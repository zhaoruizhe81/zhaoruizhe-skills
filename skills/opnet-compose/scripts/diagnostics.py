"""Classify 14.5.A diagnostics at the stage that produced them."""

import re


class EnvironmentFailure(Exception):
    pass


WRITE_MESSAGES = {
    "project": "Access of attributes in null model and null object not permitted.",
    "net": "There are missing model files.",
    "sequences": "ACV #0: attribute (tmm propagation models) is unknown (check for EMAC_EOL delimiter)",
}
WRITE_MESSAGES.update(
    {"graph_" + key: WRITE_MESSAGES[key] for key in ("net", "sequences")}
)


def check_log(stage, text):
    if stage.startswith("run-") and not text.replace("\a", "").strip():
        raise ValueError(f"{stage}: empty simulation log, missing Simulation Completed")
    if any(
        msg in text.lower()
        for msg in ("license not obtained", "license checkout failed")
    ):
        raise EnvironmentFailure(stage + ": license unavailable")
    if re.search(
        "Program Abort|Fatal Error|Unable to load specified distribution", text
    ):
        raise ValueError(f"{stage}: {text[-650:]}")
    # EMA buffers its diagnostics separately from our success marker.
    clean = text.replace("OPQ OK " + stage + "\n", "").replace(
        "OPQ OK " + stage + "\r\n", ""
    )
    messages = re.findall(r"\* Error:\s*([^\r\n]+)", clean)
    if stage.startswith("run-") and "Recoverable Error" in text:
        raise ValueError(
            f"{stage}: " + text.split("Recoverable Error", 1)[1].strip(" >|\r\n")[:400]
        )
    if clean.count("Recoverable Error") != len(messages):
        raise ValueError(f"{stage}: incomplete EMA diagnostics")
    for message in messages:
        if message.strip() != WRITE_MESSAGES.get(stage):
            raise ValueError(f"{stage}: {message}")
    return len(messages)


def generator_notes(folder):
    notes = {}
    for stage, description in WRITE_MESSAGES.items():
        log = folder / "logs" / (stage + ".log")
        if log.exists():
            count = check_log(stage, log.read_text(errors="replace"))
            if count:
                notes[stage] = {"count": count, "message": description}
    return notes
