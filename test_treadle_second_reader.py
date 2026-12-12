"""The second reader of how a business reaches its customers (plan item 1b,
docs/treadle/SECOND_READER_2026-12-12.md): Claude Haiku reads the same answers with the same
instructions as the free reader; a label the two give alike stands, and a label they give
differently is asked of the founder. No call leaves this file: every model is stubbed."""
from __future__ import annotations

from packs.market_research_next import reach_reader


# --------------------------------------------------------------------------- the call itself
def test_no_key_means_no_second_reading_and_no_call(monkeypatch):
    import treadle.llm as llm

    called = []
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(llm, "_call_anthropic", lambda *a, **k: called.append(a) or ("{}", 1, 1))
    assert reach_reader.haiku_model("system", "user") is None and not called
    # And a key with the second reader switched off is no call either.
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setenv("TREADLE_SECOND_READER", "0")
    assert reach_reader.haiku_model("system", "user") is None and not called


def test_the_second_reader_asks_haiku_with_the_same_words_and_counts_what_it_cost(monkeypatch):
    import treadle.llm as llm

    asked = []

    def answer(system, user, max_tokens, model, json_mode=True):
        asked.append((system, user, max_tokens, model, json_mode))
        llm._note_served("claude-haiku-5-5-20261101", model)
        return '{"ways": []}', 2000, 600

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setattr(llm, "_call_anthropic", answer)
    before = llm.get_usage().summary()
    assert reach_reader.haiku_model("the rules", "the answers") == {"ways": []}
    assert asked == [("the rules", "the answers", 6000, "claude-haiku-5-5", True)]
    assert reach_reader.SECOND_MODEL == "claude-haiku-5-5"
    # Which model served it is kept for the reading, and the call is priced on it.
    assert reach_reader.second_served_by() == "claude-haiku-5-5-20261101"
    assert reach_reader.second_served_by() == ""                    # read once
    spent = reach_reader.second_spent()
    assert spent["in"] == 2000 and spent["out"] == 600 and spent["usd"] == round(2000 * 0.1e-6 + 600 * 0.5e-6, 6)
    assert reach_reader.second_spent() == {}                        # read once
    # And on the process's total, where the operator's meter (GET /usage) reads every paid call.
    assert llm.get_usage().calls == before["calls"] + 1


def test_an_outage_or_no_json_from_haiku_is_no_second_reading(monkeypatch):
    import treadle.llm as llm

    def broken(*a, **k):
        raise TimeoutError("no answer")

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setattr(llm, "_call_anthropic", broken)
    assert reach_reader.haiku_model("s", "u") is None
    monkeypatch.setattr(llm, "_call_anthropic", lambda *a, **k: ("not json at all", 10, 5))
    assert reach_reader.haiku_model("s", "u") is None
    monkeypatch.setattr(llm, "_call_anthropic", lambda *a, **k: ("[1, 2]", 10, 5))
    assert reach_reader.haiku_model("s", "u") is None


# --------------------------------------------------------------------------- the review page
def test_who_is_there_is_ticked_on_the_review_page_and_kept(tmp_path, monkeypatch):
    # A question about who is there has to be answerable by ticking, and saving the ticks
    # must not put a festival's visitors back to people who live nearby.
    import intake

    monkeypatch.setenv("JOBS_DB_PATH", str(tmp_path / "survey.sqlite"))
    session = {"survey_version": "2026-10", "extracted": {}, "original_description": "Felt tents at a summer fair."}
    intake.apply_form_answers(session, {"delivery_mode": "Families come to the fair field and stay a night."})
    shown = intake.set_reach(session, [{"moves": "customer", "where": "point", "names": ["Hollowmere"],
                                        "buyers": "public", "present": "visitors"}])
    assert [w["present"] for w in shown["ways"]] == ["visitors"]
    assert intake.intake_record(session)["reach"]["ways"][0]["present"] == "visitors"


# --------------------------------------------------------------------------- comparing two readings
from packs.market_research_next import reach  # noqa: E402


def _w(moves, where, names=(), present="residents", said="", **more):
    return {"moves": moves, "where": where, "names": list(names), "present": present, "when": "now",
            "buyers": "public", "said": said, "source": "ticked", **more}


def _r(*ways):
    return reach.accepted({"ways": list(ways)})


