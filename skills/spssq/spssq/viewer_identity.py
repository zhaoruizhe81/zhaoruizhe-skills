"""Shared checks for the run and Viewer names allocated by Run.create."""

import re

_RUN = re.compile(r"[0-9]{8}-[0-9]{6}-([0-9a-f]{12})")


def validate_output(run_id, output):
    match = _RUN.fullmatch(run_id) if isinstance(run_id, str) else None
    if not match or output != "Spssq_" + match[1]:
        raise ValueError("运行编号与专用查看器名称不符")
    return output


def matches_viewer(title, output):
    """A Viewer title must identify exactly one session document."""
    if not isinstance(title, str) or not isinstance(output, str):
        return False
    match = re.fullmatch(r"[^\[\]]*\[([^\[\]]+)\][^\[\]]*", title)
    return match is not None and match[1].casefold() == output.casefold()
