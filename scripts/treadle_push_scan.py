"""scripts/treadle_push_scan.py: what a push would publish that it must not.

The repository is public. Before a push, everything outgoing is read, commit by commit:
every line each commit adds (so a key added in one commit and taken out in the next is still
found: the push publishes both), every file name each commit touches, and every commit
message from the base to the head. Four kinds of thing are looked for:

  key      an API key or token, by the shapes providers give them, and any value of a local
           environment file named with --env
  email    an email address, other than the commit trailer's and made-up domains
  answer   a run of words, a whole short answer, or an amount of money that a founder typed
           into the survey, read from the jobs database named with --db
  id       a report, session or account id held in that database, whole or by its first
           eight characters

The database is opened read only. Nothing read from it is printed or written: the output is
a count for each kind and the place of each hit (file and line, with the commit), never the
text that matched. A file name that holds a hit is not printed either.

    .venv/bin/python scripts/treadle_push_scan.py BASE --db PATH [--db PATH] [--env PATH]
    .venv/bin/python scripts/treadle_push_scan.py origin/branch --db ../.jobs.sqlite

Exit 0 when nothing is found, 1 when something is, 2 when the scan could not run.

Not looked for: a figure a founder typed that the database keeps as a bare number (a number
with no sign of money matches too much made-up test data to be worth a hit).
"""
from __future__ import annotations

import argparse
import contextlib
import json
import pathlib
import re
import sqlite3
import subprocess
import sys
from dataclasses import dataclass, field
from typing import Iterable, Iterator

ROOT = pathlib.Path(__file__).resolve().parent.parent

#: Words in a run that must match for an answer to count as copied. Seven words of a
#: founder's own sentence in a row are their sentence, not a common phrase.
RUN_WORDS = 7
#: A run must hold this many words that are not small words, so "it is one of the best" is
#: no hit.
RUN_CONTENT = 3
#: A short answer counts whole when it has at least this many words and characters, and as
#: many words that are not small words as a run needs.
WHOLE_WORDS, WHOLE_CHARS = 4, 20
#: Significant figures an amount needs to say something of its own.
AMOUNT_FIGURES = 3

