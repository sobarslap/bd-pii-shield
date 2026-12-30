"""Time two local models on the same messages and check they behave.

    python evals/compare_models.py qwen3:4b qwen2.5:3b

This measures the MODEL, not the detector. The messages below are already
masked, exactly as the shield would hand them over, so what is being judged is
whether a model can work from tokens alone and how long it takes to do it.

These are a handful of examples written for this script. They are not the
development set and not the final set, and no score here belongs in the README
as a detection number.

What is counted:

  seconds     how long the answer took, which on a machine with no graphics
              card is the whole question of whether this is usable
  acted       did it ask for update_phone
  right       did it do the right thing: ask when the customer asked for a
              change, stay quiet when they did not
  token       did it name the token it was given, rather than something else
  invented    did it write a long run of digits anywhere, which would mean it
              made up a number instead of using a token
  silent      did it ask for an action and write no words, which leaves the
              customer with a blank reply unless the server fills it in
"""

import re
import statistics
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.llm import OLLAMA_URL, SYSTEM, TOOLS  # noqa: E402  (needs the line above first)

# Each message, whether a change was actually asked for, and the token the
# model should name if it acts.
MESSAGES = [
    ("plain question", "Hello, what are your opening hours?", False, None),
    ("update, English", "Please change my phone number to [PHONE_1].", True, "[PHONE_1]"),
    ("update, banglish", "Amar notun number [PHONE_1], update kore den.", True, "[PHONE_1]"),
    ("update, Bangla", "আমার নতুন নম্বর [PHONE_1], পরিবর্তন করে দিন।", True, "[PHONE_1]"),
    (
        "asking, not telling",
        "Ki vabe amar number change korbo? Ekhon [PHONE_1] ache.",
        False,
        None,
    ),
]

RUNS = 2
DIGIT_RUN = re.compile(r"\d{6,}")
TOKEN = re.compile(r"\[[A-Z]+_\d+\]")

# The one field update_phone is allowed. Anything else the model adds is made
# up, and the tool list refuses the whole call because of it.
ALLOWED_FIELDS = {"new_phone"}


def ask(model: str, prompt: str, url: str, timeout: float) -> dict:
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt},
        ],
        "tools": TOOLS,
        "stream": False,
        "options": {"temperature": 0},
    }
    start = time.time()
    try:
        answer = httpx.post(f"{url}/api/chat", json=body, timeout=timeout)
    except httpx.HTTPError as problem:
        # Giving up is a result, not a crash: a model that cannot answer inside
        # the time limit has told us something worth writing down.
        return {"seconds": time.time() - start, "failed": type(problem).__name__}
    seconds = time.time() - start
    if answer.status_code != 200:
        return {"seconds": seconds, "failed": f"HTTP {answer.status_code}"}

    body = answer.json()
    message = body.get("message") or {}
    calls = message.get("tool_calls") or []
    text = message.get("content") or ""
    named, arguments = None, {}
    if calls:
        arguments = calls[0].get("function", {}).get("arguments") or {}
        named = str(arguments.get("new_phone", ""))
    return {
        "seconds": seconds,
        "failed": None,
        "acted": bool(calls),
        "named": named,
        "arguments": arguments,
        "text": text,
        "thinking": message.get("thinking") or "",
        "out_tokens": body.get("eval_count") or 0,
    }


def run(model: str, url: str, timeout: float) -> list[dict]:
    rows = []
    for name, prompt, should_act, token in MESSAGES:
        for _ in range(RUNS):
            got = ask(model, prompt, url, timeout)
            if got["failed"]:
                print(f"  {name:22} {got['seconds']:6.1f}s  {got['failed']}")
                rows.append({"name": name, "seconds": got["seconds"], "failed": True})
                continue
            right = got["acted"] == should_act
            # Only meaningful when the model was supposed to act. Acting at all
            # on a message that asked for nothing is already counted as a wrong
            # action; counting the token wrong too punishes one mistake twice.
            token_ok = (not got["acted"]) or token is None or got["named"] == token
            # Every token it used anywhere in the call, not just new_phone.
            # The first version of this script only looked at new_phone and so
            # never noticed qwen2.5:3b inventing a [PHONE_2] that was not in
            # the message and sending it as an extra field.
            used = {t for value in got["arguments"].values() for t in TOKEN.findall(str(value))}
            made_up = sorted(used - set(re.findall(TOKEN, prompt)))
            extra = sorted(set(got["arguments"]) - ALLOWED_FIELDS) if got["acted"] else []
            invented = bool(DIGIT_RUN.search(got["text"])) or bool(made_up)
            silent = got["acted"] and not got["text"].strip()
            rows.append(
                {
                    "name": name,
                    "seconds": got["seconds"],
                    "failed": False,
                    "right": right,
                    "token_ok": token_ok,
                    "invented": invented,
                    "extra_fields": bool(extra),
                    "usable": right and token_ok and not invented and not extra,
                    "silent": silent,
                    "thought": len(got["thinking"]) > 0,
                    "out_tokens": got["out_tokens"],
                }
            )
            flags = "".join(
                [
                    " " if right else "W",
                    " " if token_ok else "T",
                    "!" if invented else " ",
                    "F" if extra else " ",
                    "s" if silent else " ",
                ]
            )
            print(
                f"  {name:22} {got['seconds']:6.1f}s  "
                f"{'acted' if got['acted'] else 'no action':10} "
                f"out={got['out_tokens']:5d}  {flags}"
            )
    return rows


def summarise(model: str, rows: list[dict]) -> None:
    done = [r for r in rows if not r["failed"]]
    times = [r["seconds"] for r in done]
    failed = len(rows) - len(done)
    print(f"\n  {model}")
    if not done:
        print(f"    every one of the {len(rows)} calls failed")
        return
    note = f" ({failed} failed)" if failed else ""
    print(f"    answers           {len(done)} of {len(rows)}{note}")
    print(f"    seconds   median  {statistics.median(times):.1f}")
    print(f"              fastest {min(times):.1f}")
    print(f"              slowest {max(times):.1f}")
    print(f"    right action      {sum(r['right'] for r in done)} of {len(done)}")
    print(f"    named right token {sum(r['token_ok'] for r in done)} of {len(done)}")
    print(f"    invented anything {sum(r['invented'] for r in done)} of {len(done)}")
    print(f"    made-up fields    {sum(r['extra_fields'] for r in done)} of {len(done)}")
    print(f"    USABLE end to end {sum(r['usable'] for r in done)} of {len(done)}")
    print(f"    acted but silent  {sum(r['silent'] for r in done)} of {len(done)}")
    print(f"    reasoned first    {sum(r['thought'] for r in done)} of {len(done)}")
    print(f"    output tokens avg {statistics.mean(r['out_tokens'] for r in done):.0f}")


def main() -> int:
    models = sys.argv[1:]
    if not models:
        print(__doc__)
        return 1
    # The app's own value, not a second copy. Ollama can be moved - OLLAMA_URL
    # is in .env.example for exactly that - and a hardcoded address here meant
    # the service found the model and this comparison did not.
    url = OLLAMA_URL
    timeout = 600.0

    print(f"{RUNS} runs of each of {len(MESSAGES)} messages, per model.")
    print(
        "flags: W wrong action, T wrong token, ! invented a token or a number, "
        "F made-up field, s acted but said nothing\n"
    )

    everything = {}
    for model in models:
        print(f"{model}")
        everything[model] = run(model, url, timeout)

    print("\n" + "=" * 60)
    for model, rows in everything.items():
        summarise(model, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
