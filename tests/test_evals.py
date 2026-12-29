"""Checks the scoring maths. If this is wrong, every number in the README is wrong.

The messages below are examples for the code only. They are not the test set.
"""

import pytest

from evals.run import check_message, lines_of, read_messages, score, wilson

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


# --- files the person has to make themselves -------------------------------


def test_a_missing_file_names_the_step_that_makes_it(tmp_path):
    """Three scripts took a path on the command line and answered a missing
    file with a pathlib traceback. Every one of those files is something the
    person produces at an earlier step, so the message has to say which."""
    with pytest.raises(SystemExit) as stopped:
        lines_of(str(tmp_path / "nope.jsonl"), "Run the thing that makes it.")

    said = str(stopped.value)
    assert "does not exist yet" in said
    assert "Run the thing that makes it." in said


def test_read_messages_points_at_the_labeller(tmp_path):
    with pytest.raises(SystemExit) as stopped:
        read_messages(str(tmp_path / "dev.jsonl"))

    assert "label.py" in str(stopped.value)


def test_a_file_that_exists_is_read_normally(tmp_path):
    path = tmp_path / "there.txt"
    path.write_text("one\ntwo\n", encoding="utf-8")

    assert lines_of(str(path), "unused") == ["one", "two"]


def test_an_unreadable_file_is_not_silently_treated_as_missing(tmp_path):
    """Only FileNotFoundError is turned into advice. A directory, or a file
    that cannot be decoded, is a different problem and must not be reported
    as "you have not made this yet"."""
    folder = tmp_path / "a_folder"
    folder.mkdir()

    with pytest.raises(OSError):
        lines_of(str(folder), "unused")


# --- evals/check_labels.py -------------------------------------------------


def test_the_scan_reads_bangla_numerals_as_digits():
    """A long number written in Bangla script must not slip past the scan
    just because it is not ASCII."""
    from evals.check_labels import to_ascii_digits

    assert to_ascii_digits("নম্বর ০১৯১১২২৩৩৪৪ এই") == "নম্বর 01911223344 এই"


def test_the_scan_finds_a_value_hiding_in_a_message_labelled_empty(capsys):
    """The point of the check: if the labeller walked past something, say so."""
    from evals.check_labels import scan

    missed = scan([{"id": "x-1", "text": "amar nid 1992765443321 ta dekhen"}])

    assert missed == 1
    assert "1992765443321" in capsys.readouterr().out


def test_the_scan_is_quiet_when_there_is_nothing_to_find(capsys):
    from evals.check_labels import scan

    missed = scan([{"id": "x-1", "text": "2000 tk cash out e 37 tk charge keno"}])

    assert missed == 0
    assert "none to miss" in capsys.readouterr().out


def test_the_scan_counts_a_bangla_digit_number_it_would_otherwise_miss(capsys):
    from evals.check_labels import scan

    assert scan([{"id": "x-1", "text": "টাকা পাঠিয়েছি ০১৯১১২২৩৩৪৪ এই নম্বরে"}]) == 1
    assert "01911223344" in capsys.readouterr().out


def test_a_missing_file_says_how_to_build_it():
    from evals.check_labels import main

    with pytest.raises(SystemExit) as stopped:
        main("evals/data/not_here.jsonl")

    assert "build_claude_labels.py" in str(stopped.value)
