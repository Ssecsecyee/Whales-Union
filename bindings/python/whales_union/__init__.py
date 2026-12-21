"""Standard-library Python bridge for the Whales Union C ABI version 1."""

from __future__ import annotations

import ctypes
import os
import sys
from dataclasses import dataclass
from enum import IntEnum
from pathlib import Path

__all__ = ["Engine", "Operation", "Status", "Step", "Result"]

_API_VERSION = 1


class Operation(IntEnum):
    EXPAND = 1
    COLLECT = 2
    EXPAND_STEPS = 3
    FACTOR = 4
    SOLVE = 5
    NORMALIZE_CALCULUS = 6
    DIFFERENTIATE = 7
    DIFFERENTIATE_STEPS = 8
    INTEGRATE = 9
    DEFINITE_INTEGRAL = 10


class Status(IntEnum):
    OK = 0
    NO_REAL_ROOTS = 1
    ALL_REAL_NUMBERS = 2
    INVALID_REQUEST = 3
    ENGINE_ERROR = 4
    INTERNAL_ERROR = 5


@dataclass(frozen=True)
class Step:
    rule_id: str
    before: str
    after: str
    variable: str


@dataclass(frozen=True)
class Result:
    status: Status
    expression: str
    error: str
    steps: tuple[Step, ...]
    conditions: tuple[str, ...]
    roots: tuple[str, ...]
    primitive: str
    lower_value: str
    upper_value: str

    @property
    def ok(self) -> bool:
        return self.status in (Status.OK, Status.NO_REAL_ROOTS, Status.ALL_REAL_NUMBERS)


class _Request(ctypes.Structure):
    _fields_ = [
        ("struct_size", ctypes.c_uint32),
        ("operation", ctypes.c_uint32),
        ("expression", ctypes.c_char_p),
        ("variable", ctypes.c_char_p),
        ("lower", ctypes.c_char_p),
        ("upper", ctypes.c_char_p),
    ]


class _StepView(ctypes.Structure):
    _fields_ = [
        ("rule_id", ctypes.c_char_p),
        ("before", ctypes.c_char_p),
        ("after", ctypes.c_char_p),
        ("variable", ctypes.c_char_p),
    ]


def _library_path(library_path: str | os.PathLike[str] | None) -> Path:
    if library_path is None:
        library_path = os.environ.get("WHALES_UNION_LIBRARY") or None

    if library_path is not None:
        path = Path(library_path).expanduser().resolve()
        if not path.is_file():
            raise FileNotFoundError(f"Whales Union native library not found: {path}")
        return path

    if sys.platform == "win32":
        filename = "whales_union_api.dll"
        preset_prefix = "windows"
    elif sys.platform.startswith("linux"):
        filename = "libwhales_union_api.so"
        preset_prefix = "linux"
    else:
        raise OSError(f"Whales Union library discovery is unsupported on {sys.platform}")

    package_dir = Path(__file__).resolve().parent
    candidates = [package_dir / filename, package_dir.parent / filename]

    # In a checkout, recognize the CMake preset output directories.
    repository = package_dir.parent.parent.parent
    if (
        repository / "bindings" / "python" == package_dir.parent
        and (repository / "CMakePresets.json").is_file()
    ):
        build_root = repository / "build"
        for configuration in ("release", "debug"):
            build_dir = build_root / f"{preset_prefix}-{configuration}"
            candidates.extend((build_dir / "api" / filename, build_dir / filename))
        candidates.extend((build_root / "api" / filename, build_root / filename))

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    raise FileNotFoundError(
        f"Could not find {filename}. Build wu_api or provide library_path or "
        "WHALES_UNION_LIBRARY. Searched: " + ", ".join(map(str, candidates))
    )


def _prototype(library: ctypes.CDLL, name: str, restype, *argtypes):
    try:
        function = getattr(library, name)
    except AttributeError as exc:
        raise OSError(f"Whales Union native library is missing {name}") from exc
    function.restype = restype
    function.argtypes = list(argtypes)
    return function


