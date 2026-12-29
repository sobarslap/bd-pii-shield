"""The grading must stay blind and the arithmetic must be right, because this
is the test that could talk someone out of masking. If it is wrong in masking's
favour it is worse than useless.

No model is needed: the model is stood in for.
"""

import pytest

from app.llm import ModelReply, ToolCall
from evals.answer_quality import (
    ask_both_ways,
    read_grades,
    read_questions,
    report,
    score_grades,
)


class EchoModel:
    """Answers with whatever it was shown, so a test can see what reached it."""

    name = "echo"
    handles_banglish = True

    def __init__(self):
        self.saw = []

    def reply(self, prompt):
        self.saw.append(prompt)
        return ModelReply(text=f"I saw: {prompt}", tool_call=None)


def test_the_masked_half_never_shows_the_model_a_real_number():
    model = EchoModel()
    with_shield, without_shield = ask_both_ways("My number is 01712345678", model)

    masked_prompt, plain_prompt = model.saw
    assert "01712345678" not in masked_prompt
    assert "[PHONE_1]" in masked_prompt
    # The unmasked half really does send it. That is the comparison.
    assert "01712345678" in plain_prompt
    # The customer-facing answer has the real value put back.
    assert "01712345678" in with_shield
    assert "01712345678" in without_shield


def test_reading_questions_numbers_them_and_ignores_comments(tmp_path):
    path = tmp_path / "q.txt"
    path.write_text("# a note\n\nFirst?\nSecond?\n", encoding="utf-8")
    assert read_questions(str(path)) == [("q-001", "First?"), ("q-002", "Second?")]


def test_an_empty_question_file_is_refused(tmp_path):
    path = tmp_path / "q.txt"
    path.write_text("# only a comment\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        read_questions(str(path))


def test_grades_are_read_and_lowercased(tmp_path):
    path = tmp_path / "g.txt"
    path.write_text("q-001 A\nq-002 same\n# note\n", encoding="utf-8")
    assert read_grades(str(path)) == {"q-001": "a", "q-002": "same"}


@pytest.mark.parametrize("line", ["q-001", "q-001 maybe", "q-001 a b"])
def test_a_grade_that_is_not_a_b_or_same_is_refused(tmp_path, line):
    path = tmp_path / "g.txt"
    path.write_text(line + "\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        read_grades(str(path))


def test_the_winner_is_decided_by_the_key_not_by_the_letter():
    """A is the masked answer for one question and the plain answer for the
    next. Reading the letter alone would get both backwards half the time."""
    key = [{"id": "q-001", "shielded": "a"}, {"id": "q-002", "shielded": "b"}]
    result = score_grades({"q-001": "a", "q-002": "a"}, key)
    assert result["shielded_won"] == 1
    assert result["plain_won"] == 1


def test_same_counts_as_a_tie_not_a_win():
    key = [{"id": "q-001", "shielded": "a"}]
    result = score_grades({"q-001": "same"}, key)
    assert (result["shielded_won"], result["plain_won"], result["tied"]) == (0, 0, 1)


def test_an_ungraded_question_is_reported_not_counted():
    key = [{"id": "q-001", "shielded": "a"}, {"id": "q-002", "shielded": "a"}]
    result = score_grades({"q-001": "a"}, key)
    assert result["ungraded"] == ["q-002"]
    assert result["graded"] == 1


def test_the_report_says_plainly_when_masking_made_things_worse():
    key = [{"id": f"q-{n:03d}", "shielded": "a"} for n in range(1, 21)]
    grades = {row["id"]: "b" for row in key}  # plain won every time
    text = report(score_grades(grades, key))
    assert "worse" in text


def test_the_report_does_not_claim_a_winner_from_a_coin_toss():
    key = [{"id": "q-001", "shielded": "a"}, {"id": "q-002", "shielded": "a"}]
    text = report(score_grades({"q-001": "a", "q-002": "b"}, key))
    assert "does not show a difference" in text


def test_the_report_survives_everything_being_a_tie():
    key = [{"id": "q-001", "shielded": "a"}]
    text = report(score_grades({"q-001": "same"}, key))
    assert "nothing to separate them" in text


class ActingModel:
    """Acts and says nothing, which is what both real models actually do."""

    name = "acting"
    handles_banglish = True

    def reply(self, prompt):
        token = "[PHONE_1]" if "[PHONE_1]" in prompt else "01712345678"
        return ModelReply(text="", tool_call=ToolCall("update_phone", {"new_phone": token}))


def test_an_action_with_no_words_still_gives_something_to_grade():
    """Both models write nothing when they act. Taking the raw text left five
    of fifty rows blank at both ends, and those are the rows worth grading."""
    with_shield, without_shield = ask_both_ways("Change my number to 01712345678", ActingModel())

    assert with_shield.strip() and without_shield.strip()
    assert "update_phone" in with_shield
    # The masked side had a token; it is restored for the reader, so the two
    # sides can be compared on equal terms.
    assert "01712345678" in with_shield
    assert "[PHONE_1]" not in with_shield


def test_a_model_that_says_nothing_and_does_nothing_is_labelled_not_blank():
    class SilentModel:
        name = "silent"
        handles_banglish = True

        def reply(self, prompt):
            return ModelReply(text="   ", tool_call=None)

    with_shield, _ = ask_both_ways("What are your hours?", SilentModel())
    assert with_shield == "[no answer at all]"


def test_a_token_the_model_invented_cannot_give_away_which_side_is_masked():
    """Found in the first real run: 13 of 50 pairs showed a bare token.

    The model writes [PHONE_1] even when it was shown the real number, because
    the system prompt teaches the shape. restore() leaves it, having nothing to
    swap in. A grader reads that as "this is the masked side" and is often
    wrong. Both answers get the same treatment, so neither is identifiable.
    """

    class InventingModel:
        name = "inventing"
        handles_banglish = True

        def reply(self, prompt):
            return ModelReply(text="Please confirm [PHONE_2] and [AMOUNT_1].", tool_call=None)

    with_shield, without_shield = ask_both_ways("My card 4539578763621486 failed", InventingModel())
    for answer in (with_shield, without_shield):
        assert "[PHONE_2]" not in answer
        assert "[AMOUNT_1]" not in answer
        assert answer.count("[a placeholder the model made up]") == 2


def test_a_real_value_restored_into_the_answer_is_left_alone():
    """The guard must not eat the thing the shield exists to put back."""

    class EchoingModel:
        name = "echoing"
        handles_banglish = True

        def reply(self, prompt):
            return ModelReply(text=f"Your number {prompt.split()[-1]} is noted.", tool_call=None)

    with_shield, _ = ask_both_ways("Update me to 01712345678", EchoingModel())
    assert "01712345678" in with_shield
    assert "placeholder" not in with_shield
