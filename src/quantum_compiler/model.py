from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class QuantumCompilerError(ValueError):
    pass


class WireKind(str, Enum):
    QUBIT = "q"
    BIT = "b"
    REGISTER = "r"


@dataclass(frozen=True)
class Wire:
    kind: WireKind
    index: int

    def __post_init__(self) -> None:
        if not isinstance(self.kind, WireKind):
            raise QuantumCompilerError("wire kind must be a WireKind")
        if type(self.index) is not int or self.index < 0:
            raise QuantumCompilerError(
                "wire index must be a non-negative integer"
            )


_FIXED_OPERANDS = {
    "X": (WireKind.QUBIT,),
    "CX": (WireKind.QUBIT, WireKind.QUBIT),
    "CCX": (WireKind.QUBIT, WireKind.QUBIT, WireKind.QUBIT),
    "Z": (WireKind.QUBIT,),
    "CZ": (WireKind.QUBIT, WireKind.QUBIT),
    "CCZ": (WireKind.QUBIT, WireKind.QUBIT, WireKind.QUBIT),
    "Z_POW": (WireKind.QUBIT,),
    "NEG": (),
    "SWAP": (WireKind.QUBIT, WireKind.QUBIT),
    "CSWAP": (
        WireKind.QUBIT,
        WireKind.QUBIT,
        WireKind.QUBIT,
    ),
    "R": (WireKind.QUBIT,),
    "HMR": (WireKind.QUBIT, WireKind.BIT),
    "BIT_INVERT": (WireKind.BIT,),
    "BIT_STORE0": (WireKind.BIT,),
    "BIT_STORE1": (WireKind.BIT,),
    "PUSH_CONDITION": (),
    "POP_CONDITION": (),
    "INFO_TAG": (),
}

_EXPONENT_PATTERN = re.compile(r"[+-]?[0-9]+\.[0-9]+\Z")


@dataclass(frozen=True)
class Instruction:
    opcode: str
    operands: tuple[Wire, ...] = ()
    condition: int | None = None
    exponent: str | None = None
    text: str | None = None

    def __post_init__(self) -> None:
        if type(self.opcode) is not str or self.opcode not in _FIXED_OPERANDS:
            if self.opcode not in {"REGISTER", "APPEND_TO_REGISTER", "DEBUG_PRINT"}:
                raise QuantumCompilerError(
                    f"unsupported KMX instruction: {self.opcode}"
                )
        if type(self.operands) is not tuple:
            raise QuantumCompilerError("operands must be a tuple")
        if any(not isinstance(operand, Wire) for operand in self.operands):
            raise QuantumCompilerError("operands must contain Wire values")

        if self.opcode in _FIXED_OPERANDS:
            expected = _FIXED_OPERANDS[self.opcode]
            if tuple(operand.kind for operand in self.operands) != expected:
                raise QuantumCompilerError(
                    f"{self.opcode} has invalid operand kinds"
                )
            if self.opcode in {
                "CX",
                "CCX",
                "CZ",
                "CCZ",
                "SWAP",
                "CSWAP",
            }:
                ids = tuple(operand.index for operand in self.operands)
                if len(set(ids)) != len(ids):
                    raise QuantumCompilerError(
                        f"{self.opcode} cannot repeat a qubit operand"
                    )
        elif self.opcode == "REGISTER":
            if tuple(operand.kind for operand in self.operands) != (
                WireKind.REGISTER,
            ):
                raise QuantumCompilerError(
                    "REGISTER requires one register operand"
                )
        elif self.opcode == "APPEND_TO_REGISTER":
            if (
                len(self.operands) != 2
                or self.operands[0].kind not in {WireKind.QUBIT, WireKind.BIT}
                or self.operands[1].kind is not WireKind.REGISTER
            ):
                raise QuantumCompilerError(
                    "APPEND_TO_REGISTER requires a wire and register operand"
                )
        elif self.opcode == "DEBUG_PRINT":
            if any(
                operand.kind is WireKind.REGISTER
                for operand in self.operands
            ):
                raise QuantumCompilerError(
                    "DEBUG_PRINT does not accept register operands"
                )

        if self.condition is not None:
            if type(self.condition) is not int or self.condition < 0:
                raise QuantumCompilerError(
                    "condition must be a non-negative bit index"
                )
        if self.opcode == "Z_POW":
            if self.exponent is None or not _EXPONENT_PATTERN.fullmatch(
                self.exponent
            ):
                raise QuantumCompilerError(
                    "Z_POW exponent must be decimal without an exponent"
                )
        elif self.exponent is not None:
            raise QuantumCompilerError(
                f"{self.opcode} does not accept an exponent"
            )
        if self.text is not None:
            if self.opcode not in {"REGISTER", "INFO_TAG"}:
                raise QuantumCompilerError(
                    "quoted text is only supported for REGISTER and INFO_TAG"
                )
            if type(self.text) is not str:
                raise QuantumCompilerError("instruction text must be a string")


@dataclass(frozen=True)
class Circuit:
    instructions: tuple[Instruction, ...]

    def __post_init__(self) -> None:
        if type(self.instructions) is not tuple:
            raise QuantumCompilerError("instructions must be a tuple")
        if any(
            not isinstance(instruction, Instruction)
            for instruction in self.instructions
        ):
            raise QuantumCompilerError(
                "instructions must contain Instruction values"
            )

        register_names: dict[int, str | None] = {}
        named_register_ids: dict[str, int] = {}
        for instruction in self.instructions:
            if instruction.opcode != "REGISTER":
                continue
            if len(instruction.operands) != 1:
                raise QuantumCompilerError(
                    "REGISTER requires one register operand"
                )
            register_id = instruction.operands[0].index
            if register_id in register_names:
                raise QuantumCompilerError(
                    f"duplicate REGISTER declaration for r{register_id}"
                )
            register_names[register_id] = instruction.text
            if instruction.text:
                previous_id = named_register_ids.get(instruction.text)
                if previous_id is not None:
                    raise QuantumCompilerError(
                        f"duplicate register name: {instruction.text}"
                    )
                named_register_ids[instruction.text] = register_id
