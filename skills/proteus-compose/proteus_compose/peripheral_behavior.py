"""Peripheral factories and backend-independent active-low matrix logic."""
import operator
from functools import reduce

from .validation import choice


class Behaviors:
    """One registry per interface. Only application code can supply factories."""

    def __init__(self):
        self._factories = {}

    def register(self, name):
        def install(factory):
            if not isinstance(name, str) or not name.strip() or not callable(factory):
                raise ValueError('外设模型需要非空名称和工厂')
            if name in self._factories:
                raise ValueError(f'外设模型重复注册 {name}')
            self._factories[name] = factory
            return factory
        return install

    def names(self):
        return tuple(self._factories)

    def create(self, name, path, *args, **kwargs):
        choice(name, path, self._factories)
        return self._factories[name](*args, **kwargs)


def matrix_low_columns(row_levels, contacts, columns, *, ops=operator):
    """One row mask per column. Lower the same logic to integers or simulator expressions."""
    terms = (ops.mul(ops.ne(ops.and_(row_levels, mask), mask), column)
             for mask, column in zip(contacts, columns, strict=True))
    return reduce(ops.or_, terms)
