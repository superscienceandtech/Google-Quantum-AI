from .model import (
    Circuit,
    Instruction,
    QuantumCompilerError,
    Wire,
    WireKind,
)
from .resources import StructuralResources, measure_resources

__all__ = [
    "Circuit",
    "Instruction",
    "KmxAdapterError",
    "PassProtocol",
    "PassResult",
    "QuantumCompilerError",
    "StructuralResources",
    "Wire",
    "WireKind",
    "cancel_adjacent_involutions",
    "measure_resources",
    "parse_kmx",
    "serialize_kmx",
]


def __getattr__(name: str):
    if name in {"KmxAdapterError", "parse_kmx", "serialize_kmx"}:
        from .kmx import KmxAdapterError, parse_kmx, serialize_kmx

        return {
            "KmxAdapterError": KmxAdapterError,
            "parse_kmx": parse_kmx,
            "serialize_kmx": serialize_kmx,
        }[name]
    if name in {"PassResult", "PassProtocol", "cancel_adjacent_involutions"}:
        from .passes import (
            PassResult,
            PassProtocol,
            cancel_adjacent_involutions,
        )

        return {
            "PassResult": PassResult,
            "PassProtocol": PassProtocol,
            "cancel_adjacent_involutions": cancel_adjacent_involutions,
        }[name]
    raise AttributeError(f"module 'quantum_compiler' has no attribute {name!r}")
