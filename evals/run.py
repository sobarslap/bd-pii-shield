"""Scores the detector against messages you labelled by hand.

    python evals/run.py evals/data/dev.jsonl

Every number in the README comes from this script. It never changes the detector.

One line of the file, as JSON:

    {"id": "dev-001", "language": "banglish", "text": "amar nid 1234567890 ta",
     "spans": [{"type": "NID", "start": 9, "end": 19}]}

`language` is banglish, bangla, english or mixed. `start` and `end` are positions
in `text`, counted in characters, where `end` is just past the last character.
A message with no personal data has an empty `spans` list, and those messages
matter: without them you cannot measure false alarms.

Two recall numbers are printed, and they answer different questions:

  Hidden   Did any part of the real value get hidden, whatever type we called it?
           This is the safety number. A leak cannot be undone.
  By type  Did we also give it the right name? This one is stricter.
"""

import json
import math
import sys
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.detect import detect  # noqa: E402

LABEL_TYPES = {"PHONE", "NID", "BIRTH_REG", "TIN", "BANK", "CARD", "PASSPORT", "EMAIL",
               "OTP", "DOB", "NAME"}
LANGUAGES = {"banglish", "bangla", "english", "mixed"}
RESULTS = Path(__file__).resolve().parent / "results"


def lines_of(path: str, hint: str) -> list[str]:
    """Reads a file the person named on the command line.

    A traceback out of pathlib tells them nothing they can act on. Every one
    of these files is something they have to produce first, so the message
    says which step makes it.
    """
    try:
        return Path(path).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        raise SystemExit(f"{path} does not exist yet.\n\n{hint}") from None


MAKE_DEV = (
    "It is the labelled set the scores are measured on. Make it by labelling\n"
    "your messages:\n"
    "    uv run python evals/label.py --new evals/data/raw.txt   (first time)\n"
    "    uv run python evals/label.py evals/data/raw.txt evals/data/dev.jsonl"
)


def read_messages(path: str) -> list[dict]:
    """Reads the file and refuses anything that would make the scores wrong."""
    messages = []
    lines = lines_of(path, MAKE_DEV)
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        where = f"{path} line {number}"
        try:
            message = json.loads(line)
        except json.JSONDecodeError as error:
            raise SystemExit(f"{where}: not valid JSON ({error})") from error
        check_message(message, where)
        messages.append(message)

    ids = [message["id"] for message in messages]
    repeated = {id_ for id_ in ids if ids.count(id_) > 1}
    if repeated:
        raise SystemExit(f"{path}: these ids appear more than once: {sorted(repeated)}")
    return messages


def check_message(message: dict, where: str) -> None:
    for field in ("id", "language", "text", "spans"):
        if field not in message:
            raise SystemExit(f"{where}: missing '{field}'")
    if message["language"] not in LANGUAGES:
        raise SystemExit(f"{where}: language must be one of {sorted(LANGUAGES)}")

    length = len(message["text"])
    seen: list[tuple[int, int]] = []
    for span in message["spans"]:
        if span.get("type") not in LABEL_TYPES:
            raise SystemExit(f"{where}: type must be one of {sorted(LABEL_TYPES)}")
        start, end = span.get("start"), span.get("end")
        if not isinstance(start, int) or not isinstance(end, int) or not 0 <= start < end <= length:
            raise SystemExit(f"{where}: span {start}-{end} is outside the text (length {length})")
        if any(start < other_end and other_start < end for other_start, other_end in seen):
            raise SystemExit(f"{where}: span {start}-{end} overlaps another span")
        seen.append((start, end))


def overlap(a: tuple[int, int], b: tuple[int, int]) -> bool:
    return a[0] < b[1] and b[0] < a[1]


def wilson(successes: int, trials: int, z: float = 1.96) -> tuple[float, float]:
    """The 95% range a score could really be in, given how few messages we have."""
    if trials == 0:
        return (0.0, 0.0)
    p = successes / trials
    denominator = 1 + z * z / trials
    centre = (p + z * z / (2 * trials)) / denominator
    margin = z * math.sqrt(p * (1 - p) / trials + z * z / (4 * trials * trials)) / denominator
    return (max(0.0, centre - margin), min(1.0, centre + margin))