TOWNS = ["Harrowmere", "Tillby", "Oxcombe", "Senlow"]
ROUND = "customers in Harrowmere, Tillby, Oxcombe and Senlow, all over Westfold"


def test_the_same_ways_in_another_order_or_split_differently_are_not_a_difference():
    a = _r(_w("customer", "point", ["Harrowmere"], said="the shop"), _w("goods", "country", ["Westfold"], said="post"))
    b = _r(_w("goods", "country", ["Westfold"], said="we post"), _w("customer", "point", ["Harrowmere"], said="shop"))
    assert reach.differences(a, b) == [] and reach.label_questions(a, b) == []
    # One delivery round given as three ways, or as one: the labels are the same.
    three = _r(*(_w("goods", "point", [t], said=ROUND) for t in TOWNS[:3]))
    one = _r(_w("goods", "point", TOWNS, said=ROUND))
    assert reach.differences(three, one) == []
    # Two shops against one: each is a customer way round a place, nothing to ask.
    two = _r(_w("customer", "point", ["Tillby"], said="our two shops"), _w("customer", "point", ["Senlow"],
                                                                               said="our two shops"))
    assert reach.label_questions(two, _r(_w("customer", "point", ["Tillby"], said="the Tillby shop"))) == []


def test_a_region_with_a_distance_is_already_a_point_so_it_is_not_asked():
    near = _r(_w("business", "region", ["Westfold"], km=20.0, said="we drive out"))
    point = _r(_w("business", "point", ["Westfold"], said="we drive out"))
    assert reach.differences(near, point) == []


def test_towns_read_as_points_by_one_and_a_region_by_the_other_ask_where_in_the_founders_words():
    first = _r(_w("goods", "point", TOWNS, said=ROUND))
    second = _r(_w("goods", "region", ["Westfold"], said=ROUND))
    asked = reach.label_questions(first, second)
    assert [(q["key"], q["label"], q["covers"]) for q in asked] == [("reach", "where", ["ways", "method", "rivals"])]
    ask = asked[0]["ask"]
    assert f'"{ROUND}"' in ask and "Harrowmere" in ask and "across the whole of Westfold" in ask
    assert "Where those customers are" in ask
    # The way the free reader gave is the one left open on the page.
    assert reach.opened(first.ways[0], reach.differences(first, second)) == ("where",)


def test_residents_against_both_asks_who_is_there_and_covers_only_that():
    said = "families up from the city for the festival week"
    first = _r(_w("customer", "point", ["Juniper Ridge"], present="residents", said=said))
    second = _r(_w("customer", "point", ["Juniper Ridge"], present="both", said=said))
    asked = reach.label_questions(first, second)
    assert [(q["label"], q["covers"]) for q in asked] == [("present", ["present"])]
    assert f'"{said}"' in asked[0]["ask"] and "Who is there to buy" in asked[0]["ask"]


def test_goods_against_business_for_one_sale_asks_what_moves_and_not_where():
    said = "we collect from your door and bring it back folded"
    first = _r(_w("goods", "point", ["Harrowmere"], said=said))
    second = _r(_w("business", "region", ["Westfold"], said=said))
    asked = reach.label_questions(first, second)
    assert [(q["label"], q["covers"]) for q in asked] == [("moves", ["ways", "rivals"])]
    assert f'"{said}"' in asked[0]["ask"] and "How customers get it" in asked[0]["ask"]
    assert reach.opened(first.ways[0], reach.differences(first, second)) == ("moves",)


def test_a_way_only_one_reading_found_is_asked_about_in_its_own_words():
    online = _w("information", "country", ["Larkfield"], said="all our advice is by video call")
    courier = _w("goods", "country", ["Larkfield"], said="we courier the stamped papers back")
    with_extra, without = _r(online, courier), _r(online)
    for first, second in ((with_extra, without), (without, with_extra)):
        asked = reach.label_questions(first, second)
        assert [q["label"] for q in asked] == ["moves"]
        assert '"we courier the stamped papers back"' in asked[0]["ask"]
        assert "separate way of selling: it is sent or delivered to the customer." in asked[0]["ask"]
        assert "video call" not in asked[0]["ask"]          # the way both gave is not in doubt
    # Only the free reader's extra way is left open; the way both gave is not.
    diffs = reach.differences(with_extra, without)
    assert [reach.opened(w, diffs) for w in with_extra.ways] == [(), ("moves",)]


