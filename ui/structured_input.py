"""Source adapters for the supported whole-cell direct editing forms."""

import re

from fraction import _unwrap, fraction_fields


DIRECT_INPUTS = {
    "fraction": ("분수", ("분자", "분모"), "1/(x+1)"),
    "root": ("제곱근", ("근호 안의 수식",), "sqrt(x)"),
    "power": ("거듭제곱", ("밑", "지수"), "(x+1)^(1/2)"),
}
_ATOM = re.compile(r"[A-Za-z][A-Za-z0-9_]*|[0-9]+")


def direct_fields(mode: str, source: str) -> tuple[str, ...] | None:
    if mode == "fraction":
        return fraction_fields(source)
    source = source.strip()
    if not source:
        return ("",) * len(DIRECT_INPUTS[mode][1])
    if any(char in source for char in "[]{}=;,\r\n"):
        return None
    if mode == "root":
        function = re.match(r"sqrt\s*(?=\()", source)
        if function is None:
            return None
        argument = source[function.end():]
        inner = _unwrap(argument)
        return (inner,) if argument != inner else None

    depth = 0
    caret = None
    for index, char in enumerate(source):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth < 0:
                return None
        elif char == "^" and depth == 0:
            if caret is not None:
                return None
            caret = index
    if depth != 0 or caret is None:
        return None
    base, exponent = source[:caret].strip(), source[caret + 1:].strip()
    inner_base, inner_exponent = _unwrap(base), _unwrap(exponent)
    # An unparenthesized unary sign is outside the base, e.g. -x^2.
    if inner_base == base and not _ATOM.fullmatch(base):
        return None
    if inner_exponent == exponent and not _ATOM.fullmatch(exponent.removeprefix("+").removeprefix("-")):
        return None
    return inner_base, inner_exponent


def direct_source(mode: str, parts: tuple[str, ...]) -> str:
    grouped = [f"({part.strip()})" for part in parts]
    if mode == "root":
        return "sqrt" + grouped[0]
    return ("/" if mode == "fraction" else "^").join(grouped)
