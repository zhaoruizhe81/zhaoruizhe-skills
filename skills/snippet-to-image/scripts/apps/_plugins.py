"""The only list of built-in workspaces. No discovery or request-dependent imports."""
from importlib import import_module


# Keep CLI view order and the original template order in published inventories.
# Append one (folder, template order) pair per new workspace.
_BUILTINS = (
    ('xshell', 10), ('navicat', 12), ('vmware', 9), ('wireshark', 11),
    ('doubao', 16), ('jimeng', 25), ('haimian', 28), ('deepseek', 17), ('kimi', 18), ('coze', 23),
    ('qwen', 19), ('yuanbao', 20), ('wenxin', 21), ('xinghuo', 22), ('bailian', 24),
    ('wanxiang', 26), ('kling', 27),
    ('idea', 13), ('eclipse', 14), ('jupyter', 15), ('hadoop', 7), ('spark', 8),
    ('ensp', 6), ('packet-tracer', 5), ('windows-server', 4), ('windows-client', 3),
    ('ssms', 2), ('access', 1),
    ('vscode', 29), ('pycharm', 30), ('devcpp', 31), ('keil', 32), ('python-idle', 33),
    ('cmd', 34), ('powershell', 35), ('ubuntu', 36), ('mysql', 37),
)


# Preset order is public. The second column preserves the independent view order.
# Navicat registers its text and framed views together in its workspace plugin.
_DOCUMENTS = (
    ('navicat', None), ('idea', 2), ('pycharm', 3), ('keil', 5), ('vscode', 1),
    ('cmd', 7), ('devcpp', 4), ('powershell', 8), ('ubuntu', 9), ('mysql', 10), ('python-idle', 6),
)


def documents(*, views=False):
    entries = _DOCUMENTS
    if views:
        entries = sorted((pair for pair in entries if pair[1] is not None), key=lambda pair: pair[1])
    for folder, _ in entries:
        yield folder, import_module(f'gui.{folder}.document')


def plugins():
    for folder, _ in _BUILTINS:
        yield folder, import_module(f'gui.{folder}.plugin')


def surfaces():
    for folder, _ in sorted(_BUILTINS, key=lambda pair: pair[1]):
        declarations = import_module(f'gui.{folder}.surface').SURFACES
        for path, surface in declarations.items():
            if path.split('/')[0] != folder:
                raise ValueError(f'{folder} cannot declare a surface for {path}')
            yield path, surface