def test_all_three_labels_differ_asks_three_questions_in_order_and_names_no_model():
    first = _r(_w("customer", "point", ["Oxcombe"], present="residents", said="come to the yard"),
               _w("goods", "point", ["Oxcombe"], said="we deliver logs"))
    second = _r(_w("customer", "region", ["Westfold"], present="visitors", said="come to the yard"),
                _w("information", "world", [], said="we deliver logs"))
    asked = reach.label_questions(first, second)
    assert [q["label"] for q in asked] == ["moves", "where", "present"]
    for q in asked:
        assert not any(word in q["ask"].lower() for word in ("gemini", "haiku", "claude", "model", " ai "))


def test_a_reading_with_nothing_sold_today_is_not_compared():
    first = _r(_w("customer", "point", ["Oxcombe"], said="come to the yard"))
    assert reach.differences(first, reach.Reach()) == [] and reach.differences(reach.Reach(), first) == []


# --------------------------------------------------------------------------- the survey session
import pytest  # noqa: E402

import intake  # noqa: E402

FOLDED = "We collect from your door and bring it back folded."
WHERE = "Customers in Harrowmere, Tillby and Senlow, all over Westfold."
SAID = {"delivery_mode": FOLDED, "geography": WHERE, "business_model": "£12 a bag."}


def _way(moves="business", where="point", names=("Harrowmere", "Tillby", "Senlow"), present="residents",
         said="We collect from your door and bring it back folded", field="delivery_mode"):
    return {"moves": moves, "where": where, "names": list(names), "within": "Westfold", "when": "now",
            "buyers": "public", "present": present, "said": said, "field": field}


def _reading(*ways):
    return {"ways": list(ways) or [_way()], "sells": "laundry collection", "currency": "GBP", "country": "GB"}


class Reader:
    def __init__(self, answer, served=""):
        self.answer, self.served, self.calls = answer, served, 0

    def __call__(self, system, user):
        self.calls += 1
        if self.served:
            reach_reader._SECOND.model = self.served
        return self.answer


