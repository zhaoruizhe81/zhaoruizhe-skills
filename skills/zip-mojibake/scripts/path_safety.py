"""Plan portable relative archive paths without accessing the filesystem."""

import re
from posixpath import splitext
from unicodedata import normalize


class UnsafePath(ValueError):
    """The entry cannot be interpreted as a safe relative path."""


_FORBIDDEN = re.compile(r'[<>:"|?*\x00-\x1f]')
_DEVICE = re.compile(r'CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]', re.I)
_LIMIT = 255  # UTF-8 bytes per component, including extension and counter


def _parts(name: str) -> list[str]:
    path = name.replace('\\', '/')
    parts = [p for p in path.split('/') if p not in ('', '.')]
    if (not parts or path.startswith('/') or re.search(r'[\x00\ud800-\udfff]', path)
            or any(p.rstrip(' ') == '..' or re.match(r'[A-Za-z]:', p) for p in parts)):
        raise UnsafePath(f'unsafe archive path: {name!r}')
    return parts


def _fit(name: str, is_dir: bool, counter: str = '') -> str:
    stem, ext = (name, '') if is_dir else splitext(name)
    if len(name.encode()) + len(counter) <= _LIMIT:
        return stem + counter + ext
    if is_dir and name.endswith('_extracted'):
        stem, counter = name.removesuffix('_extracted'), '_extracted' + counter
    budget = _LIMIT - len(counter) - len(ext.encode())
    if budget < 4:  # An oversized extension leaves no room for a UTF-8 character.
        stem, ext, budget = name, '', _LIMIT - len(counter)
    stem = stem.encode()[:budget].decode(errors='ignore')
    if stem.endswith((' ', '.')):
        stem = stem[:-1] + '_'
    return stem + counter + ext


def _clean(raw: str, is_dir: bool, strict: bool) -> str:
    name = normalize('NFC', raw)
    safe = _FORBIDDEN.sub('_', name).rstrip(' .') or '_'
    if _DEVICE.fullmatch(safe.partition('.')[0].rstrip(' ')):
        safe = '_' + safe
    safe = _fit(safe, is_dir)
    if strict and safe != name:
        raise ValueError(f'non-portable archive component: {raw!r}')
    return safe


class _Directory:
    def __init__(self, name: str, explicit: bool = False):
        self.name = name
        self.explicit = explicit
        self.source: dict[str, _Directory] = {}
        self.output: dict[str, _Directory] = {}
        self.used: dict[str, int] = {}  # folded name -> next counter to try

    def allocate(self, name: str, is_dir: bool, strict: bool) -> str:
        key = normalize('NFC', name.casefold())
        candidate = name
        if strict and key in self.used:
            raise ValueError(f'archive path conflict: {name!r}')
        base = key
        while key in self.used:
            number = self.used[base]
            self.used[base] += 1
            candidate = _fit(name, is_dir, f' ({number})')
            key = normalize('NFC', candidate.casefold())
        self.used[key] = 2
        return candidate


class PathPlan:
    """Allocate one archive's names in entry order, including implicit parents."""

    def __init__(self, on_conflict: str = 'rename'):
        if on_conflict not in ('rename', 'error'):
            raise ValueError(f'unknown conflict policy: {on_conflict!r}')
        self._strict = on_conflict == 'error'
        self._root = _Directory('')

    def claim(self, name: str, is_dir: bool = False) -> str:
        return self._plan(name, is_dir, reserve=False)

    def reserve_dir(self, name: str) -> str:
        """Reserve a fresh leaf under the already planned parent path."""
        return self._plan(name, True, reserve=True)

    def _plan(self, name: str, is_dir: bool, reserve: bool) -> str:
        parts = _parts(name)
        cleaned = [_clean(p, is_dir or i < len(parts) - 1, self._strict)
                   for i, p in enumerate(parts)]
        parent = self._root
        result = []
        for i, raw in enumerate(parts):
            last = i == len(parts) - 1
            if last and not is_dir:
                result.append(parent.allocate(cleaned[i], False, self._strict))
                break
            # Only exact source spellings share a subtree. Generated paths
            # instead refer to the assigned names of already planned parents.
            child = (parent.output if reserve else parent.source).get(raw)
            if child and (not last or (not reserve and not child.explicit)):
                if last:
                    child.explicit = True
            else:
                assigned = parent.allocate(cleaned[i], True, self._strict)
                child = _Directory(assigned, explicit=last)
                parent.output[assigned] = child
                if not reserve:
                    parent.source.setdefault(raw, child)
            result.append(child.name)
            parent = child
        return '/'.join(result)
