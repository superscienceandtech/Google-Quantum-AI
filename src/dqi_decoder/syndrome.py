"""Logical DQI syndrome evaluation; no circuit register mapping is implied."""

from collections.abc import Sequence

from .field import add, multiply, power, validate_element

DQI_ERROR_SYMBOL_COUNT = 4095
DQI_SYNDROME_COUNT = 70
_ALPHA = 0b10


def compute_dqi_syndrome(error_symbols: Sequence[int]) -> tuple[int, ...]:
    """Compute the 70 indexed syndromes defined in arXiv:2610.23832v2.

    The input is the mathematical vector (e_0, ..., e_4094), with each
    symbol represented in the field module's polynomial basis. Output index
    i is s_i = sum_j e_j * alpha**((i + 1) * j). This does not define the
    verifier's register names, bit ordering, or serialization.
    """
    if len(error_symbols) != DQI_ERROR_SYMBOL_COUNT:
        raise ValueError(
            f"expected {DQI_ERROR_SYMBOL_COUNT} error symbols, "
            f"got {len(error_symbols)}"
        )
    symbols = tuple(validate_element(symbol) for symbol in error_symbols)

    syndromes: list[int] = []
    for syndrome_index in range(DQI_SYNDROME_COUNT):
        evaluation_point = power(_ALPHA, syndrome_index + 1)
        value = 0
        for coefficient in reversed(symbols):
            value = add(multiply(value, evaluation_point), coefficient)
        syndromes.append(value)
    return tuple(syndromes)


def compute_dqi_syndrome_sparse(
    nonzero_symbols: Sequence[Sequence[int]],
) -> tuple[int, ...]:
    """Compute DQI syndromes from sparse ``(position, value)`` entries.

    Positions are unique integer indices in ``0..4094``. Values follow the
    field-element validation contract; zero-valued entries are accepted but
    contribute nothing. An empty sequence represents the zero vector, unlike
    the fixed-length dense input required by :func:`compute_dqi_syndrome`.
    """
    if isinstance(nonzero_symbols, (str, bytes)) or not isinstance(
        nonzero_symbols, Sequence
    ):
        raise TypeError("sparse symbols must be a non-string sequence of pairs")

    entries = tuple(nonzero_symbols)
    validated_entries: list[tuple[int, int]] = []
    seen_positions: set[int] = set()
    for entry in entries:
        if (
            isinstance(entry, (str, bytes))
            or not isinstance(entry, Sequence)
            or len(entry) != 2
        ):
            raise TypeError("each sparse symbol must be a (position, value) pair")

        position, value = entry
        if type(position) is not int:
            raise TypeError("sparse positions must be integers")
        if not 0 <= position < DQI_ERROR_SYMBOL_COUNT:
            raise ValueError(
                f"sparse position must be in [0, {DQI_ERROR_SYMBOL_COUNT - 1}]"
            )
        if position in seen_positions:
            raise ValueError(f"duplicate sparse position: {position}")
        seen_positions.add(position)
        validated_entries.append((position, validate_element(value)))

    syndromes = [0] * DQI_SYNDROME_COUNT
    for position, value in validated_entries:
        if value == 0:
            continue

        point = power(_ALPHA, position)
        contribution = multiply(value, point)
        for syndrome_index in range(DQI_SYNDROME_COUNT):
            syndromes[syndrome_index] = add(
                syndromes[syndrome_index],
                contribution,
            )
            if syndrome_index + 1 < DQI_SYNDROME_COUNT:
                contribution = multiply(contribution, point)

    return tuple(syndromes)
