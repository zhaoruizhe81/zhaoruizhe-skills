"""IDEA source folders, compact packages and project tree defaults."""
from collections import defaultdict
from pathlib import PureWindowsPath

from scripts.apps import java_project


def _kind(path, entries):
    entry = entries[path]
    name = path.name.lower()
    if not entry.folder:
        return 'maven' if name == 'pom.xml' else 'file'
    if entry.module:
        return 'module'
    parents = [part.lower() for part in path.parts[:-1]]
    if 'java' in parents or 'kotlin' in parents:
        return 'package'
    # In a Maven layout src/main/java, rather than src itself, is the source root.
    if (name == 'src' and path / 'main' in entries) or (
            name == 'test' and path.parent.name.lower() == 'src' and path.parent / 'main' in entries):
        return 'folder'
    if name in ('out', 'target', 'build'):
        return 'excluded'
    if name in ('test', 'tests') or (name in ('java', 'kotlin') and path.parent.name.lower() == 'test'):
        return 'test'
    if name in ('java', 'kotlin', 'src'):
        return 'source'
    if parents and parents[0] == 'src' and path.parts[1].lower() not in ('main', 'test', 'resources'):
        return 'package'
    return 'folder'


def _rows(entries, selected):
    children = defaultdict(list)
    kinds = {path: _kind(path, entries) for path in entries}
    for path in entries:
        children[path.parent].append(path)
    # Folders precede files at each level, preserving caller order within a group.
    for siblings in children.values():
        siblings.sort(key=lambda path: not entries[path].folder)
    rows = []
    stack = [(path, 1) for path in reversed(children[PureWindowsPath()])]
    while stack:
        path, depth = stack.pop()
        name = path.name
        # IDEA compacts empty intermediate Java packages, keeping their real paths for selection.
        if kinds[path] == 'package' and any(p.lower() in ('java', 'kotlin') for p in path.parts[:-1]):
            while len(children[path]) == 1 and path != selected:
                child = children[path][0]
                if entries[path].expanded is not None or entries[path].status or kinds[child] != 'package':
                    break
                path = child
                name += '.' + path.name
        entry = entries[path]
        nested = children[path]
        expanded = bool(nested) if entry.expanded is None else entry.expanded
        row = dict(name=name, path=path.as_posix(), depth=depth, kind=kinds[path],
                   expanded=expanded, selected=path == selected)
        if entry.module:
            row['module'] = entry.module
        if entry.status:
            row['status'] = entry.status
        rows.append(row)
        if expanded:
            stack.extend((child, depth + 1) for child in reversed(nested))
        elif selected and path in selected.parents:
            raise ValueError(f'--project-tree selected path is inside collapsed folder {path.as_posix()}')
    return rows


def project_only(config, plan, *, rows=None):
    return java_project.project_only(config, plan, rows=rows or _rows)


def project_settings(config, request, source_path, *, rows=_rows, source_root=None):
    return java_project.project_settings(config, request, source_path, rows=rows, source_root=source_root)
