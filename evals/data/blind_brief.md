# Label these 200 messages

You are a customer-support agent at a Bangladeshi mobile wallet. For each message,
mark anything that would identify a real customer if the message were sent to an
outside AI company.

Judge each one the way a careful person would. Do not pattern-match. If a call is
genuinely debatable, make it and say why in `notes` — do not guess silently.

Work only from this file and `messages.txt`. Do not look for the project's README,
its source code, or anyone else's labels.

## Rules

- **Never change the message text.** Copy it exactly: typos, garbled values, odd
  spacing, emoji, Bangla digits. If a value looks mistyped, that *is* the data.
  Label it as written or leave it; do not repair it.
- One JSON object per line, all 200, in order, including messages with nothing to
  mark. Line number in `messages.txt` = `id`.
- `start` and `end` are Python character offsets into `text`. Find them by searching
  for the value, never by counting.

## Types

`PHONE` `NID` `BIRTH_REG` `TIN` `BANK` `CARD` `PASSPORT` `EMAIL` `OTP` `DOB`

Nothing else is a type. Names, addresses and IP addresses are out of scope — leave
them alone.

## Format

```
{"id": 1, "text": "...", "pii": [{"start": 4, "end": 16, "text": "...", "type": "PHONE"}], "notes": ""}
```

`notes` is for anything you found arguable. Disagreement is the useful output here;
a confident wrong answer is not.
