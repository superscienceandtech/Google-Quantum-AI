from __future__ import annotations

from .model import (
    Circuit,
    Instruction,
    QuantumCompilerError,
    Wire,
    WireKind,
)

try:
    from tools.kickmix_compiler import (
        Circuit as ExistingCircuit,
        Instruction as ExistingInstruction,
        KmxSyntaxError,
        Wire as ExistingWire,
        WireKind as ExistingWireKind,
        parse_kmx as existing_parse_kmx,
        serialize_kmx as existing_serialize_kmx,
    )
except ImportError as error:
    raise ImportError(
        "the KMX compatibility adapter requires the packaged "
        "tools.kickmix_compiler compatibility module"
    ) from error


class KmxAdapterError(ValueError):
    pass


def _to_existing_wire_kind(kind: WireKind):
    return ExistingWireKind(kind.value)


def _from_existing_wire_kind(kind):
    return WireKind(kind.value)


def _to_existing_wire(wire: Wire) -> ExistingWire:
    return ExistingWire(_to_existing_wire_kind(wire.kind), wire.index)


def _from_existing_wire(wire) -> Wire:
    return Wire(_from_existing_wire_kind(wire.kind), wire.index)


def _to_existing_instruction(instruction: Instruction) -> ExistingInstruction:
    try:
        return ExistingInstruction(
            instruction.opcode,
            tuple(_to_existing_wire(wire) for wire in instruction.operands),
            instruction.condition,
            instruction.exponent,
            instruction.text,
        )
    except (TypeError, ValueError) as error:
        raise KmxAdapterError(str(error)) from error


def _from_existing_instruction(instruction) -> Instruction:
    try:
        return Instruction(
            instruction.opcode,
            tuple(_from_existing_wire(wire) for wire in instruction.operands),
            instruction.condition,
            instruction.exponent,
            instruction.text,
        )
    except QuantumCompilerError as error:
        raise KmxAdapterError(str(error)) from error


def parse_kmx(text: str) -> Circuit:
    if type(text) is not str:
        raise KmxAdapterError("KMX text must be a string")
    try:
        existing = existing_parse_kmx(text)
        return Circuit(
            tuple(
                _from_existing_instruction(instruction)
                for instruction in existing.instructions
            )
        )
    except (KmxSyntaxError, KmxAdapterError, TypeError, ValueError) as error:
        if isinstance(error, KmxAdapterError):
            raise
        raise KmxAdapterError(str(error)) from error


def serialize_kmx(circuit: Circuit) -> str:
    if not isinstance(circuit, Circuit):
        raise KmxAdapterError("circuit must be a typed Circuit")
    try:
        existing = ExistingCircuit(
            tuple(
                _to_existing_instruction(instruction)
                for instruction in circuit.instructions
            )
        )
        return existing_serialize_kmx(existing)
    except (KmxSyntaxError, KmxAdapterError, TypeError, ValueError) as error:
        if isinstance(error, KmxAdapterError):
            raise
        raise KmxAdapterError(str(error)) from error


def to_existing_circuit(circuit: Circuit) -> ExistingCircuit:
    if not isinstance(circuit, Circuit):
        raise KmxAdapterError("circuit must be a typed Circuit")
    try:
        return ExistingCircuit(
            tuple(
                _to_existing_instruction(instruction)
                for instruction in circuit.instructions
            )
        )
    except (KmxSyntaxError, KmxAdapterError, TypeError, ValueError) as error:
        if isinstance(error, KmxAdapterError):
            raise
        raise KmxAdapterError(str(error)) from error


def from_existing_circuit(circuit) -> Circuit:
    if not isinstance(circuit, ExistingCircuit):
        raise KmxAdapterError("circuit must be an existing KMX Circuit")
    try:
        return Circuit(
            tuple(
                _from_existing_instruction(instruction)
                for instruction in circuit.instructions
            )
        )
    except (KmxAdapterError, TypeError, ValueError) as error:
        if isinstance(error, KmxAdapterError):
            raise
        raise KmxAdapterError(str(error)) from error
