"""ICU MessageFormat parser shared by the app-i18n-localization-skill scripts.

Supports the first-generation ICU MessageFormat subset used in catalogs:
simple arguments, number/date/time/spellout/ordinal/duration arguments with
an optional style, plural / selectordinal (with offset) and select blocks,
`#` inside plural branches, and ICU apostrophe quoting (DOUBLE_OPTIONAL
mode: `''` is a literal apostrophe, `'{'` quotes a brace, a lone `'` that
is not followed by `{`, `}` (or `#` in a plural branch) is literal).

Python 3.9+, standard library only.
"""
import re
from dataclasses import dataclass, field

SIMPLE_TYPES = {"number", "date", "time", "spellout", "ordinal", "duration"}
CHOICE_TYPES = {"plural", "select", "selectordinal"}
PLURAL_KEYWORDS = ("zero", "one", "two", "few", "many", "other")

_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+")
_WORD_RE = re.compile(r"[A-Za-z]+")
_SELECTOR_RE = re.compile(r"[^\s{}]+")
_OFFSET_RE = re.compile(r"offset\s*:\s*(\d+)")


class IcuError(ValueError):
    """Raised when a message is not valid ICU MessageFormat."""

    def __init__(self, message, pos=None):
        suffix = f" (at {pos})" if pos is not None else ""
        super().__init__(message + suffix)
        self.pos = pos


@dataclass
class Text:
    value: str


@dataclass
class Pound:
    """`#` inside a plural branch: the (offset-adjusted) plural number."""


@dataclass
class Arg:
    name: str
    kind: str = "simple"
    style: str = None


@dataclass
class Choice:
    name: str
    kind: str
    offset: int = 0
    branches: list = field(default_factory=list)  # [(selector, [nodes])]


class _Parser:
    def __init__(self, text):
        self.s = text
        self.i = 0

    def ws(self):
        while self.i < len(self.s) and self.s[self.i].isspace():
            self.i += 1

    def at_end(self):
        return self.i >= len(self.s)

    def parse(self):
        return self.nodes(nested=False, pound=False)

    def nodes(self, nested, pound):
        s = self.s
        out, buf = [], []

        def flush():
            if buf:
                out.append(Text("".join(buf)))
                buf.clear()

        while self.i < len(s):
            ch = s[self.i]
            if ch == "'":
                nxt = s[self.i + 1:self.i + 2]
                if nxt == "'":
                    buf.append("'")
                    self.i += 2
                elif nxt and (nxt in "{}" or (pound and nxt == "#")):
                    self.i += 1  # opening quote
                    while self.i < len(s):
                        c = s[self.i]
                        if c == "'":
                            if s[self.i + 1:self.i + 2] == "'":
                                buf.append("'")
                                self.i += 2
                                continue
                            self.i += 1  # closing quote
                            break
                        buf.append(c)
                        self.i += 1
                else:
                    buf.append("'")
                    self.i += 1
            elif ch == "{":
                flush()
                out.append(self.arg(pound))
            elif ch == "}":
                if nested:
                    flush()
                    return out  # closing brace is consumed by the caller
                raise IcuError("unmatched '}'", self.i)
            elif ch == "#" and pound:
                flush()
                out.append(Pound())
                self.i += 1
            else:
                buf.append(ch)
                self.i += 1
        if nested:
            raise IcuError("unclosed '{' (missing '}')", len(s))
        flush()
        return out

    def raw_until_close(self):
        depth = 1
        start = self.i
        while self.i < len(self.s):
            c = self.s[self.i]
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    style = self.s[start:self.i].strip()
                    self.i += 1
                    return style
            self.i += 1
        raise IcuError("unclosed '{' (missing '}')", len(self.s))

    def arg(self, pound):
        s = self.s
        self.i += 1  # '{'
        self.ws()
        m = _NAME_RE.match(s, self.i)
        if not m:
            raise IcuError("invalid or missing argument name", self.i)
        name = m.group()
        self.i = m.end()
        self.ws()
        if self.at_end():
            raise IcuError("unclosed '{' (missing '}')", self.i)
        if s[self.i] == "}":
            self.i += 1
            return Arg(name)
        if s[self.i] != ",":
            raise IcuError(f"unexpected {s[self.i]!r} in argument {name!r}", self.i)
        self.i += 1
        self.ws()
        m = _WORD_RE.match(s, self.i)
        if not m:
            raise IcuError(f"missing argument type for {name!r}", self.i)
        kind = m.group()
        self.i = m.end()
        self.ws()
        if self.at_end():
            raise IcuError("unclosed '{' (missing '}')", self.i)
        if kind in SIMPLE_TYPES:
            if s[self.i] == "}":
                self.i += 1
                return Arg(name, kind)
            if s[self.i] != ",":
                raise IcuError(f"unexpected {s[self.i]!r} after type {kind!r}", self.i)
            self.i += 1
            return Arg(name, kind, self.raw_until_close())
        if kind in CHOICE_TYPES:
            if s[self.i] != ",":
                raise IcuError(f"{kind} argument {name!r} needs ',' before its branches", self.i)
            self.i += 1
            self.ws()
            offset = 0
            if kind != "select":
                om = _OFFSET_RE.match(s, self.i)
                if om:
                    offset = int(om.group(1))
                    self.i = om.end()
            branches = []
            branch_pound = kind in ("plural", "selectordinal") or pound
            while True:
                self.ws()
                if self.at_end():
                    raise IcuError("unclosed '{' (missing '}')", self.i)
                if s[self.i] == "}":
                    self.i += 1
                    break
                sm = _SELECTOR_RE.match(s, self.i)
                if not sm:
                    raise IcuError(f"expected a branch selector in {name!r}", self.i)
                selector = sm.group()
                self.i = sm.end()
                self.ws()
                if self.at_end() or s[self.i] != "{":
                    raise IcuError(f"branch {selector!r} of {name!r} needs '{{...}}'", self.i)
                self.i += 1
                body = self.nodes(nested=True, pound=branch_pound)
                self.i += 1  # consume the branch's closing brace
                branches.append((selector, body))
            if not branches:
                raise IcuError(f"{kind} argument {name!r} has no branches")
            return Choice(name, kind, offset, branches)
        raise IcuError(f"unknown argument type {kind!r}", self.i)


