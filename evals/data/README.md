# The test messages

## What is in here, and which files count

| File | Who wrote it | Counts towards a score? |
|---|---|---|
| `example.jsonl` | Claude | **No.** Three lines showing the format. |
| `synthetic.jsonl` | Claude, via `build_synthetic.py` | **No.** 70 messages for checking the pipeline runs. |
| `questions.txt` | Claude | **No.** 50 questions for the answer-quality test. |
| `dev.jsonl` | **You and your friends** | **Yes.** Does not exist yet. |

**Why Claude's messages cannot count.** The same assistant wrote the detector and
those messages, so both carry the same blind spots. It will write the cases it
already handles and not think of the ones it does not: the NID with a typo, the
number broken across a line, the customer who writes their phone three different
ways in one message. A score measured on them reads high and means nothing. They
exist so the scripts can be run and shown to work, and for no other reason.

You and your friends write the real messages. Put the 200 development messages in
`dev.jsonl` in this folder. Keep the 100 final messages **outside this project**.
Until `dev.jsonl` exists, the scores table in the main README stays empty.

## How to write a message

One line of `dev.jsonl` is one message, as JSON:

```json
{"id": "dev-001", "language": "banglish", "text": "amar nid 1234567890 ta", "spans": [{"type": "NID", "start": 9, "end": 19}]}
```

- `id` is any name you like, but each one only once.
- `language` is `banglish`, `bangla`, `english` or `mixed`.
- `text` is the message a customer might really write.
- `spans` marks every piece of personal data. `start` is how many characters come
  before it, and `end` is one past its last character. Counting from 0.
- `type` is one of: `OTP`, `DOB`, `PHONE`, `NID`, `BIRTH_REG`, `TIN`, `BANK`, `CARD`,
  `PASSPORT`, `EMAIL`.

## Rules

- **Invented values only.** Never a real NID, phone number or account number.
- **About 90 of the 200 should contain no personal data at all**, but look
  suspicious: order numbers, prices, dates, codes. Without them we cannot measure
  false alarms, and a tool that hides everything would look perfect.
- Aim for 100 Banglish, 100 Bangla script, 50 English and 50 mixed across the
  whole set, development and final together.
- Ask a friend to label 50 of them again on their own, then compare. The README
  reports how often you two agreed.

## Labelling without counting characters

Put the raw messages one per line in a plain text file, then:

```powershell
uv run python evals/label.py evals/data/raw.txt evals/data/dev.jsonl
```

It shows one message at a time, points at anything that might be personal data,
and you press one key: `p` phone, `n` NID, `b` birth registration, `t` TIN,
`k` bank, `c` card, `s` passport, `e` email, or **`x` for "not personal"**.

Press `x` often. A number you mark harmless is how a false alarm becomes
measurable, so those keystrokes are worth as much as the others.

It writes the file as you go. Ctrl+C stops and keeps everything; run it again
and it carries on from where you stopped. At the end it checks the file is
valid.

**Its suggestions are deliberately crude, and they do not come from
`app/detect.py`.** If the detector chose what you were asked about, anything the
detector cannot see would never be offered, so you could never label it, so it
could never count as a miss — recall would be 100% by construction and the
number would be a lie. Because the suggester is crude it will miss things and
sometimes point at only half a value. Type the right value in at the
`anything missed?` prompt; what you type replaces what it guessed.

## Check your file before scoring

```powershell
uv run python evals/run.py evals/data/dev.jsonl
```

It stops with a clear message if a span sits outside the text, two spans overlap,
a type is misspelled or an id is used twice.
