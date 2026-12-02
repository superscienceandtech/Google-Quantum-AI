"""Opt-in GF(2^12) arithmetic candidates using logarithm tables.

This module does not replace or re-export from :mod:`dqi_decoder.field`.
It preserves the existing polynomial-basis integer encoding and modulus.

Tables are initialized at import time.  Their construction uses an independent
carryless-polynomial implementation and the fixed primitive element alpha=2.
No field operation in this module is used to build the tables.
"""

from __future__ import annotations


FIELD_DEGREE = 12
FIELD_SIZE = 1 << FIELD_DEGREE
FIELD_MODULUS_POLYNOMIAL = (1 << 12) | (1 << 6) | (1 << 4) | (1 << 1) | 1
_ELEMENT_MASK = FIELD_SIZE - 1
_ORDER = FIELD_SIZE - 1
_ALPHA = 2


def validate_element(value: object) -> int:
    if type(value) is not int:
        raise TypeError("field elements must be integers")
    if not 0 <= value < FIELD_SIZE:
        raise ValueError(f"field element must be in [0, {FIELD_SIZE - 1}]")
    return value


def add(left: int, right: int) -> int:
    validate_element(left)
    validate_element(right)
    return left ^ right


def _independent_multiply(left: int, right: int) -> int:
    product = 0
    while right:
        if right & 1:
            product ^= left
        left <<= 1
        right >>= 1
    while product.bit_length() > FIELD_DEGREE:
        product ^= FIELD_MODULUS_POLYNOMIAL << (
            product.bit_length() - FIELD_DEGREE - 1
        )
    return product & _ELEMENT_MASK


def _build_tables() -> tuple[tuple[int, ...], tuple[int, ...]]:
    exp = [0] * _ORDER
    log = [-1] * FIELD_SIZE
    value = 1
    for exponent in range(_ORDER):
        exp[exponent] = value
        log[value] = exponent
        value = _independent_multiply(value, _ALPHA)
    if value != 1:
        raise RuntimeError("candidate table construction did not cycle at GF order")
    if any(index == -1 for index in log[1:]):
        raise RuntimeError("candidate table construction missed a field element")
    return tuple(exp), tuple(log)


_EXP, _LOG = _build_tables()


def multiply(left: int, right: int) -> int:
    validate_element(left)
    validate_element(right)
    if left == 0 or right == 0:
        return 0
    exponent = _LOG[left] + _LOG[right]
    if exponent >= _ORDER:
        exponent -= _ORDER
    return _EXP[exponent]


def square(value: int) -> int:
    validate_element(value)
    if value == 0:
        return 0
    exponent = _LOG[value] * 2
    if exponent >= _ORDER:
        exponent %= _ORDER
    return _EXP[exponent]


def inverse(value: int) -> int:
    validate_element(value)
    if value == 0:
        raise ValueError("zero has no multiplicative inverse")
    exponent = (-_LOG[value]) % _ORDER
    return _EXP[exponent]


def power(base: int, exponent: int) -> int:
    validate_element(base)
    if type(exponent) is not int:
        raise TypeError("exponent must be an integer")
    if exponent < 0:
        raise ValueError("exponent must be nonnegative")
    if base == 0:
        return 1 if exponent == 0 else 0
    return _EXP[(_LOG[base] * exponent) % _ORDER]
