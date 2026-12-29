"""Does hiding the data make the AI's answers worse?

    python evals/answer_quality.py ask evals/data/questions.txt qwen2.5:3b
    python evals/answer_quality.py score evals/results/grades.txt

The worry this answers is a fair one. If the model only ever sees [PHONE_1], it
may give vaguer or clumsier answers than a model that sees the real number. If
it does, masking has a cost, and the cost should be known rather than assumed
away.

`ask` puts every question to the model twice: once masked, once as written. It
writes the two answers side by side as A and B, in an order decided by a coin
toss and recorded only in a separate key file. You grade the sheet without
knowing which is which, because knowing would bend the grades.

`score` joins your grades to the key and reports who won, with a 95% range.

The unmasked half really does send the raw question to the model. That is the
point of the comparison. Use invented data only, and keep the model local.

The grades file is one line per question:

    q-001 a      A is better
    q-002 b      B is better
    q-003 same   no real difference
"""

import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.llm import ModelUnavailable, OllamaModel  # noqa: E402
from app.mask import mask, restore  # noqa: E402
from app.vault import MemoryVault  # noqa: E402
from evals.run import lines_of, share, wilson  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"
SHEET = RESULTS / "answer_pairs.jsonl"
KEY = RESULTS / "answer_key.jsonl"


def read_questions(path: str) -> list[tuple[str, str]]:
    lines = [
        line.strip()
        for line in lines_of(
            path,
            "It holds the questions to ask, one per line. evals/data/questions.txt\n"
            "is the one that ships with the project.",
        )
    ]
    questions = [line for line in lines if line and not line.startswith("#")]
    if not questions:
        raise SystemExit(f"{path}: no questions found")
    return [(f"q-{number:03d}", text) for number, text in enumerate(questions, start=1)]


# A token still standing after restore() was never a real one: the vault had
# nothing to swap in. The model writes them anyway, on both sides, because the
# system prompt teaches the shape. Left alone they wreck the blinding, since a
# grader reads a bare [PHONE_1] as "this is the masked one" - often wrongly.
MADE_UP = re.compile(r"\[[A-Z]+(?:_[A-Z]+)*_\d+\]")
INVENTED = "[a placeholder the model made up]"


def hide_made_up_tokens(answer: str) -> str:
    """Applied to both answers equally, so it cannot give either one away.

    It keeps the fault visible - the model inventing a placeholder is worth
    marking down - while removing the thing that identifies which side is which.
    """
    return MADE_UP.sub(INVENTED, answer)


def as_answer(reply) -> str:
    """What the customer would actually be shown.

    A model that decides to act writes nothing at all: measured, both models,
    every single tool call. Taking the raw text would leave those rows of the
    grading sheet blank at both ends, and they are exactly the rows worth
    grading, because acting on a request is the thing the shield has to not
    break. So an action is written out instead of being lost.
    """
    if reply.text.strip():
        return reply.text
    if reply.tool_call is not None:
        arguments = ", ".join(
            f"{name}={value}" for name, value in reply.tool_call.arguments.items()
        )
        return f"[no words, but asked to run {reply.tool_call.name}({arguments})]"
    return "[no answer at all]"


def ask_both_ways(question: str, model: OllamaModel) -> tuple[str, str]:
    """Returns (answer with masking, answer without). Each conversation is its
    own vault, thrown away after, so nothing is kept between questions."""
    vault = MemoryVault()
    masked = mask(question, "eval", vault, "eval")
    with_shield = restore(as_answer(model.reply(masked)), "eval", vault, "eval")
    without_shield = as_answer(model.reply(question))
    return hide_made_up_tokens(with_shield), hide_made_up_tokens(without_shield)


