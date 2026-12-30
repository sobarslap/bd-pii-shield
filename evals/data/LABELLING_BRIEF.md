# Labelling: what to do

Thanks for doing this. It takes about an hour and a half, and it can be done in
sittings — the tool remembers where you stopped.

## What this is for

There is a piece of software that tries to spot personal information in a
customer's message and hide it before an AI sees it. To find out whether it
actually works, somebody has to go through real messages and mark where the
personal information is, **without** knowing what the software thinks. Your
marks become the right answers it gets measured against.

So the honest answer here is whatever *you* think, as someone who reads
messages like these. There is no key to match.

## Two rules, and they matter more than the rest

1. **Do not read the project's README first**, and do not open
   `evals/data/claude_labelled.jsonl` or `evals/data/dev.jsonl`. They contain
   somebody else's answers and the software's own rules. Once you have read
   either, your marks are partly theirs and the measurement is worth much less.
2. **If you are unsure, mark it anyway and tell me afterwards which ones they
   were.** Disagreement is the interesting part, not a problem. The cases that
   two people mark differently are exactly what needs discussing.

## Running it

Open PowerShell in the project folder and run these two lines.

```
.venv\Scripts\activate
```

```
uv run python evals/label.py evals/data/raw.txt evals/data/dev.jsonl
```

It shows one message at a time and asks you a few questions about it. `Ctrl+C`
stops and keeps everything you have done; run the same line again to carry on.

## What it asks

**Language.** `1` Banglish (Bangla written in English letters), `2` Bangla
script, `3` English, `4` a real mix of two.

**Then, for each thing it offers you**, one key:

| Key | | What it means |
|---|---|---|
| `p` | phone | A mobile number |
| `n` | NID | National ID number |
| `b` | birth reg | Birth registration number |
| `t` | TIN | Tax number (e-TIN) |
| `k` | bank | A bank account number |
| `c` | card | A debit or credit card number |
| `s` | passport | Passport number |
| `e` | email | An email address |
| `o` | code | A one-time code (OTP) or a PIN |
| `d` | date of birth | A full date of birth |
| `x` | — | **Not personal. This is the one you will press most** |

At the end it asks whether anything was missed. If the tool never offered you
something that should have been marked, type it in exactly as it appears in the
message. Short codes often get missed this way — a four-digit PIN, for example.

## How to decide

Ask one question: **could a stranger who read only this message use that to
identify this person, reach them, or pretend to be them?**

Mark it if yes. Press `x` if no.

That means **money amounts, dates that are not birthdays, order numbers,
transaction numbers, reference codes, ticket numbers and complaint numbers are
all `x`** — they identify a payment or a parcel, not a person. Most messages
contain nothing at all, so `x` is the normal answer and a long run of them is
not a sign you are doing it wrong.

## Things you will have to judge for yourself

These have no obvious answer, and I would rather have your opinion than a rule:

- A number the writer **calls** their NID or TIN, but which has the wrong number
  of digits for one. Is it still their NID?
- A **bank routing number** — it names a bank branch rather than a person.
- A **one-time code** the writer is quoting while saying somebody asked them for
  it. Personal information, or just a number in a story?
- A **birth year on its own**, with no day or month.
- Only the **last four digits** of a card.

Whatever you decide, decide it the same way each time, and note which ones made
you hesitate.

## Two things to know

The numbers in these messages are invented. Nothing here belongs to a real
person, so nothing can be leaked by marking it.

Somebody has labelled these messages before you. You will not see their answers,
and you are not trying to agree with them — if you did see them, this whole
exercise would be pointless. Where you two differ, that difference is a result
in its own right.

## When you are done

Tell me, and send nothing — the file is already in the right place. If you
stopped partway, that is still useful; say how far you got.
