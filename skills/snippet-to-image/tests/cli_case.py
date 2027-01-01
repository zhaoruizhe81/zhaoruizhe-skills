import contextlib
import io

from scripts import snip


def run_cli(*argv):
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        status = snip.main(list(argv))
    if status:
        raise SystemExit(status)
