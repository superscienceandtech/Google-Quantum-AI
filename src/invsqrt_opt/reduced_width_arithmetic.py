"""Isolated fixed-point arithmetic using the INVSQRT-002 reduced widths.

This is a classical integer model. Candidate widths are enforced at the
selected coefficient loads, Horner outputs, and product accumulation; the
baseline implementation remains unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .contract import OFFICIAL_INVSQRT_SPEC, validate_input
from .fixed_point import FixedPointPrecision
from .precision_experiment import WIDTH_CANDIDATES, WidthCandidate

_BASELINE_PRECISION = FixedPointPrecision()
_DOMAIN_WIDTH = 2 * OFFICIAL_INVSQRT_SPEC.np + 2
_COEFFICIENT_NAMES = {
    "coefficient_c1": 1,
    "coefficient_c2": 2,
    "coefficient_c3": 3,
}


class ArithmeticFailure(ArithmeticError):
    """A candidate run failed a source-width, underflow, or domain guard."""

    def __init__(
        self,
        *,
        kind: str,
        stage: str,
        value: int,
        width: int,
        detail: str,
    ) -> None:
        super().__init__(
            f"{kind} at {stage}: value={value}, width={width}: {detail}"
        )
        self.kind = kind
        self.stage = stage
        self.value = value
        self.width = width
        self.detail = detail


@dataclass(frozen=True)
class ReducedWidthResult:
    input_value: int
    shift_pairs: int
    normalized_register: int
    interval_case: int
    coefficient_integers: tuple[int, int, int, int]
    delta_terms: tuple[tuple[int, int], ...]
    horner_registers: tuple[int, int, int]
    square_register: int
    product_register: int
    correction_register: int
    result_register: int
    output_bits: int
    narrowed_register_values: tuple[tuple[str, int, int], ...]

    @property
    def phase_turns_numerator(self) -> int:
        return self.result_register

    @property
    def phase_turns_denominator(self) -> int:
        return 1 << self.output_bits


def store_unsigned(value: int, width: int, *, stage: str) -> int:
    """Store an integer in exactly ``width`` unsigned bits or fail explicitly."""
    if type(value) is not int:
        raise ValueError("Unsigned register value must be an integer")
    if type(width) is not int or width < 1:
        raise ValueError("Unsigned register width must be a positive integer")
    if value < 0:
        raise ArithmeticFailure(
            kind="underflow",
            stage=stage,
            value=value,
            width=width,
            detail="negative value cannot be represented as unsigned",
        )
    if value >= 1 << width:
        raise ArithmeticFailure(
            kind="overflow",
            stage=stage,
            value=value,
            width=width,
            detail="value exceeds the unsigned register maximum",
        )
    return value


def unsigned_subtract(
    minuend: int,
    subtrahend: int,
    width: int,
    *,
    stage: str,
    require_positive: bool = False,
) -> int:
    """Perform exact subtraction and reject unrepresentable unsigned results."""
    if type(minuend) is not int or type(subtrahend) is not int:
        raise ValueError("Subtraction operands must be integers")
    result = minuend - subtrahend
    if result < 0:
        raise ArithmeticFailure(
            kind="underflow",
            stage=stage,
            value=result,
            width=width,
            detail="unsigned subtraction produced a negative result",
        )
    if require_positive and result == 0:
        raise ArithmeticFailure(
            kind="arithmetic",
            stage=stage,
            value=result,
            width=width,
            detail="the baseline requires a strictly positive Horner result",
        )
    return store_unsigned(result, width, stage=stage)


def truncated_product(
    rows: Iterable[tuple[int, int]],
    operand: int,
    output_fraction_bits: int,
    operand_fraction_bits: int,
    register_width: int,
    *,
    stage: str,
) -> int:
    """Accumulate the baseline's row-truncated product in a bounded register."""
    for name, value, minimum in (
        ("output_fraction_bits", output_fraction_bits, 0),
        ("operand_fraction_bits", operand_fraction_bits, 0),
        ("register_width", register_width, 1),
    ):
        if type(value) is not int or value < minimum:
            raise ValueError(f"{name} must be an integer of at least {minimum}")
    if type(operand) is not int or operand < 0:
        raise ValueError("operand must be a non-negative integer")

    accumulator = 0
    limit = 1 << register_width
    for row_index, row in enumerate(rows):
        if not isinstance(row, tuple) or len(row) != 2:
            raise ValueError("each product row must be a (control, weight) tuple")
        control, weight = row
        if type(control) is not int or control not in (0, 1):
            raise ValueError("row control must be the integer 0 or 1")
        if type(weight) is not int:
            raise ValueError("row weight must be an integer")
        exponent = output_fraction_bits - operand_fraction_bits + weight
        contribution = (
            operand << exponent if exponent >= 0 else operand >> -exponent
        )
        accumulator += control * contribution
        if accumulator >= limit:
            raise ArithmeticFailure(
                kind="overflow",
                stage=f"{stage}.row[{row_index}]",
                value=accumulator,
                width=register_width,
                detail="row accumulation exceeds the configured product register",
            )
    return accumulator


