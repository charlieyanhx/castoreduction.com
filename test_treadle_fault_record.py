"""A run keeps each fault with the layer it sits in, and a tally of its outside calls by
tool, so "was it a tool or the orchestrator?" is answered by counting (run_files.py,
run_faults.py, scripts/treadle_faults.py). Every name and address here is made up."""
from __future__ import annotations

import json
import time

import pytest

from packs.market_research_next import open_tools, research
from packs.market_research_next.analysis import base, channels, pricing_pages
from tools.registry import Evidence
from treadle import execution_limits as limits
from treadle import run_faults, run_files
from treadle.harness.agent import AgentResult, Step


@pytest.fixture
def run(tmp_path, monkeypatch):
    monkeypatch.setenv("CASTOR_TRANSCRIPT_DIR", str(tmp_path))
    folder = run_files.begin("job-faults")
    yield folder
    run_files.end()


def kept(folder, name):
    path = folder / name
    return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []


def page(url, **more):
    return Evidence(source="read_page", category="scrape", count=1, payload={"url": url, "content": "Tea by post", **more})


# ----------------------------------------------------------------------- the record
def test_a_fault_is_kept_with_its_layer_how_it_showed_and_which_section_wrote_it(run, monkeypatch):
    monkeypatch.setenv(run_files.ENV_TASK, "r0-pricing")
    assert run_files.fault(run_files.TOOL, "the map gave another town", tool="places", showed=run_files.PLAUSIBLE,
                           effect="rivals counted round the wrong town")
    assert run_files.fault("somewhere else", "x" * 900, showed="oddly")
    first, second = kept(run, "faults.jsonl")
    assert (first["layer"], first["showed"], first["tool"], first["task"]) == ("tool", "plausible", "places", "r0-pricing")
    assert first["what"] == "the map gave another town" and first["effect"] == "rivals counted round the wrong town"
    # A layer or a way of showing that is not one of the known ones is kept, and said to be unsorted.
    assert (second["layer"], second["showed"], len(second["what"])) == ("unsorted", "quiet", 600)


def test_outside_a_run_nothing_is_kept_and_nothing_raises(tmp_path, monkeypatch):
    monkeypatch.delenv(run_files.ENV_DIR, raising=False)
    assert run_files.fault(run_files.TOOL, "x") is False
    assert run_files.tool_call("read_page", run_files.FAILED, why="x") is False
    assert run_files.task_env("r0-pricing") == {}
    assert run_faults.summary(tmp_path)["kept"] is False
    assert "kept no record" in run_faults.said(run_faults.summary(tmp_path))[0]


def test_an_error_caught_and_passed_over_is_a_fault_and_a_key_never_reaches_the_file(run):
    try:
        raise OSError("refused, api_key=sk-ant-abcdefgh12345678")
    except OSError as exc:
        run_files.note_exception("lead search", exc, layer=run_files.TOOL, tool="web_search")
        run_files.note_exception("section pricing", exc)
    tool, unsorted = kept(run, "faults.jsonl")
    assert (tool["layer"], tool["tool"], tool["where"], tool["showed"]) == ("tool", "web_search", "lead search", "quiet")
    assert unsorted["layer"] == "unsorted" and len(kept(run, "errors.jsonl")) == 2
    assert "sk-ant-" not in (run / "faults.jsonl").read_text() and "OSError" in tool["what"]


def test_a_section_process_is_told_which_section_it_is(run):
    assert run_files.task_env("r0-market size/1") == {run_files.ENV_TASK: "r0-marketsize1"}
    assert run_files.task_env("") == {}


def _faults_in_a_section():
    run_files.fault(run_files.TOOL, "the page reader was refused", tool="read_page")
    return {"ok": True}


def test_a_fault_entered_by_a_real_section_process_names_its_section(run):
    from treadle.isolated import ManagedCall

    call = ManagedCall.start(_faults_in_a_section, deadline=time.monotonic() + 8, model_calls=1, tool_calls=1,
                             label="r0-pricing")
    try:
        until = time.monotonic() + 8
        while call.poll() is None and time.monotonic() < until:
            time.sleep(0.02)
    finally:
        call.close()
    (fault,) = kept(run, "faults.jsonl")
    assert (fault["task"], fault["layer"], fault["tool"]) == ("r0-pricing", "tool", "read_page")


