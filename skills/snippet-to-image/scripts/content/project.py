"""Read display-only project paths and freeze optional IDEA node metadata."""
import json
from dataclasses import dataclass
from pathlib import PureWindowsPath


@dataclass(frozen=True)
class ProjectEntry:
    path: str
    module: str | None = None
    status: str | None = None
    expanded: bool | None = None
    selected: bool = False

    @property
    def folder(self):
        return self.path.endswith(('/', '\\')) or self.module is not None or self.expanded is not None


_FIELDS = {'path', 'module', 'status', 'expanded', 'selected', 'children'}
_STATUSES = ('ignored', 'unversioned', 'modified', 'added', 'deleted')


def project_entries(value):
    """Flatten nested JSON before request construction. Keep simple path strings intact."""
    items = value if isinstance(value, list) else [value]
    if not items:
        raise ValueError('requires at least one project path')
    result = []
    stack = [('', item) for item in reversed(items)]
    while stack:
        parent, item = stack.pop()
        obj = item if isinstance(item, dict) else {'path': item}
        if extra := obj.keys() - _FIELDS:
            raise ValueError(f'unknown project field {sorted(extra)[0]}')
        path = obj.get('path')
        if not isinstance(path, str) or not path.strip() or not path.isprintable():
            raise ValueError('requires a printable project path')
        path = path.strip()
        if parent and (PureWindowsPath(path).anchor or path.startswith(('~/', '~\\'))):
            raise ValueError(f'child paths must be relative: {path}')
        path = parent + path
        if isinstance(item, str):
            result.append(path)
            continue
        for key in ('selected', 'expanded'):
            if key in obj and not isinstance(obj[key], bool):
                raise ValueError(f'{key} must be a boolean for {path}')
        if 'status' in obj and obj['status'] not in _STATUSES:
            raise ValueError(f"status must be one of {', '.join(_STATUSES)} for {path}")
        module = obj.get('module')
        if 'module' in obj and (not isinstance(module, str) or not module.strip() or not module.isprintable()):
            raise ValueError(f'module must be a nonempty label for {path}')
        if 'children' in obj:
            if not isinstance(obj['children'], list):
                raise ValueError(f'children must be a list for {path}')
            path = path.rstrip('/\\') + '/'
            stack.extend((path, child) for child in reversed(obj['children']))
        result.append(ProjectEntry(path, module.strip() if module else None, obj.get('status'),
                                   obj.get('expanded'), obj.get('selected', False)))
    return result


def project_document(text):
    """A plain path per line, or the same JSON array accepted by project_tree."""
    data = text.strip()
    if data.startswith(('[', '{')):
        return project_entries(json.loads(data))
    return project_entries([line for line in data.splitlines() if line.strip()])
