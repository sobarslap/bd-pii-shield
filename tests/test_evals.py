"""Checks the scoring maths. If this is wrong, every number in the README is wrong.

The messages below are examples for the code only. They are not the test set.
"""

import json
import sys

import pytest

from evals.run import LABEL_TYPES, check_message, lines_of, read_messages, score, wilson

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
    """ROUTING, not NAME: NAME became a real type when the detector started
    finding names. A routing number is the type this project deliberately does
    not have, so it is the honest stand-in for one the scorer cannot read."""
    with pytest.raises(SystemExit, match="type must be one of"):
        check_message({"id": "x", "language": "english", "text": "hello",
                       "spans": [{"type": "ROUTING", "start": 0, "end": 5}]}, "test")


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


# --- evals/sealed_test.py --------------------------------------------------


SEALED = {
    "id": "secret-id-9",
    "language": "english",
    "text": "my supersecretvalue is ZZTOP00042 here",
    "spans": [{"type": "PASSPORT", "start": 23, "end": 33}],
}


def test_it_refuses_a_test_set_kept_inside_the_project():
    """A sealed set in here is one `git add -A` from being development data."""
    from evals.sealed_test import PROJECT, refuse_if_inside

    with pytest.raises(SystemExit) as stopped:
        refuse_if_inside(PROJECT / "evals" / "data" / "claude_labelled.jsonl")

    assert "inside the project" in str(stopped.value)


def test_it_accepts_a_path_outside_the_project(tmp_path):
    from evals.sealed_test import refuse_if_inside

    refuse_if_inside(tmp_path / "final.jsonl")  # must not raise


def test_the_summary_never_prints_a_message_a_value_or_an_id():
    """The whole point. A score has to be readable over a shoulder, or
    pasteable into a README, without burning the set it came from."""
    from evals.run import score
    from evals.sealed_test import summarise

    printed = "\n".join(summarise(score([SEALED])))

    for secret in ("supersecretvalue", "ZZTOP00042", "secret-id-9", "here"):
        assert secret not in printed, secret


def test_the_summary_still_says_what_failed_in_numbers():
    from evals.run import score
    from evals.sealed_test import summarise

    printed = "\n".join(summarise(score([SEALED])))

    assert "Missed values: 1" in printed
    assert "PASSPORT" in printed


def test_the_run_log_records_a_score_without_the_data(tmp_path, monkeypatch):
    """Tracked by git on purpose, so it can hold no message text at all."""
    import evals.sealed_test as sealed
    from evals.run import score

    log = tmp_path / "sealed_runs.md"
    monkeypatch.setattr(sealed, "LOG", log)
    monkeypatch.setattr(sealed, "PROJECT", tmp_path)

    sealed.log_run("abc123def456", tmp_path / "final.jsonl", score([SEALED]), 1)
    written = log.read_text(encoding="utf-8")

    assert "abc123def456" in written
    for secret in ("supersecretvalue", "ZZTOP00042", "secret-id-9"):
        assert secret not in written, secret


def test_scoring_the_same_set_twice_is_counted(tmp_path, monkeypatch):
    """Score, fix, rescore is tuning on the test set by a slower route. It
    cannot be prevented from here, so it is made visible instead."""
    import evals.sealed_test as sealed
    from evals.run import score

    log = tmp_path / "sealed_runs.md"
    monkeypatch.setattr(sealed, "LOG", log)
    monkeypatch.setattr(sealed, "PROJECT", tmp_path)

    assert sealed.previous_runs("abc123def456") == 0
    sealed.log_run("abc123def456", tmp_path / "f.jsonl", score([SEALED]), 1)
    assert sealed.previous_runs("abc123def456") == 1
    sealed.log_run("abc123def456", tmp_path / "f.jsonl", score([SEALED]), 2)
    assert sealed.previous_runs("abc123def456") == 2
    # A different set is counted separately.
    assert sealed.previous_runs("999999999999") == 0


