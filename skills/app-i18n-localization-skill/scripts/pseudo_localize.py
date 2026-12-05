#!/usr/bin/env python3
"""Generate a pseudo-localized catalog from the source catalog.

Pseudo-localization accents vowels, wraps each string in brackets and
expands it by roughly 35 percent. Run the app in this locale before any
real translation to expose hardcoded strings, truncation and encoding
problems.

The message is parsed as ICU, so only literal text is accented. These
are copied verbatim and the output stays valid for the real runtime:
  - ICU variables, argument types, selectors, `#`
  - HTML-like tags (<b>, <a href="...">) including attributes
  - URLs (http://, https://)
  - printf tokens (%s, %1$d) and Chrome placeholders ($NAME$)
Quoting is normalized (a literal apostrophe is written as '').
For messages with a plural/select block the expansion padding is added
as trailing literal text after the block, so it shows in every branch.

Usage:
  python3 pseudo_localize.py messages/en.json messages/en-XA.json [--expand 0.35]

The output file is a development aid. Do not ship it: convert_catalog.py
skips en-XA and ar-XB by default for that reason.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _icu  # noqa: E402

ACCENT = str.maketrans({
    "a": "à", "e": "ē", "i": "ï", "o": "ō", "u": "ū",
    "A": "À", "E": "Ē", "I": "Ï", "O": "Ō", "U": "Ū",
    "c": "ç", "n": "ñ", "s": "š", "y": "ÿ",
    "C": "Ç", "N": "Ñ", "S": "Š", "Y": "Ÿ",
})

PROTECT_RE = re.compile(
    r"(</?[A-Za-z][^<>]*>"            # tags with attributes
    r"|https?://[^\s<>\"')]+"          # URLs
    r"|%(?:\d+\$)?[sdifu@]"            # printf tokens
    r"|\$[A-Za-z0-9_@]+\$)"            # chrome placeholders
)


def accent(text):
    parts = PROTECT_RE.split(text)
    # re.split with one capture group: odd indexes are the protected parts.
    return "".join(p if i % 2 else p.translate(ACCENT) for i, p in enumerate(parts))


def transform(nodes):
    out = []
    for node in nodes:
        if isinstance(node, _icu.Text):
            out.append(_icu.Text(accent(node.value)))
        elif isinstance(node, _icu.Choice):
            out.append(_icu.Choice(
                node.name, node.kind, node.offset,
                [(sel, transform(body)) for sel, body in node.branches],
            ))
        else:
            out.append(node)
    return out


def pseudo(text, expand=0.35):
    nodes = transform(_icu.parse(text))
    pad = "ē" * max(1, int(len(text) * expand))
    return "[" + _icu.serialize(nodes) + " " + pad + "]"


def walk(obj, path, expand, errors):
    if isinstance(obj, dict):
        return {k: walk(v, f"{path}.{k}" if path else k, expand, errors) for k, v in obj.items()}
    if isinstance(obj, str):
        try:
            return pseudo(obj, expand)
        except _icu.IcuError as exc:
            errors.append(f"{path}: {exc}")
            return obj
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--expand", type=float, default=0.35)
    args = parser.parse_args(argv)

    src = Path(args.source)
    data = json.loads(src.read_text(encoding="utf-8"))
    errors = []
    result = walk(data, "", args.expand, errors)
    if errors:
        print(f"FAILED: {len(errors)} message(s) are not valid ICU; fix the source first")
        for line in errors:
            print(f"  - {line}")
        return 1
    Path(args.output).write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Wrote pseudo locale: {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
