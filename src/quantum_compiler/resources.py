from __future__ import annotations

from dataclasses import dataclass

from .model import Circuit, WireKind


@dataclass(frozen=True)
class StructuralResources:
    qubit_count: int
    bit_count: int
    register_count: int
    instruction_count: int
    opcode_counts: dict[str, int]
    z_pow_count: int

    def to_dict(self) -> dict[str, object]:
        return {
            "qubit_count": self.qubit_count,
            "bit_count": self.bit_count,
            "register_count": self.register_count,
            "instruction_count": self.instruction_count,
            "opcode_counts": dict(self.opcode_counts),
            "z_pow_count": self.z_pow_count,
        }


def measure_resources(circuit: Circuit) -> StructuralResources:
    if not isinstance(circuit, Circuit):
        raise TypeError("circuit must be a typed Circuit")

    qubit_ids = set()
    bit_ids = set()
    opcode_counts: dict[str, int] = {}
    register_count = 0
    z_pow_count = 0

    for instruction in circuit.instructions:
        opcode_counts[instruction.opcode] = (
            opcode_counts.get(instruction.opcode, 0) + 1
        )
        if instruction.opcode == "Z_POW":
            z_pow_count += 1
        if instruction.opcode == "REGISTER":
            register_count += 1
        for wire in instruction.operands:
            if wire.kind is WireKind.QUBIT:
                qubit_ids.add(wire.index)
            elif wire.kind is WireKind.BIT:
                bit_ids.add(wire.index)

    return StructuralResources(
        qubit_count=len(qubit_ids),
        bit_count=len(bit_ids),
        register_count=register_count,
        instruction_count=len(circuit.instructions),
        opcode_counts=dict(sorted(opcode_counts.items())),
        z_pow_count=z_pow_count,
    )
