"""The labelling tool decides what the scores are made of, so a fault here
quietly corrupts every number that follows.

Two things matter most and are tested hardest: the offsets it writes, and that
its suggestions do not come from the detector being measured.
"""

import json

import pytest

from evals.label import (
    KEYS,
    ask,
    candidates,
    label_one,
    main,
    overlaps,
    read_raw,
    show,
    write_starter,
)
from evals.run import LABEL_TYPES, read_messages


def answers(*keys):
    """Replays keystrokes in order, so a test can drive the asking."""
    queue = list(keys)
    return lambda: queue.pop(0)


def nothing_extra():
    return ""


# --- what it offers you -----------------------------------------------------


def test_it_offers_a_plain_phone_number():
    assert candidates("call me on 01712345678 today") == [(11, 22)]


def test_it_offers_a_number_written_with_dashes():
    text = "amar number 01712-345678 ta"
    [(start, end)] = candidates(text)
    assert text[start:end] == "01712-345678"


def test_it_offers_bangla_digits():
    text = "আমার নম্বর ০১৭১২৩৪৫৬৭৮"
    [(start, end)] = candidates(text)
    assert text[start:end] == "০১৭১২৩৪৫৬৭৮"


def test_it_offers_an_email():
    text = "send it to rahim.test@example.com please"
    [(start, end)] = candidates(text)
    assert text[start:end] == "rahim.test@example.com"


def test_it_offers_a_passport_shape():
    text = "passport BR1234567 ache"
    assert [text[a:b] for a, b in candidates(text)] == ["BR1234567"]


def test_it_leaves_a_short_number_alone():
    assert candidates("reference 44556 was given") == []


def test_it_does_not_swallow_the_punctuation_after_a_number():
    text = "my number is 01712345678."
    [(start, end)] = candidates(text)
    assert text[start:end] == "01712345678"


def test_it_offers_both_numbers_when_there_are_two():
    text = "old 01712345678 new 01812345678"
    assert len(candidates(text)) == 2


def test_the_suggester_does_not_use_the_detector():
    """The point of the whole design. If app/detect.py chose what you were
    asked about, anything it cannot see could never be labelled, so it could
    never be counted as a miss, and recall would be 100% by construction.

    This string is one the detector deliberately ignores: ten digits next to
    the word order. The labeller must still offer it, so a human can decide.
    """
    from app.detect import detect

    text = "order 9876543210 kothay"
    assert detect(text) == []
    assert [text[a:b] for a, b in candidates(text)] == ["9876543210"]


# --- what it writes ---------------------------------------------------------


def test_the_offsets_point_at_the_value_and_nothing_else():
    text = "Amar notun number 01712-345678, update kore den."
    message = label_one(text, answers("p"), answers("1"), nothing_extra)
    [span] = message["spans"]
    assert text[span["start"] : span["end"]] == "01712-345678"
    assert span["type"] == "PHONE"
    assert message["language"] == "banglish"


def test_saying_not_personal_records_no_span():
    """How a false alarm becomes measurable: the number is there and labelled
    as harmless, so the detector hiding it counts against it."""
    message = label_one("order 9876543210 kothay", answers("x"), answers("1"), nothing_extra)
    assert message["spans"] == []


def test_a_value_the_suggester_missed_can_be_added_by_hand():
    text = "ticket raised by staff, ref QQ-11-2222-33 ok"
    typed = iter(["QQ-11-2222-33", ""])
    message = label_one(text, answers("x", "n"), answers("3"), lambda: next(typed))
    [span] = message["spans"]
    assert text[span["start"] : span["end"]] == "QQ-11-2222-33"
    assert span["type"] == "NID"


def test_typing_something_not_in_the_message_is_refused_not_saved(capsys):
    text = "call 01712345678"
    typed = iter(["01999999999", ""])
    message = label_one(text, answers("p"), answers("3"), lambda: next(typed))
    assert len(message["spans"]) == 1  # only the real one
    assert "not in the message" in capsys.readouterr().out


