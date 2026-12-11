"""The push scan finds what must not go out, and says only where it is.

Every business, figure, id, key and address here is made up. A key is assembled at run time
so this file itself does not carry a key's shape.
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sqlite3
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("treadle_push_scan", ROOT / "scripts" / "treadle_push_scan.py")
scan_mod = importlib.util.module_from_spec(_SPEC)
sys.modules.setdefault(_SPEC.name, scan_mod)
_SPEC.loader.exec_module(scan_mod)

JOB_ID = "0f1e2d3c-4b5a-4968-8776-655443322110"
SESSION_ID = "a0b1c2d3-e4f5-4061-8273-948596a7b8c9"
ANSWER = "We sell hand thrown teapots from a cabin beside the Marlow Cross canal towpath"
SHORT = "Glazed mugs to order online"
PRICE = "Each teapot sells for £1,275 or a mug for £14.85"
SECRET_VALUE = "made-up-" + "secret-value-0123456789"   # assembled: the scan would flag it


def _fake_key() -> str:
    return "sk-" + "ant-" + "api03-" + "Z" * 40


@pytest.fixture()
def db(tmp_path: pathlib.Path) -> pathlib.Path:
    path = tmp_path / "jobs.sqlite"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE jobs (id TEXT PRIMARY KEY, kind TEXT, params_json TEXT)")
        conn.execute("CREATE TABLE intake_sessions (id TEXT PRIMARY KEY, data_json TEXT)")
        conn.execute("INSERT INTO jobs VALUES (?, 'plan', ?)", (JOB_ID, json.dumps({
            "description": ANSWER, "intake": {"facts": {"product": SHORT, "price": PRICE}}})))
        conn.execute("INSERT INTO intake_sessions VALUES (?, ?)",
                     (SESSION_ID, json.dumps({"answers": [{"text": "yes"}]})))
    return path


@pytest.fixture()
def store(db: pathlib.Path, tmp_path: pathlib.Path) -> "scan_mod.Store":
    env = tmp_path / "local.env"
    env.write_text(f"# a comment\nSOME_KEY={SECRET_VALUE}\nSHORT=abc\nURL=https://made-up.test/x\n")
    return scan_mod.load_store([db], [env])


MAIL = "pat.doe" + "@" + "made-up-mail.co.uk"


def _hits(text: str, store) -> list:
    return scan_mod.scan([scan_mod.Line("notes.md:7", text)], store)


def test_a_run_of_a_founders_words_is_found(store):
    hits = _hits(f'BRIEF = "{ANSWER.lower()} every weekend"', store)
    assert [(h.kind, h.where) for h in hits] == [("answer", "notes.md:7")]


def test_a_common_phrase_is_not_a_founders_answer(store):
    assert _hits("we sell from a cabin and it is one of the best", store) == []


def test_a_short_answer_counts_whole(store):
    assert [h.kind for h in _hits("# made from: glazed mugs to order online.", store)] == ["answer"]
    assert _hits("glazed mugs to order", store) == []


def test_a_distinctive_amount_is_found_and_a_round_one_is_not(store):
    assert [h.kind for h in _hits("price = '£1,275'", store)] == ["answer"]
    assert [h.kind for h in _hits("a mug at GBP 14.85", store)] == ["answer"]
    assert _hits("£1,200 and £14 and $0.30", store) == []


def test_ids_whole_and_by_their_first_eight_characters(store):
    assert [h.kind for h in _hits(f"see report {JOB_ID}", store)] == ["id"]
    assert [h.kind for h in _hits(f"session {SESSION_ID[:8]} again", store)] == ["id"]
    assert _hits("commit 0f1e2d3 and abcdef12", store) == []


@pytest.mark.parametrize("text", [
    "ANTHROPIC_API_KEY=" + _fake_key(),
    "key = 'AIza" + "B" * 35 + "'",
    "token: ghp_" + "c" * 36,
    "aws AKIA" + "D" * 16,
    "-----BEGIN RSA " + "PRIVATE KEY-----",
    'api_key = "' + "e" * 24 + '"',
    "Authorization: Bearer " + "f" * 30,
])
def test_key_shapes_are_found(store, text):
    assert "key" in [h.kind for h in _hits(text, store)]


def test_a_value_of_the_environment_file_is_found(store):
    assert [h.kind for h in _hits(f"x = {SECRET_VALUE}", store)] == ["key"]
    assert _hits("SHORT=abc", store) == []


def test_the_environment_file_reader_takes_off_quotes_and_comments(tmp_path):
    env = tmp_path / "e.env"
    env.write_text("A=plain-value-0123456789 # a note\nexport B='quoted value 0123456789'\n"
                   'C="has # inside 0123456789"\n')
    assert set(scan_mod._env_values(env)) == {"plain-value-0123456789", "quoted value 0123456789",
                                              "has # inside 0123456789"}


def test_emails_are_found_except_the_trailer_and_example_domains(store):
    assert [h.kind for h in _hits("write to " + MAIL, store)] == ["email"]
    assert _hits("Co-Authored-By: Claude <noreply@anthropic.com>", store) == []
    assert _hits("owner@example.com and a@shop.test", store) == []
    assert _hits("icon@2x.png and git@github.com", store) == []


def test_nothing_that_matched_is_printed(store):
    hits = _hits(f"{ANSWER} {JOB_ID} {_fake_key()} {MAIL} £1,275", store)
    printed = scan_mod.report(hits, 1)
    assert {h.kind for h in hits} == {"answer", "id", "key", "email"}
    for secret in (ANSWER, JOB_ID, JOB_ID[:8], _fake_key(), "pat.doe", "1,275", "1275"):
        assert secret not in printed


def test_added_lines_carry_their_file_and_new_line_number():
    diff = "\n".join([
        "diff --git a/x.py b/x.py", "--- a/x.py", "+++ b/x.py",
        "@@ -3,0 +4,3 @@", "+first", "++++ b/not-a-header", "+second\fafter a form feed",
        "@@ -10 +13 @@", "-old", "+third",
        "\\ No newline at end of file",
        "diff --git a/gone.py b/gone.py", "--- a/gone.py", "+++ /dev/null", "@@ -1 +0,0 @@", "-bye",
        "diff --git a/new name.py b/new name.py", "--- /dev/null", "+++ b/new name.py",
        "@@ -0,0 +1 @@", "+fourth",
    ])
    lines = list(scan_mod.added_lines(diff, "abcdef0123"))
    assert [(l.where, l.text) for l in lines] == [
        ("x.py:4 (commit abcdef0)", "first"), ("x.py:5 (commit abcdef0)", "+++ b/not-a-header"),
        ("x.py:6 (commit abcdef0)", "second\fafter a form feed"),
        ("x.py:13 (commit abcdef0)", "third"), ("new name.py:1 (commit abcdef0)", "fourth")]


def test_a_line_that_starts_like_a_file_header_is_still_scanned(store):
    diff = "\n".join(["--- a/x.py", "+++ b/x.py", "@@ -0,0 +1,2 @@", "+++ " + _fake_key(), "+next"])
    hits = scan_mod.scan(scan_mod.added_lines(diff, "abcdef0123"), store)
    assert [(h.kind, h.where) for h in hits] == [("key", "x.py:1 (commit abcdef0)")]


def test_an_anthropic_key_is_one_hit_not_two(store):
    assert len(_hits("k = " + _fake_key(), store)) == 1


@pytest.mark.parametrize("text", [
    '{"api_key": "' + "g" * 24 + '"}',
    "MY_API_KEY=" + "h" * 24,
    '"TunnelSecret": "' + "i" * 44 + '"',
    "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----",
    "token = hf_" + "j" * 34,
])
def test_more_key_shapes_are_found(store, text):
    assert "key" in [h.kind for h in _hits(text, store)]


def test_a_sentence_wrapped_onto_the_next_line_is_read_whole(store):
    words = ANSWER.lower().split()
    lines = [scan_mod.Line("m:1", " ".join(words[:4]), "message x"),
             scan_mod.Line("m:2", " ".join(words[4:9]), "message x")]
    assert [(h.kind, h.where) for h in scan_mod.scan(lines, store)] == [("answer", "m:2")]
    apart = [scan_mod.Line("m:1", " ".join(words[:4]), "message x"),
             scan_mod.Line("n:1", " ".join(words[4:9]), "message y")]
    assert scan_mod.scan(apart, store) == []


def test_an_id_beside_an_underscore_is_found_and_a_longer_hex_run_is_not(store):
    assert [h.kind for h in _hits(f"out/report_{JOB_ID[:8]}.md", store)] == ["id"]
    assert _hits(JOB_ID[:8] + "9" * 32, store) == []


def test_a_file_name_that_holds_an_id_is_not_printed(store):
    line = scan_mod.Line(f"out/{JOB_ID[:8]}/a.md:3 (commit abcdef0)", "x = " + _fake_key(),
                         "c:out", f"out/{JOB_ID[:8]}/a.md")
    hits = scan_mod.scan([line], store)
    assert [h.kind for h in hits] == ["key"] and JOB_ID[:8] not in hits[0].where


def _git(repo: pathlib.Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True,
                          text=True).stdout.strip()


@pytest.fixture()
def repo(tmp_path: pathlib.Path) -> pathlib.Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q")
    _git(repo, "config", "user.email", "tester@example.com")
    _git(repo, "config", "user.name", "Tester")
    (repo / "a.txt").write_text("clean line\n")
    _git(repo, "add", "a.txt")
    _git(repo, "commit", "-q", "-m", "base")
    return repo


def test_the_diff_and_every_commit_message_are_read(repo, db, capsys, monkeypatch):
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "a.txt").write_text("clean line\nquote: " + ANSWER + "\n")
    _git(repo, "commit", "-qam", "add a note")
    (repo / "b.txt").write_text("nothing here\n")
    _git(repo, "add", "b.txt")
    _git(repo, "commit", "-q", "-m", f"second\n\nfrom report {JOB_ID[:8]}")
    monkeypatch.setattr(scan_mod, "ROOT", repo)
    lines = scan_mod.outgoing(base, cwd=repo)
    hits = scan_mod.scan(lines, scan_mod.load_store([db]))
    first = _git(repo, "rev-parse", "--short=7", "HEAD~1")
    second = _git(repo, "rev-parse", "--short=7", "HEAD")
    assert sorted((h.kind, h.where) for h in hits) == [
        ("answer", f"a.txt:2 (commit {first})"), ("id", f"commit {second} message line 3")]


def test_a_key_added_in_one_commit_and_taken_out_in_the_next_is_found(repo, db, monkeypatch):
    base = _git(repo, "rev-parse", "HEAD")
    (repo / "k.txt").write_text("k = " + _fake_key() + "\n")
    _git(repo, "add", "k.txt")
    _git(repo, "commit", "-q", "-m", "add")
    (repo / "k.txt").write_text("k = from the environment\n")
    _git(repo, "commit", "-qam", "take out")
    hits = scan_mod.scan(scan_mod.outgoing(base, cwd=repo), scan_mod.load_store([db]))
    assert [h.kind for h in hits] == ["key"]


def test_a_file_name_is_scanned_and_withheld(repo, db):
    base = _git(repo, "rev-parse", "HEAD")
    name = f"report {JOB_ID[:8]}.md"
    (repo / name).write_text("nothing\n")
    _git(repo, "add", name)
    _git(repo, "commit", "-q", "-m", "a report")
    hits = scan_mod.scan(scan_mod.outgoing(base, cwd=repo), scan_mod.load_store([db]))
    assert [h.kind for h in hits] == ["id"]
    assert JOB_ID[:8] not in scan_mod.report(hits, 1)


def test_main_exits_one_on_a_hit_zero_when_clean_two_on_a_bad_path(repo, db, capsys, monkeypatch):
    monkeypatch.setattr(scan_mod, "ROOT", repo)
    base = _git(repo, "rev-parse", "HEAD")
    assert scan_mod.main([base, "--db", str(db)]) == 0
    (repo / "c.txt").write_text(PRICE + "\n")
    _git(repo, "add", "c.txt")
    _git(repo, "commit", "-q", "-m", "prices")
    assert scan_mod.main([base, "--db", str(db)]) == 1
    out = capsys.readouterr().out
    assert "c.txt:1" in out and "1,275" not in out
    assert scan_mod.main([base, "--db", str(db.parent / "missing.sqlite")]) == 2
    assert scan_mod.main(["no-such-ref", "--db", str(db)]) == 2


def test_the_database_is_opened_read_only(db):
    before = db.read_bytes()
    scan_mod.load_store([db])
    assert db.read_bytes() == before


def test_a_database_path_with_a_question_mark_is_read_and_nothing_is_made(db, tmp_path):
    odd = tmp_path / "a?b #c.sqlite"
    odd.write_bytes(db.read_bytes())
    before = sorted(p.name for p in tmp_path.iterdir())
    assert JOB_ID in scan_mod.load_store([odd]).ids
    assert sorted(p.name for p in tmp_path.iterdir()) == before


def test_a_file_that_is_no_jobs_database_is_refused(tmp_path):
    other = tmp_path / "other.sqlite"
    with sqlite3.connect(other) as conn:
        conn.execute("CREATE TABLE t (x)")
    with pytest.raises(sqlite3.DatabaseError):
        scan_mod.load_store([other])
