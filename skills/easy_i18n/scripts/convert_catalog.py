#!/usr/bin/env python3
"""Convert central ICU JSON catalogs to platform files.

Usage:
  python3 convert_catalog.py android messages/ app/src/main/res
  python3 convert_catalog.py chrome  messages/ extension/_locales
      [--source en] [--exclude en-XA ar-XB] [--allow-unconverted]

Messages are parsed as real ICU (quoting, nesting). An entry that cannot be
expressed on the target is NOT written as broken text: it is skipped, listed
as SKIPPED, and the exit code is 1 (use --allow-unconverted to accept).

Android (res/values*/strings.xml)
  - {name}                -> %N$s, N fixed by the SOURCE locale's order of
                             first appearance, so every locale takes the
                             same argument order from code.
  - one top-level `{n, plural, ...}` with only zero/one/two/few/many/other
    branches and no offset -> <plurals> (text before/after the block is
    copied into each item, `#` -> %N$d). `=0`/`=1` exact matches, select,
    selectordinal, offsets and nested blocks cannot be expressed: split
    them into separate keys in the catalog.
  - Escaping: backslash, apostrophe, quote, newline, tab, a leading @ or ?,
    edge spaces. `%` becomes %% when the string takes arguments; a string
    with no argument and a % gets formatted="false". Markup such as <b> is
    written escaped (&lt;b&gt;): render it with HtmlCompat.fromHtml.
  - Folders: values, values-pt-rBR, values-b+zh+Hans+CN (script or numeric
    region need the BCP 47 form), values-b+es+419.
Chrome (_locales/<locale>/messages.json)
  - {name} -> $NAME$ plus a placeholders entry ($1, $2 ... in source order)
  - a literal $ is written $$ ; `_notes.json` becomes "description"
  - plural/select cannot be expressed: skipped (use separate keys and
    Intl.PluralRules in code)
  - Locale names are mapped onto Chrome's supported set (zh-Hans -> zh_CN,
    zh-Hant -> zh_TW, pt-BR -> pt_BR). Unsupported locales are skipped.
Both: pseudo locales (en-XA, ar-XB) are excluded; name collisions after
key normalization are errors. Exit codes: 0 ok, 1 skipped/problem, 2 usage.
"""
import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _catalog  # noqa: E402
import _icu  # noqa: E402

DEFAULT_EXCLUDE = ["en-XA", "ar-XB"]
QUANTITIES = ("zero", "one", "two", "few", "many", "other")

JAVA_KEYWORDS = set("""abstract assert boolean break byte case catch char class const continue
default do double else enum extends final finally float for goto if implements import instanceof
int interface long native new package private protected public return short static strictfp super
switch synchronized this throw throws transient try void volatile while true false null""".split())

# Locales accepted by Chrome extensions (documented list; verify against
# https://developer.chrome.com/docs/extensions/reference/api/i18n#locales).
CHROME_LOCALES = set("""ar am bg bn ca cs da de el en en_AU en_GB en_US es es_419 et fa fi fil fr
gu he hi hr hu id it ja kn ko lt lv ml mr ms nl no pl pt_BR pt_PT ro ru sk sl sr sv sw ta te th tr uk
vi zh_CN zh_TW""".split())


class Unconvertible(Exception):
    pass


class Report:
    def __init__(self):
        self.written = []
        self.skipped = []   # (locale, key, reason)
        self.warnings = []
        self.errors = []
        self.notes = []

    def warn(self, locale, key, msg):
        self.warnings.append(f"{locale}: {key}: {msg}")

    def skip(self, locale, key, reason):
        self.skipped.append((locale, key, reason))


def norm_locale(locale):
    return locale.replace("_", "-").lower()


def is_excluded(locale, excluded):
    return norm_locale(locale) in {norm_locale(x) for x in excluded}


# ---------------------------------------------------------------- shared

