"""The comparison must be fair, so these check the parts that decide fairness:
the type mapping, the Bangladeshi phone patterns, and that Presidio's findings
are scored by exactly the same code as ours.

Nothing here needs Presidio or the spaCy model installed. The engine is stood
in for, so these run on any machine and in GitHub Actions.
"""

import re

import pytest

from evals.compare_presidio import (
    AS_OURS,
    BD_PHONE_PATTERNS,
    LOOK_FOR,
    Found,
    headline,
    presidio_finder,
    report,
)
from evals.run import score


class FakeResult:
    def __init__(self, entity_type, start, end):
        self.entity_type = entity_type
        self.start = start
        self.end = end


class FakeEngine:
    """Stands in for Presidio. Records what it was asked for."""

    def __init__(self, results=()):
        self.results = list(results)
        self.asked_for = None

    def analyze(self, text, entities, language):
        self.asked_for = entities
        return self.results


def test_presidio_names_become_our_names():
    engine = FakeEngine([FakeResult("PHONE_NUMBER", 0, 11)])
    found = presidio_finder(engine)("01712345678 is mine")
    assert found == [Found(type="PHONE", start=0, end=11, value="01712345678")]


def test_a_name_we_do_not_know_is_kept_not_dropped():
    """Silently dropping it would hide a false alarm and flatter Presidio."""
    engine = FakeEngine([FakeResult("US_DRIVER_LICENSE", 0, 5)])
    found = presidio_finder(engine)("ABC12 something")
    assert found[0].type == "US_DRIVER_LICENSE"


def test_presidio_is_only_asked_for_types_we_also_look_for():
    """Marking it down for finding names we never look for would rig the result."""
    engine = FakeEngine()
    presidio_finder(engine)("anything")
    assert engine.asked_for == LOOK_FOR
    assert "PERSON" not in engine.asked_for
    assert "DATE_TIME" not in engine.asked_for
    assert "LOCATION" not in engine.asked_for


def test_every_mapped_type_is_one_the_scorer_knows():
    from evals.run import LABEL_TYPES

    assert set(AS_OURS.values()) <= LABEL_TYPES


def test_presidio_findings_are_scored_by_the_same_code_as_ours():
    messages = [{
        "id": "m1", "language": "english", "text": "call 01712345678 now",
        "spans": [{"type": "PHONE", "start": 5, "end": 16}],
    }]
    engine = FakeEngine([FakeResult("PHONE_NUMBER", 5, 16)])
    result = score(messages, presidio_finder(engine))
    assert result["caught_at_all"]["PHONE"] == 1
    assert result["misses"] == []


def test_a_miss_by_presidio_is_counted_as_a_miss():
    messages = [{
        "id": "m1", "language": "banglish", "text": "amar number 01712345678",
        "spans": [{"type": "PHONE", "start": 12, "end": 23}],
    }]
    result = score(messages, presidio_finder(FakeEngine()))
    assert result["caught_at_all"]["PHONE"] == 0
    assert len(result["misses"]) == 1


@pytest.mark.parametrize(
    "number",
    [
        "01712345678",
        "01812-345678",
        "+8801912345678",
        "8801612345678",
        "01345678901",
    ],
)
def test_the_bangladesh_pattern_finds_latin_digit_numbers(number):
    pattern = re.compile(BD_PHONE_PATTERNS[0][0])
    assert pattern.search(number), number


def test_the_bangladesh_pattern_finds_bangla_digit_numbers():
    """Given to Presidio too, so no part of the gap is a handicap we imposed."""
    pattern = re.compile(BD_PHONE_PATTERNS[1][0])
    assert pattern.search("আমার নম্বর ০১৭১২৩৪৫৬৭৮")


def test_the_bangladesh_pattern_leaves_a_short_number_alone():
    pattern = re.compile(BD_PHONE_PATTERNS[0][0])
    assert not pattern.search("call 0171234")


def test_headline_counts_what_it_says_it_counts():
    messages = [{
        "id": "m1", "language": "english", "text": "call 01712345678 now",
        "spans": [{"type": "PHONE", "start": 5, "end": 16}],
    }]
    engine = FakeEngine([FakeResult("PHONE_NUMBER", 5, 16)])
    h = headline(score(messages, presidio_finder(engine)))
    assert h == {
        "hidden": 1, "total": 1, "recall": 1.0, "low": h["low"], "high": h["high"],
        "precision": 1.0, "misses": 0, "false_alarms": 0,
    }


def test_the_report_names_all_three_systems_and_admits_the_mismatch():
    messages = [{
        "id": "m1", "language": "english", "text": "call 01712345678 now",
        "spans": [{"type": "PHONE", "start": 5, "end": 16}],
    }]
    results = {
        "ours": score(messages),
        "presidio": score(messages, presidio_finder(FakeEngine())),
        "presidio + BD phone": score(messages, presidio_finder(FakeEngine())),
    }
    text = report(results, len(messages))
    assert "ours" in text and "presidio + BD phone" in text
    assert "not marked" in text  # it says Presidio was not marked down unfairly
