"""Offline WU-09 review queue. Only a reviewed entry in the ledger closes work."""

import argparse
import ast
import json
from pathlib import Path
import re

from wolfram_reference import OPTION_PAGES, SESSION


ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "tools" / "reference_reviews.json"
BASE = "https://reference.wolfram.com/language/ref/"
ALIASES = {alias: symbol for symbol, aliases in SESSION.items() for alias in aliases}


def symbol(value):
    """Share one identity across WU labels and official links, including section links."""
    value = ALIASES.get(value, value)
    match = re.fullmatch(r"(?:https://reference\.wolfram\.com/language/ref/)?"
                         r"([A-Za-z][A-Za-z0-9]*)(?:\.html)?(?:[?#].*)?", value)
    if not match:
        raise ValueError(f"Invalid reference: {value}")
    return match[1]


def official_url(name):
    return BASE + symbol(name) + ".html"


def inventory(ui):
    """Read literal application metadata without importing Qt or executing source."""
    help_tree = ast.parse((ui / "help_catalog.py").read_text(encoding="utf-8-sig"))
    commands = {}
    for node in ast.walk(help_tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "CommandHelp":
            name, form, _, _, example = map(ast.literal_eval, node.args[:5])
            commands[name] = [form, example]

    parser = ast.parse((ui / "advanced_commands.py").read_text(encoding="utf-8-sig"))
    settings = {node.targets[0].id: node.value for node in parser.body
                if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)}
    options = ast.literal_eval(settings["_STYLE_OPTIONS"])
    def option_names(node):
        if isinstance(node, ast.Name):
            return option_names(settings[node.id])
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return option_names(node.left) | option_names(node.right)
        if isinstance(node, ast.Set):
            return ast.literal_eval(node)
        raise ValueError("Review unsupported option declarations")

    kinds = {}
    for key, value in zip(settings["_OPTIONS_BY_KIND"].keys, settings["_OPTIONS_BY_KIND"].values):
        for label in option_names(value):
            kinds.setdefault(label, []).append(ast.literal_eval(key))
    grouped = {}
    for label, details in commands.items():
        grouped.setdefault(symbol(label), {})[label] = details
    for label, (attribute, kind) in options.items():
        # WU-specific spellings use related pages for comparison only.
        target = OPTION_PAGES.get(label, (label,))[0]
        grouped.setdefault(target, {})[label] = [attribute, kind, sorted(kinds[label])]
    plot = ast.parse((ui / "plot.py").read_text(encoding="utf-8-sig"))
    for node in plot.body:
        if not isinstance(node, ast.Assign):
            continue
        key = getattr(node.targets[0], "id", "")
        if key == "LINE_COLORS":
            for color, rgb in ast.literal_eval(node.value).items():
                grouped.setdefault(symbol(color.capitalize()), {})[key] = rgb
        elif key == "LEGEND_VALUES":
            for value in ast.literal_eval(node.value):
                grouped.setdefault(symbol(value), {})[key] = "PlotLegends"
    return grouped


def plan(current, reviews, candidates=(), changed=(), version="current", forms=()):
    """Compare only requested scope. URL presence alone is not evidence."""
    requested = {symbol(item) for item in candidates}
    refresh = {symbol(item) for item in changed}
    additions = {}
    for name, form in forms:
        name = symbol(name)
        if not form.strip():
            raise ValueError("Empty form")
        record = reviews.get(name, {})
        known = set(record.get("extra_forms", []))
        for values in record.get("scope", {}).values():
            if len(values) == 2:
                known.update(part.strip() for part in values[0].split(" / "))
        if form.strip() not in known or record.get("version") != version:
            additions.setdefault(name, set()).add(form.strip())
    prior = {name for name, entry in reviews.items() if entry.get("scope")}
    for name in sorted(current.keys() | requested | refresh | prior | additions.keys()):
        record = reviews.get(name)
        scope = current.get(name, {})
        if not record:
            reason = "implemented" if scope else "new"
        elif not all(record.get(field) for field in ("reviewed", "section", "summary")):
            reason = "incomplete"
        elif record.get("version") != version:
            reason = "version"
        elif name in refresh:
            reason = "recheck"
        elif name in prior and not scope:
            reason = "removed"
        elif scope and record.get("scope") != scope:
            reason = "scope"
        elif name in additions:
            reason = "form"
        else:
            continue
        task = {"symbol": name, "reason": reason, "url": official_url(name),
                "version": version, "scope": scope}
        if name in additions:
            task["forms"] = sorted(additions[name])
        yield task


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidates", nargs="*", help="additional official names or reference URLs")
    parser.add_argument("--changed", action="append", default=[], help="force targeted recheck")
    parser.add_argument("--form", nargs=2, action="append", default=[], metavar=("NAME", "FORM"),
                        help="request a new call shape for a known or proposed symbol")
    parser.add_argument("--version", default="current", help="reference version being compared")
    parser.add_argument("--inventory", action="store_true", help="show WU inputs for manual review")
    parser.add_argument("--report", action="store_true", help="include reviewed entries and source links")
    args = parser.parse_args()
    current = inventory(ROOT / "ui")
    if args.inventory or args.report:
        if args.candidates or args.changed or args.form or args.version != "current":
            parser.error("listing modes take no candidates, changes or versions")
        if args.inventory and args.report:
            parser.error("choose one listing mode")
    if args.inventory:
        result = current
    else:
        ledger = json.loads(LEDGER.read_text(encoding="utf-8"))
        if args.report:
            result = {name: dict(record, url=official_url(name)) for name, record in ledger.items()}
        else:
            try:
                result = list(plan(current, ledger, args.candidates, args.changed, args.version, args.form))
            except ValueError as exc:
                parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=True, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
