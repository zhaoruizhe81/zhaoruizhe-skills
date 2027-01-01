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
    def bind(self):
        """Select a home and cache scope without forcing discovery."""
        token = _current.set(self)
        try:
            yield self
        finally:
            _current.reset(token)

    @contextmanager
    def use(self):
        with self.bind():
            if self.snapshot is None:
                from .discovery import report
                report()
            yield self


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

    @contextmanager
    def use(self):
        with self._state.use() as state:
            yield state

    @property
    def snapshot(self):
        with self.use() as state:
            return state.snapshot

    def refresh(self):
        """Rescan manifests, then publish all dependent caches as a unit."""
        with self._lock:
            with _Generation(self).use() as next_state:
                self._state = next_state
                return next_state.snapshot

    def run(self, argv):
        from scripts.arguments import HelpExit
        from scripts.snip import main
        with self._state.bind():
            try:
                return main(argv)
            except HelpExit as exc:
                return exc.code


default_registry = PluginRegistry()
_override_lock = RLock()


@lru_cache(maxsize=1)
def _override(home):
    return PluginRegistry(home)


def generation():
    if state := _current.get():
        return state
    home = _home()
    if home == default_registry.home:
        return default_registry._state
    # lru_cache alone can construct several registries on concurrent misses.
    with _override_lock:
        return _override(home)._state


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
            # Discovery itself uses scoped helpers when validating assets.
            with state.bind():
                return cached(*args, **kwargs)

    def clear():
        state = generation()
        with state.lock:
            state.functions.pop(function, None)

    wrapped.cache_clear = clear
    return wrapped