# ---------------------------------------------------------------- every tool call
def test_every_tool_a_run_can_call_is_entered_however_it_ends(run):
    answers = {"https://ok.example/": page("https://ok.example/"),
               "https://none.example/": Evidence(source="read_page", category="scrape", count=0, payload={}),
               "https://bad.example/": Evidence.empty("read_page", "scrape", error="page answered 404"),
               "https://moved.example/a": page("https://moved.example/a", landed="https://moved.example.us/b")}

    def reader(url, max_chars=6000):
        if "raises" in url:
            raise TimeoutError("slow")
        return answers[url]

    tool = open_tools.recorded("read_page", reader)
    assert tool.__wrapped__ is reader
    for url in answers:
        assert tool(url=url) is answers[url]                  # what the tool returns is untouched
    with pytest.raises(TimeoutError):
        tool("https://raises.example/")
    calls = kept(run, "tools.jsonl")
    assert [(c["outcome"], c["asked"]) for c in calls] == [
        ("ok", "https://ok.example/"), ("empty", "https://none.example/"), ("failed", "https://bad.example/"),
        ("ok", "https://moved.example/a"), ("failed", "https://raises.example/")]
    assert calls[0]["chars"] == len("Tea by post") and calls[3]["landed"] == "https://moved.example.us/b"
    assert calls[2]["why"] == "page answered 404" and calls[4]["why"] == "raised TimeoutError"
    faults = kept(run, "faults.jsonl")
    # A failed call is a loud fault of the tool; an answer for another page is a plausible
    # one; an empty answer is counted and not called a fault.
    assert [(f["layer"], f["showed"], f["tool"]) for f in faults] == [
        ("tool", "loud", "read_page"), ("tool", "plausible", "read_page"), ("tool", "loud", "read_page")]


def test_an_address_is_kept_without_what_can_carry_a_key(run):
    for address in ("https://api.example/v1/places?key=abcdef1234567890", "https://x.example/a?access_token=abcdefgh12345",
                    "https://user:pw12345678@x.example/a#frag", "https://x.example/a?appid=77&client_secret=zzzzzzzz"):
        run_files.tool_call("read_page", run_files.FAILED, asked=address, why=f"could not read {address}")
    run_files.fault(run_files.TOOL, "led elsewhere", landed="https://y.example/b?token=abcdefgh", counts={"n": 1})
    text = (run / "tools.jsonl").read_text() + (run / "faults.jsonl").read_text()
    for secret in ("abcdef1234567890", "abcdefgh12345", "pw12345678", "zzzzzzzz", "appid", "abcdefgh", "?"):
        assert secret not in text, secret
    calls = kept(run, "tools.jsonl")
    assert [c["asked"] for c in calls] == ["https://api.example/v1/places", "https://x.example/a", "https://x.example/a",
                                           "https://x.example/a"]
    assert calls[0]["why"] == "could not read https://api.example/v1/places"
    assert kept(run, "faults.jsonl")[-1]["landed"] == "https://y.example/b" and kept(run, "faults.jsonl")[-1]["counts"] == {"n": 1}
    # A search's words are no address and are kept as asked; and nothing a caller passes can raise or take a core field.
    run_files.tool_call("web_search", run_files.OK, asked="tea club: is it worth it?", ms=float("nan"), outcome_="x", task="mine")
    last = kept(run, "tools.jsonl")[-1]
    assert last["asked"] == "tea club: is it worth it?" and "ms" not in last and "task" not in last
    assert run_files.fault(object(), object(), tool=None, showed=None, where=None, effect=None) is True


def test_a_request_a_tool_makes_itself_is_part_of_that_tools_call(run):
    class Session:
        def request(self, method, url, **kwargs):
            raise OSError("down")

    def places(query):
        try:
            base.http_json("GET", "https://maps.example/v1", session=Session())
        except base.AnalysisError as exc:
            return Evidence.empty("places", "geo", error=str(exc))

    open_tools.recorded("places", places)(query="bakers")
    inner, outer = kept(run, "tools.jsonl")
    assert (inner["tool"], inner["inside"], inner["outcome"]) == ("maps.example", "places", "failed")
    assert outer["tool"] == "places" and "inside" not in outer
    (fault,) = kept(run, "faults.jsonl")                       # one failure, one fault: the tool's
    assert fault["tool"] == "places"
    found = run_faults.summary(run)
    assert found["calls"] == 1 and found["tools"]["maps.example"]["inside"] == "places"
    assert "(inside places)" in "\n".join(run_faults.said(found))
    # Outside a tool's call, the request stands on its own.
    with pytest.raises(base.AnalysisError):
        base.http_json("GET", "https://maps.example/v1", session=Session())
    assert "inside" not in kept(run, "tools.jsonl")[-1] and len(kept(run, "faults.jsonl")) == 2


