#!/usr/bin/env python3
"""Tool-agnostic diff translation workflow for ICU JSON catalogs.

It does not call any translation service. It finds what changed, hands
exactly that to whoever translates (an LLM CLI, an agent, a person, DeepL),
then validates and records the result. A lock file remembers, per locale
and key, the hash of the source text + note that each translation was made
from, and whether the translation is "machine" or "reviewed".

Commands (all take --dir messages --source en):
  status [--locale ja ...]     pending / stale / orphan / review counts
  export --locale ja [--limit N] [--out file]
                               JSON work order: instructions, glossary,
                               and only the keys that need translating
  import file.json             accept translations, validate each one
                               against the source, write the locale file,
                               update the lock (status "machine")
  review --locale ja (--all | --prefix onboarding. | KEY ...)
                               mark translations as human-reviewed
  adopt  --locale ja [--as reviewed|machine]
                               start tracking an existing translation
                               without re-translating it
  prune  --locale ja           delete keys that no longer exist in source

Import file shape: {"locale": "ja", "translations": {"home.title": "ホーム"}}
A translation that fails validation (placeholders, tags, ICU, plural
categories) is rejected and reported; the others are still accepted.
Exit code: 0 ok, 1 rejected translations or pending work with --check, 2 usage.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _catalog  # noqa: E402

LOCK_NAME = "_lock.json"
INSTRUCTIONS = [
    "Translate only the 'source' text of each item into the target locale.",
    "Keep ICU variables such as {name}, # and plural/select structure exactly; "
    "translate only the text inside branches. Provide every plural category "
    "the target language needs (CLDR), always including 'other'.",
    "Keep HTML-like tags, URLs, %s / %1$d tokens and line breaks unchanged.",
    "Follow the glossary: keep 'do not translate' terms, use fixed translations.",
    "Keep UI text short; do not exceed the source length by much, especially buttons.",
    "Use 'note' to pick the right sense of ambiguous words.",
    "Return JSON: {\"locale\": \"<target>\", \"translations\": {\"<key>\": \"<text>\"}}",
]


def lock_path(base):
    return Path(base) / LOCK_NAME


def load_lock(base):
    path = lock_path(base)
    if not path.exists():
        return {"version": 1, "locales": {}}
    return _catalog.read_json(path)


def save_lock(base, lock):
    lock_path(base).write_text(
        json.dumps(lock, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )


class Ctx:
    def __init__(self, args):
        self.base = Path(args.dir)
        self.source = args.source
        src_path = self.base / f"{self.source}.json"
        if not src_path.exists():
            raise SystemExit(f"ERROR: source catalog not found: {src_path}")
        self.skeleton = _catalog.read_json(src_path)
        self.src = _catalog.load_locale(src_path)
        self.notes = _catalog.load_notes(self.base)
        self.lock = load_lock(self.base)

    def src_hash(self, key):
        return _catalog.message_hash(self.src[key], self.notes.get(key, ""))

    def target(self, locale):
        path = self.base / f"{locale}.json"
        return _catalog.load_locale(path) if path.exists() else {}

    def tracked(self, locale):
        return self.lock["locales"].setdefault(locale, {})

    def classify(self, locale):
        target, tracked = self.target(locale), self.tracked(locale)
        pending, stale, untracked = [], [], []
        for key in self.src:
            if key not in target:
                pending.append(key)
            elif key not in tracked:
                untracked.append(key)
            elif tracked[key]["hash"] != self.src_hash(key):
                stale.append(key)
        orphans = sorted(set(target) - set(self.src))
        return pending, stale, untracked, orphans


def target_locales(ctx, requested):
    if requested:
        return requested
    return [p.stem for p in _catalog.locale_files(ctx.base) if p.stem != ctx.source]


def cmd_status(ctx, args):
    exit_code = 0
    for locale in target_locales(ctx, args.locale):
        pending, stale, untracked, orphans = ctx.classify(locale)
        tracked = ctx.tracked(locale)
        machine = sum(1 for k, v in tracked.items() if k in ctx.src and v.get("status") == "machine")
        reviewed = sum(1 for k, v in tracked.items() if k in ctx.src and v.get("status") == "reviewed")
        print(f"{locale}: pending {len(pending)}, stale {len(stale)}, untracked {len(untracked)}, "
              f"orphan {len(orphans)} | machine {machine}, reviewed {reviewed} / {len(ctx.src)} keys")
        for label, keys in (("pending", pending), ("stale", stale),
                            ("untracked (run adopt)", untracked), ("orphan (run prune)", orphans)):
            for key in keys[:20]:
                print(f"    {label}: {key}")
            if len(keys) > 20:
                print(f"    {label}: ... {len(keys) - 20} more")
        if (pending or stale) and args.check:
            exit_code = 1
    return exit_code


def cmd_export(ctx, args):
    if not args.locale or len(args.locale) != 1:
        raise SystemExit("ERROR: export needs exactly one --locale")
    locale = args.locale[0]
    pending, stale, _, _ = ctx.classify(locale)
    keys = [k for k in ctx.src if k in set(pending) | set(stale)]
    if args.limit:
        keys = keys[:args.limit]
    target = ctx.target(locale)
    glossary = Path(args.glossary).read_text(encoding="utf-8") if args.glossary and Path(args.glossary).exists() else ""
    items = []
    for key in keys:
        nodes, _ = _catalog.parse_message(ctx.src[key])
        item = {"key": key, "source": ctx.src[key]}
        if ctx.notes.get(key):
            item["note"] = ctx.notes[key]
        if key in target:
            item["previous_translation"] = target[key]
        items.append(item)
    order = {
        "source_locale": ctx.source,
        "target_locale": locale,
        "instructions": INSTRUCTIONS,
        "glossary": glossary,
        "count": len(items),
        "items": items,
    }
    text = json.dumps(order, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"Wrote {len(items)} item(s) to {args.out}")
    else:
        sys.stdout.write(text)
    return 0


def cmd_import(ctx, args):
    payload = _catalog.read_json(args.file)
    locale = payload.get("locale")
    translations = payload.get("translations")
    if not locale or not isinstance(translations, dict):
        raise SystemExit('ERROR: import file must be {"locale": ..., "translations": {...}}')
    if locale == ctx.source:
        raise SystemExit("ERROR: refusing to overwrite the source locale")
    if not _catalog.LOCALE_RE.match(locale):
        raise SystemExit(f"ERROR: invalid locale {locale!r}")
    target = ctx.target(locale)
    tracked = ctx.tracked(locale)
    rejected, accepted, warnings = [], 0, []
    for key, text in translations.items():
        if key not in ctx.src:
            rejected.append(f"{key}: not a source key")
            continue
        if not isinstance(text, str) or not text.strip():
            rejected.append(f"{key}: translation must be a non-empty string")
            continue
        s_nodes, s_problems = _catalog.parse_message(ctx.src[key])
        t_nodes, t_problems = _catalog.parse_message(text)
        if s_nodes is None or t_nodes is None or t_problems:
            rejected.append(f"{key}: " + "; ".join(t_problems or s_problems))
            continue
        errors, warns = _catalog.compare_messages(locale, ctx.src[key], s_nodes, text, t_nodes)
        if errors:
            rejected.append(f"{key}: " + "; ".join(errors))
            continue
        warnings.extend(f"{key}: {w}" for w in warns)
        target[key] = text
        tracked[key] = {"hash": ctx.src_hash(key), "status": "machine"}
        accepted += 1
    out = _catalog.unflatten_like(ctx.skeleton, target)
    (ctx.base / f"{locale}.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    save_lock(ctx.base, ctx.lock)
    for line in warnings:
        print(f"WARN: {line}")
    for line in rejected:
        print(f"REJECTED: {line}")
    print(f"{locale}: accepted {accepted}, rejected {len(rejected)}")
    return 1 if rejected else 0


def cmd_review(ctx, args):
    locale = args.locale[0] if args.locale and len(args.locale) == 1 else None
    if not locale:
        raise SystemExit("ERROR: review needs exactly one --locale")
    tracked = ctx.tracked(locale)
    if args.all:
        keys = list(tracked)
    else:
        keys = [k for k in tracked if k in args.keys or (args.prefix and k.startswith(args.prefix))]
        unknown = [k for k in args.keys if k not in tracked]
        for k in unknown:
            print(f"WARN: {k} is not tracked for {locale}")
    for key in keys:
        if key in ctx.src and tracked[key]["hash"] == ctx.src_hash(key):
            tracked[key]["status"] = "reviewed"
    save_lock(ctx.base, ctx.lock)
    print(f"{locale}: marked {len(keys)} key(s) as reviewed")
    return 0


def cmd_adopt(ctx, args):
    if not args.locale or len(args.locale) != 1:
        raise SystemExit("ERROR: adopt needs exactly one --locale")
    locale = args.locale[0]
    target, tracked = ctx.target(locale), ctx.tracked(locale)
    count = 0
    for key in target:
        if key in ctx.src and key not in tracked:
            tracked[key] = {"hash": ctx.src_hash(key), "status": args.status}
            count += 1
    save_lock(ctx.base, ctx.lock)
    print(f"{locale}: now tracking {count} existing translation(s) as {args.status}")
    return 0


def cmd_prune(ctx, args):
    if not args.locale or len(args.locale) != 1:
        raise SystemExit("ERROR: prune needs exactly one --locale")
    locale = args.locale[0]
    target, tracked = ctx.target(locale), ctx.tracked(locale)
    orphans = [k for k in target if k not in ctx.src]
    for key in orphans:
        del target[key]
        tracked.pop(key, None)
    for key in [k for k in tracked if k not in ctx.src]:
        del tracked[key]
    out = _catalog.unflatten_like(ctx.skeleton, target)
    (ctx.base / f"{locale}.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    save_lock(ctx.base, ctx.lock)
    print(f"{locale}: removed {len(orphans)} orphan key(s)")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("command", choices=["status", "export", "import", "review", "adopt", "prune"])
    parser.add_argument("keys", nargs="*", help="keys (review) or the import file (import)")
    parser.add_argument("--dir", default="messages")
    parser.add_argument("--source", default="en")
    parser.add_argument("--locale", action="append")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--out")
    parser.add_argument("--glossary", default="glossary.md")
    parser.add_argument("--check", action="store_true", help="status: exit 1 when work is pending")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--prefix")
    parser.add_argument("--as", dest="status", choices=["machine", "reviewed"], default="machine")
    args = parser.parse_args(argv)

    try:
        ctx = Ctx(args)
        if args.command == "import":
            if len(args.keys) != 1:
                raise SystemExit("ERROR: import needs exactly one file")
            args.file = args.keys[0]
        return {
            "status": cmd_status, "export": cmd_export, "import": cmd_import,
            "review": cmd_review, "adopt": cmd_adopt, "prune": cmd_prune,
        }[args.command](ctx, args)
    except _catalog.CatalogError as exc:
        print("ERROR: " + "; ".join(exc.errors))
        return 2


if __name__ == "__main__":
    sys.exit(main())