def test_the_fingerprint_changes_when_the_set_changes(tmp_path):
    from evals.sealed_test import fingerprint

    one = tmp_path / "a.jsonl"
    one.write_text('{"id": "t-1"}\n', encoding="utf-8")
    same = fingerprint(one)
    one.write_text('{"id": "t-2"}\n', encoding="utf-8")

    assert fingerprint(one) != same


def test_failures_are_written_beside_the_set_not_into_the_project(tmp_path):
    from evals.run import score
    from evals.sealed_test import PROJECT, write_failures

    out = write_failures(tmp_path / "final.jsonl", score([SEALED]))

    assert out.parent == tmp_path
    assert PROJECT not in out.parents
    assert "ZZTOP00042" in out.read_text(encoding="utf-8")


# --- the second annotator's file -------------------------------------------
# Three judgement calls are made when converting it. Each is tested, because a
# silent change to any of them would quietly move a published number.

def _pair(their_text, their_pii, our_text=None, language="english"):
    """One message as each side wrote it, ready for convert()."""
    return (
        {1: {"id": 1, "text": their_text, "pii": their_pii, "hard_negatives": []}},
        {1: {"id": "dev-001", "language": language, "text": our_text or their_text,
             "spans": []}},
    )


def test_their_type_names_become_ours():
    from evals.data.build_second_annotator import convert

    theirs, mine = _pair(
        "bank 2051 0099 8876 21 ar otp 882211",
        [{"start": 5, "end": 22, "text": "2051 0099 8876 21", "type": "ACCOUNT"},
         {"start": 30, "end": 36, "text": "882211", "type": "OTP_PIN"}],
    )
    rows, _, _ = convert(theirs, mine)

    assert [s["type"] for s in rows[0]["spans"]] == ["BANK", "OTP"]


def test_a_routing_span_is_excluded_and_counted_not_dropped_quietly():
    from evals.data.build_second_annotator import convert

    theirs, mine = _pair(
        "routing number 090260325 ta thik ki na",
        [{"start": 15, "end": 24, "text": "090260325", "type": "ROUTING"}],
    )
    rows, _, excluded = convert(theirs, mine)

    assert rows[0]["spans"] == []
    assert excluded["ROUTING"] == 1  # counted, so the script can report it


def test_a_message_they_rewrote_is_dropped_whole():
    from evals.data.build_second_annotator import convert

    theirs, mine = _pair(
        "agent number 01544-221109 vul dilam",
        [{"start": 13, "end": 25, "text": "01544-221109", "type": "PHONE"}],
        our_text="agent number 01544-props221 vul dilam",
    )
    rows, dropped, _ = convert(theirs, mine)

    assert rows == []
    assert dropped and dropped[0][0] == 1


def test_leading_space_is_not_a_rewrite_and_offsets_still_land():
    """Their copy of message 77 gained a leading space. That is not a change to
    the message, but it shifts every offset, so spans are found by value."""
    from evals.data.build_second_annotator import convert

    theirs, mine = _pair(
        " call 01712345678 please",
        [{"start": 6, "end": 17, "text": "01712345678", "type": "PHONE"}],
        our_text="call 01712345678 please",
    )
    rows, dropped, _ = convert(theirs, mine)

    assert dropped == []
    span = rows[0]["spans"][0]
    assert rows[0]["text"][span["start"]:span["end"]] == "01712345678"


def test_a_value_that_appears_twice_stops_the_build():
    from evals.data.build_second_annotator import convert

    theirs, mine = _pair(
        "01712345678 ar 01712345678 duita",
        [{"start": 0, "end": 11, "text": "01712345678", "type": "PHONE"}],
    )
    with pytest.raises(SystemExit):
        convert(theirs, mine)


