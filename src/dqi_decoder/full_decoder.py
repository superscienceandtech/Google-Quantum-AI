"""Bounded classical integration of the DQI syndrome-decoding components."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from .error_evaluator import EVALUATOR_REGISTER_WIDTH, xor_accumulate_error_evaluator
from .error_locations import (
    DQI_MAX_ERROR_LOCATIONS,
    ErrorLocationResult,
    NoErrorLocations,
    evaluate_error_locations,
)
from .error_magnitudes import (
    EvaluatorMismatchError,
    NoErrorMagnitudes,
    recover_error_magnitudes,
)
from .field import validate_element
from .iterative_eea import (
    BoundedEEAResult,
    ZeroSyndromeTerminal,
    xor_accumulate_bounded_iterative_eea,
)
from .locator_polynomial import (
    LOCATOR_REGISTER_WIDTH,
    NoErrorLocator,
    xor_accumulate_error_locator,
)
from .syndrome import (
    DQI_ERROR_SYMBOL_COUNT,
    DQI_SYNDROME_COUNT,
    compute_dqi_syndrome,
)

FullDecodeStatus = Literal[
    "no_error",
    "decoded",
    "invalid_input",
    "unsupported_input",
    "decoding_failure",
    "verification_failure",
]


@dataclass(frozen=True)
class FullDecodeResult:
    status: FullDecodeStatus
    syndrome: tuple[int, ...] | None
    error_symbols: tuple[int, ...] | None = None
    error_positions: tuple[int, ...] | None = None
    position_magnitudes: tuple[tuple[int, int], ...] | None = None
    locator_polynomial: tuple[int, ...] | None = None
    evaluator_polynomial: tuple[int, ...] | None = None
    detail: str | None = None


def _failure(
    status: FullDecodeStatus,
    syndrome: tuple[int, ...] | None,
    detail: str,
) -> FullDecodeResult:
    return FullDecodeResult(
        status=status,
        syndrome=syndrome,
        detail=detail,
    )


def _validate_syndrome(syndromes: object) -> tuple[int, ...] | FullDecodeResult:
    if (
        isinstance(syndromes, (str, bytes))
        or not isinstance(syndromes, Sequence)
    ):
        return _failure(
            "unsupported_input",
            None,
            "syndrome input must be a non-string sequence of field elements",
        )
    if len(syndromes) != DQI_SYNDROME_COUNT:
        return _failure(
            "invalid_input",
            None,
            f"expected {DQI_SYNDROME_COUNT} syndrome elements, got {len(syndromes)}",
        )
    try:
        return tuple(validate_element(value) for value in syndromes)
    except (TypeError, ValueError) as error:
        return _failure("invalid_input", None, str(error))


def decode_syndrome(syndromes: Sequence[int]) -> FullDecodeResult:
    """Decode a 70-symbol DQI syndrome through the audited P020–P024 chain.

    The input is a mathematical syndrome sequence, not a received word or a
    verifier-serialized register. Failure outcomes expose a status and reason
    but no partial locator, evaluator, positions, magnitudes, or error vector.
    """
    validated = _validate_syndrome(syndromes)
    if isinstance(validated, FullDecodeResult):
        return validated
    syndrome = validated

    try:
        eea_result = xor_accumulate_bounded_iterative_eea(syndrome)
        if isinstance(eea_result, ZeroSyndromeTerminal):
            if (
                eea_result.terminal_outcome != "no_error"
                or eea_result.input_syndrome != syndrome
                or eea_result.eea_state is not None
                or eea_result.active_rounds != 0
                or eea_result.trace != ()
                or eea_result.eea_scratch_status != "not_allocated"
            ):
                return _failure(
                    "verification_failure",
                    syndrome,
                    "P020 returned an inconsistent zero-syndrome terminal",
                )
            return FullDecodeResult(status="no_error", syndrome=syndrome)
        if not isinstance(eea_result, BoundedEEAResult):
            return _failure(
                "decoding_failure",
                syndrome,
                "P020 returned an unsupported EEA result type",
            )
        if eea_result.input_syndrome != syndrome:
            return _failure(
                "verification_failure",
                syndrome,
                "P020 did not preserve the input syndrome",
            )

        eea_output, locator = xor_accumulate_error_locator(
            eea_result,
            (0,) * LOCATOR_REGISTER_WIDTH,
        )
        if eea_output is not eea_result or len(locator) != LOCATOR_REGISTER_WIDTH:
            return _failure(
                "verification_failure",
                syndrome,
                "P021 did not preserve the EEA result or locator width",
            )

        evaluator_syndrome, evaluator_locator, evaluator = (
            xor_accumulate_error_evaluator(
                syndrome,
                locator,
                (0,) * EVALUATOR_REGISTER_WIDTH,
            )
        )
        if evaluator_syndrome != syndrome or evaluator_locator != locator:
            return _failure(
                "verification_failure",
                syndrome,
                "P022 did not preserve its syndrome or locator inputs",
            )

        locations: ErrorLocationResult = evaluate_error_locations(locator)
        magnitude_result = recover_error_magnitudes(
            syndrome,
            locator,
            evaluator,
            locations,
        )
        if (
            magnitude_result.syndrome != syndrome
            or magnitude_result.locator != locator
            or magnitude_result.evaluator != evaluator
            or magnitude_result.locations != locations
        ):
            return _failure(
                "verification_failure",
                syndrome,
                "P024 did not preserve its input values",
            )

        position_magnitudes = magnitude_result.position_magnitudes
        if (
            len(position_magnitudes) > DQI_MAX_ERROR_LOCATIONS
            or tuple(position for position, _ in position_magnitudes)
            != locations.positions
        ):
            return _failure(
                "verification_failure",
                syndrome,
                "P024 magnitudes do not match the complete P023 position set",
            )
        error_symbols = [0] * DQI_ERROR_SYMBOL_COUNT
        for position, magnitude in position_magnitudes:
            if (
                type(position) is not int
                or not 0 <= position < DQI_ERROR_SYMBOL_COUNT
                or error_symbols[position] != 0
            ):
                return _failure(
                    "verification_failure",
                    syndrome,
                    "P024 returned a duplicate or unsupported error position",
                )
            if (
                type(magnitude) is not int
                or not 0 < magnitude < 1 << 12
            ):
                return _failure(
                    "verification_failure",
                    syndrome,
                    "P024 returned an invalid nonzero GF(2^12) magnitude",
                )
            error_symbols[position] = magnitude
        error_pattern = tuple(error_symbols)
    except EvaluatorMismatchError as error:
        return _failure("verification_failure", syndrome, str(error))
    except (NoErrorLocator, NoErrorLocations, NoErrorMagnitudes) as error:
        return _failure("decoding_failure", syndrome, str(error))

    reconstructed_syndrome = compute_dqi_syndrome(error_pattern)
    if reconstructed_syndrome != syndrome:
        return _failure(
            "verification_failure",
            syndrome,
            "reconstructed error pattern does not reproduce the input syndrome",
        )

    return FullDecodeResult(
        status="decoded",
        syndrome=syndrome,
        error_symbols=error_pattern,
        error_positions=locations.positions,
        position_magnitudes=magnitude_result.position_magnitudes,
        locator_polynomial=locator,
        evaluator_polynomial=evaluator,
    )