def message_nodes(locale, key, text, report):
    nodes, problems = _catalog.parse_message(text)
    if nodes is None or problems:
        report.skip(locale, key, "; ".join(problems) or "invalid ICU")
        return None
    return nodes


def positions(source_nodes, nodes):
    """Argument positions, fixed by the source locale's order."""
    order = _icu.arg_order(source_nodes) if source_nodes else []
    for name in _icu.arg_order(nodes):
        if name not in order:
            order.append(name)
    return {name: i + 1 for i, name in enumerate(order)}


def typed_format_warning(locale, key, nodes, report):
    for n in _icu.walk(nodes):
        if isinstance(n, _icu.Arg) and n.kind != "simple":
            report.warn(locale, key,
                        f"{{{n.name}, {n.kind}}} loses its {n.kind} formatting; "
                        "format the value in code before passing it")
            return


# --------------------------------------------------------------- android

def android_name(key):
    name = re.sub(r"[^a-z0-9_]", "_", key.replace(".", "_").replace("-", "_").lower())
    if not name or name[0].isdigit():
        raise Unconvertible(f"resource name '{name}' must not start with a digit")
    if name in JAVA_KEYWORDS:
        raise Unconvertible(f"resource name '{name}' is a Java keyword (R.string.{name} would not compile)")
    return name


def android_folder(locale, source):
    if locale == source:
        return "values"
    lang, script, region = _catalog.split_tag(locale)
    if script or (region and region.isdigit()):
        return "values-b+" + "+".join(p for p in (lang, script, region) if p)
    if region:
        return f"values-{lang}-r{region}"
    return f"values-{lang}"


def android_escape(text, formatted):
    text = text.replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"')
    text = text.replace("\n", "\\n").replace("\t", "\\t")
    if formatted:
        text = text.replace("%", "%%")
    return text


def android_render(nodes, pos, plural_var, formatted):
    parts = []
    for node in nodes:
        if isinstance(node, _icu.Text):
            parts.append(android_escape(node.value, formatted))
        elif isinstance(node, _icu.Arg):
            conv = "d" if node.name == plural_var else "s"
            parts.append(f"%{pos[node.name]}${conv}")
        elif isinstance(node, _icu.Pound):
            parts.append(f"%{pos[plural_var]}$d")
        else:
            raise Unconvertible("nested plural/select cannot be expressed as an Android string")
    text = "".join(parts)
    if text.startswith(("@", "?")):
        text = "\\" + text
    lead = len(text) - len(text.lstrip(" "))
    text = "\\u0020" * lead + text[lead:]
    trail = len(text) - len(text.rstrip(" "))
    if trail and not text.endswith("\\u0020"):
        text = text[:len(text) - trail] + "\\u0020" * trail
    return text


def android_entry(nodes, pos):
    """Return ('string', text, formatted) or ('plurals', {quantity: text})."""
    choices = [n for n in nodes if isinstance(n, _icu.Choice)]
    if not choices:
        formatted = any(isinstance(n, _icu.Arg) for n in nodes)
        return "string", android_render(nodes, pos, None, formatted), formatted
    if len(choices) > 1 or any(isinstance(n, _icu.Choice) for n in nodes if n not in choices):
        raise Unconvertible("more than one plural/select block in a message")
    block = choices[0]
    if block.kind != "plural":
        raise Unconvertible(f"{block.kind} has no Android equivalent; use one key per case")
    if block.offset:
        raise Unconvertible("plural offset is not supported on Android")
    items = {}
    index = nodes.index(block)
    prefix, suffix = nodes[:index], nodes[index + 1:]
    for selector, body in block.branches:
        if selector not in QUANTITIES:
            raise Unconvertible(
                f"exact match {selector} cannot be expressed in <plurals>; "
                "use a separate key for that case"
            )
        if any(isinstance(n, _icu.Choice) for n in _icu.walk(body)):
            raise Unconvertible("nested plural/select inside a plural branch")
        items[selector] = android_render(prefix + body + suffix, pos, block.name, True)
    return "plurals", items, True


