"""Catalog loading and message comparison shared by the app-i18n-localization-skill scripts.

Catalog layout (see SKILL.md):
  messages/<locale>.json   one file per locale, nested objects, string leaves
  messages/_notes.json     optional context notes per key (same shape)
  messages/_lock.json      written by translate_diff.py
Files whose names start with "_" or "." are never treated as locales.

Python 3.9+, standard library only.
"""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

import _icu

LOCALE_RE = re.compile(r"^[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{2,8})*$")
TAG_RE = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9-]*)\b[^<>]*?(/?)>")
PRINTF_RE = re.compile(r"%(?:\d+\$)?[sdifu@]")

# Cardinal plural categories per language (CLDR 44 subset).
# (categories that must exist, categories that should exist). A missing
# "must" category is an error, a missing "should" category is a warning.
# Languages not listed here are not checked. Verify against the current
# CLDR plural chart before relying on a language that is not in this table.
PLURAL_RULES = {}
for _langs, _must, _should in [
    ("ja zh ko vi th id ms my lo km", ("other",), ()),
    ("en de nl sv da nb no fi et el hu tr bg hi fa bn sw ta te ml mr kn gu fil",
     ("one", "other"), ()),
    ("es it pt fr ca", ("one", "other"), ("many",)),
    ("ru uk pl cs sk lt", ("one", "few", "many", "other"), ()),
    ("ro hr sr bs", ("one", "few", "other"), ()),
    ("sl", ("one", "two", "few", "other"), ()),
    ("lv", ("zero", "one", "other"), ()),
    ("he", ("one", "two", "other"), ()),
    ("ar", ("zero", "one", "two", "few", "many", "other"), ()),
]:
    for _lang in _langs.split():
        PLURAL_RULES[_lang] = (set(_must), set(_should))


class CatalogError(Exception):
    def __init__(self, errors):
        super().__init__("; ".join(errors))
        self.errors = list(errors)


def flatten(obj, prefix="", out=None, errors=None):
    """Flatten nested dicts into dotted keys. Collects problems in errors."""
    out = {} if out is None else out
    errors = [] if errors is None else errors
    for key, value in obj.items():
        name = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            flatten(value, name, out, errors)
        elif isinstance(value, str):
            if name in out:
                errors.append(f"key collision after flattening: {name}")
            out[name] = value
        else:
            kind = type(value).__name__
            errors.append(f"value of {name} must be a string or object, got {kind}")
    return out, errors


def unflatten_like(skeleton, flat, prefix=""):
    """Rebuild a nested dict that mirrors skeleton, using values from flat.

    Keys absent from flat are omitted, so the source key order is kept.
    """
    out = {}
    for key, value in skeleton.items():
        name = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            child = unflatten_like(value, flat, name)
            if child:
                out[key] = child
        elif name in flat:
            out[key] = flat[name]
    return out


def read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise CatalogError([f"{Path(path).name}: invalid JSON ({exc})"])
    if not isinstance(data, dict):
        raise CatalogError([f"{Path(path).name}: top level must be an object"])
    return data


def locale_files(base):
    files = []
    for path in sorted(Path(base).glob("*.json")):
        if path.name.startswith(("_", ".")):
            continue
        files.append(path)
    return files


def load_locale(path):
    flat, errors = flatten(read_json(path))
    if errors:
        raise CatalogError([f"{Path(path).stem}: {e}" for e in errors])
    return flat


def load_all(base, errors=None):
    """Load every locale. Problems go to errors if given, else raise."""
    catalogs, problems = {}, []
    for path in locale_files(base):
        locale = path.stem
        if not LOCALE_RE.match(locale):
            problems.append(f"{path.name}: not a valid locale file name")
            continue
        try:
            catalogs[locale] = load_locale(path)
        except CatalogError as exc:
            problems.extend(exc.errors)
    if errors is not None:
        errors.extend(problems)
    elif problems:
        raise CatalogError(problems)
    return catalogs


def load_notes(base):
    path = Path(base) / "_notes.json"
    if not path.exists():
        return {}
    return load_locale(path)