def test_spans_come_out_in_order():
    text = "old 01712345678 new 01812345678"
    message = label_one(text, answers("p", "p"), answers("3"), nothing_extra)
    starts = [span["start"] for span in message["spans"]]
    assert starts == sorted(starts)


def test_overlapping_spans_are_refused():
    """evals/run.py rejects a file with overlapping spans, so they must never
    be written in the first place."""
    assert overlaps([{"start": 5, "end": 10}], 8, 12)
    assert not overlaps([{"start": 5, "end": 10}], 10, 15)


def test_every_key_maps_to_a_type_the_scorer_knows():
    assert set(KEYS.values()) == LABEL_TYPES


def test_the_highlight_shows_the_value_in_place():
    assert show("call 01712345678 now", 5, 16) == "call >>>01712345678<<< now"


# --- the file it produces ---------------------------------------------------


def test_reading_raw_skips_blanks_and_comments(tmp_path):
    path = tmp_path / "raw.txt"
    path.write_text("# note\n\nFirst message\nSecond message\n", encoding="utf-8")
    assert read_raw(str(path)) == ["First message", "Second message"]


def test_an_empty_raw_file_is_refused(tmp_path):
    path = tmp_path / "raw.txt"
    path.write_text("\n# nothing\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        read_raw(str(path))


def test_the_file_it_writes_passes_the_scorer(tmp_path, monkeypatch):
    raw = tmp_path / "raw.txt"
    raw.write_text("call 01712345678 now\norder 9876543210 kothay\n", encoding="utf-8")
    out = tmp_path / "dev.jsonl"

    replies = iter(["3", "p", "", "3", "x", ""])
    monkeypatch.setattr("builtins.input", lambda *_: next(replies))
    main(str(raw), str(out))

    messages = read_messages(str(out))  # raises SystemExit if malformed
    assert [m["id"] for m in messages] == ["dev-001", "dev-002"]
    assert messages[0]["spans"][0]["type"] == "PHONE"
    assert messages[1]["spans"] == []


def test_stopping_and_starting_again_does_not_relabel_or_lose_work(tmp_path, monkeypatch):
    raw = tmp_path / "raw.txt"
    raw.write_text("call 01712345678 now\norder 9876543210 kothay\n", encoding="utf-8")
    out = tmp_path / "dev.jsonl"

    first = iter(["3", "p", "", KeyboardInterrupt])

    def stop_after_one(*_):
        value = next(first)
        if value is KeyboardInterrupt:
            raise KeyboardInterrupt
        return value

    monkeypatch.setattr("builtins.input", stop_after_one)
    main(str(raw), str(out))
    assert len(out.read_text(encoding="utf-8").splitlines()) == 1

    second = iter(["3", "x", ""])
    monkeypatch.setattr("builtins.input", lambda *_: next(second))
    main(str(raw), str(out))

    lines = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    assert [m["id"] for m in lines] == ["dev-001", "dev-002"]


def test_a_hand_typed_value_replaces_the_half_right_guess(capsys):
    """The suggester offered "99-1234" out of "AB-99-1234". Refusing the
    human's correction would leave the machine's partial span in the file."""
    text = "amar NID ta AB-99-1234 like this"
    typed = iter(["AB-99-1234", ""])
    message = label_one(text, answers("x", "n"), answers("3"), lambda: next(typed))

    [span] = message["spans"]
    assert text[span["start"] : span["end"]] == "AB-99-1234"
    assert span["type"] == "NID"


def test_replacing_a_span_says_so(capsys):
    text = "amar NID ta AB-99-1234 like this"
    typed = iter(["AB-99-1234", ""])
    label_one(text, answers("n", "n"), answers("3"), lambda: next(typed))
    assert "replacing the NID" in capsys.readouterr().out


# --- the first command a new person runs -----------------------------------


def test_a_missing_raw_file_explains_itself(tmp_path):
    """It used to raise FileNotFoundError from inside pathlib. The first
    command anyone runs should not answer with a traceback."""
    with pytest.raises(SystemExit) as stopped:
        read_raw(str(tmp_path / "raw.txt"))

    said = str(stopped.value)
    assert "does not exist yet" in said
    assert "--new" in said
    assert "Traceback" not in said


def test_a_raw_file_with_only_notes_says_so(tmp_path):
    raw = tmp_path / "raw.txt"
    raw.write_text("# a note\n\n   \n", encoding="utf-8")

    with pytest.raises(SystemExit) as stopped:
        read_raw(str(raw))

    assert "no messages in it yet" in str(stopped.value)


def test_the_starter_file_has_no_live_messages_in_it(tmp_path):
    """The examples in the template are Claude's. Live, they would become
    dev-001 and dev-002 and put Claude's writing into a measured set."""
    raw = tmp_path / "raw.txt"
    write_starter(str(raw))

    with pytest.raises(SystemExit) as stopped:
        read_raw(str(raw))
    assert "no messages in it yet" in str(stopped.value)


def test_the_starter_warns_against_real_data(tmp_path):
    raw = tmp_path / "raw.txt"
    write_starter(str(raw))

    assert "INVENTED DATA ONLY" in raw.read_text(encoding="utf-8")


def test_the_starter_never_overwrites_work_already_done(tmp_path):
    raw = tmp_path / "raw.txt"
    raw.write_text("amar number lagbe\n", encoding="utf-8")

    with pytest.raises(SystemExit) as stopped:
        write_starter(str(raw))

    assert "Not touching it" in str(stopped.value)
    assert raw.read_text(encoding="utf-8") == "amar number lagbe\n"


# --- answers that arrive with extra words on them --------------------------


def replies(*lines):
    queue = list(lines)
    return lambda _prompt="": queue.pop(0)


PASTED = [
    ("1    banglish", "1"),
    ("p    phone  (01712-445566)", "p"),
    ("  X  ", "x"),
    ("2 bangla", "2"),
]


@pytest.mark.parametrize(("typed", "meant"), PASTED)
def test_a_pasted_answer_still_counts(monkeypatch, typed, meant):
    """People paste a crib sheet line, not a single character. Being told off
    for that 200 times would be the tool's fault."""
    monkeypatch.setattr("builtins.input", replies(typed))

    assert ask("? ", {"1", "2", "p", "x"}) == meant


def test_a_wrong_word_is_still_refused(monkeypatch, capsys):
    """Taking the first word must not become taking the first letter:
    "pizza" is not "p"."""
    monkeypatch.setattr("builtins.input", replies("pizza", "p"))

    assert ask("? ", {"p", "x"}) == "p"
    assert "please answer one of" in capsys.readouterr().out


def test_an_empty_line_asks_again(monkeypatch):
    monkeypatch.setattr("builtins.input", replies("", "   ", "x"))

    assert ask("? ", {"p", "x"}) == "x"


def test_a_typed_value_keeps_its_spaces(monkeypatch):
    """The "anything missed?" answer is a real value, read whole. If it went
    through ask() it would be cut at the first space and "AB 99 1234" would
    become "AB". The suggester only offers "99 1234" here, so the human has
    to type the rest, and the correction has to survive being typed."""
    text = "passport AB 99 1234 lagbe"
    assert [text[a:b] for a, b in candidates(text)] == ["99 1234"]

    monkeypatch.setattr(
        "builtins.input",
        replies("1", "x", "AB 99 1234", "s", ""),
    )

    labelled = label_one(text)

    assert len(labelled["spans"]) == 1
    only = labelled["spans"][0]
    assert only["type"] == "PASSPORT"
    assert text[only["start"]:only["end"]] == "AB 99 1234"