KEY_SHAPES: tuple[tuple[str, re.Pattern], ...] = tuple((name, re.compile(rx)) for name, rx in (
    ("Anthropic key", r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    ("OpenAI key", r"\bsk-(?!ant-)(?:proj-|svcacct-)?[A-Za-z0-9_\-]{32,}"),
    ("Google key", r"\bAIza[0-9A-Za-z_\-]{35}"),
    ("GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{40,})"),
    ("Hugging Face token", r"\bhf_[A-Za-z0-9]{30,}"),
    ("SendGrid key", r"\bSG\.[A-Za-z0-9_\-]{16,}\.[A-Za-z0-9_\-]{16,}"),
    ("Slack token", r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),
    ("AWS key id", r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    ("AWS secret key", r"(?i)aws.{0,20}?secret.{0,20}?['\"=:\s][A-Za-z0-9/+=]{40}\b"),
    ("Stripe key", r"\b(?:sk|rk|pk)_(?:live|test)_[A-Za-z0-9]{16,}"),
    ("Stripe webhook secret", r"\bwhsec_[A-Za-z0-9]{24,}"),
    ("private key", r"-----BEGIN (?:[A-Z]+ )*PRIVATE KEY(?: BLOCK)?-----"),
    ("tunnel secret", r"(?i)\"?tunnel_?secret\"?\s*[:=]\s*\"?[A-Za-z0-9+/=]{20,}"),
    ("JSON web token", r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}"),
    ("bearer token", r"(?i)\bbearer\s+[A-Za-z0-9_\-\.=]{24,}"),
    # A secret given a name: quoted or not, in code, JSON or an environment file.
    ("assigned secret", r"(?i)\b[\w\-]*(?:api[_\-]?key|secret|token|password|passwd)[\w\-]*"
                        r"['\"]?\s*[:=]\s*['\"]?[A-Za-z0-9_\-\./+=]{20,}"),
))

EMAIL = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}\b")
#: Addresses that are not anyone's: the commit trailer, a git remote, and the domains set
#: aside for examples.
ALLOWED_EMAILS = frozenset({"noreply@anthropic.com", "noreply@github.com", "git@github.com"})
ALLOWED_DOMAINS = re.compile(r"(?i)@(?:[\w\-]+\.)*(?:example\.(?:com|org|net)|[\w\-]+\.(?:test|example|invalid|localhost))$")
#: "icon@2x.png" is a picture's name, not an address.
NOT_ADDRESSES = re.compile(r"(?i)\.(?:png|jpe?g|gif|svg|webp|ico)$")

MONEY = re.compile(r"(?:([£$€₹¥])|\b(GBP|USD|EUR|INR|CAD|AUD|NZD)\s?)\s?"
                   r"(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?(?!\d)")
SIGNS = {"GBP": "£", "USD": "$", "EUR": "€", "INR": "₹", "CAD": "$", "AUD": "$", "NZD": "$"}
UUID = re.compile(r"(?<![0-9a-f])[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}(?![0-9a-f])")
#: Eight characters of hex on their own; an underscore or a letter beside them does not hide
#: them ("report_0f1e2d3c"), a longer run of hex (a commit's full name) is not one.
HEX8 = re.compile(r"(?<![0-9a-f])[0-9a-f]{8}(?![0-9a-f])")
WORD = re.compile(r"[a-z0-9]+")
SMALL = frozenset(
    "a an and are as at be but by for from had has have he her his i if in is it its me my "
    "no not of on or our she so that the their them they this to was we were what when which "
    "who will with you your do does did can just very more most also than then there".split())


@dataclass(frozen=True)
class Line:
    """One outgoing line: where it is, and its text. `source` groups the lines of one file
    in one commit, or one message, so a sentence that wraps onto the next line is still
    read whole. `path` is the file the line is in, so a hit in a file whose name itself
    holds an id is not printed with that name."""
    where: str
    text: str
    source: str = ""
    path: str = ""


@dataclass(frozen=True)
class Hit:
    kind: str
    what: str
    where: str


@dataclass
class Store:
    """What the database holds that must not go out. Never printed."""
    runs: set[tuple[str, ...]] = field(default_factory=set)
    wholes: set[tuple[str, ...]] = field(default_factory=set)
    amounts: set[str] = field(default_factory=set)
    ids: set[str] = field(default_factory=set)
    secrets: set[str] = field(default_factory=set)

    def add_answer(self, text: str) -> None:
        words = tuple(WORD.findall(text.lower()))
        if len(words) >= RUN_WORDS:
            self.runs.update(r for r in _runs(words) if _content(r) >= RUN_CONTENT)
        elif len(words) >= WHOLE_WORDS and len(text.strip()) >= WHOLE_CHARS \
                and _content(words) >= RUN_CONTENT:
            self.wholes.add(words)
        self.amounts.update(a for a in _amounts(text) if _distinctive(a))

    @property
    def heads(self) -> frozenset[str]:
        return frozenset(i[:8] for i in self.ids)


def _runs(words: tuple[str, ...]) -> Iterator[tuple[str, ...]]:
    for i in range(len(words) - RUN_WORDS + 1):
        yield words[i:i + RUN_WORDS]


def _content(run: Iterable[str]) -> int:
    return sum(1 for w in run if w not in SMALL)


def _amounts(text: str) -> Iterator[str]:
    """Each amount of money in the text, as one form: its sign, the digits, and the pence."""
    for m in MONEY.finditer(text):
        sign = m.group(1) or SIGNS[m.group(2).upper()]
        whole = m.group(3).replace(",", "")
        pence = m.group(4) or ""
        yield f"{sign}{int(whole)}" + (f".{pence.ljust(2, '0')}" if pence and int(pence) else "")


def _distinctive(amount: str) -> bool:
    """An amount that says something of its own: three significant figures, pence counted.
    "£800", "£45", "$0.30" and "$1,500" are what a made-up business says too, and matching
    them flagged fifty lines of made-up tests in five commits; "£1,275" and "£4.85" are not."""
    figures = amount.lstrip("£$€₹¥").replace(".", "").strip("0")
    return len(figures) >= AMOUNT_FIGURES


def _strings(value) -> Iterator[str]:
    """Every string inside a JSON value."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


#: Where the founders' own words are kept, and where the ids are. A table or column a
#: database does not have is skipped, so an older store still scans; a database with none
#: of these tables is refused, since scanning against nothing would say "clean".
ANSWER_SOURCES = (("jobs", "params_json"), ("intake_sessions", "data_json"),
                  ("iteration", "data_json"), ("feedback", "comment"))
ID_SOURCES = (("jobs", "id"), ("jobs", "owner_id"), ("intake_sessions", "id"),
              ("shared_reports", "job_id"), ("accounts", "id"))


def load_store(paths: Iterable[pathlib.Path], env_files: Iterable[pathlib.Path] = ()) -> Store:
    store = Store()
    for path in paths:
        # A URI built from the resolved path: "?" or "#" in a name would otherwise cut it,
        # open another file and drop the read-only flag.
        uri = f"{pathlib.Path(path).resolve().as_uri()}?mode=ro"
        with contextlib.closing(sqlite3.connect(uri, uri=True)) as conn:
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not tables & {t for t, _ in ANSWER_SOURCES + ID_SOURCES}:
                raise sqlite3.DatabaseError(f"{path} holds none of the tables of a jobs database")
            _load_answers(conn, tables, store)
            _load_ids(conn, tables, store)
    for env in env_files:
        store.secrets.update(_env_values(env))
    return store


def _load_answers(conn: sqlite3.Connection, tables: set[str], store: Store) -> None:
    for table, column in ANSWER_SOURCES:
        if table in tables and column in _columns(conn, table):
            # Table and column names come from the constants above, never from input.
            for (raw,) in conn.execute(f"SELECT {column} FROM {table}"):
                for text in _answer_texts(raw):
                    store.add_answer(text)


def _load_ids(conn: sqlite3.Connection, tables: set[str], store: Store) -> None:
    for table, column in ID_SOURCES:
        if table in tables and column in _columns(conn, table):
            store.ids.update(str(i).lower() for (i,) in conn.execute(f"SELECT {column} FROM {table}")
                             if i and len(str(i)) >= 8)


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r[1] for r in conn.execute(f"PRAGMA table_info({table})")}


def _answer_texts(raw) -> Iterator[str]:
    if not isinstance(raw, str) or not raw.strip():
        return
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError):
        yield raw
        return
    yield from _strings(value)


def _env_values(path: pathlib.Path) -> Iterator[str]:
    """The values of KEY=value lines long enough to be a secret, quotes and a comment after
    an unquoted value taken off."""
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[7:].strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        value = line.split("=", 1)[1].strip()
        if value[:1] in ("'", '"') and value[0] in value[1:]:
            value = value[1:value.index(value[0], 1)]
        else:
            value = re.split(r"\s+#", value, maxsplit=1)[0].strip()
        if len(value) >= 16 and not value.lower().startswith(("http://", "https://")):
            yield value


def scan(lines: Iterable[Line], store: Store) -> list[Hit]:
    heads = store.heads
    hits: list[Hit] = []
    carried: dict[str, tuple[str, ...]] = {}
    for line in lines:
        words = tuple(WORD.findall(line.text.lower()))
        before = carried.get(line.source, ())
        carried[line.source] = words[-(RUN_WORDS - 1):] if len(words) >= RUN_WORDS - 1 \
            else (before + words)[-(RUN_WORDS - 1):]
        found = list(_scan_line(line, store, heads, before + words))
        if found and _holds_id(line.path.lower(), store.ids, heads):
            found = [Hit(h.kind, h.what, _withheld(line)) for h in found]
        hits.extend(found)
    return hits


def _withheld(line: Line) -> str:
    return line.where.replace(line.path, "<a file whose name holds an id>", 1)


def _scan_line(line: Line, store: Store, heads: frozenset[str],
               words: tuple[str, ...]) -> Iterator[Hit]:
    text = line.text
    for name, shape in KEY_SHAPES:
        if shape.search(text):
            yield Hit("key", name, line.where)
    if any(s in text for s in store.secrets):
        yield Hit("key", "a value of the environment file", line.where)
    for m in EMAIL.finditer(text):
        address = m.group(0)
        if address.lower() not in ALLOWED_EMAILS and not ALLOWED_DOMAINS.search(address) \
                and not NOT_ADDRESSES.search(address):
            yield Hit("email", "an email address", line.where)
    yield from _answer_hits(line, store, words)
    if _holds_id(text.lower(), store.ids, heads):
        yield Hit("id", "a report, session or account id", line.where)


def _holds_id(lowered: str, ids: set[str], heads: frozenset[str]) -> bool:
    """A whole id, or the first eight characters of one, which is how an id is quoted in a
    note ("job 1a2b3c4d")."""
    if not ids:
        return False
    if any(u in ids for u in UUID.findall(lowered)):
        return True
    return any(h in heads for h in HEX8.findall(lowered))


def _answer_hits(line: Line, store: Store, words: tuple[str, ...]) -> Iterator[Hit]:
    """`words` holds the last words of the line before from the same file or message, so a
    sentence wrapped across two lines is read whole."""
    if store.runs and any(r in store.runs for r in _runs(words)):
        yield Hit("answer", "a run of a founder's words", line.where)
    elif store.wholes and _holds_whole(words, store.wholes):
        yield Hit("answer", "a founder's whole answer", line.where)
    if store.amounts and any(a in store.amounts for a in _amounts(line.text)):
        yield Hit("answer", "an amount a founder typed", line.where)


def _holds_whole(words: tuple[str, ...], wholes: set[tuple[str, ...]]) -> bool:
    """A set lookup for each length a whole answer can have: comparing every answer at every
    place took minutes on a long diff."""
    sizes = range(WHOLE_WORDS, RUN_WORDS)
    return any(words[i:i + n] in wholes for n in sizes for i in range(len(words) - n + 1))


# --------------------------------------------------------------------------- what goes out
#: Each commit opens with this mark, its full name, a nought byte, its message and the end
#: mark; its diff follows.
_OPEN, _NAME_END, _MESSAGE_END = "\x01", "\x00", "\x02"
HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def _git(*args: str, cwd: pathlib.Path | None = None) -> str:
    done = subprocess.run(["git", *args], cwd=cwd or ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if done.returncode:
        # git's own words may hold a line of the diff; only which command failed is said.
        raise RuntimeError(f"git {args[0]} failed with status {done.returncode}")
    return done.stdout


def added_lines(diff: str, commit: str = "") -> Iterator[Line]:
    """The lines a unified diff with no context adds, each with its file and its line in the
    new file. A file's header is read only between hunks, so an added line whose own text
    starts "++ " is a line and not a file name."""
    path, number, old_left, new_left = "", 0, 0, 0
    tag = f" (commit {commit[:7]})" if commit else ""
    previous = ""
    for raw in diff.split("\n"):
        if old_left or new_left:
            if raw.startswith("+"):
                yield Line(f"{path}:{number}{tag}", raw[1:], f"{commit}:{path}", path)
                number, new_left = number + 1, new_left - 1
            elif raw.startswith("-"):
                old_left -= 1
            continue
        hunk = HUNK.match(raw)
        if hunk:
            old_left = int(hunk.group(1)) if hunk.group(1) is not None else 1
            number = int(hunk.group(2))
            new_left = int(hunk.group(3)) if hunk.group(3) is not None else 1
        elif raw.startswith("+++ ") and previous.startswith("--- "):
            target = raw[4:].rstrip("\t")
            path = target[2:] if target.startswith("b/") else target
        previous = raw


def message_lines(sha: str, body: str) -> Iterator[Line]:
    for n, text in enumerate(body.split("\n"), 1):
        yield Line(f"commit {sha[:7]} message line {n}", text, f"message {sha}")


def commit_lines(log: str) -> Iterator[Line]:
    """From `git log -p`: each commit's message, the names of the files it touches and the
    lines it adds."""
    for record in log.split(_OPEN)[1:]:
        head, _, diff = record.partition(_MESSAGE_END)
        sha, _, body = head.partition(_NAME_END)
        yield from message_lines(sha, body.strip("\n"))
        yield from added_lines(diff, sha)


def name_lines(names: str, sha: str) -> Iterator[Line]:
    for name in filter(None, names.split("\x00")):
        yield Line(f"a file name in commit {sha[:7]}", name, f"names {sha}", name)


def outgoing(base: str, head: str = "HEAD", cwd: pathlib.Path | None = None) -> list[Line]:
    """Every commit from the base to the head, one by one, merges against each parent."""
    span = f"{base}..{head}"
    plain = ("--no-color", "--no-ext-diff", "--no-textconv", "--text", "--unified=0",
             "--src-prefix=a/", "--dst-prefix=b/", "--no-renames")
    log = _git("log", "-p", "-m", *plain, "--format=%x01%H%x00%B%x02",
               span, cwd=cwd)
    lines = list(commit_lines(log))
    for sha in _git("rev-list", span, cwd=cwd).split():
        names = _git("show", "-m", "--format=", "--name-only", "-z", "--no-renames", sha, cwd=cwd)
        lines.extend(name_lines(names, sha))
    return lines


def report(hits: list[Hit], scanned: int) -> str:
    kinds = ("key", "email", "answer", "id")
    counts = {k: sum(1 for h in hits if h.kind == k) for k in kinds}
    out = [f"{scanned} outgoing lines read. " + ", ".join(f"{k}: {counts[k]}" for k in kinds)]
    out += [f"  [{h.kind}] {h.what} at {h.where}" for h in hits]
    out.append("Clean." if not hits else "Not clean: rewrite these with made-up values before a push.")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("base", help="the commit the push starts from, e.g. origin/<branch>")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--db", action="append", default=[], type=pathlib.Path,
                    help="a jobs database to read founders' answers and ids from, read only")
    ap.add_argument("--env", action="append", default=[], type=pathlib.Path,
                    help="an environment file whose values must not go out")
    args = ap.parse_args(argv)
    missing = [p for p in [*args.db, *args.env] if not p.is_file()]
    if missing:
        print(f"No such file: {', '.join(map(str, missing))}", file=sys.stderr)
        return 2
    if not args.db:
        print("Warning: no --db given, so founders' answers and report ids are not looked for.",
              file=sys.stderr)
    try:
        store = load_store(args.db, args.env)
        lines = outgoing(args.base, args.head)
        hits = scan(lines, store)
    except Exception as exc:                                  # noqa: BLE001
        # Only the kind of failure: its message may quote what was being read.
        print(f"The scan could not run: {type(exc).__name__}", file=sys.stderr)
        return 2
    print(report(hits, len(lines)))
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
