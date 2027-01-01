"""File checks, stable JSON fingerprints and report output for captured evidence."""

import json
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class EvidenceMissing(RuntimeError):
    """A required capture is unavailable for review."""


def sha(data):
    return sha256(data).hexdigest()


def digest(path):
    return sha(path.read_bytes())


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)


def fingerprint(value):
    return sha(canonical(value).encode('utf-8'))


def evidence_file(folder, name, expected=None):
    """Check a captured file before reading it or copying it into a replay."""
    path = folder / name
    if path.is_symlink() or not path.is_file():
        raise EvidenceMissing(f'缺少采集证据 {name}')
    if expected is not None and digest(path) != expected:
        raise ValueError(f'{name} 摘要不符')
    return path


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def save(path, obj):
    """Engine traces preserve insertion order, unlike sorted pipeline reports."""
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
