#!/usr/bin/env python3
"""Validate locale catalogs against the source catalog.

For the source catalog and every other locale file it checks:
  - values are strings (no numbers, arrays, null) and keys do not collide
  - no value is empty or whitespace only
  - every message is valid ICU MessageFormat (balanced braces, quoting,
    known argument types) and every plural/select has an `other` branch
  - plural categories fit the language (e.g. ru needs one/few/many/other)
For every non-source locale it also checks, against the source:
  - the key set (missing keys, extra keys)
  - the argument-name set per key (ICU variables)
  - markup tags (<b>, <a>, ...) and printf tokens (%s, %1$d) match

Usage:
  python3 validate_locales.py [messages_dir] [--source en]
                              [--allow-missing] [--min-coverage 0.9]

Default is strict: any missing key fails. With --allow-missing, missing
keys become warnings and each locale must reach --min-coverage (default
0.9) of the source keys. Use this only for platforms that fall back per
key to the source locale (Chrome _locales, Android, Paraglide, ...).
Exit code: 0 ok, 1 validation problems, 2 usage or unreadable catalogs.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _catalog  # noqa: E402


def check_own(locale, flat, errors, warnings, parsed):
    for key, value in flat.items():
        if not value.strip():
            errors.append(f"{locale}: empty value {key}")
            continue
        nodes, problems = _catalog.parse_message(value)
        for problem in problems:
            errors.append(f"{locale}: {problem} in {key}")
        parsed[(locale, key)] = nodes


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("messages_dir", nargs="?", default="messages")
    parser.add_argument("--source", default="en")
    parser.add_argument("--allow-missing", action="store_true")
    parser.add_argument("--min-coverage", type=float, default=0.9)
    args = parser.parse_args(argv)

    load_errors = []
    catalogs = _catalog.load_all(args.messages_dir, load_errors)
    if args.source not in catalogs:
        print(f"ERROR: source catalog not found: {Path(args.messages_dir) / (args.source + '.json')}")
        for line in load_errors:
            print(f"  - {line}")
        return 2

    errors, warnings, parsed = list(load_errors), [], {}
    source = catalogs[args.source]
    check_own(args.source, source, errors, warnings, parsed)
    for key in source:
        nodes = parsed.get((args.source, key))
        if nodes is not None:
            cat_err, cat_warn = _catalog.plural_category_report(args.source, nodes)
            errors.extend(f"{args.source}: {e} in {key}" for e in cat_err)
            warnings.extend(f"{args.source}: {w} in {key}" for w in cat_warn)

    others = [loc for loc in sorted(catalogs) if loc != args.source]
    if not others:
        warnings.append("only the source catalog was found; nothing to compare")

    for locale in others:
        data = catalogs[locale]
        check_own(locale, data, errors, warnings, parsed)
        missing = sorted(set(source) - set(data))
        extra = sorted(set(data) - set(source))
        coverage = (len(source) - len(missing)) / len(source) if source else 1.0
        if args.allow_missing:
            if coverage < args.min_coverage:
                errors.append(
                    f"{locale}: coverage {coverage:.0%} is below {args.min_coverage:.0%} "
                    f"({len(missing)} key(s) missing)"
                )
            elif missing:
                warnings.append(f"{locale}: {len(missing)} key(s) fall back to {args.source} (coverage {coverage:.0%})")
        else:
            errors.extend(f"{locale}: missing key {k}" for k in missing)
        errors.extend(f"{locale}: extra key {k}" for k in extra)
        for key in sorted(set(source) & set(data)):
            s_nodes = parsed.get((args.source, key))
            t_nodes = parsed.get((locale, key))
            if s_nodes is None or t_nodes is None:
                continue  # already reported as invalid ICU / empty
            cmp_err, cmp_warn = _catalog.compare_messages(
                locale, source[key], s_nodes, data[key], t_nodes
            )
            errors.extend(f"{locale}: {e} in {key}" for e in cmp_err)
            warnings.extend(f"{locale}: {w} in {key}" for w in cmp_warn)

    for line in warnings:
        print(f"WARN: {line}")
    if errors:
        print(f"FAILED: {len(errors)} problem(s)")
        for line in errors:
            print(f"  - {line}")
        return 1
    print(f"OK: {len(source)} keys, {len(others)} translated locale(s) consistent with {args.source}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