@pytest.fixture()
def survey(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DB_PATH", str(tmp_path / "survey.sqlite"))
    session = {"survey_version": "2026-10", "extracted": {}, "original_description": "A laundry round."}
    intake.apply_form_answers(session, SAID)
    return session


def test_the_second_reader_is_asked_once_for_the_same_words(survey):
    first, second = Reader(_reading()), Reader(_reading(), served="claude-haiku-5-5")
    intake.read_reach(survey, model=first, second=second)
    intake.read_reach(survey, model=first, second=second)
    intake.read_reach(survey, model=first, second=second, force=True)
    assert second.calls == 1 and first.calls == 2           # force reads the free reader again only
    kept = survey["reach_reading"]["second"]
    assert kept["available"] and kept["usable"] and kept["read_by"] == "claude-haiku-5-5"
    assert "spent" not in kept                       # a stand-in reader costs nothing to record
    assert kept["read_from"] == survey["reach_reading"]["read_from"]
    # The same labels: nothing is asked, and the run is told both readers agreed.
    assert not [q for q in intake.reach_payload(survey)["questions"] if q.get("label")]
    readers = intake.intake_record(survey)["reach_readers"]
    assert readers == {"first": "", "second": "claude-haiku-5-5", "second_missing": False, "differed": [],
                       "settled_by": "readers"}
    # A changed answer is read again by both.
    intake.apply_form_answers(survey, {**SAID, "geography": "Customers all over Westfold."})
    intake.read_reach(survey, model=first, second=second)
    assert second.calls == 2


def test_no_second_reading_leaves_the_free_labels_standing_and_says_so(survey):
    second = Reader(None)
    intake.read_reach(survey, model=Reader(_reading()), second=second)
    assert survey["reach_reading"]["second"]["available"] is False
    assert not [q for q in intake.reach_payload(survey)["questions"] if q.get("label")]
    assert intake.intake_record(survey)["reach_readers"]["second_missing"] is True
    # Tried again after a while, three times at most for the same words.
    for _ in range(5):
        survey["reach_reading"]["second"]["tried_at"] = 0
        intake.read_reach(survey, model=Reader(_reading()), second=second)
    assert second.calls == 3


def test_a_second_reading_that_quotes_nothing_is_no_second_reading(survey):
    made_up = _way(said="We also post parcels across the country", moves="goods", where="country", names=["UK"])
    intake.read_reach(survey, model=Reader(_reading()), second=Reader(_reading(made_up)))
    kept = survey["reach_reading"]["second"]
    assert kept["available"] and kept["usable"] is False
    assert not [q for q in intake.reach_payload(survey)["questions"] if q.get("label")]
    assert intake.intake_record(survey)["reach_readers"]["second_missing"] is True


def test_no_free_reading_means_the_second_reader_is_not_asked(survey):
    second = Reader(_reading())
    intake.read_reach(survey, model=Reader(None), second=second)
    assert second.calls == 0 and "second" not in survey["reach_reading"]


def test_ticks_stand_and_the_second_reader_is_not_paid_for_them(survey):
    intake.set_reach(survey, [{"moves": "business", "where": "region", "names": ["Westfold"], "present": "residents"}])
    second = Reader(_reading())
    intake.read_reach(survey, model=Reader(_reading()), second=second)
    assert second.calls == 0 and not [q for q in intake.reach_payload(survey)["questions"] if q.get("label")]


def test_readings_that_differ_ask_the_founder_and_leave_the_choice_open(survey):
    region = _way(where="region", names=["Westfold"], said="all over Westfold", field="geography")
    intake.read_reach(survey, model=Reader(_reading()), second=Reader(_reading(region)))
    shown = intake.reach_payload(survey)
    labels = [q for q in shown["questions"] if q.get("label")]
    assert [(q["label"], q["covers"]) for q in labels] == [("where", ["ways", "method", "rivals"])]
    assert '"all over Westfold"' in labels[0]["ask"]
    assert [w.get("open") for w in shown["ways"]] == [["where"]]
    readers = intake.intake_record(survey)["reach_readers"]
    assert readers["differed"] == ["where"] and readers["settled_by"] == "open"
    # The founder chooses; then nothing is asked about it again, and the record says who settled it.
    intake.set_reach(survey, [{"moves": "business", "where": "region", "names": ["Westfold"], "present": "residents",
                               "seen": shown["settle"]}])
    assert not [q for q in intake.reach_payload(survey)["questions"] if q.get("label")]
    assert survey["reach_settled"]["labels"] == ["where"]
    assert intake.intake_record(survey)["reach_readers"]["settled_by"] == "founder"


def test_a_page_that_sends_no_choice_of_who_is_there_cannot_settle_that_question(survey):
    both = _way(present="both")
    intake.read_reach(survey, model=Reader(_reading()), second=Reader(_reading(both)))
    shown = intake.reach_payload(survey)
    assert [q["label"] for q in shown["questions"] if q.get("label")] == ["present"]
    with pytest.raises(ValueError, match="who is there"):
        intake.set_reach(survey, [{"moves": "business", "where": "point", "names": ["Harrowmere"],
                                   "seen": shown["settle"]}])
    intake.set_reach(survey, [{"moves": "business", "where": "point", "names": ["Harrowmere"], "present": "both",
                               "seen": shown["settle"]}])
    assert intake.intake_record(survey)["reach"]["ways"][0]["present"] == "both"


def test_the_page_offers_who_is_there_and_leaves_an_open_label_unchosen():
    import pathlib

    js = (pathlib.Path(__file__).parent / "web" / "survey.js").read_text()
    row = js[js.index("function reachRow("):js.index("var moneyChoices")]
    assert 'field("Who is there to buy", [present])' in row and "present: present.value" in row
    assert 'opened("moves") ? "" :' in row and 'opened("where") ? "" :' in row and 'opened("present") ? "" :' in row
    send = js[js.index("function renderReach("):]
    assert "!w.moves || !w.present" in send


# --------------------------------------------------------------------------- scoring two readers
import copy  # noqa: E402
import json  # noqa: E402
import pathlib  # noqa: E402

from packs.market_research_next import line_set  # noqa: E402

_LINES = pathlib.Path(__file__).parent / "tests" / "treadle" / "lines"
_LABEL_CHECKS = ("ways", "method", "rivals", "present")


def _heel_bar():
    case = next(c for c in json.loads((_LINES / "cases.json").read_text())["cases"] if c["id"] == "heel-bar")
    raw = json.loads((_LINES / "answers.json").read_text())["answers"]["heel-bar"]["reach"]
    return case, raw


def _changed(raw, **way):
    out = copy.deepcopy(raw)
    out["ways"][0].update(way)
    return out


def _scored(case, first, second=None, *, with_second=True):
    raws = {"reach": first, **({"reach_second": second} if with_second else {})}
    return {e["check"]: e for e in line_set.run(case, raws) if e["check"] in _LABEL_CHECKS}


def test_one_reader_or_two_that_agree_score_as_before():
    case, raw = _heel_bar()
    alone, agreed = _scored(case, raw, with_second=False), _scored(case, raw, raw)
    assert {k: e["verdict"] for k, e in alone.items()} == {k: e["verdict"] for k, e in agreed.items()}
    assert not any(e.get("questioned") for e in agreed.values())
    # An unreachable second reader is one reader.
    assert {k: e["verdict"] for k, e in _scored(case, raw, None).items()} == {
        k: e["verdict"] for k, e in alone.items()}


def test_a_right_label_questioned_by_the_other_reader_stays_right_and_is_marked():
    case, raw = _heel_bar()
    region = _changed(raw, where="region", names=["Gloucestershire"], distance=None)
    got = _scored(case, raw, region)
    assert [got[k]["verdict"] for k in ("ways", "method", "rivals")] == ["right"] * 3
    assert all(got[k].get("questioned") for k in ("ways", "method", "rivals"))
    assert not got["present"].get("questioned")


def test_a_wrong_where_the_other_reader_differs_on_is_asked():
    case, raw = _heel_bar()
    region = _changed(raw, where="region", names=["Gloucestershire"], distance=None)
    got = _scored(case, region, raw)
    assert [got[k]["verdict"] for k in ("ways", "method")] == ["asked"] * 2
    # A shop's rivals are on the map round a place or across a region alike.
    assert got["rivals"]["verdict"] == "right" and got["rivals"]["questioned"]
    assert got["present"]["verdict"] == "right"


def test_a_wrong_who_is_there_is_asked_only_by_a_question_about_it():
    case, raw = _heel_bar()
    visitors = _changed(raw, present="visitors")
    assert _scored(case, visitors, raw)["present"]["verdict"] == "asked"
    assert _scored(case, visitors, visitors)["present"]["verdict"] == "wrong"     # both agree: wrong in silence


def test_a_question_about_what_moves_does_not_settle_the_method():
    case, raw = _heel_bar()
    posted = _changed(raw, moves="goods", where="country", names=["UK"], distance=None, within=None)
    got = _scored(case, posted, raw)
    assert got["ways"]["verdict"] == "asked" and got["rivals"]["verdict"] == "asked"
    assert got["method"]["verdict"] == "wrong"


def test_the_line_set_records_a_second_reading_only_when_asked_for_one():
    case, raw = _heel_bar()
    first = lambda s, u: raw                                    # noqa: E731
    none = lambda s, u: None                                    # noqa: E731
    assert "reach_second" not in line_set.read(case, first, none)
    kept = line_set.read(case, first, none, second_model=lambda s, u: raw)
    assert kept["reach_second"] == raw and kept["reach"] == raw


# --------------------------------------------------------------------------- after the review
def test_a_way_only_the_second_reader_found_is_on_the_page_to_choose_or_remove(survey):
    posted = _way(moves="goods", where="region", names=["Westfold"], said="all over Westfold", field="geography")
    intake.read_reach(survey, model=Reader(_reading()), second=Reader(_reading(_way(), posted)))
    shown = intake.reach_payload(survey)
    assert [q["label"] for q in shown["questions"] if q.get("label")] == ["moves"]
    # The free reader's way stands as it was; the other reader's extra way is a row whose
    # kind the founder chooses, or which they remove: pressing on does not settle it.
    assert [(w["moves"], w.get("open")) for w in shown["ways"]] == [("business", None), ("goods", ["moves"])]
    assert "remove" in [q for q in shown["questions"] if q.get("label")][0]["ask"]


def test_ticks_from_a_page_that_did_not_show_the_question_do_not_settle_it(survey):
    region = _way(where="region", names=["Westfold"], said="all over Westfold", field="geography")
    intake.read_reach(survey, model=Reader(_reading()), second=Reader(_reading(region)))
    shown = intake.reach_payload(survey)
    ticks = [{"moves": "business", "where": "point", "names": ["Harrowmere"], "present": "residents"}]
    with pytest.raises(ValueError, match="read again"):
        intake.set_reach(survey, ticks)                                # a page from before the question
    with pytest.raises(ValueError, match="read again"):
        intake.set_reach(survey, [{**ticks[0], "seen": "an older token"}])
    intake.set_reach(survey, [{**ticks[0], "seen": shown["settle"]}])
    assert survey["reach_settled"]["labels"] == ["where"]
    # With nothing open there is no token to send, and none is needed.
    assert intake.reach_payload(survey).get("settle") is None


def test_a_second_reader_that_breaks_after_answering_loses_nothing_and_is_not_paid_again(survey, monkeypatch):
    def broken(system, user):
        raise RuntimeError("the answer could not be handled")

    first = Reader(_reading())
    intake.read_reach(survey, model=first, second=broken)
    reading = survey["reach_reading"]
    assert reading["available"] and reading["reach"]["ways"]                # the free reading is kept
    assert reading["second"]["available"] is False and reading["second"]["tries"] == 1
    again = Reader(_reading())
    intake.read_reach(survey, model=first, second=again)                   # within the wait: not asked
    assert again.calls == 0 and first.calls == 1


def test_a_way_the_free_reader_left_unplaced_is_asked_once_not_twice(survey):
    unplaced = _way(where=None, names=[])
    intake.read_reach(survey, model=Reader(_reading(unplaced)), second=Reader(_reading()))
    questions = intake.reach_payload(survey)["questions"]
    assert [q.get("label") for q in questions] == [None]                   # the place question, alone


def test_only_a_label_question_is_counted_as_what_the_second_reader_cost():
    case, raw = _heel_bar()
    unplaced = _changed(raw, where=None, names=[], distance=None, within=None)
    got = _scored(case, unplaced, None)
    assert got["ways"]["verdict"] == "asked" and not got["ways"].get("questioned")


def test_locals_and_visitors_on_two_ways_are_both_on_one_way():
    # The same reading written two ways is no difference: who is there is compared by who
    # it covers, not by how the reader split the ways.
    said = "island people going to market, and a few tourists"
    one = _r(_w("customer", "point", ["Kelpie Jetty"], present="both", said=said))
    two = _r(_w("customer", "point", ["Kelpie Jetty"], present="residents", said=said),
             _w("customer", "point", ["Kelpie Jetty"], present="visitors", said=said))
    assert reach.differences(one, two) == []
    only_locals = _r(_w("customer", "point", ["Kelpie Jetty"], present="residents", said=said))
    assert [d.label for d in reach.differences(one, only_locals)] == ["present"]


def test_an_unplaced_way_does_not_hide_a_where_difference_on_a_placed_one():
    shop = _w("customer", "point", ["Tillby"], said="our shop in Tillby")
    cafes = {**_w("customer", None, [], said="we supply cafes"), "buyers": "business", "source": "read",
             "field": "delivery_mode"}
    free = reach.accepted({"ways": [shop, cafes]}, {"delivery_mode": "we supply cafes"})
    assert [w.moves for w in free.unplaced] == ["customer"]
    other = _r(_w("customer", "region", ["Westfold"], said="our shop in Tillby"),
               {**_w("customer", "region", ["Westfold"], said="we supply cafes"), "buyers": "business"})
    assert [d.label for d in reach.differences(free, other)] == ["where"]
    # A free reading with only the unplaced way leaves where to its own question.
    alone = reach.accepted({"ways": [cafes]}, {"delivery_mode": "we supply cafes"})
    assert reach.differences(alone, other) == []


def test_a_second_reading_under_way_holds_the_report_and_a_refused_page_is_shown_afresh(survey):
    first = Reader(_reading())
    intake.read_reach(survey, model=first, second=Reader(None))
    import time as _time
    claim = {"read_from": survey["reach_reading"]["read_from"], "available": False, "usable": False,
             "pending": True, "tried_at": _time.time(), "tries": 1}
    survey["reach_reading"] = {**survey["reach_reading"], "second": claim}
    asked = intake.reach_payload(survey)["questions"]
    assert any("still being read" in q["ask"] for q in asked)
    # A claim is not tried again while its call may still be running, even past the
    # ordinary wait for a reader that could not be reached.
    later = Reader(_reading())
    survey["reach_reading"]["second"]["tried_at"] = _time.time() - intake._RETRY_AFTER_S - 1
    intake.read_reach(survey, model=first, second=later)
    assert later.calls == 0
    import pathlib
    js = (pathlib.Path(__file__).parent / "web" / "survey.js").read_text()
    send = js[js.index("function renderReach("):]
    assert "/read again/.test(" in send and '"/form"' in send


def test_the_token_changes_when_the_readings_change_under_the_same_labels(survey):
    region = _way(where="region", names=["Westfold"], said="all over Westfold", field="geography")
    intake.read_reach(survey, model=Reader(_reading()), second=Reader(_reading(region)))
    before = intake.reach_payload(survey)["settle"]
    other = _way(names=["Harrowmere"])
    intake.read_reach(survey, model=Reader(_reading(other)), second=Reader(None), force=True)
    after = intake.reach_payload(survey)
    assert [q["label"] for q in after["questions"] if q.get("label")] == ["where"] and after["settle"] != before


def _claimed(survey):
    import time as _time
    claim = {"read_from": survey["reach_reading"]["read_from"], "available": False, "usable": False,
             "pending": True, "tried_at": _time.time(), "tries": 1}
    return {**survey["reach_reading"], "second": claim}


def test_ticks_are_not_taken_while_the_second_reading_is_under_way(survey):
    intake.read_reach(survey, model=Reader(_reading()), second=Reader(None))
    survey["reach_reading"] = _claimed(survey)
    with pytest.raises(ValueError, match="still being read"):
        intake.set_reach(survey, [{"moves": "business", "where": "point", "names": ["Harrowmere"],
                                   "present": "residents"}])
    assert "reach_ticked" not in survey


def test_a_second_reader_that_breaks_leaves_no_try_under_way(survey):
    def broken(system, user):
        raise RuntimeError("no answer")

    intake.read_reach(survey, model=Reader(_reading()), second=broken)
    assert survey["reach_reading"]["second"].get("pending") is not True
    assert not any("still being read" in q["ask"] for q in intake.reach_payload(survey)["questions"])


def test_what_the_founder_saved_during_the_second_reading_is_not_written_over(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DB_PATH", str(tmp_path / "survey.sqlite"))
    session = intake.start_session()
    session = intake.get_session(session["session_id"])
    session.update({"survey_version": "2026-10", "original_description": "A laundry round."})
    intake.apply_form_answers(session, SAID)
    intake.save_session(session)

    def meanwhile(system, user):
        other = intake.get_session(session["id"])            # another request, while Haiku answers
        intake.set_reach_money(other, currency="EUR", country="IE")
        return _reading()

    intake.read_reach(session, model=Reader(_reading()), second=meanwhile)
    stored = intake.get_session(session["id"])
    assert stored["reach_money"]["currency"] == "EUR" and stored["reach_reading"]["second"]["available"]


def test_what_the_second_reading_cost_is_kept_with_it(survey):
    def paid(system, user):
        reach_reader._SECOND.model = "claude-haiku-5-5"
        reach_reader._SECOND.spent = {"in": 1700, "out": 700, "usd": 0.00052}
        return _reading()

    intake.read_reach(survey, model=Reader(_reading()), second=paid)
    assert survey["reach_reading"]["second"]["spent"] == {"in": 1700, "out": 700, "usd": 0.00052}


def test_every_paid_try_is_counted_on_the_reading(survey):
    def unusable(system, user):
        reach_reader._SECOND.spent = {"in": 1000, "out": 100, "usd": 0.00015}
        return None

    def raising(system, user):
        reach_reader._SECOND.spent = {"in": 1000, "out": 100, "usd": 0.00015}
        raise RuntimeError("answered, then could not be handled")

    intake.read_reach(survey, model=Reader(_reading()), second=unusable)
    survey["reach_reading"]["second"]["tried_at"] = 0
    intake.read_reach(survey, model=Reader(_reading()), second=raising)
    kept = survey["reach_reading"]["second"]
    assert kept["tries"] == 2 and kept["spent"] == {"in": 2000, "out": 200, "usd": 0.0003}
