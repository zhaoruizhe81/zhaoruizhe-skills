"""Checks common to the two static cluster data formats."""
from .scene import fields


def record(raw, label, **defaults):
    result = fields(raw, label, **defaults)
    for key, value in result.items():
        if type(value) is int and not 0 <= value <= 2**53 - 1:
            raise ValueError(f'{label}.{key} must be a nonnegative, JS-safe integer')
    return result


def unique(rows, key, label):
    index = {}
    for row in rows:
        value = row[key]
        if isinstance(value, str) and not value.strip():
            raise ValueError(f'{label}.{key} cannot be empty')
        if value in index:
            raise ValueError(f'duplicate {label}.{key}: {value}')
        index[value] = row
    return index


def derived(row, raw, label, **values):
    """Keep asserted totals honest even when they are also given in the input."""
    for key, value in values.items():
        if key in raw and row[key] != value:
            raise ValueError(f'{label}.{key} conflicts with its detail rows (expected {value})')
        row[key] = value