def convert_android(catalogs, source, out_dir, excluded, report):
    source_nodes = {}
    for key, text in catalogs[source].items():
        nodes = message_nodes(source, key, text, report)
        if nodes is not None:
            source_nodes[key] = nodes
    notes = catalogs.get("__notes__", {})
    for locale, entries in catalogs.items():
        if locale == "__notes__" or is_excluded(locale, excluded):
            continue
        try:
            folder = Path(out_dir) / android_folder(locale, source)
        except ValueError as exc:
            report.errors.append(f"{locale}: {exc}")
            continue
        root = ET.Element("resources")
        seen = {}
        count = 0
        for key in sorted(entries):
            try:
                name = android_name(key)
            except Unconvertible as exc:
                report.skip(locale, key, str(exc))
                continue
            if name in seen:
                report.errors.append(f"{locale}: keys '{seen[name]}' and '{key}' both become '{name}'")
                continue
            seen[name] = key
            nodes = source_nodes.get(key) if locale == source else message_nodes(locale, key, entries[key], report)
            if nodes is None:
                continue
            if key not in source_nodes:
                report.warn(locale, key, "key is not in the source locale; argument order follows this locale")
            try:
                kind, payload, formatted = android_entry(nodes, positions(source_nodes.get(key), nodes))
            except Unconvertible as exc:
                report.skip(locale, key, str(exc))
                continue
            typed_format_warning(locale, key, nodes, report)
            if key in notes:
                root.append(ET.Comment(" " + notes[key].replace("--", "- -") + " "))
            if kind == "string":
                attrs = {"name": name}
                if not formatted and "%" in "".join(n.value for n in nodes if isinstance(n, _icu.Text)):
                    attrs["formatted"] = "false"
                el = ET.SubElement(root, "string", attrs)
                el.text = payload
            else:
                el = ET.SubElement(root, "plurals", {"name": name})
                for quantity in QUANTITIES:
                    if quantity in payload:
                        item = ET.SubElement(el, "item", {"quantity": quantity})
                        item.text = payload[quantity]
            count += 1
        folder.mkdir(parents=True, exist_ok=True)
        tree = ET.ElementTree(root)
        ET.indent(tree, space="    ")
        tree.write(folder / "strings.xml", encoding="utf-8", xml_declaration=True)
        with open(folder / "strings.xml", "a", encoding="utf-8") as fh:
            fh.write("\n")
        report.written.append(f"android: {folder / 'strings.xml'} ({count} entries)")


# ---------------------------------------------------------------- chrome

def chrome_locale(locale):
    """Map a catalog locale onto a Chrome-supported locale, or None."""
    try:
        lang, script, region = _catalog.split_tag(locale)
    except ValueError:
        return None
    if lang == "zh":
        if script == "Hant" or region in ("TW", "HK", "MO"):
            return "zh_TW"
        if script == "Hans" or region in ("CN", "SG", None):
            return "zh_CN"
    candidates = []
    if region:
        candidates.append(f"{lang}_{region}")
    candidates.append(lang)
    for cand in candidates:
        if cand in CHROME_LOCALES:
            return cand
    return None


def chrome_key(key):
    return re.sub(r"[^A-Za-z0-9_@]", "_", key)


def chrome_message(nodes, pos):
    parts, placeholders = [], {}
    for node in nodes:
        if isinstance(node, _icu.Text):
            parts.append(node.value.replace("$", "$$"))
        elif isinstance(node, _icu.Arg):
            parts.append(f"${node.name.upper()}$")
            placeholders[node.name] = pos[node.name]
        else:
            raise Unconvertible(
                "chrome.i18n has no plural/select; use separate keys and Intl.PluralRules"
            )
    entry = {"message": "".join(parts)}
    if placeholders:
        upper = {}
        for name in placeholders:
            if name.upper() in upper:
                raise Unconvertible(
                    f"placeholders '{upper[name.upper()]}' and '{name}' collide (Chrome ignores case)"
                )
            upper[name.upper()] = name
        entry["placeholders"] = {
            name: {"content": f"${placeholders[name]}"}
            for name in sorted(placeholders, key=lambda n: placeholders[n])
        }
    return entry


