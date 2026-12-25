"""Developer-only, offline Wolfram signature review (Python 3.10+).

    python tools/wolfram_reference.py D --form "D[f,x]" --form "D[f,{x,n}]"
    python tools/wolfram_reference.py D --html local.html

Use only authorized UTF-8 inputs. Mark individual usage forms with
<code class="usage"> or <p class="code">. Only structural data goes to stdout.
Wolfram terms prohibit scraping. No HTTP client, redirects or resource loading.
https://www.wolfram.com/legal/terms/wolfram/
"""

import argparse
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys


GRAPHS = {"Plot", "Plot3D", "ParametricPlot", "ParametricPlot3D", "DensityPlot", "ContourPlot"}
MATH = {
    "Expand", "Factor", "Solve", "D", "Integrate", "Abs", "ArcCos", "ArcSin",
    "ArcTan", "Cos", "Exp", "Log", "Sin", "Sqrt", "Tan",
}
OPTIONS = {"PlotStyle", "PlotLegends", "PlotRange", "Axes", "GridLines", "Mesh"}
STYLES = {"Directive", "AbsoluteThickness", "Thickness", "RGBColor", "Dashing"}
CONSTANTS = {"Blue", "Red", "Black", "Automatic", "None", "All"}
NAMES = GRAPHS | MATH | OPTIONS | STYLES | CONSTANTS
MAX_BYTES = 2 * 1024 * 1024
MAX_FORM = 256
MAX_FORMS = 16


def reference_url(name):
    if name not in NAMES:
        raise ValueError("unsupported symbol")
    return f"https://reference.wolfram.com/language/ref/{name}.html"


class UsageParser(HTMLParser):
    """Read marked usage nodes only, never follow embedded links."""

    def __init__(self):
        super().__init__()
        self.forms = []
        self.active = None
        self.parts = []

    def handle_starttag(self, tag, attrs):
        classes = (dict(attrs).get("class") or "").split()
        if self.active:
            if tag not in {"span", "i", "em", "b", "a", "sub", "var", "strong"}:
                raise ValueError("unsupported markup in signature")
        elif (tag == "code" and "usage" in classes) or (tag == "p" and "code" in classes):
            self.active = tag
            self.parts = []

    def handle_data(self, data):
        if self.active:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == self.active:
            self.forms.append("".join(self.parts).strip())
            self.active = None

    def signatures(self, html):
        self.feed(html)
        self.close()
        if self.active:
            raise ValueError("incomplete signature markup")
        return self.forms


def argument_shape(argument):
    if argument in {"\u2026", "..."}:
        return "ellipsis"
    if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]*", argument):
        return "symbol"
    if argument.startswith("{") and argument.endswith("}"):
        return [argument_shape(item) for item in split_arguments(argument[1:-1])]
    raise ValueError("unsupported argument syntax")


def split_arguments(body):
    if not body:
        return []
    depth = 0
    start = 0
    fields = []
    for index, char in enumerate(body):
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth < 0:
                raise ValueError("unbalanced list")
        elif char == "," and depth == 0:
            fields.append(body[start:index].strip())
            start = index + 1
    if depth:
        raise ValueError("unbalanced list")
    fields.append(body[start:].strip())
    return fields


def structure(name, form):
    if len(form) > MAX_FORM:
        raise ValueError("signature too long")
    if name in CONSTANTS:
        if form != name:
            raise ValueError("expected a constant")
        return {"kind": "constant"}
    if name in OPTIONS and form == name:
        return {"kind": "option"}
    if not form.startswith(name + "[") or not form.endswith("]"):
        raise ValueError("expected a matching usage signature")
    shapes = [argument_shape(field) for field in split_arguments(form[len(name) + 1:-1])]
    return {"kind": "call", "arguments": shapes}


def review(name, forms, source, version=None):
    url = reference_url(name)
    if not 1 <= len(forms) <= MAX_FORMS:
        raise ValueError(f"expected 1 to {MAX_FORMS} usage forms")
    signatures = []
    for form in forms:
        signature = structure(name, form)
        if signature not in signatures:
            signatures.append(signature)
    return {
        "name": name,
        "url": url,
        "source": source,
        "reviewed_utc": datetime.now(timezone.utc).date().isoformat(),
        "reference_version": version,
        "signatures": signatures,
        "wu_support": "unverified",
        "wu_revision": None,
        "mathematica_verified": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("name", choices=sorted(NAMES))
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--form", action="append", help="one manually reviewed signature, repeatable")
    inputs.add_argument("--html", type=Path, help="authorized local HTML file")
    parser.add_argument("--version", help="manually verified reference version")
    args = parser.parse_args(argv)
    try:
        if args.version and not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,3}){0,2}", args.version):
            raise ValueError("invalid version")
        if args.html:
            if args.html.drive.startswith("\\") or not args.html.is_file():
                raise ValueError("expected a local HTML file")
            with args.html.open("rb") as stream:
                data = stream.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise ValueError("HTML exceeds 2 MiB")
            forms = UsageParser().signatures(data.decode("utf-8-sig"))
            result = review(args.name, forms, "local_html", args.version)
        else:
            result = review(args.name, args.form, "manual", args.version)
    except (OSError, ValueError, RecursionError) as error:
        print(f"Review failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
