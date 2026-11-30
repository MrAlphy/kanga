"""Check every UI translation against the English source.

    python scripts/check_locales.py            # all languages
    python scripts/check_locales.py de fr      # some languages

For each locale file: same keys as en.ts (no missing, no extra), the same
``{placeholders}``, no empty strings, and a file that parses as the expected
``const xx: Record<string, string> = {...}; export default xx;`` module.
Exit code 1 when anything is wrong.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

LOCALES = Path(__file__).resolve().parent.parent / "web" / "src" / "locales"
PAIR = re.compile(r'^\s*("(?:[^"\\]|\\.)*")\s*:\s*("(?:[^"\\]|\\.)*")\s*,?\s*$')
PLACEHOLDER = re.compile(r"\{[a-z_0-9]+\}")


def load(path: Path) -> dict[str, str]:
    text = path.read_text("utf-8")
    body = text[text.index("{") + 1:text.rindex("}")]
    out: dict[str, str] = {}
    # entries may share a line: split on '", "' boundaries safely by scanning tokens
    for match in re.finditer(r'("(?:[^"\\]|\\.)*")\s*:\s*("(?:[^"\\]|\\.)*")', body):
        key, value = json.loads(match.group(1)), json.loads(match.group(2))
        if key in out:
            raise ValueError(f"duplicate key {key}")
        out[key] = value
    if not re.search(r"export default \w+;\s*$", text):
        raise ValueError("missing 'export default <name>;'")
    return out


def main(codes: list[str]) -> int:
    source = load(LOCALES / "en.ts")
    files = [LOCALES / f"{c.replace('-', '_')}.ts" for c in codes] if codes else \
        sorted(p for p in LOCALES.glob("*.ts") if p.name != "en.ts")
    failed = False
    for path in files:
        problems: list[str] = []
        try:
            data = load(path)
        except (OSError, ValueError) as exc:
            print(f"{path.name}: cannot read - {exc}")
            failed = True
            continue
        missing = sorted(set(source) - set(data))
        extra = sorted(set(data) - set(source))
        if missing:
            problems.append(f"{len(missing)} missing: {', '.join(missing[:12])}{' …' if len(missing) > 12 else ''}")
        if extra:
            problems.append(f"{len(extra)} extra: {', '.join(extra[:12])}{' …' if len(extra) > 12 else ''}")
        for key, value in data.items():
            if key not in source:
                continue
            if not value.strip():
                problems.append(f"empty: {key}")
            if sorted(PLACEHOLDER.findall(value)) != sorted(PLACEHOLDER.findall(source[key])):
                problems.append(f"placeholders differ: {key}")
        if problems:
            failed = True
            print(f"{path.name}: " + "; ".join(problems[:20]))
        else:
            print(f"{path.name}: ok ({len(data)} strings)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
