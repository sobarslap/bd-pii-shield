"""Scores a test set that nobody working on this code is allowed to read.

The 200 messages in evals/data/ are a DEVELOPMENT set and always will be. They
were read in full while fixing five detector bugs, so a score on them is
fitted to them. That cannot be undone by splitting them up afterwards.

A test set has to be sealed instead: labelled once, kept outside this project,
and scored by a script that reports numbers and nothing else. This is that
script.

    uv run python evals/sealed_test.py C:/somewhere/outside/final.jsonl

What it will not do:

  - print a message, a value, or the id of anything that failed. Only counts
    and rates reach the screen, so a score can be pasted into a README or
    read over a shoulder without burning the set.
  - accept a file inside this project. If the test set is in here, it is one
    `git add -A` away from being development data.
  - stay quiet about being run twice. Score, fix, rescore is the same
    contamination as tuning on the set directly, only slower. Every run
    appends to evals/sealed_runs.md, which IS tracked by git, so the number
    of times a set has been scored is part of the project's history and
    visible to anyone reading it. The hash in that log identifies which file
    was scored without revealing a word of it.

The failures do get written out, because a test set you cannot learn from is
no use either. They go in a file beside the input, outside this project,
where the person who owns the data can read them. What they do with them is
their decision, and if they fix the detector afterwards the honest thing is
to say the published number predates the fix.
"""

import hashlib
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from evals.run import score, share, wilson  # noqa: E402

PROJECT = Path(__file__).resolve().parent.parent
LOG = PROJECT / "evals" / "sealed_runs.md"

INSIDE = """{path}
is inside the project, at {relative}.

A sealed test set cannot live here. One `git add -A` and it is committed, and
from then on it is development data like everything else in evals/data/.

Put it somewhere else on this machine and pass that path instead. evals/holdout/
is in .gitignore as a second safety net, but a directory outside the project
is the first one.
"""


def refuse_if_inside(path: Path) -> None:
    try:
        relative = path.relative_to(PROJECT)
    except ValueError:
        return
    raise SystemExit(INSIDE.format(path=path, relative=relative))


def fingerprint(path: Path) -> str:
    """Identifies the file without revealing it, so the log can say which set
    a score came from."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def previous_runs(mark: str) -> int:
    if not LOG.exists():
        return 0
    return LOG.read_text(encoding="utf-8").count(f"| `{mark}` |")


def summarise(result: dict) -> list[str]:
    """Counts and rates only. Never a message, a value or an id: `misses` and
    `false_alarms` are deliberately not touched here."""
    values = sum(result["truth"].values())
    hidden = sum(result["caught_at_all"].values())
    low, high = wilson(hidden, values)

    lines = [
        f"Messages scored: {result['messages']}",
        f"Values in them:  {values}",
        "",
        f"{'Type':<12}{'Real':>5}{'Hidden':>8}{'Right type':>12}",
    ]
    for kind in sorted(result["truth"]):
        real = result["truth"][kind]
        lines.append(
            f"{kind:<12}{real:>5}{result['caught_at_all'][kind]:>8}"
            f"{result['exact'][kind]:>12}"
        )

    lines += [
        "",
        f"Hidden at all: {hidden}/{values} = {share(hidden, values):.2f}"
        f"   95% range {low:.2f} to {high:.2f}",
        "",
        "By language, hidden at all:",
    ]
    for language in sorted(result["language_truth"]):
        real = result["language_truth"][language]
        caught = result["language_caught"][language]
        lo, hi = wilson(caught, real)
        lines.append(
            f"  {language:<10} {caught:>3}/{real:<4} = {share(caught, real):.2f}"
            f"   95% range {lo:.2f} to {hi:.2f}"
        )

    lines += [
        "",
        f"Missed values: {len(result['misses'])}",
        f"False alarms:  {len(result['false_alarms'])}",
    ]
    return lines


def write_failures(path: Path, result: dict) -> Path:
    """Beside the input, outside the project, for the data's owner only."""
    out = path.with_name(path.stem + "_failures.jsonl")
    rows = [{"kind": "missed", **m} for m in result["misses"]]
    rows += [{"kind": "false alarm", **f} for f in result["false_alarms"]]
    out.write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
        encoding="utf-8",
    )
    return out


def log_run(mark: str, path: Path, result: dict, run_number: int) -> None:
    values = sum(result["truth"].values())
    hidden = sum(result["caught_at_all"].values())
    if not LOG.exists():
        LOG.write_text(
            "# Sealed test runs\n\n"
            "Written by `evals/sealed_test.py`, one row per run, and tracked by\n"
            "git on purpose: scoring a sealed set more than once, with fixes in\n"
            "between, is tuning on it by a slower route. If a set has been\n"
            "scored several times below, read its later scores with that in\n"
            "mind.\n\n"
            "The hash is of the test file's bytes. It says which set was scored\n"
            "and proves two runs used the same one, without revealing anything\n"
            "in it. No message, value or id is recorded here or anywhere else\n"
            "inside this project.\n\n"
            "| Hash | Date | Run | Messages | Values | Hidden | Missed | False alarms |\n"
            "|---|---|---|---|---|---|---|---|\n",
            encoding="utf-8",
        )
    with LOG.open("a", encoding="utf-8") as log:
        log.write(
            f"| `{mark}` | {date.today().isoformat()} | {run_number} | "
            f"{result['messages']} | {values} | "
            f"{hidden}/{values} = {share(hidden, values):.2f} | "
            f"{len(result['misses'])} | {len(result['false_alarms'])} |\n"
        )


def main(argument: str) -> None:
    path = Path(argument).resolve()
    refuse_if_inside(path)
    if not path.exists():
        raise SystemExit(f"{path} does not exist.")

    mark = fingerprint(path)
    seen = previous_runs(mark)

    # Imported here so that refusing a bad path costs nothing and, more to the
    # point, so this script reads no data before it has checked where it lives.
    from evals.run import read_messages

    result = score(read_messages(str(path)))

    print()
    if seen:
        print(
            f"!! This set has been scored {seen} time(s) before. If anything was\n"
            f"!! fixed in between, the number below is no longer a clean test\n"
            f"!! score, and saying so is part of reporting it.\n"
        )
    print("\n".join(summarise(result)))

    failures = write_failures(path, result)
    log_run(mark, path, result, seen + 1)
    print()
    print(f"Every failure, with its message, is in {failures}")
    print("That file is outside this project. It stays out: do not copy it in.")
    print(f"A row with no message text in it was added to {LOG.relative_to(PROJECT)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if len(sys.argv) != 2:
        raise SystemExit(
            "usage: python evals/sealed_test.py <labelled test file OUTSIDE this project>"
        )
    main(sys.argv[1])
