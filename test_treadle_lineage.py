"""A figure says where it came from (packs/market_research_next/analysis/lineage.py): the
code that made it, the figures it used, and how the founder's words under it were read.
Asked for only by a diagnosis: the figures themselves are the same with or without it."""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from packs.market_research_next import quantity_reader as qr, quantity_set
from packs.market_research_next.analysis import economics, lineage

ROOT = Path(__file__).resolve().parent
SET = ROOT / "tests" / "treadle" / "quantities"


GROOMER = dict(business_model="Mobile dog grooming. We charge £45 per groom.",
               unit_economics="Each groom costs about £9 in shampoo and fuel.",
               fixed_costs="Van lease £320 a month, insurance £95 a month, phone £25 a month.",
               service_capacity="I can do 6 grooms a day, 5 days a week.",
               success_target="£60,000 a year in sales.")
#: The typed reading of GROOMER, each record quoting the answer verbatim: every figure is
#: read from these alone (plan item "one reader per figure").
GROOMER_READ = [
    {"kind": "price", "amount": 45, "currency": "GBP", "per": "groom", "said": "We charge £45 per groom",
     "field": "business_model"},
    {"kind": "unit_cost", "amount": 9, "currency": "GBP", "per": "groom",
     "said": "Each groom costs about £9 in shampoo and fuel", "field": "unit_economics"},
    {"kind": "fixed_cost", "amount": 320, "currency": "GBP", "period": "month", "label": "van lease",
     "said": "Van lease £320 a month", "field": "fixed_costs"},
    {"kind": "fixed_cost", "amount": 95, "currency": "GBP", "period": "month", "label": "insurance",
     "said": "insurance £95 a month", "field": "fixed_costs"},
    {"kind": "fixed_cost", "amount": 25, "currency": "GBP", "period": "month", "label": "phone",
     "said": "phone £25 a month", "field": "fixed_costs"},
    {"kind": "capacity", "amount": 6, "of": "groom", "period": "day", "days_a_week": 5,
     "said": "I can do 6 grooms a day, 5 days a week", "field": "service_capacity"},
    {"kind": "goal_sales", "amount": 60000, "currency": "GBP", "period": "year", "said": "£60,000 a year in sales",
     "field": "success_target"},
]


def _context(quantities=None, **facts: str) -> dict:
    return qr._context(facts, "", GROOMER_READ if quantities is None else quantities)


def _by_key(tree: list[dict]) -> dict[str, dict]:
    return {row["key"]: row for row in tree}


def test_asking_where_figures_came_from_changes_no_figure():
    plain = economics.figures(_context(**GROOMER))["figures"]
    explained = economics.explain(_context(**GROOMER))
    assert plain and [{k: row[k] for k in plain[0]} for row in explained] == plain
    assert not lineage.active()
    # And the figures the report is written from never carry any of it.
    assert all(set(row) == {"key", "label", "value", "unit", "formula", "basis"} for row in plain)


def test_break_even_names_the_code_that_made_it_and_the_figures_it_used():
    row = _by_key(economics.explain(_context(**GROOMER)))["break_even_month"]
    assert row["made_by"]["function"] == "_break_even"
    assert row["made_by"]["file"] == "packs/market_research_next/analysis/economics.py"
    source = (ROOT / row["made_by"]["file"]).read_text().splitlines()
    assert "_figure(" in "".join(source[row["made_by"]["line"] - 3:row["made_by"]["line"] + 1])
    assert set(row["uses"]) == {"fixed_costs_month", "unit_margin"}


def test_a_price_names_the_typed_record_and_the_words_it_quotes():
    # One reader: the price is the typed record, never a pattern run over the words.
    row = _by_key(economics.explain(_context(**GROOMER)))["price"]
    (read,) = row["read"]
    assert read["how"] == "typed" and read["kind"] == "price" and "pattern" not in read
    assert read["field"] == "business_model" and "£45 per groom" in read["text"]
    assert read["read_by"]["function"] == "_price"


def test_each_fixed_cost_line_is_a_reading_of_its_own():
    row = _by_key(economics.explain(_context(**GROOMER)))["fixed_costs_month"]
    assert row["value"] == 440 and len(row["read"]) == 3
    assert {(r["how"], r["kind"]) for r in row["read"]} == {("typed", "fixed_cost")}
    assert {r["field"] for r in row["read"]} == {"fixed_costs"}
    assert sorted(r["value"] for r in row["read"]) == [25, 95, 320]


def test_a_typed_price_names_the_quote_and_the_answer_it_was_read_from():
    case = next(c for c in quantity_set.load(SET / "answer_set.json")["cases"] if c["id"] == "pie-stall")
    kept = quantity_set.load(SET / "readings.json")["readings"][case["id"]]
    row = _by_key(economics.explain(quantity_set.context_of(case, kept)))["price"]
    (read,) = row["read"]
    assert read["how"] == "typed" and read["kind"] == "price"
    assert read["field"] in case["answers"] and read["text"] in case["answers"][read["field"]]