def score(messages: list[dict], find: Callable[[str], list] = detect) -> dict:
    """Scores whatever `find` returns, so our detector and Presidio are judged
    by exactly the same code. Anything with .type, .start, .end and .value does."""
    truth = defaultdict(int)
    caught_by_type = defaultdict(int)
    caught_at_all = defaultdict(int)
    exact = defaultdict(int)
    reported = defaultdict(int)
    right = defaultdict(int)
    language_truth = defaultdict(int)
    language_caught = defaultdict(int)
    misses, false_alarms = [], []

    for message in messages:
        found = find(message["text"])
        language = message["language"]

        for span in message["spans"]:
            where = (span["start"], span["end"])
            truth[span["type"]] += 1
            language_truth[language] += 1

            hidden = [entity for entity in found if overlap(where, (entity.start, entity.end))]
            same_type = [entity for entity in hidden if entity.type == span["type"]]

            if hidden:
                caught_at_all[span["type"]] += 1
                language_caught[language] += 1
            if same_type:
                caught_by_type[span["type"]] += 1
            if any(entity.start == where[0] and entity.end == where[1] for entity in same_type):
                exact[span["type"]] += 1
            if not hidden:
                misses.append(
                    {"id": message["id"], "language": language, "type": span["type"],
                     "value": message["text"][where[0] : where[1]], "text": message["text"]}
                )

        for entity in found:
            reported[entity.type] += 1
            matching = [
                span
                for span in message["spans"]
                if overlap((entity.start, entity.end), (span["start"], span["end"]))
            ]
            if any(span["type"] == entity.type for span in matching):
                right[entity.type] += 1
            if not matching:
                false_alarms.append(
                    {"id": message["id"], "language": language, "type": entity.type,
                     "value": entity.value, "text": message["text"]}
                )

    return {
        "truth": truth, "caught_by_type": caught_by_type, "caught_at_all": caught_at_all,
        "exact": exact, "reported": reported, "right": right,
        "language_truth": language_truth, "language_caught": language_caught,
        "misses": misses, "false_alarms": false_alarms, "messages": len(messages),
    }


def share(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


def report(result: dict) -> str:
    lines = [f"Messages scored: {result['messages']}", ""]
    lines.append(f"{'Type':10} {'Real':>5} {'Found':>6} {'Prec':>6} {'Recall':>7} "
                 f"{'F1':>6} {'Exact':>6}  {'Recall 95% range':>18}")

    for type_ in sorted(set(result["truth"]) | set(result["reported"])):
        real = result["truth"][type_]
        precision = share(result["right"][type_], result["reported"][type_])
        recall = share(result["caught_by_type"][type_], real)
        f1 = share(2 * precision * recall, precision + recall)
        low, high = wilson(result["caught_by_type"][type_], real)
        lines.append(
            f"{type_:10} {real:5} {result['reported'][type_]:6} {precision:6.2f} {recall:7.2f} "
            f"{f1:6.2f} {share(result['exact'][type_], real):6.2f}  "
            f"{low:8.2f} to {high:.2f}"
        )

    hidden = sum(result["caught_at_all"].values())
    total = sum(result["truth"].values())
    low, high = wilson(hidden, total)
    lines += [
        "",
        f"Hidden at all (the safety number): {hidden}/{total} = {share(hidden, total):.2f}"
        f"  95% range {low:.2f} to {high:.2f}",
        "",
        "By language, hidden at all:",
    ]
    for language in sorted(result["language_truth"]):
        real = result["language_truth"][language]
        caught = result["language_caught"][language]
        low, high = wilson(caught, real)
        lines.append(f"  {language:9} {caught:4}/{real:<4} = {share(caught, real):.2f}"
                     f"  95% range {low:.2f} to {high:.2f}")

    lines += ["", f"Missed values: {len(result['misses'])}",
              f"False alarms:  {len(result['false_alarms'])}"]
    return "\n".join(lines)


def write_lines(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), "utf-8")


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: python evals/run.py <messages.jsonl>")

    result = score(read_messages(sys.argv[1]))
    print(report(result))

    RESULTS.mkdir(exist_ok=True)
    write_lines(RESULTS / "misses.jsonl", result["misses"])
    write_lines(RESULTS / "false_alarms.jsonl", result["false_alarms"])
    print(f"\nEvery miss and false alarm is written to {RESULTS}")


if __name__ == "__main__":
    main()
