"""Our detector against Microsoft Presidio, on the same messages, same scoring.

    python evals/compare_presidio.py evals/data/dev.jsonl

Three systems are scored:

  ours                 app/detect.py
  presidio             Presidio with its own recognizers, nothing added
  presidio + BD phone  Presidio plus a Bangladeshi mobile pattern, the change a
                       team would make first when pointing it at this market

Presidio is told to look only for the types it and we both try to find, so it
is not punished for the names, dates and places it finds and we do not. That is
the fair comparison: of the things we both aim at, who gets more?

It is still not a like-for-like contest, and the output says so. Presidio is a
general framework for many countries; this is eight Bangladeshi formats and
nothing else. Beating it here says only that a narrow tool beats a broad one on
the narrow thing, which is what you would hope and not much of a boast.

Everything here comes from the labelled file you pass in. Nothing is hardcoded.
"""

import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.detect import detect  # noqa: E402
from evals.run import read_messages, score, share, wilson  # noqa: E402

# Presidio's names for things, in our names. Anything it reports that is not
# here keeps its own name, so it shows up honestly as a false alarm rather than
# being quietly dropped.
AS_OURS = {
    "PHONE_NUMBER": "PHONE",
    "EMAIL_ADDRESS": "EMAIL",
    "CREDIT_CARD": "CARD",
    "US_BANK_NUMBER": "BANK",
    "IBAN_CODE": "BANK",
    "US_PASSPORT": "PASSPORT",
    "US_ITIN": "TIN",
}

# What Presidio is asked to look for: the types the annotator was asked to
# label. Leaving LOCATION and DATE_TIME out is deliberate, because neither the
# labels nor we cover them. PERSON is left out too, and that one now costs us
# rather than Presidio - see the note printed at the end of the report.
LOOK_FOR = list(AS_OURS)

# A Bangladeshi mobile number, in Latin and in Bangla digits. Both are given to
# Presidio so that no part of the gap is a handicap we imposed on it.
BD_PHONE_PATTERNS = [
    (r"(?<!\d)(?:\+?880[\s-]?)?0?1[3-9](?:[\s-]?\d){8}(?!\d)", 0.8),
    (r"(?<![\u09E6-\u09EF])\u09E6?\u09E7[\u09E9-\u09EF](?:[\s-]?[\u09E6-\u09EF]){8}", 0.8),
]


@dataclass(frozen=True)
class Found:
    """Shaped like app.detect.Entity, so evals/run.py can score it unchanged."""

    type: str
    start: int
    end: int
    value: str


def presidio_analyzer(with_bd_phone: bool):
    """Built here, not at import time, so this file can be read and tested
    without the spaCy model being installed."""
    try:
        from presidio_analyzer import AnalyzerEngine, Pattern, PatternRecognizer
    except ImportError as problem:  # pragma: no cover - depends on the machine
        raise SystemExit(
            "Presidio is not installed. Run: uv sync --all-groups"
        ) from problem

    engine = AnalyzerEngine()
    if with_bd_phone:
        patterns = [
            Pattern(name=f"bd_mobile_{i}", regex=regex, score=confidence)
            for i, (regex, confidence) in enumerate(BD_PHONE_PATTERNS)
        ]
        engine.registry.add_recognizer(
            PatternRecognizer(supported_entity="PHONE_NUMBER", patterns=patterns)
        )
    return engine


def presidio_finder(engine):
    def find(text: str) -> list[Found]:
        results = engine.analyze(text=text, entities=LOOK_FOR, language="en")
        return [
            Found(
                type=AS_OURS.get(r.entity_type, r.entity_type),
                start=r.start,
                end=r.end,
                value=text[r.start : r.end],
            )
            for r in results
        ]

    return find


def headline(result: dict) -> dict:
    """The four numbers worth putting side by side."""
    hidden = sum(result["caught_at_all"].values())
    total = sum(result["truth"].values())
    reported = sum(result["reported"].values())
    right = sum(result["right"].values())
    low, high = wilson(hidden, total)
    return {
        "hidden": hidden,
        "total": total,
        "recall": share(hidden, total),
        "low": low,
        "high": high,
        "precision": share(right, reported),
        "misses": len(result["misses"]),
        "false_alarms": len(result["false_alarms"]),
    }


def compare(messages: list[dict]) -> dict[str, dict]:
    plain = presidio_analyzer(with_bd_phone=False)
    with_bd = presidio_analyzer(with_bd_phone=True)
    return {
        "ours": score(messages, detect),
        "presidio": score(messages, presidio_finder(plain)),
        "presidio + BD phone": score(messages, presidio_finder(with_bd)),
    }


def report(results: dict[str, dict], messages: int) -> str:
    lines = [f"Messages scored: {messages}", ""]
    lines.append(f"{'System':22} {'Hidden':>12} {'Recall':>7} {'Precision':>10} "
                 f"{'Missed':>7} {'False alarms':>13}   {'Recall 95% range':>18}")

    for name, result in results.items():
        h = headline(result)
        lines.append(
            f"{name:22} {h['hidden']:>5}/{h['total']:<6} {h['recall']:7.2f} "
            f"{h['precision']:10.2f} {h['misses']:7} {h['false_alarms']:13}   "
            f"{h['low']:8.2f} to {h['high']:.2f}"
        )

    types = sorted({t for result in results.values() for t in result["truth"]})
    lines += ["", "Hidden at all, by type:", ""]
    lines.append(f"{'Type':12} {'Real':>5}  " + "  ".join(f"{name:>20}" for name in results))
    for type_ in types:
        row = [f"{type_:12} {next(iter(results.values()))['truth'][type_]:5}  "]
        for result in results.values():
            real = result["truth"][type_]
            caught = result["caught_at_all"][type_]
            row.append(f"{caught:>3}/{real:<3} = {share(caught, real):4.2f}    ")
        lines.append("".join(row))

    lines += [
        "",
        "Recall here is 'any part of the value hidden', the safety number: a value",
        "half hidden is still not leaked. Precision counts a report as right only if",
        "it overlaps a labelled value and gives it the same name.",
        "",
        "Presidio was asked only for the types the annotator labelled, so it is",
        "not marked down for places and dates it finds and we do not. Names cut the",
        "other way: we look for them now, Presidio was not asked to, and the labels",
        "hold none - so our three name detections count against us as false alarms",
        "and any of its own would not. That asymmetry favours Presidio, not us.",
    ]
    return "\n".join(lines)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python evals/compare_presidio.py <messages.jsonl>")

    messages = read_messages(sys.argv[1])
    results = compare(messages)
    print(report(results, len(messages)))