def test_a_second_annotator_file_can_be_converted_without_touching_the_first(tmp_path, monkeypatch):
    """The converter now serves two annotators. Writing to the default output
    when a path was given would silently overwrite annotator 2's scored file.
    """
    import evals.data.build_second_annotator as build

    source = tmp_path / "in.jsonl"
    source.write_text(json.dumps({
        "id": 1, "text": "tk pathaisi 01712345678 e", "pii": [
            {"start": 12, "end": 23, "text": "01712345678", "type": "PHONE"}
        ],
    }) + "\n", "utf-8")
    mine = tmp_path / "mine.jsonl"
    mine.write_text(json.dumps({
        "id": "dev-001", "language": "banglish",
        "text": "tk pathaisi 01712345678 e", "spans": [],
    }) + "\n", "utf-8")
    out = tmp_path / "out.jsonl"

    monkeypatch.setattr(build, "MINE", mine)
    monkeypatch.setattr(build, "OUT", tmp_path / "must_not_be_written.jsonl")
    monkeypatch.setattr(sys, "argv", ["build", str(source), str(out)])
    build.main()

    assert json.loads(out.read_text("utf-8"))["spans"][0]["type"] == "PHONE"
    assert not (tmp_path / "must_not_be_written.jsonl").exists()


def test_the_converter_refuses_a_half_given_pair_of_paths(monkeypatch):
    import evals.data.build_second_annotator as build

    monkeypatch.setattr(sys, "argv", ["build", "only-one.jsonl"])
    with pytest.raises(SystemExit):
        build.main()


def test_the_names_builder_puts_each_name_at_its_real_offset(tmp_path, monkeypatch):
    """Offsets are resolved by searching the message, so a wrong value cannot
    quietly land on the wrong characters: it fails instead."""
    import evals.data.build_names_ceiling as build

    source = tmp_path / "blind.jsonl"
    source.write_text(
        json.dumps({"id": "dev-001", "language": "banglish",
                    "text": "nid te naam Md Karim Hossain kintu", "spans": []}) + "\n",
        encoding="utf-8",
    )
    out = tmp_path / "names.jsonl"
    monkeypatch.setattr(build, "SOURCE", source)
    monkeypatch.setattr(build, "OUT", out)
    monkeypatch.setattr(build, "NAMES", [("dev-001", "Md Karim Hossain")])

    build.main()

    row = json.loads(out.read_text(encoding="utf-8"))
    span = row["spans"][0]
    assert span["type"] == "NAME"
    assert row["text"][span["start"] : span["end"]] == "Md Karim Hossain"


def test_the_names_builder_refuses_a_value_that_is_not_in_the_message(tmp_path, monkeypatch):
    import evals.data.build_names_ceiling as build

    source = tmp_path / "blind.jsonl"
    source.write_text(
        json.dumps({"id": "dev-001", "language": "banglish", "text": "no name here",
                    "spans": []}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(build, "SOURCE", source)
    monkeypatch.setattr(build, "OUT", tmp_path / "names.jsonl")
    monkeypatch.setattr(build, "NAMES", [("dev-001", "Md Karim Hossain")])

    with pytest.raises(SystemExit, match="expected exactly 1"):
        build.main()


def test_the_names_builder_refuses_an_id_the_source_does_not_hold(tmp_path, monkeypatch):
    import evals.data.build_names_ceiling as build

    source = tmp_path / "blind.jsonl"
    source.write_text(
        json.dumps({"id": "dev-001", "language": "banglish", "text": "hello",
                    "spans": []}) + "\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(build, "SOURCE", source)
    monkeypatch.setattr(build, "OUT", tmp_path / "names.jsonl")
    monkeypatch.setattr(build, "NAMES", [("dev-999", "Karim")])

    with pytest.raises(SystemExit, match="not in"):
        build.main()


def test_the_scorer_knows_the_name_type():
    """NAME became a real label type when the detector started finding names.
    Without this the names ceiling file cannot be scored at all."""
    assert "NAME" in LABEL_TYPES