def _encode(value: str | None, field: str, *, optional: bool = False) -> bytes | None:
    if value is None and optional:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{field} must be a string" + (" or None" if optional else ""))
    if "\0" in value:
        raise ValueError(f"{field} must not contain an embedded NUL")
    return value.encode("utf-8")


def _decode(value: bytes | None, field: str) -> str:
    if value is None:
        raise RuntimeError(f"Whales Union native response returned NULL for {field}")
    return value.decode("utf-8")


class Engine:
    """Load the native library and execute synchronous requests."""

    def __init__(self, library_path: str | os.PathLike[str] | None = None) -> None:
        path = _library_path(library_path)
        try:
            library = ctypes.CDLL(str(path))
        except OSError as exc:
            raise OSError(f"Could not load Whales Union native library {path}: {exc}") from exc

        version = _prototype(library, "wu_api_version", ctypes.c_uint32)()
        if version != _API_VERSION:
            raise RuntimeError(
                f"Unsupported Whales Union ABI version {version}; expected {_API_VERSION}"
            )

        self._library = library
        response = ctypes.c_void_p
        index = ctypes.c_size_t
        _prototype(library, "wu_execute", response, ctypes.POINTER(_Request))
        _prototype(library, "wu_response_free", None, response)
        _prototype(library, "wu_response_status", ctypes.c_uint32, response)

        for field in ("expression", "error", "primitive", "lower_value", "upper_value"):
            _prototype(library, f"wu_response_{field}", ctypes.c_char_p, response)
        for field in ("step", "condition", "root"):
            _prototype(library, f"wu_response_{field}_count", index, response)
        _prototype(
            library, "wu_response_step_at", ctypes.c_int,
            response, index, ctypes.POINTER(_StepView),
        )
        for field in ("condition", "root"):
            _prototype(library, f"wu_response_{field}_at", ctypes.c_char_p, response, index)

    def execute(
        self,
        operation: Operation,
        expression: str,
        *,
        variable: str | None = None,
        lower: str | None = None,
        upper: str | None = None,
    ) -> Result:
        """Return an immutable Python copy of the native response."""
        if not isinstance(operation, Operation):
            raise TypeError("operation must be an Operation")

        request = _Request(
            ctypes.sizeof(_Request),
            operation.value,
            _encode(expression, "expression"),
            _encode(variable, "variable", optional=True),
            _encode(lower, "lower", optional=True),
            _encode(upper, "upper", optional=True),
        )
        library = self._library
        handle = library.wu_execute(ctypes.byref(request))
        if not handle:
            raise MemoryError("Whales Union could not allocate a native response")

        try:
            return self._copy_response(handle)
        finally:
            library.wu_response_free(handle)

    def _copy_response(self, handle: int) -> Result:
        library = self._library
        status = Status(library.wu_response_status(handle))
        steps = []
        for index in range(library.wu_response_step_count(handle)):
            view = _StepView()
            if not library.wu_response_step_at(handle, index, ctypes.byref(view)):
                raise RuntimeError(f"Whales Union native response is missing step {index}")
            steps.append(Step(
                rule_id=_decode(view.rule_id, "rule_id"),
                before=_decode(view.before, "before"),
                after=_decode(view.after, "after"),
                variable=_decode(view.variable, "variable"),
            ))

        return Result(
            status=status,
            expression=_decode(library.wu_response_expression(handle), "expression"),
            error=_decode(library.wu_response_error(handle), "error"),
            steps=tuple(steps),
            conditions=tuple(
                _decode(library.wu_response_condition_at(handle, index), "condition")
                for index in range(library.wu_response_condition_count(handle))
            ),
            roots=tuple(
                _decode(library.wu_response_root_at(handle, index), "root")
                for index in range(library.wu_response_root_count(handle))
            ),
            primitive=_decode(library.wu_response_primitive(handle), "primitive"),
            lower_value=_decode(library.wu_response_lower_value(handle), "lower_value"),
            upper_value=_decode(library.wu_response_upper_value(handle), "upper_value"),
        )