def message_hash(source_text, note=""):
    return hashlib.sha1(f"{source_text}\n\x00\n{note}".encode("utf-8")).hexdigest()[:12]


def split_tag(locale):
    """Split a BCP 47 style tag into (language, script, region)."""
    parts = re.split(r"[-_]", locale)
    lang, script, region = parts[0].lower(), None, None
    for part in parts[1:]:
        if len(part) == 4 and part.isalpha() and script is None:
            script = part.title()
        elif ((len(part) == 2 and part.isalpha()) or (len(part) == 3 and part.isdigit())) and region is None:
            region = part.upper()
        else:
            raise ValueError(f"unsupported locale subtag {part!r} in {locale!r}")
    return lang, script, region


def tag_counter(text):
    """Multiset of HTML-like tags by name, e.g. {'b': 1, '/b': 1}."""
    counter = Counter()
    for close, name, selfclose in TAG_RE.findall(text):
        counter[("/" if close else "") + name.lower() + ("/" if selfclose else "")] += 1
    return counter


def parse_message(text):
    """Return (nodes, errors). nodes is None when the message is unparseable."""
    try:
        nodes = _icu.parse(text)
    except _icu.IcuError as exc:
        return None, [f"invalid ICU message: {exc}"]
    return nodes, _icu.structure_problems(nodes)


def plural_category_report(locale, nodes):
    """Return (errors, warnings) about plural categories for the locale."""
    errors, warnings = [], []
    lang = split_tag(locale)[0]
    rules = PLURAL_RULES.get(lang)
    if rules is None:
        return errors, warnings
    must, should = rules
    for node in _icu.walk(nodes):
        if not (isinstance(node, _icu.Choice) and node.kind == "plural"):
            continue
        present = {sel for sel, _ in node.branches}
        missing = sorted(must - present)
        if missing:
            errors.append(
                f"plural '{node.name}' lacks categories {missing} required by '{lang}'"
            )
        soft = sorted(should - present)
        if soft:
            warnings.append(
                f"plural '{node.name}' lacks {soft} (recommended for '{lang}'; "
                "'other' is used as the fallback)"
            )
        extra = sorted(
            s for s in present
            if s in _icu.PLURAL_KEYWORDS and s not in must | should | {"other"}
        )
        if extra:
            warnings.append(
                f"plural '{node.name}' has categories {extra} that '{lang}' never uses"
            )
    return errors, warnings


def compare_messages(locale, source_text, source_nodes, target_text, target_nodes):
    """Compare a translation with its source. Returns (errors, warnings)."""
    errors, warnings = [], []
    s_names = _icu.arg_names(source_nodes)
    t_names = _icu.arg_names(target_nodes)
    if s_names != t_names:
        missing = sorted(s_names - t_names)
        extra = sorted(t_names - s_names)
        errors.append(
            f"placeholder mismatch: missing {missing}, unexpected {extra}"
        )
    s_kinds = {n.name: n.kind for n in _icu.walk(source_nodes) if isinstance(n, _icu.Arg)}
    t_kinds = {n.name: n.kind for n in _icu.walk(target_nodes) if isinstance(n, _icu.Arg)}
    for name in sorted(set(s_kinds) & set(t_kinds)):
        if s_kinds[name] != t_kinds[name]:
            warnings.append(
                f"placeholder '{name}' changed type {s_kinds[name]} -> {t_kinds[name]}"
            )
    if tag_counter(source_text) != tag_counter(target_text):
        errors.append(
            "markup tags differ: source "
            f"{dict(tag_counter(source_text))} vs translation {dict(tag_counter(target_text))}"
        )
    if Counter(PRINTF_RE.findall(source_text)) != Counter(PRINTF_RE.findall(target_text)):
        errors.append("printf-style placeholders (%s, %1$d ...) differ from the source")
    cat_err, cat_warn = plural_category_report(locale, target_nodes)
    errors.extend(cat_err)
    warnings.extend(cat_warn)
    return errors, warnings