def test_an_error_a_section_stopped_on_is_loud_and_one_passed_over_is_quiet(run):
    try:
        raise ValueError("no price on the page")
    except ValueError as exc:
        run_files.note_exception("section pricing", exc)
        run_files.note_exception("reading a lead", exc, layer=run_files.TOOL)
    assert [(f["layer"], f["showed"]) for f in kept(run, "faults.jsonl")] == [("unsorted", "loud"), ("tool", "quiet")]


def test_the_tools_handed_to_a_run_are_the_recorded_ones():
    registry = open_tools.research_tools()
    assert all(hasattr(meta.fn, "__wrapped__") for meta in registry.values())
    assert registry["read_page"].fn.__wrapped__ is open_tools.read_page


def test_a_direct_request_is_entered_by_its_host_and_never_its_address(run):
    class Response:
        def __init__(self, status, body):
            self.status_code, self._body = status, body

        def json(self):
            if self._body is ValueError:
                raise ValueError("no json")
            return self._body

    class Session:
        def __init__(self, answer):
            self.answer = answer

        def request(self, method, url, **kwargs):
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer

    url = "https://maps.example/v1/places?key=AIzaSECRETSECRETSECRET123"
    assert base.http_json("GET", url, session=Session(Response(200, {"places": [1]}))) == {"places": [1]}
    assert base.http_json("GET", url, session=Session(Response(200, {}))) == {}
    for answer in (Response(503, {}), Response(200, ValueError), OSError("down")):
        with pytest.raises(base.AnalysisError):
            base.http_json("GET", url, session=Session(answer))
    calls = kept(run, "tools.jsonl")
    assert [(c["tool"], c["via"], c["outcome"]) for c in calls] == [
        ("maps.example", "http", "ok"), ("maps.example", "http", "empty"), ("maps.example", "http", "failed"),
        ("maps.example", "http", "failed"), ("maps.example", "http", "failed")]
    assert [c.get("why") for c in calls[2:]] == ["answered 503", "returned no JSON", "unreachable (OSError)"]
    assert "AIza" not in (run / "tools.jsonl").read_text() and "key=" not in (run / "tools.jsonl").read_text()


# ---------------------------------------------------------- what the orchestrator did
def test_what_the_researcher_did_with_its_steps_and_its_leads_is_kept(run):
    steps = [Step(0, "web_search", {}, True, ""), Step(1, "web_search", {}, False, "", error="empty"),
             Step(2, "read_page", {}, True, "")]
    result = AgentResult(goal="g", answer="a", steps=steps, completed=True, stop_reason="done", compactions=2,
                         evidence=[page("https://one.example/"), page("https://two.example/"), page("https://three.example/")])
    leads = [{"url": f"https://{n}.example/"} for n in ("one", "two", "three", "four", "five", "six")]
    research._keep_research("competitive_landscape", result, leads, 1, 8)
    (line,) = kept(run, "research.jsonl")
    assert {k: line[k] for k in ("section", "steps", "max_steps", "stop", "called", "failed_steps", "folded", "leads",
                                 "pages_by_researcher", "pages_by_code")} == {
        "section": "competitive_landscape", "steps": 3, "max_steps": 8, "stop": "done",
        "called": {"web_search": 2, "read_page": 1}, "failed_steps": 1, "folded": 2, "leads": 6,
        "pages_by_researcher": 1, "pages_by_code": 2}
    assert not kept(run, "faults.jsonl")                       # it finished: nothing to enter
    stopped = AgentResult(goal="g", answer="", steps=steps, completed=False, stop_reason="max_steps")
    research._keep_research("market_size", stopped, [], 0, 3)
    (fault,) = kept(run, "faults.jsonl")
    assert (fault["layer"], fault["where"]) == ("orchestrator", "market_size")
    assert "stopped before it finished (max_steps) after 3 of 3 steps" in fault["what"]
    research._keep_research("x", None, [], 0, 3)               # nothing to read: never the run's problem
    assert len(kept(run, "faults.jsonl")) == 1 and len(kept(run, "research.jsonl")) == 2