def parse(text):
    """Parse a message into a list of nodes. Raises IcuError."""
    return _Parser(text).parse()


def escape_literal(text, pound=False):
    """Serialize literal text so that parse() returns it unchanged."""
    out = []
    for ch in text:
        if ch == "'":
            out.append("''")
        elif ch in "{}" or (ch == "#" and pound):
            out.append("'" + ch + "'")
        else:
            out.append(ch)
    return "".join(out)


def serialize(nodes, pound=False):
    out = []
    for node in nodes:
        if isinstance(node, Text):
            out.append(escape_literal(node.value, pound))
        elif isinstance(node, Pound):
            out.append("#")
        elif isinstance(node, Arg):
            if node.kind == "simple":
                out.append("{" + node.name + "}")
            elif node.style is None:
                out.append("{" + node.name + ", " + node.kind + "}")
            else:
                out.append("{" + node.name + ", " + node.kind + ", " + node.style + "}")
        elif isinstance(node, Choice):
            head = "{" + node.name + ", " + node.kind + ","
            if node.offset:
                head += f" offset:{node.offset}"
            body = " ".join(
                f"{sel} {{{serialize(b, node.kind != 'select' or pound)}}}"
                for sel, b in node.branches
            )
            out.append(head + " " + body + "}")
    return "".join(out)


def walk(nodes):
    """Yield every node, descending into plural/select branches."""
    for node in nodes:
        yield node
        if isinstance(node, Choice):
            for _, body in node.branches:
                yield from walk(body)


def arg_names(nodes):
    return {n.name for n in walk(nodes) if isinstance(n, (Arg, Choice))}


def arg_order(nodes):
    """Argument names in order of first appearance."""
    order = []
    for n in walk(nodes):
        if isinstance(n, (Arg, Choice)) and n.name not in order:
            order.append(n.name)
    return order


def structure_problems(nodes):
    """Structural problems of every plural/select block."""
    problems = []
    for n in walk(nodes):
        if not isinstance(n, Choice):
            continue
        selectors = [sel for sel, _ in n.branches]
        if "other" not in selectors:
            problems.append(f"ICU {n.kind} block '{n.name}' has no 'other' branch")
        dupes = sorted({s for s in selectors if selectors.count(s) > 1})
        for d in dupes:
            problems.append(f"ICU {n.kind} block '{n.name}' repeats branch '{d}'")
        if n.kind in ("plural", "selectordinal"):
            for sel in selectors:
                if not (sel in PLURAL_KEYWORDS or re.fullmatch(r"=\d+", sel)):
                    problems.append(
                        f"ICU {n.kind} block '{n.name}' has invalid selector '{sel}'"
                    )
    return problems
