"""Publish complete JSON replies without redirecting the host's streams."""
import json
import sys
from threading import RLock


_write_lock = RLock()


def write_json(data, *, indent=None):
    record = json.dumps(data, ensure_ascii=False, indent=indent) + '\n'
    stream = sys.stdout
    if stream is not None:
        # Only the final write shares a possibly non-thread-safe text stream.
        with _write_lock:
            stream.write(record)