def test_leads_left_unopened_for_want_of_calls_and_a_lead_that_will_not_open_are_entered(run):
    def broken(url):
        raise ConnectionError("reset")

    leads = [{"url": "https://one.example/"}, {"url": "https://two.example/"}, {"url": "https://three.example/"}]
    some = AgentResult(goal="g", answer="a")
    with limits.activate_budget(model_calls=5, tool_calls=4, deadline=time.monotonic() + 60):
        research._read_leads(some, leads, {"read_page": type("T", (), {"fn": staticmethod(broken)})})
        limits.check_budget()
    faults = kept(run, "faults.jsonl")
    assert [(f["layer"], f["where"]) for f in faults] == [
        ("tool", "reading a lead"), ("tool", "reading a lead"), ("orchestrator", "reading the leads")]
    assert "left unopened: the task had 2 outside call(s) left" in faults[-1]["what"]


def test_a_budget_that_runs_out_says_so_once_with_what_was_spent(run):
    with limits.activate_budget(model_calls=5, tool_calls=2, deadline=time.monotonic() + 60):
        limits.charge_tool_call(), limits.charge_tool_call()
        for _ in range(3):
            with pytest.raises(limits.BudgetExceeded):
                limits.charge_tool_call()
    (fault,) = kept(run, "faults.jsonl")
    assert (fault["layer"], fault["showed"]) == ("orchestrator", "loud") and "tool calls ran out" in fault["what"]
    assert fault["counts"]["tool_calls"] == 2 and fault["limits"]["tool_calls"] == 2


def test_a_lead_search_that_breaks_is_not_the_same_as_one_that_finds_nobody(run, monkeypatch):
    monkeypatch.setattr(channels, "sold_by", lambda context: frozenset({"online"}))
    monkeypatch.setattr(channels, "search_query", lambda context: "loose tea by post")

    def down(query):
        raise OSError("search is down")

    assert channels.leads({}, {"web_search": type("T", (), {"fn": staticmethod(down)})}) == []
    (fault,) = kept(run, "faults.jsonl")
    assert (fault["layer"], fault["tool"], fault["where"]) == ("tool", "web_search", "lead search")
    assert fault["effect"] == "no sellers were handed to the researcher"


def test_pricing_enters_a_rival_it_could_not_price_under_the_layer_to_blame(run):
    def tool(payloads):
        def fn(**args):
            return Evidence(source="read_page", category="scrape", count=1, payload=payloads.get(args.get("url"), {}))
        return type("T", (), {"fn": staticmethod(fn)})()

    site = "https://haldentea.example/"
    pages = {site: {"url": site, "content": "Our story and our teas", "links": []},
             "https://haldentea.example/pricing": {"url": "x", "content": "Nothing priced here", "links": []}}
    brief = {"venture": {"product": "tea"}, "competitors": [{"name": "Halden Tea", "url": site},
                                                             {"name": "Shop own brands", "url": None}]}
    pricing_pages.gather("g", context=json.dumps(brief), registry={"read_page": tool(pages), "web_search": tool({})})
    faults = {f["what"].split(":")[0]: f for f in kept(run, "faults.jsonl")}
    assert faults["Halden Tea"]["layer"] == "tool" and "show no prices" in faults["Halden Tea"]["what"]
    assert faults["Shop own brands"]["layer"] == "orchestrator" and "no website of its own" in faults["Shop own brands"]["what"]
    assert faults["Shop own brands"]["cause"] == "it was chosen to be priced and the search found no site of its own"
    # The reader is told the same words whether the search broke or found nothing: the record tells them apart.
    def down(**args):
        return Evidence.empty("web_search", "search", error="search answered 500")

    broken = {"read_page": tool(pages), "web_search": type("T", (), {"fn": staticmethod(down)})()}
    (run / "faults.jsonl").unlink()
    result = pricing_pages.gather("g", context=json.dumps({**brief, "competitors": brief["competitors"][1:]}), registry=broken)
    (fault,) = kept(run, "faults.jsonl")
    assert (fault["layer"], fault["cause"]) == ("tool", "the search for its site failed")
    assert [s.error for s in result.steps if s.tool == "pricing_lookup"] == ["no website of its own was found"]
    assert all(f["tool"] == "pricing_lookup" and f["effect"] == "no price for this rival" for f in faults.values())