def _bit(value: int, index: int) -> int:
    return (value >> index) & 1


def _width_for(candidate: WidthCandidate, name: str, default: int) -> int:
    for register in candidate.narrowed_registers:
        if register.name == name:
            return register.candidate_width
    return default


def _selected_widths(candidate: WidthCandidate) -> dict[str, int]:
    widths = {
        register.name: register.candidate_width
        for register in candidate.narrowed_registers
    }
    expected_names = {
        "coefficient_c1",
        "coefficient_c2",
        "coefficient_c3",
        "horner_r1",
        "horner_r2",
        "mantissa_product",
    }
    if not set(widths).issubset(expected_names):
        raise ValueError(f"Unsupported candidate register in {candidate.candidate_id}")
    if len(widths) != len(candidate.narrowed_registers):
        raise ValueError(f"Duplicate candidate registers in {candidate.candidate_id}")
    return widths


def evaluate_reduced_width(
    value: object,
    candidate: WidthCandidate,
) -> ReducedWidthResult:
    """Run the full baseline arithmetic sequence with candidate words enforced."""
    if not isinstance(candidate, WidthCandidate):
        raise ValueError("candidate must be a WidthCandidate")
    if candidate.candidate_id not in {item.candidate_id for item in WIDTH_CANDIDATES}:
        raise ValueError(f"Unknown INVSQRT-002 candidate: {candidate.candidate_id}")
    widths = _selected_widths(candidate)
    x = validate_input(value)
    n_p = OFFICIAL_INVSQRT_SPEC.np
    precision = _BASELINE_PRECISION

    normalized_width = _DOMAIN_WIDTH
    shift_pairs = (normalized_width - x.bit_length()) // 2
    normalized = store_unsigned(
        x << (2 * shift_pairs), normalized_width, stage="normalized_input"
    )
    top = _bit(normalized, normalized_width - 1)
    second = _bit(normalized, normalized_width - 2)
    third = _bit(normalized, normalized_width - 3)
    interval_case = third if top == 0 else 2 + second

    source_coefficients = precision.coefficient_table()[interval_case]
    coefficients = list(source_coefficients)
    narrowed_values: dict[str, tuple[int, int]] = {}
    for name, coefficient_index in _COEFFICIENT_NAMES.items():
        width = _width_for(candidate, name, precision.coef_bits)
        coefficient = store_unsigned(
            coefficients[coefficient_index],
            width,
            stage=f"load.{name}",
        )
        coefficients[coefficient_index] = coefficient
        if name in widths:
            narrowed_values[name] = (coefficient, width)
    for coefficient_index, coefficient in enumerate(coefficients):
        store_unsigned(
            coefficient,
            _width_for(
                candidate,
                f"coefficient_c{coefficient_index}",
                precision.coef_bits,
            ),
            stage=f"load.coefficient_c{coefficient_index}",
        )

    delta = [(top & third, -1)]
    delta.extend(
        (_bit(normalized, normalized_width - 2 - fractional_position),
         -fractional_position)
        for fractional_position in range(
            2, min(precision.delta_bits, normalized_width - 2) + 1
        )
    )

    horner_values: list[int] = []
    current = coefficients[3]
    for stage_index, accumulator_coefficient_index in enumerate((2, 1, 0), 1):
        current_width = _width_for(
            candidate,
            "coefficient_c3" if stage_index == 1
            else "horner_r1" if stage_index == 2
            else "horner_r2",
            precision.coef_bits,
        )
        current = store_unsigned(
            current, current_width, stage=f"horner.r{stage_index}.operand"
        )
        product = truncated_product(
            delta,
            current,
            precision.coef_bits,
            precision.coef_bits,
            precision.coef_bits,
            stage=f"horner.r{stage_index}.product",
        )
        output_width = _width_for(
            candidate,
            f"horner_r{stage_index}",
            precision.coef_bits,
        )
        current = unsigned_subtract(
            coefficients[accumulator_coefficient_index],
            product,
            output_width,
            stage=f"horner.r{stage_index}",
            require_positive=True,
        )
        horner_values.append(current)
        if f"horner_r{stage_index}" in widths:
            narrowed_values[f"horner_r{stage_index}"] = (
                current,
                output_width,
            )
    y0 = current

    coefficient_width = precision.coef_bits
    y_bits = {
        fractional_position: _bit(
            y0, coefficient_width - fractional_position
        )
        for fractional_position in range(1, coefficient_width + 1)
    }
    square_width = precision.square_bits
    square = 0
    for fractional_position in range(1, coefficient_width + 1):
        if 2 * fractional_position <= square_width:
            square += y_bits[fractional_position] << (
                square_width - 2 * fractional_position
            )
        for other_position in range(
            fractional_position + 1, coefficient_width + 1
        ):
            product_position = fractional_position + other_position - 1
            if product_position <= square_width:
                square += (
                    y_bits[fractional_position] & y_bits[other_position]
                ) << (square_width - product_position)
    square = store_unsigned(square, square_width, stage="square")

    product_width = precision.product_bits
    product_register_width = _width_for(
        candidate, "mantissa_product", product_width + 2
    )
    normalized_rows = [
        (_bit(normalized, bit_position), bit_position - normalized_width + 2)
        for bit_position in range(normalized_width)
    ]
    product = truncated_product(
        normalized_rows,
        square,
        product_width,
        square_width,
        product_register_width,
        stage="mantissa_product",
    )
    if "mantissa_product" in widths:
        narrowed_values["mantissa_product"] = (product, product_register_width)

    correction = unsigned_subtract(
        3 << product_width,
        product,
        product_width + 2,
        stage="newton_correction",
    )
    result_width = precision.result_bits
    result = truncated_product(
        (
            (y_bits[fractional_position], -fractional_position)
            for fractional_position in range(1, coefficient_width + 1)
        ),
        correction,
        result_width,
        product_width,
        result_width + 1,
        stage="newton_result",
    )
    output = store_unsigned(
        result << shift_pairs,
        precision.output_bits(n_p),
        stage="phase_output",
    )

    return ReducedWidthResult(
        input_value=x,
        shift_pairs=shift_pairs,
        normalized_register=normalized,
        interval_case=interval_case,
        coefficient_integers=tuple(coefficients),  # type: ignore[arg-type]
        delta_terms=tuple(delta),
        horner_registers=tuple(horner_values),  # type: ignore[arg-type]
        square_register=square,
        product_register=product,
        correction_register=correction,
        result_register=output,
        output_bits=precision.output_bits(n_p),
        narrowed_register_values=tuple(
            (name, value, width)
            for name, (value, width) in sorted(narrowed_values.items())
        ),
    )


def candidate_by_id(candidate_id: str) -> WidthCandidate:
    for candidate in WIDTH_CANDIDATES:
        if candidate.candidate_id == candidate_id:
            return candidate
    raise ValueError(f"Unknown INVSQRT-002 candidate: {candidate_id}")
