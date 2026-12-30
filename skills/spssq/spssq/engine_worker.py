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
    return {k: payload[k] for k in ("version", "assignment_id", "question") if k in payload}


def submit(spss, request):
    root = Path(request["root"])
    syntax = (root / "analysis.sps").read_bytes()
    code = syntax.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    if "job_id" in request:
        identity = binding(request)
        if identity and (
            identity.get("version") != 2
            or len(identity) != 3
            or (identity["assignment_id"] is not None and not identity["question"])
        ):
            raise ValueError("invalid engine binding")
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
    request = {}
    try:
        payload = json.loads(Path(req).read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("invalid engine request")
        request = payload
        request.pop("_dispatched", None)
        import spss

        reply = dict(ok=True, data=submit(spss, request))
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
        reply.update(
            binding(request), job_id=request["job_id"], inputs=request["sha256"], pid=os.getpid()
        )
        # This survives loss of the bridge response or of the waiting CLI.
        publish(Path(request["root"]) / "receipt.json", reply)
    publish(Path(res), reply)


if __name__ == "__main__":
    main(*sys.argv[1:])
