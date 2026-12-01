from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from tools.participant_optimizer import cancel_adjacent_involutions as existing_cancel

from .kmx import from_existing_circuit, to_existing_circuit
from .model import Circuit, QuantumCompilerError
from .resources import StructuralResources, measure_resources


_BARRIERS = frozenset(
    {
        "REGISTER",
        "APPEND_TO_REGISTER",
        "DEBUG_PRINT",
        "INFO_TAG",
        "HMR",
        "R",
        "BIT_STORE0",
        "BIT_STORE1",
        "PUSH_CONDITION",
        "POP_CONDITION",
    }
)


@dataclass(frozen=True)
class PassResult:
    circuit: Circuit
    canceled_pairs: int
    pass_name: str
    before: StructuralResources
    after: StructuralResources


class PassProtocol(Protocol):
    def run(self, circuit: Circuit) -> PassResult:
        ...


def cancel_adjacent_involutions(circuit: Circuit) -> PassResult:
    if not isinstance(circuit, Circuit):
        raise QuantumCompilerError("circuit must be a Circuit")

    output_instructions = []
    segment = []
    canceled_pairs = 0

    def flush_segment() -> None:
        nonlocal canceled_pairs
        if not segment:
            return
        existing_segment = to_existing_circuit(Circuit(tuple(segment)))
        existing_result = existing_cancel(existing_segment)
        typed_result = from_existing_circuit(existing_result.circuit)
        output_instructions.extend(typed_result.instructions)
        canceled_pairs += existing_result.canceled_pairs
        segment.clear()

    for instruction in circuit.instructions:
        if instruction.opcode in _BARRIERS:
            flush_segment()
            output_instructions.append(instruction)
        else:
            segment.append(instruction)
    flush_segment()

    result_circuit = Circuit(tuple(output_instructions))
    return PassResult(
        pass_name="cancel_adjacent_involutions",
        circuit=result_circuit,
        canceled_pairs=canceled_pairs,
        before=measure_resources(circuit),
        after=measure_resources(result_circuit),
    )