def convert_chrome(catalogs, source, out_dir, excluded, report):
    source_nodes = {}
    for key, text in catalogs[source].items():
        nodes = message_nodes(source, key, text, report)
        if nodes is not None:
            source_nodes[key] = nodes
    notes = catalogs.get("__notes__", {})
    used = {}
    for locale, entries in catalogs.items():
        if locale == "__notes__" or is_excluded(locale, excluded):
            continue
        target = chrome_locale(locale)
        if target is None:
            report.errors.append(
                f"{locale}: not a locale Chrome supports (e.g. use pt-BR or pt-PT, not pt); skipped"
            )
            continue
        if target in used:
            report.errors.append(f"{locale} and {used[target]} both map to Chrome locale {target}")
            continue
        used[target] = locale
        messages, seen, count = {}, {}, 0
        for key in sorted(entries):
            ckey = chrome_key(key)
            if ckey in seen:
                report.errors.append(f"{locale}: keys '{seen[ckey]}' and '{key}' both become '{ckey}'")
                continue
            seen[ckey] = key
            nodes = source_nodes.get(key) if locale == source else message_nodes(locale, key, entries[key], report)
            if nodes is None:
                continue
            try:
                entry = chrome_message(nodes, positions(source_nodes.get(key), nodes))
            except Unconvertible as exc:
                report.skip(locale, key, str(exc))
                continue
            typed_format_warning(locale, key, nodes, report)
            if key in notes:
                entry["description"] = notes[key]
            messages[ckey] = entry
            count += 1
        folder = Path(out_dir) / target
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "messages.json").write_text(
            json.dumps(messages, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        report.written.append(f"chrome: {folder / 'messages.json'} ({count} messages)")
    src_target = chrome_locale(source)
    if src_target:
        report.notes.append(f'set "default_locale": "{src_target}" in manifest.json')


# ------------------------------------------------------------------ main

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("target", choices=["android", "chrome"])
    parser.add_argument("messages_dir")
    parser.add_argument("out_dir")
    parser.add_argument("--source", default="en")
    parser.add_argument("--exclude", nargs="*", default=DEFAULT_EXCLUDE,
                        help="locales to skip (default: en-XA ar-XB)")
    parser.add_argument("--allow-unconverted", action="store_true",
                        help="exit 0 even if some entries were skipped")
    args = parser.parse_args(argv)

    load_errors = []
    catalogs = _catalog.load_all(args.messages_dir, load_errors)
    if load_errors:
        print("FAILED: unreadable catalog(s)")
        for line in load_errors:
            print(f"  - {line}")
        return 2
    if args.source not in catalogs:
        print(f"ERROR: source locale {args.source} not found in {args.messages_dir}")
        return 2
    try:
        catalogs["__notes__"] = _catalog.load_notes(args.messages_dir)
    except _catalog.CatalogError as exc:
        print("FAILED: _notes.json: " + "; ".join(exc.errors))
        return 2

    report = Report()
    fn = convert_android if args.target == "android" else convert_chrome
    fn(catalogs, args.source, args.out_dir, args.exclude, report)

    for line in report.written:
        print(line)
    for line in report.notes:
        print(f"NOTE: {line}")
    for line in report.warnings:
        print(f"WARN: {line}")
    for locale, key, reason in report.skipped:
        print(f"SKIPPED: {locale}: {key}: {reason}")
    for line in report.errors:
        print(f"ERROR: {line}")
    print(f"Done: {len(report.written)} output(s), {len(report.skipped)} skipped, "
          f"{len(report.errors)} error(s), {len(report.warnings)} warning(s)")
    if report.errors:
        return 1
    if report.skipped and not args.allow_unconverted:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