def test_an_answer_cut_off_and_asked_again_is_a_loud_fault_of_the_model_call(run):
    from treadle import llm

    sent = []

    def model(system, user, max_tokens, tier):
        sent.append(max_tokens)
        return {"_parse_error": llm.TRUNCATED} if len(sent) == 1 else {"ok": True}

    assert base.call_model("s", {}, model=model, max_tokens=4000) == {"ok": True}
    (fault,) = kept(run, "faults.jsonl")
    assert (fault["layer"], fault["tool"], fault["showed"]) == ("tool", "model", "loud")
    assert "cut off at 4000 tokens; asked again with 8000" in fault["what"]


# ------------------------------------------------------------------ reading it back
def test_a_runs_faults_are_read_back_by_layer_with_a_tally_for_each_tool(run, monkeypatch, capsys):
    monkeypatch.setenv(run_files.ENV_TASK, "r0-competitive_landscape")
    run_files.tool_call("web_search", run_files.OK, ms=900, asked="loose tea by post")
    run_files.tool_call("web_search", run_files.EMPTY, ms=400, asked="tea club")
    run_files.tool_call("read_page", run_files.FAILED, ms=12000, asked="https://bad.example/", why="page answered 404")
    run_files.tool_call("read_page", run_files.OK, ms=700, asked="https://moved.example/", landed="https://x.example/")
    run_files.tool_call("maps.example", run_files.OK, via="http", ms=300)
    run_files.fault(run_files.ORCHESTRATOR, "the researcher stopped before it finished (max_steps)", where="market_size")
    research._keep_research("competitive_landscape", AgentResult(goal="g", answer="a", completed=True, stop_reason="done"),
                            [{"url": "https://one.example/"}], 0, 8)
    found = run_faults.summary(run)
    assert found["kept"] and found["calls"] == 5
    assert found["tools"]["read_page"] == {"via": "tool", "inside": "", "calls": 2, "ok": 1, "empty": 0, "failed": 1, "ms": 12700,
                                           "landed": 1, "tasks": ["r0-competitive_landscape"]}
    assert found["tools"]["web_search"]["empty"] == 1 and found["tools"]["maps.example"]["via"] == "http"
    assert {layer: len(v) for layer, v in found["faults"].items()} == {"tool": 1, "orchestrator": 1}
    text = "\n".join(run_faults.said(found))
    assert "2 fault(s) entered, 5 outside call(s), 0 error(s) kept in full." in text
    assert "TOOL (1)" in text
    assert "[loud] read_page in r0-competitive_landscape: page answered 404. Asked: https://bad.example/." in text
    assert "ORCHESTRATOR (1)" in text and "read_page: 2: 1 / 0 / 1, 12.7s, 1 led to another page" in text
    assert "competitive_landscape: 0 of 8 steps, stopped: done; called nothing; handed 1 lead(s)" in text
    # A line that is not a record is passed over, and the script finds the folder by the start of its name.
    with (run / "faults.jsonl").open("a") as stream:
        stream.write("not json\n" + json.dumps({"layer": ["x"], "what": "odd"}) + "\n")
    with (run / "tools.jsonl").open("a") as stream:
        stream.write(json.dumps({"tool": "read_page", "outcome": "ok", "ms": "soon", "task": 7}) + "\n")
    again = run_faults.summary(run)
    assert len(again["faults"]["tool"]) == 1 and len(again["faults"]["unsorted"]) == 1
    assert again["tools"]["read_page"]["ms"] == 12700
    import importlib.util
    import sys
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("treadle_faults", Path(__file__).parent / "scripts" / "treadle_faults.py")
    treadle_faults = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(treadle_faults)

    assert treadle_faults.folder_of("job-fau") == run and treadle_faults.folder_of(str(run)) == run
    assert treadle_faults.folder_of("no-such-run") is None and not (run.parent / "no-such-run").exists()
    assert treadle_faults.folder_of("/no/such/place") is None and treadle_faults.folder_of("") is None
    monkeypatch.setattr(sys, "argv", ["treadle_faults.py", "job-fau"])
    assert treadle_faults.main() == 0 and "CALLS BY TOOL" in capsys.readouterr().out
