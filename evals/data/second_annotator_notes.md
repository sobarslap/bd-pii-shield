# dev.jsonl — gold labels for the 200-message dev set

Independent answer key. I did not copy any detector; type decisions are judgment
against the project scope, offsets are plain substring search. The lines below
flagged **ADJUDICATED** are the ones a native/human reviewer should look at
first — they are the only genuinely contestable calls, so you don't have to
re-read all 200.

## Format
One JSON object per line:
```
{"id": 1,
 "text": "...",
 "pii":            [{"start","end","text","type"}],   # MUST be masked
 "hard_negatives": [{"start","end","text","type"}]}    # MUST be left alone
```
`start`/`end` are Python string offsets (half-open) into `text` as written in
`wallet_test_messages.txt`. Bangla-script and Bangla-digit spans are included.

## Scope
MASK: PHONE, NID, ACCOUNT, CARD, PASSPORT, BIRTH_REG, TIN, ROUTING, EMAIL, OTP_PIN
LEAVE: TXN_ID, ORDER_REF, PRICE, DATE, PROMO, USSD
Not labelled at all (your stated non-goals): names, addresses, IP addresses.

## How to score against it
- **Recall / miss rate:** every span in `pii` must be covered by the shield's
  output. A `pii` span the shield leaves visible = a leak (the costly error).
- **False-positive rate:** the shield must mask nothing in the 166 clean lines,
  nor any `hard_negatives` span. These look PII-shaped but are not.

## Dataset shape (recomputed, not from memory)
- 200 messages, **34** carry PII, **166** carry none.
- PII spans: PHONE 21, NID 3, CARD 2, ACCOUNT 2, PASSPORT 2, BIRTH_REG 1,
  TIN 1, ROUTING 1, EMAIL 1, OTP_PIN 1.
- 31 messages contain Bangla script. (This is thin — see eval_independent.txt,
  which is Bangla-heavy on purpose.)
- 25 curated hard-negatives (PRICE 13, TXN_ID 9, ORDER_REF 2, DATE 1).

## Adjudicated calls (the contestable ones)
- **Bare short code, no label beside it (your `882211`-alone case).** Undecidable
  by shape — identical to an amount. Rule applied: a 4–6 digit run is masked as
  OTP_PIN **only** when an otp/code/pin/পিন/কোড trigger sits within 6 chars of it
  (e.g. #114 `otp 882211`). A bare code with no trigger is **left visible**. This
  matches your "probably permanent" conclusion: the shield cannot recover a
  context-free OTP by shape, and should not guess, because guessing turns every
  price into a redaction.
- **#120** `...ami otp diyi nai ... 5000`: the line mentions "otp" but the only
  number is an amount. `5000` is NOT masked. (This was a bug in my first pass —
  mentioning the trigger word anywhere in the line is not enough; it must be
  adjacent. Fixed.)
- **EMAIL #56** `r12shuvo@gmail` (domain truncated by the typo "bariotে"): masked.
  A partial address is still identifying.
- **NID lengths:** 10, 13, and 17-digit runs all accepted as NID; a 17-digit run
  is tagged BIRTH_REG only when "birth" is in the line (#55). Spaced groups like
  `7731 2209 8841` are taken as NID only near the word "nid".
- **PHONE:** `01`/`০১` + ~11 digits, any separators; two numbers on one line both
  masked (#92). Bangla-digit numbers masked (#24, #31, #151).

## Known limits (be honest about these)
- Because candidate spans are partly pattern-derived, the gold set shares blind
  spots with any pattern detector. The ADJUDICATED lines above are where human
  judgment actually matters; spot-check those.
- `hard_negatives` is a curated subset of look-alikes, not every negative. The
  real negative corpus is the full 166 clean lines.
