"""Inclusive limits in the decimal representation used by plans and measured records."""

from decimal import Decimal


def delta(value, reference):
    return Decimal(str(value)) - Decimal(str(reference))


def within(value, reference, tolerance):
    return abs(delta(value, reference)) <= Decimal(str(tolerance))
