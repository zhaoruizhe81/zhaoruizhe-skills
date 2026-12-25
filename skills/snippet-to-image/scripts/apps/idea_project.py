"""Project-relative display paths shared by Java editors, with IDEA's default tree layout."""
from collections import defaultdict
from pathlib import PureWindowsPath

from ..content.project import ProjectEntry, project_document
from .editor import label


def _path(raw, option, root):
    text = label(raw, option)
    path = PureWindowsPath(text)
    if path.anchor or path.parts[:1] == ('~',):
        if not path.is_relative_to(root) or not (root.anchor or root.parts[:1] == ('~',)):
            raise ValueError(f'--{option} path must be relative or inside --project: {text}')
        path = path.relative_to(root)
    if not path.name or '..' in path.parts:
        raise ValueError(f'--{option} requires a path inside the project: {text}')
    if option == 'tabs' and text.endswith(('/', '\\')):
        raise ValueError(f'--tabs expects a file, not a directory: {text}')
    return path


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


def _hints(tabs):
    """Use the shortest distinguishing parent suffix for duplicate tab names."""
    groups = defaultdict(set)
    for path in tabs:
        groups[path.name.lower()].add(path.parent)
    hints = []
    for path in tabs:
        parents = groups[path.name.lower()]
        if len(parents) == 1:
            hints.append('')
            continue
        parts = path.parent.parts
        for size in range(1, len(parts) + 1):
            suffix = PureWindowsPath(*parts[-size:])
            if not any(other != path.parent and PureWindowsPath(*other.parts[-size:]) == suffix
                       for other in parents):
                hints.append(suffix.as_posix())
                break
        else:
            hints.append('./' + path.parent.as_posix() if parts else './')
    return hints


def _root(config, request):
    project = label(request.project, 'project') if request.project is not None else 'demo'
    root = PureWindowsPath(project)
    if root.is_absolute():
        config['projectPath'] = str(root)
    elif project.startswith(('~/', '/')):
        config['projectPath'] = project
    config['project'] = root.name if 'projectPath' in config and root.name else project
    return root


def _add(entries, path, entry, option):
    for part in (*reversed(path.parents[:-1]), path):
        node = entry if part == path else ProjectEntry(part.as_posix() + '/')
        previous = entries.get(part)
        if previous and previous.folder != node.folder:
            raise ValueError(f'--{option} file and directory conflict at {part.as_posix()}')
        if not previous or (part == path and option == 'project-tree'):
            entries[part] = node


def _nodes(paths, root):
    entries = {}
    for value in paths:
        node = ProjectEntry(label(value, 'project-tree')) if isinstance(value, str) else value
        _add(entries, _path(node.path, 'project-tree', root), node, 'project-tree')
    return entries


def project_only(config, plan, *, rows=None):
    request = plan.request
    root = _root(config, request)
    entries = _nodes(request.project_tree or project_document(plan.raw), root)
    selected = [path for path, entry in entries.items() if entry.selected]
    if len(selected) > 1:
        raise ValueError('--project-tree expects at most one selected node')
    config.update(projectTree=(rows or _rows)(entries, selected[0] if selected else None), rootSelected=not selected,
                  rootExpanded=True, code=None, console=None)
    return config


def project_settings(config, request, source_path, *, rows=_rows, source_root=None):
    """Merge open tabs with declared files and folders, resolving bare filenames once."""
    root = _root(config, request)
    relative = None
    # Never display the source's absolute host path or inspect neighboring files.
    if source_root is None and config['frame'] == 'workspace' and source_path and source_path.is_relative_to(request.base):
        candidate = source_path.relative_to(request.base)
        if '..' not in candidate.parts and len(candidate.parts) > 1:
            relative = PureWindowsPath(candidate)
            if not request.tabs and not request.project_tree:
                config['tabs'] = [relative.as_posix()]
    if source_root is None and not request.project_tree and 'projectPath' not in config and not any(
            '/' in name or '\\' in name for name in config['tabs']):
        return

    entries = _nodes(request.project_tree, root)
    files = defaultdict(list)
    for path, entry in entries.items():
        if entry.selected:
            raise ValueError('selected is for --view project. Choose the workspace file with --active-tab')
        if not entry.folder:
            files[path.name.lower()].append(path)
    tabs = []
    for raw in config['tabs']:
        path = _path(raw, 'tabs', root)
        if '/' not in raw and '\\' not in raw:
            candidates = files[path.name.lower()]
            if not request.tabs and relative and (not candidates or relative in candidates):
                path = relative
            elif len(candidates) == 1:
                path = candidates[0]
            elif len(candidates) > 1:
                raise ValueError(f'--tabs needs a project-relative path for ambiguous file {path.name}')
            elif source_root is not None and path.suffix.lower() == '.java':
                path = source_root / path
        _add(entries, path, ProjectEntry(path.as_posix()), 'tabs')
        tabs.append(path)
    config['tabs'] = [path.name for path in tabs]
    config['tabHints'] = _hints(tabs)
    if config['frame'] == 'workspace':
        config['projectTree'] = rows(entries, tabs[config['activeTab'] - 1])
