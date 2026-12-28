"""Checks the scoring maths. If this is wrong, every number in the README is wrong.

The messages below are examples for the code only. They are not the test set.
"""

import pytest

from evals.run import check_message, read_messages, score, wilson

MESSAGES = [
    {
        "id": "a",
        "language": "english",
        "text": "my number is 01712345678",
        "spans": [{"type": "PHONE", "start": 13, "end": 24}],
    },
    {
        "id": "b",
        "language": "english",
        "text": "order 1234567890",
        "spans": [{"type": "NID", "start": 6, "end": 16}],  # on purpose: the detector misses it
    },
    {
        "id": "c",
        "language": "english",
        "text": "the code is 123456789012",  # no personal data, but it looks suspicious
        "spans": [],
    },
]


def test_wilson_matches_a_hand_calculated_interval():
    low, high = wilson(8, 10)

    assert round(low, 3) == 0.490
    assert round(high, 3) == 0.943


def test_wilson_on_no_messages_is_not_a_crash():
    assert wilson(0, 0) == (0.0, 0.0)


def test_a_caught_value_a_miss_and_a_false_alarm_are_counted():
    result = score(MESSAGES)

    assert result["caught_by_type"]["PHONE"] == 1
    assert result["truth"]["PHONE"] == 1

    assert [miss["type"] for miss in result["misses"]] == ["NID"]
    assert [alarm["type"] for alarm in result["false_alarms"]] == ["NUMBER"]


def test_the_language_count_uses_the_label_not_a_guess():
    assert score(MESSAGES)["language_truth"] == {"english": 2}


def test_a_span_outside_the_text_is_refused():
    with pytest.raises(SystemExit, match="outside the text"):
        check_message({"id": "x", "language": "english", "text": "short",
                       "spans": [{"type": "PHONE", "start": 0, "end": 99}]}, "test")


def test_an_unknown_type_is_refused():
    with pytest.raises(SystemExit, match="type must be one of"):
        check_message({"id": "x", "language": "english", "text": "hello",
                       "spans": [{"type": "NAME", "start": 0, "end": 5}]}, "test")


def test_overlapping_spans_are_refused():
    with pytest.raises(SystemExit, match="overlaps"):
        check_message({"id": "x", "language": "english", "text": "0171234567890",
                       "spans": [{"type": "PHONE", "start": 0, "end": 11},
                                 {"type": "NID", "start": 3, "end": 13}]}, "test")


def test_a_repeated_id_is_refused(tmp_path):
    path = tmp_path / "twice.jsonl"
    path.write_text(
        '{"id": "a", "language": "english", "text": "hi", "spans": []}\n'
        '{"id": "a", "language": "english", "text": "ho", "spans": []}\n',
        encoding="utf-8",
    )

    with pytest.raises(SystemExit, match="more than once"):
        read_messages(str(path))