def test_every_figure_of_the_frozen_set_can_be_traced_to_the_founders_words():
    cases = quantity_set.load(SET / "answer_set.json")["cases"]
    kept = quantity_set.load(SET / "readings.json")["readings"]
    seen = 0
    for case in cases:
        tree = _by_key(economics.explain(quantity_set.context_of(case, kept[case["id"]])))
        for key, row in tree.items():
            seen += 1
            assert row["made_by"], (case["id"], key)
            assert row["uses"] or row["read"], f"{case['id']}: {key} names neither a figure nor a reading"
            missing = [k for k in row["uses"] if k not in tree]
            assert not missing, f"{case['id']}: {key} uses {missing}, which the run did not make"
    assert seen > 60


def test_every_figure_in_the_calculator_says_what_it_was_made_from():
    """Read from the source, so a figure added later cannot leave it out."""
    module = ast.parse((ROOT / "packs/market_research_next/analysis/economics.py").read_text())
    calls = [n for n in ast.walk(module) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Name) and n.func.id == "_figure"]
    bare = [n.lineno for n in calls if not {k.arg for k in n.keywords} & {"uses", "read"}]
    # 42 since the figures with no typed kind went (membership, per client, blended mix, starting volume).
    assert len(calls) >= 42 and not bare, f"economics.py lines {bare}: a figure with no uses= and no read="


def test_the_tree_is_printed_down_to_the_words():
    text = economics.explained(_context(**GROOMER), "break_even_month")
    assert "break_even_month = 13" in text and "economics.py" in text and "_break_even" in text
    assert "fixed_costs_month = 440" in text and "by the typed fixed_cost" in text
    assert "by the typed price" in text and "£45 per groom" in text
    assert "pattern" not in text
    json.dumps(economics.explain(_context(**GROOMER)))              # and it is plain data


def test_a_run_keeps_the_figures_it_was_written_from_in_its_own_folder(tmp_path, monkeypatch):
    from packs.market_research_next.research import LocalResearchBackend
    from treadle import run_files

    monkeypatch.setenv("CASTOR_TRANSCRIPT_DIR", str(tmp_path))
    folder = run_files.begin("job-7")
    try:
        given = LocalResearchBackend(lambda **_: {})._inputs("revenue", _context(**GROOMER))
        LocalResearchBackend(lambda **_: {})._inputs("pricing", _context(**GROOMER))    # written once, not per section
    finally:
        run_files.end()
    (line,) = (folder / "figures.jsonl").read_text().splitlines()
    stored = json.loads(line)
    kept = {row["key"]: row for row in stored["figures"]}
    assert stored["plan"]["years"][0]["made_by"]["function"] == "_from_money"
    assert {k: row["value"] for k, row in kept.items()} == {row["key"]: row["value"] for row in given.economics}
    assert kept["break_even_month"]["made_by"]["function"] == "_break_even"
    assert "made_by" not in given.economics[0]                    # the writer is handed the figures alone


def test_outside_a_run_the_writers_inputs_write_nothing(tmp_path, monkeypatch):
    from packs.market_research_next.research import LocalResearchBackend

    monkeypatch.setenv("CASTOR_TRANSCRIPT_DIR", str(tmp_path))
    LocalResearchBackend(lambda **_: {})._inputs("revenue", _context(**GROOMER))
    assert list(tmp_path.iterdir()) == []


def test_a_revenue_row_names_the_function_that_decided_it_and_what_it_read():
    from packs.market_research_next.analysis import revenue_plan

    plain = revenue_plan.plan(_context(**GROOMER))
    explained = revenue_plan.explain(_context(**GROOMER))
    assert plain["years"] and [{k: row[k] for k in made} for row, made in zip(explained["years"], plain["years"])] == plain["years"]
    assert all(row.get("made_by") for row in explained["years"])
    first = explained["years"][0]
    assert first["made_by"]["function"] == "_from_money"            # not _row or _held, which only shape it
    assert first["made_by"]["file"].endswith("analysis/revenue_plan.py")
    read = {r["field"]: r for r in first["read"]}
    assert set(read) == {"success_target", "business_model", "service_capacity"}
    assert all(r["how"] == "typed" for r in read.values())
    assert read["success_target"]["kind"] == "goal_sales" and read["business_model"]["kind"] == "price"


def test_a_plan_with_no_rows_says_why_and_what_was_read():
    from packs.market_research_next.analysis import revenue_plan

    facts = dict(GROOMER, success_target="£900,000 a year in sales.")
    read = GROOMER_READ[:-1] + [dict(GROOMER_READ[-1], amount=900000, said="£900,000 a year in sales")]
    explained = revenue_plan.explain(_context(read, **facts))
    assert explained["years"] == [] and "capacity" in explained["reason"]
    assert {r["what"] for r in explained["read"]} >= {"goal", "price", "capacity"}
