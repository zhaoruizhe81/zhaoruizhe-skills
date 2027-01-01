"""A registry owns one discovery snapshot and all metadata derived from it."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import cache, lru_cache, wraps
import math
import os
from pathlib import Path
from threading import RLock


def plugin_timeout():
    try:
        seconds = float(os.environ.get('SNIPPET_PLUGIN_TIMEOUT', '10'))
    except ValueError:
        seconds = 0
    if not math.isfinite(seconds) or seconds <= 0:
        raise ValueError('SNIPPET_PLUGIN_TIMEOUT 必须是正数，单位为秒')
    return seconds


class _Generation:
    def __init__(self, owner, snapshot=None):
        self.owner = owner
        self.home = owner.home
        self.snapshot = snapshot
        self.functions = {}
        self.lock = RLock()

    @contextmanager
    def use(self):
        token = _current.set(self)
        try:
            yield self
        finally:
            _current.reset(token)


_current = ContextVar('snip_registry', default=None)


def _home():
    override = os.environ.get('SNIPPET_PLUGIN_HOME')
    return Path(override).expanduser().absolute() if override else Path.home() / '.config/snippet-to-image'


class PluginRegistry:
    """Pin one generation for a request or batch. Refresh only affects future users."""

    def __init__(self, home=None, *, snapshot=None):
        self.home = Path(home).expanduser().absolute() if home is not None else _home()
        self._lock = RLock()
        self._state = _Generation(self, snapshot)

    def use(self):
        return self._state.use()

    @property
    def snapshot(self):
        from .discovery import report
        with self.use():
            return report()

    def refresh(self):
        """Rescan manifests, then publish all dependent caches as a unit."""
        from .discovery import report
        with self._lock:
            next_state = _Generation(self)
            with next_state.use():
                result = report()
            self._state = next_state
            return result

    def run(self, argv):
        from scripts.snip import main
        with self.use():
            return main(argv)


default_registry = PluginRegistry()


@lru_cache(maxsize=1)
def _override(home):
    return PluginRegistry(home)


def generation():
    if state := _current.get():
        return state
    home = _home()
    return (default_registry if home == default_registry.home else _override(home))._state


def scoped(function):
    """Memoize inside the generation, so retired registries can be garbage collected."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        state = generation()
        with state.lock:
            if function not in state.functions:
                state.functions[function] = cache(function)
            cached = state.functions[function]
            # Concurrent first readers must receive the same dynamically built classes.
            if _current.get() is state:
                return cached(*args, **kwargs)
            with state.use():
                return cached(*args, **kwargs)

    def clear():
        state = generation()
        with state.lock:
            state.functions.pop(function, None)

    wrapped.cache_clear = clear
    return wrapped
