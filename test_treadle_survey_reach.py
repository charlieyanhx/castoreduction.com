"""The survey reads how the business reaches its customers once, keeps it with the answers
it was read from, and hands it to the run (intake.read_reach, reach.py)."""
from __future__ import annotations

import pytest

import intake
from packs.market_research_next import reach

ANSWERS = {"business_model": "£45 a class.", "delivery_mode": "At the workshop for now. Perhaps kits by post next year.",
           "geography": "Workshop in Ludlow, people come from about 8 miles around."}
DESCRIPTION = "Weekend woodturning classes in a small workshop."
READ = {"ways": [
    {"moves": "customer", "where": "point", "names": ["Ludlow"], "distance": {"amount": 8, "unit": "miles"},
     "when": "now", "buyers": "public", "present": "residents", "said": "At the workshop for now", "field": "delivery_mode"},
    {"moves": "goods", "where": None, "names": [], "when": "planned", "buyers": "public", "present": "residents",
     "said": "Perhaps kits by post next year", "field": "delivery_mode"}],
    "sells": "woodturning classes", "currency": "GBP", "country": "GB"}


@pytest.fixture(autouse=True)
def isolated_survey_database(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_DB_PATH", str(tmp_path / "survey.sqlite"))


class Model:
    def __init__(self, answer=READ):
        self.answer, self.calls = answer, 0

    def __call__(self, system, user):
        self.calls += 1
        return self.answer


def _session(answers=ANSWERS):
    session = {"survey_version": "2026-10", "extracted": {}, "original_description": DESCRIPTION}
    intake.apply_form_answers(session, answers)
    return session


def test_the_answers_are_read_once_and_the_record_rides_with_the_run():
    session, model = _session(), Model()
    intake.read_reach(session, model=model)
    intake.read_reach(session, model=model)
    assert model.calls == 1                                   # the same words are not sent twice
    record = intake.intake_record(session)
    found = reach.accepted(record["reach"], {"description": DESCRIPTION, **record["facts"]})
    assert [(w.moves, w.where, w.names, round(w.km, 1), w.unit) for w in found.ways] == [
        ("customer", "point", ("Ludlow",), 12.9, "mi")]
    assert [w.moves for w in found.planned()] == ["goods"] and found.sells == "woodturning classes"
    # And a tool reading the run's context finds it there.
    context = {"prep": {"venture": {"customer_inputs": {"description": DESCRIPTION, "intake": record}}}}
    assert reach.of(context).channel() == "in_person"


def test_a_changed_answer_is_read_again_and_the_old_reading_never_rides_on():
    session, model = _session(), Model()
    intake.read_reach(session, model=model)
    intake.apply_form_answers(session, {**ANSWERS, "geography": "Workshop in Bridgnorth."})
    # Changed and not yet read again: the reading of the old words is not the record.
    assert "reach" not in intake.intake_record(session)
    intake.read_reach(session, model=model)
    assert model.calls == 2


def test_a_reader_that_cannot_be_reached_leaves_no_record_and_the_founder_is_asked_to_tick():
    session = _session()
    assert intake.read_reach(session, model=Model(None))["available"] is False
    assert "reach" not in intake.intake_record(session)
    # Asked to tick how customers get it, and to choose the country and currency: neither needs a reader.
    assert [q["key"] for q in intake.reach_payload(session)["questions"]] == ["reach", "money"]


def test_a_survey_from_before_the_founders_own_words_were_kept_is_not_read():
    session = {"survey_version": "2026-01", "extracted": {"delivery_mode": "in person"}}
    assert intake.read_reach(session, model=Model()) is None


# --- shown back, corrected by ticks, and held until an open question is answered
UNPLACED = {"ways": [READ["ways"][0], {"moves": "goods", "where": None, "names": [], "when": "now", "buyers": "business",
                                      "present": "residents", "said": "£45 a class", "field": "business_model"}],
            "sells": "woodturning classes", "currency": "GBP", "country": "GB"}
TICKED = [{"moves": "customer", "where": "point", "names": ["Ludlow"], "km": 12.9, "unit": "mi"},
          {"moves": "goods", "where": "country", "names": ["UK"], "buyers": "business"}]


def test_the_reading_is_shown_back_with_what_is_still_to_be_answered():
    session = _session()
    intake.read_reach(session, model=Model())
    shown = intake.reach_payload(session)
    assert shown["available"] and not shown["questions"] and shown["sells"] == "woodturning classes"
    assert shown["lines"][0] == {"what": "Customers come to you", "read": "at Ludlow, from about 8 miles around",
                                 "said": "At the workshop for now"}
    assert shown["lines"][1]["what"].startswith("Later, not yet")
    asked = _session()
    intake.read_reach(asked, model=Model(UNPLACED))
    assert [q["key"] for q in intake.reach_payload(asked)["questions"]] == ["reach"]


def test_ticks_are_the_founders_own_answer_and_stand_over_any_reading():
    session = _session()
    intake.read_reach(session, model=Model(UNPLACED))
    shown = intake.set_reach(session, TICKED)
    assert shown["ticked"] and not shown["questions"]
    record = intake.intake_record(session)["reach"]
    assert [(w["moves"], w["where"], w["source"]) for w in record["ways"]] == [
        ("customer", "point", "ticked"), ("goods", "country", "ticked")]
    assert record["sells"] == "woodturning classes"             # what was read and not corrected is kept
    # A later change to the words does not undo what the founder ticked.
    intake.apply_form_answers(session, {**ANSWERS, "geography": "Workshop in Ludlow, near the castle."})
    assert intake.intake_record(session)["reach"]["ways"][1]["where"] == "country"
    with pytest.raises(ValueError, match="names no place"):
        intake.set_reach(session, [{"moves": "customer", "where": "point", "names": []}])
    with pytest.raises(ValueError, match="at least one way"):
        intake.set_reach(session, [])


def _surveyed(monkeypatch, answer):
    from fastapi.testclient import TestClient
    import api as api_mod
    from packs.market_research_next import reach_reader

    monkeypatch.setattr(reach_reader, "gemini_model", Model(answer))
    client = TestClient(api_mod.app)
    sid = intake.start_session(owner_id=client.get("/auth/me").json()["owner"])["session_id"]
    full = {**{k: "not sure yet" for k in ("status_quo", "monthly_cost_estimate", "customer_evidence", "named_competitors",
                                           "success_target", "service_capacity", "scalability", "acquisition_channels",
                                           "unit_economics", "fixed_costs", "constraints")}, **ANSWERS}
    shown = client.post(f"/intake/{sid}/form", json={"answers": full, "survey_version": "2026-10"}).json()
    return client, sid, shown


def test_the_review_page_is_sent_the_reading_and_a_report_waits_for_an_open_question(monkeypatch):
    client, sid, shown = _surveyed(monkeypatch, UNPLACED)
    assert [q["key"] for q in shown["reach"]["questions"]] == ["reach"]
    assert client.get(f"/intake/{sid}/form").json()["reach"]["lines"]
    refused = client.post(f"/intake/{sid}/confirm", json={"commit": False})
    assert refused.status_code == 409 and refused.json()["detail"]["open"] == ["reach"]
    assert "how the business reaches its customers" in refused.json()["detail"]["message"]
    saved = client.post(f"/intake/{sid}/reach", json={"ways": TICKED})
    assert saved.status_code == 200 and saved.json()["reach"]["ticked"] and not saved.json()["reach"]["questions"]
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 200
    bad = client.post(f"/intake/{sid}/reach", json={"ways": [{"moves": "customer", "where": "point", "names": []}]})
    assert bad.status_code == 400 and "names no place" in bad.json()["detail"]


def test_a_report_waits_until_a_place_has_its_distance_and_none_is_supplied(monkeypatch):
    # A place with no distance was given 1.5 km by the code, and the counts of customers
    # and of sellers were made over it (until 2026-12-09). The founder is asked instead.
    client, sid, shown = _surveyed(monkeypatch, READ)
    shop = {"moves": "customer", "where": "point", "names": ["Ludlow"], "within": "Shropshire"}
    saved = client.post(f"/intake/{sid}/reach", json={"ways": [shop], "country": "GB"})
    asked = saved.json()["reach"]["questions"]
    assert saved.status_code == 200 and [q["key"] for q in asked] == ["reach"]
    assert "how far do customers come from to get to Ludlow" in asked[0]["ask"]
    refused = client.post(f"/intake/{sid}/confirm", json={"commit": False})
    assert refused.status_code == 409 and refused.json()["detail"]["open"] == ["reach"]
    assert "how far the business reaches" in refused.json()["detail"]["message"]
    saved = client.post(f"/intake/{sid}/reach", json={"ways": [{**shop, "km": 4.8, "unit": "mi"}], "country": "GB"})
    assert saved.status_code == 200 and not saved.json()["reach"]["questions"]
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 200


def test_a_clear_reading_holds_nothing_up_and_with_no_reading_the_founder_ticks(monkeypatch):
    client, sid, shown = _surveyed(monkeypatch, READ)
    assert shown["reach"]["available"] and not shown["reach"]["questions"]
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 200
    # No reader could be reached. Nothing reads the founder's sentences any more, so a
    # report with no record would look nowhere near them: they are asked to tick, which
    # needs no reader.
    client, sid, shown = _surveyed(monkeypatch, None)
    assert [q["key"] for q in shown["reach"]["questions"]] == ["reach", "money"] and not shown["reach"]["lines"]
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 409
    assert client.post(f"/intake/{sid}/reach", json={"ways": TICKED, "country": "GB"}).status_code == 200
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 200


def test_a_way_with_no_place_is_sent_to_the_page_to_be_placed_and_cannot_be_saved_without_one(monkeypatch):
    # Found by walking the page, 2026-12-08: the editor was filled with the placed ways
    # only, so saving what was on the page "answered" the question and dropped the way the
    # question was about.
    session = _session()
    intake.read_reach(session, model=Model(UNPLACED))
    shown = intake.reach_payload(session)
    assert [(w["moves"], w.get("where")) for w in shown["ways"]] == [("customer", "point"), ("goods", None)]
    with pytest.raises(ValueError, match="where"):
        intake.set_reach(session, shown["ways"])            # sent back as it came: not an answer
    assert not session.get("reach_ticked")


# --- a named place has to be found on the map before it counts
class Finder:
    """Stands in for the map lookup: finds every place except the ones named."""

    def __init__(self, *missing):
        self.missing, self.asked = set(missing), []

    def __call__(self, place, *, within=None, country=None, area=False):
        self.asked.append((place, within, country, area))
        return None if place in self.missing else {"name": place, "lat": 52.37, "lng": -2.72}


def test_a_place_that_cannot_be_found_on_the_map_is_asked_about_and_one_that_can_is_kept_with_where_it_is():
    # One real set of answers gave a name that was not a place. The founder can see it
    # shown back, but should not have to notice: the map is asked, once for each name.
    session, finder = _session(), Finder()
    intake.read_reach(session, model=Model())
    intake.place_reach(session, find=finder)
    intake.place_reach(session, find=finder)
    # Each name is looked up once, held to the country the business is in; customers come
    # to this one, so it may be a venue and need not be an area.
    assert finder.asked == [("Ludlow", None, "GB", False)]
    assert not intake.reach_payload(session)["questions"]
    assert intake.intake_record(session)["reach"]["spots"] == {"Ludlow": [52.37, -2.72]}
    lost, nowhere = _session(), Finder("Ludlow")
    intake.read_reach(lost, model=Model())
    intake.place_reach(lost, find=nowhere)
    asked = intake.reach_payload(lost)["questions"]
    assert [q["key"] for q in asked] == ["reach"] and '"Ludlow"' in asked[0]["ask"] and "map" in asked[0]["ask"]
    # Ticked again with a name the map knows, the question goes.
    place = {"moves": "business", "where": "point", "names": ["Ludlow Castle"], "within": "Shropshire"}
    intake.set_reach(lost, [{**place, "km": 15}])
    intake.place_reach(lost, find=nowhere)
    assert nowhere.asked[-1] == ("Ludlow Castle", "Shropshire", "GB", True)       # the business travels: an area
    assert not intake.reach_payload(lost)["questions"]
    # Found on the map, with no distance: how far is asked, and no distance is supplied.
    intake.set_reach(lost, [place])
    intake.place_reach(lost, find=nowhere)
    asked = intake.reach_payload(lost)["questions"]
    assert [q["key"] for q in asked] == ["reach"] and "how far from Ludlow Castle" in asked[0]["ask"]


def test_a_place_with_no_county_and_no_country_behind_it_is_asked_about_and_never_looked_up():
    # The map gave a music hall in California for "the old town" of a town in England.
    # With nothing to hold its answer to, the answer is not asked for.
    session, finder = _session(), Finder()
    intake.read_reach(session, model=Model({"ways": [READ["ways"][0]], "currency": "GBP"}))   # no country was read
    intake.place_reach(session, find=finder)
    assert not finder.asked
    assert [q["key"] for q in intake.reach_payload(session)["questions"]] == ["reach"]
    assert "spots" not in intake.intake_record(session)["reach"]


def test_with_no_map_to_ask_nothing_is_asked_and_a_lookup_that_fails_is_tried_again(monkeypatch):
    from packs.market_research_next.analysis import service_area

    session = _session()
    intake.read_reach(session, model=Model())
    monkeypatch.setattr(service_area, "can_locate", lambda env=None: False)
    intake.place_reach(session)
    assert not intake.reach_payload(session)["questions"] and "spots" not in intake.intake_record(session)["reach"]

    def broken(place, region=None):
        raise OSError("the map is down")

    intake.place_reach(session, find=broken)
    assert not session.get("reach_places")                    # not remembered as "not found"
    assert not intake.reach_payload(session)["questions"]


# --- the currency and the country of the business
NO_MONEY = {**READ, "currency": None, "country": None}


def test_the_currency_and_country_read_are_shown_back_and_the_founders_own_choice_stands_over_them():
    session = _session()
    intake.read_reach(session, model=Model())
    assert intake.reach_payload(session)["money"] == {
        "currency": "GBP", "country": "GB", "read": "British pounds (£), United Kingdom"}
    shown = intake.set_reach_money(session, currency="EUR", country="IE")
    assert shown["money"]["read"] == "euros (€), Ireland"
    record = intake.intake_record(session)["reach"]
    assert (record["currency"], record["country"]) == ("EUR", "IE")
    # Ticking the ways afterwards does not undo it, and neither does a changed answer.
    intake.set_reach(session, TICKED)
    intake.apply_form_answers(session, {**ANSWERS, "geography": "Workshop in Ludlow, near the castle."})
    record = intake.intake_record(session)["reach"]
    assert (record["currency"], record["country"]) == ("EUR", "IE")
    for bad in ({"currency": "pounds", "country": "IE"}, {"currency": None, "country": "Narnia"},
                {"currency": None, "country": None}):
        with pytest.raises(ValueError):
            intake.set_reach_money(session, **bad)


def test_with_neither_read_the_founder_is_asked_and_a_country_alone_gives_its_currency():
    session = _session()
    intake.read_reach(session, model=Model(NO_MONEY))
    shown = intake.reach_payload(session)
    assert [q["key"] for q in shown["questions"]] == ["money"]
    assert shown["money"] == {"currency": None, "country": None, "read": ""}
    shown = intake.set_reach_money(session, currency=None, country="CA")
    assert not shown["questions"]
    assert shown["money"] == {"currency": "CAD", "country": "CA", "read": "Canadian dollars (CA$), Canada"}
    # A currency with no country is enough for the figures, and is not asked about again.
    other = _session()
    intake.read_reach(other, model=Model(NO_MONEY))
    assert not intake.set_reach_money(other, currency="CHF", country=None)["questions"]


def test_the_page_can_save_them_with_the_ways_or_alone_and_a_report_waits_until_they_are_known(monkeypatch):
    client, sid, shown = _surveyed(monkeypatch, NO_MONEY)
    assert [q["key"] for q in shown["reach"]["questions"]] == ["money"]
    refused = client.post(f"/intake/{sid}/confirm", json={"commit": False})
    assert refused.status_code == 409 and refused.json()["detail"]["open"] == ["money"]
    assert "country" in refused.json()["detail"]["message"] and "tick" not in refused.json()["detail"]["message"]
    assert client.post(f"/intake/{sid}/reach", json={"country": "Atlantis"}).status_code == 400
    saved = client.post(f"/intake/{sid}/reach", json={"country": "IN", "currency": "INR"})
    assert saved.status_code == 200 and saved.json()["reach"]["money"]["read"] == "Indian rupees (₹), India"
    assert "numbers" in saved.json()                    # the figures come back too, in the currency just chosen
    assert client.post(f"/intake/{sid}/confirm", json={"commit": False}).status_code == 200
    both = client.post(f"/intake/{sid}/reach", json={"ways": TICKED, "country": "GB", "currency": "GBP"})
    assert both.status_code == 200 and both.json()["reach"]["ticked"] and both.json()["reach"]["money"]["country"] == "GB"


def test_the_page_is_given_every_country_and_currency_to_choose_from():
    from fastapi.testclient import TestClient
    import api as api_mod

    choices = TestClient(api_mod.app).get("/intake/choices/money").json()
    countries = {code: (name, currency) for code, name, currency in choices["countries"]}
    assert countries["CA"] == ("Canada", "CAD") and countries["IN"] == ("India", "INR") and len(countries) > 200
    currencies = dict(choices["currencies"])
    assert currencies["CHF"] == "Swiss francs (CHF)" and currencies["CAD"] == "Canadian dollars (CA$)"
    assert set(c for _, c in countries.values()) <= set(currencies)


# --------------------------------------------------------------------------- 2026-12-08, step 4
def test_the_founder_is_shown_where_the_map_found_each_place():
    # Nothing checked that the place the map gave was the one named: a made-up name with a
    # real county behind it could come back as a venue there. No rule can tell; the founder
    # can, so what the map found is said back beside the place they named.
    session = _session()
    intake.read_reach(session, model=Model())

    def finder(name, **kw):
        return {"name": name, "lat": 52.37, "lng": -2.72, "found": "Ludlow Retail Park, Shropshire, UK"}

    intake.place_reach(session, find=finder)
    assert intake.reach_payload(session)["places"] == [
        {"name": "Ludlow", "found": "Ludlow Retail Park, Shropshire, UK"}]
    assert intake._current_reach(session)["spots"] == {"Ludlow": [52.37, -2.72]}


def test_the_finder_says_what_the_map_called_the_place():
    from packs.market_research_next.analysis import service_area

    class Resp:
        status_code = 200

        def json(self):
            return {"places": [{"location": {"latitude": 53.0, "longitude": -2.0}, "types": ["locality"],
                                "formattedAddress": "Marlow Cross, Westshire, UK",
                                "displayName": {"text": "Marlow Cross"}}]}

    class Session:
        def request(self, *args, **kwargs):
            return Resp()

    found = service_area.find("Marlow Cross", country="GB", env={"GOOGLE_MAPS_API_KEY": "k"}, session=Session())
    assert found["found"] == "Marlow Cross, Westshire, UK"
