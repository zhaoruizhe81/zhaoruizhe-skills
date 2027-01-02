"""Run one external entry or hook in a disposable interpreter with a bounded JSON reply."""
import inspect
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

from scripts.apps.registry import Registry
from scripts.core.limits import MAX_INPUT_BYTES
from . import _protocol, discovery
from .declarations import compile_entry
from .lifecycle import PluginRegistry, plugin_timeout
from .runtime import _checked_registry, register_plugins


_ROOT = Path(__file__).resolve().parents[2]
_SEQUENCES = ('rules', 'query.splitter', 'template.paginate')


def _json(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')


def _exchange(payload, timeout):
    # A private file bounds host reads and avoids waiting for inherited pipes at shutdown.
    env = {**os.environ, 'SNIPPET_PLUGIN_HOME': str(discovery.home())}
    # -m needs the package root on sys.path. Ignore PYTHON* and user site packages,
    # then restore the caller's directory in the child before loading any plugin.
    command = [sys.executable, '-E', '-s', '-B', '-m', 'scripts.plugins.worker', os.getcwd()]
    with tempfile.TemporaryFile() as output:
        with subprocess.Popen(command, cwd=_ROOT, env=env,
                              stdin=subprocess.PIPE, stdout=output, stderr=subprocess.DEVNULL,
                              start_new_session=os.name == 'posix') as child:
            try:
                child.communicate(payload, timeout=timeout)
            except subprocess.TimeoutExpired:
                raise ValueError(f'插件进程超时（{timeout:g} 秒）') from None
            finally:
                # Stop helpers left behind by a crashing, stuck or already exited provider.
                if os.name == 'posix':
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                elif child.returncode is None:
                    child.kill()
        if child.returncode:
            raise ValueError(f'插件进程异常退出（退出码 {child.returncode}）')
        size = output.seek(0, os.SEEK_END)
        if size > MAX_INPUT_BYTES:
            raise ValueError('插件进程返回数据过大')
        output.seek(0)
        try:
            reply = json.loads(output.read(size), object_pairs_hook=discovery._unique)
            if not isinstance(reply, dict) or len(reply) != 1:
                raise ValueError
            _json(reply)  # Reject lone surrogates, NaN and overflowing numbers.
        except (ValueError, RecursionError) as exc:
            raise ValueError('插件进程异常退出或返回无效 JSON') from exc
    if isinstance(reply.get('error'), str):
        raise ValueError(reply['error'])
    if 'result' not in reply:
        raise ValueError('插件进程返回格式错误')
    return reply['result']


def call(plugin, hook, view=None, framed=False, *args, clock=None):
    timeout = plugin_timeout()
    payload = dict(path=str(plugin.path), data=plugin.data, hook=hook, view=view, framed=framed,
                   params=_protocol.arguments(hook, args, clock))
    if hook != 'describe':
        # Request includes fields from the whole generation, even if a sibling has
        # since been disabled. Send the declarations, never classes or callables.
        payload['providers'] = [(str(p.path), p.data, p.builtin) for p in discovery.active() if p.id != plugin.id]
    return _protocol.result(hook, _exchange(_json(payload), timeout), args)


def _signature(fn, count, **kwargs):
    if inspect.iscoroutinefunction(fn) or inspect.isasyncgenfunction(fn):
        raise ValueError('expected a synchronous hook')
    inspect.signature(fn).bind(*([None] * count), **kwargs)


def _check(registry):
    for spec in (*registry.views.values(), *registry.framed.values()):
        if not spec.template:
            raise ValueError('external views require a window template')
        _signature(spec.template.configure, 1, clock=None)
        _signature(spec.template.defaults, 1)
        for fn, count in ((spec.template.paginate, 2), (spec.validate, 2), (spec.rules, 2),
                          (spec.binary, 1), (spec.query and spec.query.splitter, 1)):
            if fn is not None:
                _signature(fn, count)
        if type(spec.grid) is not bool:
            _signature(spec.grid, 1)
    for fn in registry.inheritance.values():
        _signature(fn, 3)


def _run(plugin, hook, view, framed, params):
    if hook == 'describe':
        registry, data = compile_entry(plugin)
        _check(registry)
        return data
    if plugin.data.get('provider') == 'registry':
        registry = _checked_registry(plugin)
    else:
        configure = discovery.load_module(plugin, plugin.data['entry'][:-3]).configure
        if not callable(configure):
            raise ValueError('expected a callable configure')
        registry = Registry()
        register_plugins(registry, [plugin], configure=configure)
    _check(registry)
    if hook == 'check':
        return None
    if hook == 'inherit':
        spec = registry.inheritance[plugin.id]
    else:
        spec = (registry.framed if framed else registry.views)[plugin.id, view]
    return _protocol.invoke(spec, hook, params)


def _respond(stream, hook, value):
    # Iterate generators inside the worker, with the same deadline and byte budget.
    many = hook in _SEQUENCES
    if many and isinstance(value, (str, bytes, dict)):
        raise ValueError(f'{hook} requires an iterable of records')
    stream.write(b'{"result":[' if many else b'{"result":')
    for index, item in enumerate(value if many else (value,)):
        if index:
            stream.write(b',')
        chunk = _json(item)
        if stream.tell() + len(chunk) + 2 > MAX_INPUT_BYTES:
            raise ValueError('插件进程返回数据过大')
        stream.write(chunk)
    stream.write(b']}' if many else b'}')


def _snapshot(plugin, providers):
    if providers is None:
        # A development copy can have incomplete views and shadow an installed version.
        return discovery.snapshot(exclude=plugin.id)
    plugins = [discovery.Plugin(data['id'], Path(path), data, builtin) for path, data, builtin in providers]
    plugins.append(plugin)
    active = tuple(sorted(plugins, key=lambda p: (p.data.get('order', 1000), p.id)))
    return discovery.Snapshot(active, active, frozenset(), ())


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('expected the worker directory')
    os.chdir(sys.argv.pop())
    # Keep both print() and direct writes to stdout out of the protocol.
    with os.fdopen(os.dup(1), 'wb') as output:
        os.dup2(2, 1)
        try:
            task = json.load(sys.stdin.buffer)
            data = task.pop('data')
            plugin = discovery.Plugin(data['id'], Path(task.pop('path')), data)
            state = _snapshot(plugin, task.pop('providers', None))
            with PluginRegistry(snapshot=state).use():
                _respond(output, task['hook'], _run(plugin, **task))
        except BaseException as exc:
            output.seek(0)
            output.truncate()
            message = f'{type(exc).__name__}: {exc}'[:4096].encode('utf-8', 'replace').decode('utf-8')
            output.write(_json(dict(error=message)))
