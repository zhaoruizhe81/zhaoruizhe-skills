"""Flat Java packages as shown in Eclipse's Package Explorer."""
from collections import defaultdict
from pathlib import PureWindowsPath


def _maven_sources(path, entries):
    return [path / kind / 'java' for kind in ('main', 'test')
            if path / kind / 'java' in entries and entries[path / kind / 'java'].folder]


def package_rows(entries, selected):
    root = PureWindowsPath()
    children = defaultdict(list)
    for path in entries:
        children[path.parent].append(path)
    for siblings in children.values():
        siblings.sort(key=lambda p: not entries[p].folder)
    rows = []

    def add(path, name, kind, depth, nested=False):
        entry = entries.get(path)
        expanded = entry.expanded if entry and entry.expanded is not None else nested
        if not expanded and selected and path in selected.parents:
            raise ValueError(f'--project-tree selected path is inside collapsed folder {path.as_posix()}')
        rows.append(dict(name=name, path=path.as_posix(), depth=depth, kind=kind, expanded=expanded,
                         hasChildren=nested, selected=path == selected))
        return expanded

    library = next((p for p in children[root] if p.name.startswith('JRE System Library')), None)
    library = library or PureWindowsPath('JRE System Library [JavaSE-21]')
    add(library, library.name, 'library', 1)
    stack = [(p, 1, p.name) for p in reversed(children[root]) if p != library]
    while stack:
        path, depth, name = stack.pop()
        nested = children[path]
        if not entries[path].folder:
            add(path, path.name, 'maven' if path.name == 'pom.xml' else 'file', depth)
            continue
        # Eclipse lists Maven source roots directly, without intermediate src/main folders.
        src = path.name.lower() == 'src'
        sources = _maven_sources(path, entries) if src else []
        if sources:
            prefixes = {p.parent for p in sources}
            if all(p != selected and entries[p].expanded is None and all(
                    child in prefixes or child in sources for child in children[p]) for p in (path, *prefixes)):
                stack.extend((p, depth, '/'.join(p.parts[-3:])) for p in reversed(sources))
                continue
        java = path.name.lower() == 'java' and path.parent.name.lower() in ('main', 'test')
        if not (src and not sources or java):
            if add(path, name, 'folder', depth, bool(nested)):
                stack.extend((p, depth + 1, p.name) for p in reversed(nested))
            continue
        if not add(path, name, 'source', depth, bool(nested)):
            continue
        # Each package containing files has a row, including packages with subpackages.
        pending = [path]
        while pending:
            folder = pending.pop()
            dirs = [p for p in children[folder] if entries[p].folder]
            files = [p for p in children[folder] if not entries[p].folder]
            show = folder != path and (files or not dirs or entries[folder].expanded is not None or folder == selected)
            if show or (folder == path and files):
                label = '.'.join(folder.relative_to(path).parts) or '(default package)'
                key = folder if folder != path else folder / '(default package)'
                if add(key, label, 'package', depth + 1, bool(files or dirs)):
                    for file in files:
                        add(file, file.name, 'file', depth + 2)
                else:
                    continue
            pending.extend(reversed(dirs))
    return rows
