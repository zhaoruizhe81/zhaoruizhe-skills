"""Publish complete JSON replies without redirecting the host's streams."""
import json
import sys
from threading import RLock


COMMAND_ERRORS = (OSError, RuntimeError, ValueError, ImportError)
_write_lock = RLock()


def write_json(data, *, indent=None):
    stream = sys.stdout
    if stream is not None:
        record = json.dumps(data, ensure_ascii=False, indent=indent) + '\n'
        # Check before writing. Even surrogateescape can emit invalid UTF-8 bytes.
        if not record.isascii():
            try:
                record.encode(getattr(stream, 'encoding', None) or 'utf-8')
            except UnicodeEncodeError:
                record = json.dumps(data, indent=indent) + '\n'
        # Only the final write shares a possibly non-thread-safe text stream.
        with _write_lock:
            stream.write(record)


def command_error(command, argv, exc, *, prefix=None):
    message = str(exc) or type(exc).__name__
    flags = argv[:argv.index('--')] if '--' in argv else argv
    if '--json' in flags:
        write_json(dict(ok=False, command=command, error=message))
    else:
        prefix = prefix or f'snip {command}'
        print(f'{prefix}  {message}', file=sys.stderr)
    return 2
