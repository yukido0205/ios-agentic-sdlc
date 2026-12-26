#!/usr/bin/env python3
"""
extract-selectors.py — Static accessibility selector & string extractor for iOS (SwiftUI & UIKit).

Fallback when a node lacks a runtime id in `inspect_screen` or exact localized copy is needed:
1. Accessibility ID enums (`enum *AXID* / *Accessibility*: String { case screen = "checkout_screen" }`).
2. Direct SwiftUI & UIKit identifiers:
   - `.accessibilityIdentifier("...")`
   - `.accessibilityIdentifier = "..."`
3. Localized strings (`*.lproj/Localizable.strings` and `Localizable.xcstrings`) matching `--keyword`.

Usage:
  python3 extract-selectors.py [repo_root] -k KEYWORD [--limit N]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ENUM_RE = re.compile(
    r"enum\s+(\w*(?:AXID|Accessibility\w*|TestID\w*)\w*)\s*:\s*String[^{]*\{(.*?)\n\}",
    re.S | re.I,
)
CASE_RE = re.compile(r'case\s+(\w+)\s*=\s*"([^"]+)"')
ALIAS_RE = re.compile(r"typealias\s+\w+\s*=\s*(\w+)")
LITERAL_RE = re.compile(r'accessibilityIdentifier\s*(?:=\s*|\(\s*)"([^"]+)"')
STRINGS_RE = re.compile(r'^"((?:[^"\\]|\\.)*)"\s*=\s*"((?:[^"\\]|\\.)*)";', re.M)
SKIP_DIRS = {"Pods", ".git", "build", "DerivedData", ".maestro", ".claude", ".agents", ".worktrees"}


def swift_files(root: Path):
    for p in root.rglob("*.swift"):
        if not SKIP_DIRS.intersection(p.parts):
            yield p


def main() -> None:
    ap = argparse.ArgumentParser(description="Extract SwiftUI/UIKit accessibilityIdentifiers and localized strings")
    ap.add_argument("root", nargs="?", default=".")
    ap.add_argument("-k", "--keyword", default="", help="filter by screen/feature keyword (case-insensitive)")
    ap.add_argument("--limit", type=int, default=80)
    args = ap.parse_args()
    root, kw = Path(args.root), args.keyword.lower()

    def hit(*xs: str) -> bool:
        return not kw or any(kw in x.lower() for x in xs)

    enums: dict[str, tuple[Path, list[tuple[str, str]]]] = {}
    users: dict[str, list[Path]] = {}
    literals: list[tuple[str, Path]] = []

    for p in swift_files(root):
        src = p.read_text(encoding="utf-8", errors="ignore")
        for name, body in ENUM_RE.findall(src):
            cases = CASE_RE.findall(body)
            if cases:
                enums[name] = (p, cases)
        for name in ALIAS_RE.findall(src):
            users.setdefault(name, []).append(p)
        for value in LITERAL_RE.findall(src):
            literals.append((value, p))

    shown = 0
    if enums:
        print("## Accessibility ID enums (enum.case -> id) — use `id:` in Maestro flows")
        for name, (path, cases) in sorted(enums.items()):
            used_in = [str(u.relative_to(root)) for u in users.get(name, []) if u != path]
            if not hit(name, str(path), *used_in, *(v for _, v in cases)):
                continue
            print(f"\n### {name}  ({path.relative_to(root)})")
            if used_in:
                print("    used in: " + ", ".join(used_in[:6]))
            for case, value in cases:
                print(f"    {case:28} {value}")
                shown += 1
                if shown >= args.limit:
                    print(f"\n... truncated at --limit {args.limit}")
                    return

    lits = [(v, p) for v, p in literals if hit(v, str(p))]
    if lits:
        print("\n## Accessibility identifier literals — use `id:` in Maestro flows")
        for v, p in lits[: args.limit]:
            print(f"    {v:40} {p.relative_to(root)}")
            shown += 1

    if kw:
        for strings in root.rglob("*.lproj/Localizable.strings"):
            if SKIP_DIRS.intersection(strings.parts):
                continue
            rows = [
                (k, v)
                for k, v in STRINGS_RE.findall(strings.read_text(encoding="utf-8", errors="ignore"))
                if kw in k.lower() or kw in v.lower()
            ]
            if rows:
                print(f"\n## Strings ({strings.relative_to(root)}) — use `text:` in Maestro flows")
                for k, v in rows[:30]:
                    print(f"    {k[:40]:40} {v[:60]}")

        for xcstrings in root.rglob("*.xcstrings"):
            if SKIP_DIRS.intersection(xcstrings.parts):
                continue
            try:
                data = json.loads(xcstrings.read_text(encoding="utf-8", errors="ignore"))
                entries = data.get("strings") or {}
                matches = [k for k in entries if kw in k.lower()]
                if matches:
                    print(f"\n## String Catalog keys ({xcstrings.relative_to(root)}) — use `text:` in Maestro flows")
                    for k in matches[:30]:
                        print(f"    {k[:80]}")
            except Exception:
                pass

    if not shown:
        print(
            "No matching accessibilityIdentifiers found in Swift sources. "
            "Propose `.accessibilityIdentifier(...)` tags in code or inspect the live simulator via `mcp__maestro__inspect_screen`.",
            file=sys.stderr,
        )


if __name__ == "__main__":
    main()