def ask(questions_path: str, model_name: str) -> None:
    questions = read_questions(questions_path)
    model = OllamaModel(model_name)
    RESULTS.mkdir(parents=True, exist_ok=True)
    toss = random.Random(20260101)  # noqa: S311 - deciding A/B order, not security

    sheet, key = [], []
    for id_, question in questions:
        print(f"  {id_} ...", flush=True)
        try:
            with_shield, without_shield = ask_both_ways(question, model)
        except ModelUnavailable as problem:
            raise SystemExit(f"{id_}: the model did not answer ({problem})") from problem

        shielded_is_a = toss.random() < 0.5
        sheet.append({
            "id": id_,
            "question": question,
            "a": with_shield if shielded_is_a else without_shield,
            "b": without_shield if shielded_is_a else with_shield,
        })
        key.append({"id": id_, "shielded": "a" if shielded_is_a else "b"})

    write_lines(SHEET, sheet)
    write_lines(KEY, key)
    print(f"\nWrote {len(sheet)} pairs to {SHEET}")
    print(f"The key is in {KEY}. Do not read it until you have graded.")
    print(f"Grade into a file, one line per question: '{sheet[0]['id']} a' or 'b' or 'same'.")


def write_lines(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")


def read_lines(path: Path) -> list[dict]:
    if not path.exists():
        raise SystemExit(f"{path} is missing. Run 'ask' first.")
    return [
        json.loads(line)
        for line in lines_of(
            str(path),
            "It is written by the 'ask' step. Run that first:\n"
            "    uv run python evals/answer_quality.py ask "
            "evals/data/questions.txt <model>",
        )
        if line
    ]


def read_grades(path: str) -> dict[str, str]:
    grades: dict[str, str] = {}
    lines = lines_of(
        path,
        "It is your grades: one line per pair, A or B. Read the sheet at\n"
        "evals/results/answer_pairs.jsonl and write them into this file.",
    )
    for number, line in enumerate(lines, start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) != 2 or parts[1].lower() not in ("a", "b", "same"):
            raise SystemExit(f"{path} line {number}: expected '<id> a|b|same', got {line!r}")
        grades[parts[0]] = parts[1].lower()
    return grades


def score_grades(grades: dict[str, str], key: list[dict]) -> dict:
    shielded_won = plain_won = tied = 0
    ungraded = []
    for row in key:
        grade = grades.get(row["id"])
        if grade is None:
            ungraded.append(row["id"])
        elif grade == "same":
            tied += 1
        elif grade == row["shielded"]:
            shielded_won += 1
        else:
            plain_won += 1
    return {
        "shielded_won": shielded_won,
        "plain_won": plain_won,
        "tied": tied,
        "ungraded": ungraded,
        "graded": shielded_won + plain_won + tied,
    }


def report(result: dict) -> str:
    graded = result["graded"]
    decided = result["shielded_won"] + result["plain_won"]
    low, high = wilson(result["shielded_won"], decided)
    lines = [
        f"Graded: {graded}",
        "",
        f"  masked answer better : {result['shielded_won']}",
        f"  plain answer better  : {result['plain_won']}",
        f"  no real difference   : {result['tied']}",
        "",
    ]
    if decided:
        lines.append(
            f"Of the {decided} where you saw a difference, masking won "
            f"{share(result['shielded_won'], decided):.2f}  95% range {low:.2f} to {high:.2f}"
        )
        if low <= 0.5 <= high:
            lines.append("That range includes 0.50, so this does not show a difference either way.")
        elif high < 0.5:
            lines.append(
                "Masking made the answers worse. That is a real cost, not a rounding error."
            )
        else:
            lines.append("Masking did not make the answers worse on these questions.")
    else:
        lines.append("You marked every pair the same, so there is nothing to separate them.")
    if result["ungraded"]:
        first = ", ".join(result["ungraded"][:5])
        lines += ["", f"Not graded yet: {len(result['ungraded'])} ({first}...)"]
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "ask":
        ask(sys.argv[2], sys.argv[3])
    elif len(sys.argv) == 3 and sys.argv[1] == "score":
        print(report(score_grades(read_grades(sys.argv[2]), read_lines(KEY))))
    else:
        raise SystemExit(
            "usage:\n"
            "  python evals/answer_quality.py ask <questions.txt> <model>\n"
            "  python evals/answer_quality.py score <grades.txt>"
        )
