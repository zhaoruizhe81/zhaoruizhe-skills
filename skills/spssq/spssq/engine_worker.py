"""One external IBM Python session. Keep compatible with Statistics 27 Python 3.8."""

import hashlib
import json
import os
import sys
import time
import uuid
from pathlib import Path


def publish(path, value):
    """Publish only complete JSON, including when a polling reader has the file open."""
    tmp = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        with tmp.open("x", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(6):
            try:
                tmp.replace(path)
                return
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.02)
    finally:
        tmp.unlink(missing_ok=True)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def literal(path):
    return "'" + path.as_posix().replace("'", "''") + "'"


def binding(payload):
    # A v1 request has none of these fields. A v2 null is an explicit lack of binding.
    keys = ("version", "assignment_id", "question", "parameters_sha256")
    return {k: payload[k] for k in keys if k in payload}


def parameters_sha256(request):
    """Hash the entire wire request except the digest itself, before execution mutates it."""
    payload = dict(request)
    payload.pop("parameters_sha256", None)
    text = json.dumps(
        payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def request_binding(request):
    identity = binding(request)
    if not identity:
        return identity
    version = identity.get("version")
    if (
        type(version) is not int
        or version not in (2, 3)
        or "assignment_id" not in identity
        or "question" not in identity
        or (identity["assignment_id"] is not None and not identity["question"])
        or ("parameters_sha256" in identity) != (version == 3)
    ):
        raise ValueError("invalid engine binding")
    if version == 3:
        actual = parameters_sha256(request)
        if (
            request.get("action") != "engine"
            or not request.get("job_id")
            or actual != identity["parameters_sha256"]
        ):
            raise ValueError("engine request parameters_sha256 mismatch")
        identity["parameters_sha256"] = actual
    return identity


def submit(spss, request, *, identity=None):
    if identity is None:
        identity = request_binding(request)
    root = Path(request["root"])
    syntax = (root / "analysis.sps").read_bytes()
    code = syntax.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    if "job_id" in request:
        inputs = {"analysis.sps": hashlib.sha256(syntax).hexdigest()}
        if request["has_data"]:
            inputs["input.sav"] = digest(root / "input.sav")
        if inputs != request["sha256"]:
            raise ValueError("input hash mismatch")
    language = {"zh": "SCHINESE", "en": "ENGLISH"}[request["language"]]
    warnings = []

    def run(command):
        spss.Submit(command)
        level = spss.GetLastErrorLevel()
        if level:
            msg = spss.GetLastErrorMessage()
            if level >= 3:
                raise RuntimeError("SPSS %s %s" % (level, msg))
            warnings.append(dict(level=level, message=msg))

    spss.StartSPSS()
    try:
        spss.SetOutput("off")
        run("CD %s." % literal(root))
        run("SET OLANG=%s." % language)
        if request["has_data"]:
            run("GET FILE=%s." % literal(root / "input.sav"))
        for fmt, filename in [("SPV", "output.spv"), ("OXML", "output.xml")]:
            path = root / filename
            if path.exists():
                raise FileExistsError(str(path))
            run(
                "OMS /TAG='spssq%s' /SELECT ALL /DESTINATION FORMAT=%s OUTFILE=%s VIEWER=NO."
                % (fmt, fmt, literal(path))
            )
        if "job_id" in request:
            publish(root / "dispatch.json", dict(identity, job_id=request["job_id"], pid=os.getpid()))
        request["_dispatched"] = True
        try:
            run(code)
        finally:
            run("OMSEND TAG=['spssqSPV' 'spssqOXML'].")
        return dict(plugin=spss.GetDefaultPlugInVersion(), warnings=warnings)
    finally:
        spss.StopSPSS()


def main(req, res):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError("duplicate engine request field")
        return obj

    request = {}
    identity = {}
    try:
        payload = json.loads(Path(req).read_text(encoding="utf-8"), object_pairs_hook=unique)
        if not isinstance(payload, dict):
            raise ValueError("invalid engine request")
        if "_dispatched" in payload:
            raise ValueError("invalid dispatch state in request")
        identity = request_binding(payload)
        expected = os.environ.get("SPSSQ_PARAMETERS_SHA256")
        if expected and identity.get("parameters_sha256") != expected:
            raise ValueError("launcher parameters_sha256 mismatch")
        request = payload
        import spss

        reply = dict(ok=True, data=submit(spss, request, identity=identity))
        if "job_id" in request:
            root = Path(request["root"])
            reply["outputs"] = {name: digest(root / name) for name in ("output.spv", "output.xml")}
    except Exception as exc:
        reply = dict(
            ok=False,
            error="%s: %s" % (type(exc).__name__, exc),
        )
    reply["dispatched"] = bool(request.get("_dispatched"))
    if {"job_id", "root", "sha256"} <= request.keys():
        reply.update(identity, job_id=request["job_id"], inputs=request["sha256"], pid=os.getpid())
        # This survives loss of the bridge response or of the waiting CLI.
        publish(Path(request["root"]) / "receipt.json", reply)
    publish(Path(res), reply)


if __name__ == "__main__":
    main(*sys.argv[1:])
