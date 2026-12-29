"""Label messages by hand, without counting characters.

    python evals/label.py evals/data/raw.txt evals/data/dev.jsonl

`raw.txt` is one message per line, as your friends sent them. Blank lines and
lines starting with # are skipped. The labelled file is written as you go, one
line at a time, so stopping with Ctrl+C loses nothing and running it again
picks up where you left off.

WHY THE SUGGESTIONS ARE DELIBERATELY STUPID
-------------------------------------------
This offers you candidate spans to label, and it finds them with its own crude
pattern: a run of digits, an email, a letter or two followed by digits. It does
NOT use app/detect.py, and that is the whole point.

If the detector chose what you were asked about, anything the detector cannot
see would never be offered, so you could never label it, so it could never be
counted as a miss. Recall would come out at 100% by construction and the number
would be a lie. The suggester has to be independent of the thing being measured.

It is crude, so it will miss things. That is what [a] is for: add anything it
missed by typing the value. A span you add by hand counts exactly the same.
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals.run import read_messages  # noqa: E402

# Bangla digits, and the separators people put inside numbers.
DIGIT = r"0-9\u09E6-\u09EF"
GAP = r"\s.\-\u2010-\u2015"

CANDIDATE = re.compile(
    rf"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"
    rf"|(?<![A-Za-z0-9])[A-Za-z]{{1,2}}[{DIGIT}]{{5,9}}(?![A-Za-z0-9])"
    rf"|[{DIGIT}][{DIGIT}{GAP}]*[{DIGIT}]"
)
ENOUGH_DIGITS = 6

KEYS = {
    "p": "PHONE",
    "n": "NID",
    "b": "BIRTH_REG",
    "t": "TIN",
    "k": "BANK",
    "c": "CARD",
    "s": "PASSPORT",
    "e": "EMAIL",
}
LANGUAGES = {"1": "banglish", "2": "bangla", "3": "english", "4": "mixed"}

PROMPT_TYPE = (
    "  what is it? [p]hone [n]id [b]irth [t]in [k]bank [c]ard [s]passport "
    "[e]mail [x]not personal > "
)
PROMPT_LANGUAGE = "  language? [1]banglish [2]bangla [3]english [4]mixed > "


def candidates(text: str) -> list[tuple[int, int]]:
    """Anything that might be personal data, found crudely and on purpose."""
    spans = []
    for match in CANDIDATE.finditer(text):
        value = match.group()
        if "@" not in value and sum(character.isdigit() for character in value) < ENOUGH_DIGITS:
            continue
        # Trim separators the pattern swept up at either end.
        start, end = match.start(), match.end()
        while start < end and text[start] in " .-":
            start += 1
        while end > start and text[end - 1] in " .-":
            end -= 1
        spans.append((start, end))
    return spans


def overlaps(spans: list[dict], start: int, end: int) -> bool:
    return any(start < s["end"] and s["start"] < end for s in spans)


def read_raw(path: str) -> list[str]:
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    messages = [line.strip() for line in lines if line.strip() and not line.startswith("#")]
    if not messages:
        raise SystemExit(f"{path}: no messages found")
    return messages


def already_done(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {
        json.loads(line)["id"]
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }


def show(text: str, start: int, end: int) -> str:
    return f"{text[:start]}>>>{text[start:end]}<<<{text[end:]}"


def ask(question: str, allowed: set[str]) -> str:
    while True:
        answer = input(question).strip().lower()
        if answer in allowed:
            return answer
        print(f"    please answer one of: {' '.join(sorted(allowed))}")


def label_one(text: str, ask_type=None, ask_language=None, ask_extra=None) -> dict:
    """The whole decision for one message. The asking is passed in so a test
    can drive it without a keyboard."""
    ask_type = ask_type or (lambda: ask(PROMPT_TYPE, set(KEYS) | {"x"}))
    ask_language = ask_language or (lambda: ask(PROMPT_LANGUAGE, set(LANGUAGES)))
    ask_extra = ask_extra or (lambda: input("  anything missed? [enter] no, or type it > ").strip())

    language = LANGUAGES[ask_language()]
    spans: list[dict] = []

    found = candidates(text)
    if found:
        print(f"  {len(found)} thing(s) that might be personal data:")
    for start, end in found:
        print(f"\n    {show(text, start, end)}")
        key = ask_type()
        if key != "x" and not overlaps(spans, start, end):
            spans.append({"type": KEYS[key], "start": start, "end": end})

    while True:
        extra = ask_extra()
        if not extra:
            break
        start = text.find(extra)
        if start < 0:
            print("    that is not in the message, character for character. try again.")
            continue
        end = start + len(extra)
        # A hand-typed value wins over anything it overlaps. The suggester is
        # crude by design and often finds only part of a value: it offered
        # "99-1234" out of "AB-99-1234". Refusing the correction would leave
        # the machine's half-right guess in the file, which is the opposite of
        # what this is for.
        clobbered = [s for s in spans if start < s["end"] and s["start"] < end]
        print(f"\n    {show(text, start, end)}")
        key = ask_type()
        if key == "x":
            continue
        for span in clobbered:
            print(f"    replacing the {span['type']} you labelled at {span['start']}")
            spans.remove(span)
        spans.append({"type": KEYS[key], "start": start, "end": end})

    spans.sort(key=lambda s: s["start"])
    return {"language": language, "text": text, "spans": spans}


def main(raw_path: str, out_path: str) -> None:
    messages = read_raw(raw_path)
    out = Path(out_path)
    done = already_done(out)
    todo = [
        (f"dev-{number:03d}", text)
        for number, text in enumerate(messages, start=1)
        if f"dev-{number:03d}" not in done
    ]

    if not todo:
        print(f"All {len(messages)} messages are already labelled in {out}.")
        return
    print(f"{len(done)} already done, {len(todo)} to go. Ctrl+C stops and keeps what you did.\n")

    labelled = 0
    try:
        for id_, text in todo:
            print(f"[{id_}]  {text}\n")
            message = {"id": id_, **label_one(text)}
            with out.open("a", encoding="utf-8") as file:
                file.write(json.dumps(message, ensure_ascii=False) + "\n")
            labelled += 1
            print(f"  saved, {len(message['spans'])} span(s)\n{'-' * 70}\n")
    except (KeyboardInterrupt, EOFError):
        print("\n\nstopped.")

    print(f"\nLabelled {labelled} this time. {out} now holds {len(done) + labelled} messages.")
    if labelled:
        read_messages(str(out))  # stops here if anything is malformed
        print("Checked: the file is valid. Score it with:")
        print(f"  uv run python evals/run.py {out}")


if __name__ == "__main__":
    # Bangla text in a Windows console dies on cp1252 without this.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) != 3:
        raise SystemExit("usage: python evals/label.py <raw.txt> <out.jsonl>")
    main(sys.argv[1], sys.argv[2])
