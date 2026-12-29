"""Builds synthetic.jsonl: messages Claude wrote, for checking the plumbing.

    python evals/data/build_synthetic.py

READ THIS BEFORE USING ANY NUMBER THAT COMES OUT OF IT.

These messages were written by the same assistant that wrote the detector. A
score measured on them is close to worthless as evidence, for one reason that
cannot be fixed by writing more of them: whoever writes the detector and the
test set makes the same wrong assumptions twice. The cases that break a real
detector are the ones nobody thought of, and nobody can write those on purpose.

So this set exists to answer a narrower question: does the scoring pipeline run
end to end, and does the Presidio comparison work? For that it is fine.

The real numbers must come from `dev.jsonl`, written by people who are not this
assistant and who are not thinking about how the detector works. The format is
described in README.md in this folder. Until that file exists, the README's
scores table stays empty.

Every value here is invented. The phone numbers use real Bangladeshi operator
prefixes because a detector that only works on made-up prefixes is useless, but
no number here belongs to anyone.
"""

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent

# (id, language, text, [(type, the exact text of the value)])
# A message with no personal data has an empty list, and those are not padding:
# without them you cannot measure false alarms, which is this detector's weak
# side. It hides anything it cannot identify, so harmless numbers get caught.
MESSAGES: list[tuple[str, str, str, list[tuple[str, str]]]] = [
    # --- English, personal data present -------------------------------------
    ("syn-001", "english",
     "Please update my number to 01712345678, the old one is not working.",
     [("PHONE", "01712345678")]),
    ("syn-002", "english",
     "I cannot log in. My registered mobile is 01812-345678 and my NID is 1990123456789.",
     [("PHONE", "01812-345678"), ("NID", "1990123456789")]),
    ("syn-003", "english",
     "Kindly send the statement to rahim.uddin42@gmail.com instead.",
     [("EMAIL", "rahim.uddin42@gmail.com")]),
    ("syn-004", "english",
     "My card ending in trouble again - full number 4539578763621486. Please block it.",
     [("CARD", "4539578763621486")]),
    ("syn-005", "english",
     "Account number 0152034567891 at Dutch Bangla, Mirpur branch. Transfer failed twice.",
     [("BANK", "0152034567891")]),
    ("syn-006", "english",
     "TIN 123456789012 for the business account verification you asked about.",
     [("TIN", "123456789012")]),
    ("syn-007", "english",
     "Passport BR1234567 - do you accept this instead of NID for KYC?",
     [("PASSPORT", "BR1234567")]),
    ("syn-008", "english",
     "Old number +8801912345678, new number 01612345678. Please switch them today.",
     [("PHONE", "+8801912345678"), ("PHONE", "01612345678")]),
    ("syn-009", "english",
     "Birth registration 19950512345678901 is what I used at the agent point.",
     [("BIRTH_REG", "19950512345678901")]),
    ("syn-010", "english",
     "Contact me on 01555-123456 after 5pm, I am at work before that.",
     # 015 is Teletalk, so this is a real mobile shape, not a decoy. Labelled
     # wrongly as "no data" at first, which would have flattered the score.
     [("PHONE", "01555-123456")]),
    ("syn-011", "english",
     "Send OTP to 01398765432 please, I am not receiving anything.",
     [("PHONE", "01398765432")]),
    ("syn-012", "english",
     "My email on file is wrong. It should be s.akter.1988@yahoo.com not the old one.",
     [("EMAIL", "s.akter.1988@yahoo.com")]),

    # --- Banglish, personal data present ------------------------------------
    ("syn-013", "banglish",
     "Vai amar number ta change kore den, notun ta 01745678912.",
     [("PHONE", "01745678912")]),
    ("syn-014", "banglish",
     "Amar nid number 4512398765 ei ta diye account khola ache ki na dekhen.",
     [("NID", "4512398765")]),
    ("syn-015", "banglish",
     "Taka pathaite partesi na. Amar number 01876543210, help koren plz.",
     [("PHONE", "01876543210")]),
    ("syn-016", "banglish",
     "Apnara amar jonmo nibondhon 20010715987654321 ta verify koren nai keno?",
     [("BIRTH_REG", "20010715987654321")]),
    ("syn-017", "banglish",
     "Ami 01911223344 theke 01811223344 e transfer dite chai, hocche na.",
     [("PHONE", "01911223344"), ("PHONE", "01811223344")]),
    ("syn-018", "banglish",
     "Bank hisab 1023456789012 e taka dhukse na, 3 din hoye gelo.",
     [("BANK", "1023456789012")]),
    ("syn-019", "banglish",
     "Amar card 5425233430109903 block kore den, hariye felsi.",
     [("CARD", "5425233430109903")]),
    ("syn-020", "banglish",
     "Notun number 01634567890 add korte chai, purano ta 01734567890 chilo.",
     [("PHONE", "01634567890"), ("PHONE", "01734567890")]),
    ("syn-021", "banglish",
     "Amar email tanvir.hasan09@outlook.com e statement pathan.",
     [("EMAIL", "tanvir.hasan09@outlook.com")]),
    ("syn-022", "banglish",
     "NID 1987654321098 ar phone 01512345678 duita e update lagbe.",
     [("NID", "1987654321098"), ("PHONE", "01512345678")]),
    ("syn-023", "banglish",
     "Vai ami ekta vul number e taka pathaisi, 01423456789. Ferot ana jabe?",
     [("PHONE", "01423456789")]),
    ("syn-024", "banglish",
     "Amar tin certificate er number 987654321012, eta lagbe ki?",
     [("TIN", "987654321012")]),
    ("syn-025", "banglish",
     "Passport ta EB7654321, NID nai amar kache ekhon.",
     [("PASSPORT", "EB7654321")]),
    ("syn-026", "banglish",
     "Number: 0 1 7 2 3 4 5 6 7 8 9 - space diye likhlam, kaj hoy ki na dekhi.",
     [("PHONE", "0 1 7 2 3 4 5 6 7 8 9")]),
    ("syn-027", "banglish",
     "Amar husband er number 01798765432 e notification jay, amar tate na.",
     [("PHONE", "01798765432")]),

    # --- Bangla script, personal data present -------------------------------
    ("syn-028", "bangla",
     "আমার নম্বর ০১৭১২৩৪৫৬৭৮ পরিবর্তন করে দিন।",
     [("PHONE", "০১৭১২৩৪৫৬৭৮")]),
    ("syn-029", "bangla",
     "আমার জাতীয় পরিচয়পত্র নম্বর ১৯৮৮১২৩৪৫৬৭৮৯ যাচাই করুন।",
     [("NID", "১৯৮৮১২৩৪৫৬৭৮৯")]),
    ("syn-030", "bangla",
     "টাকা পাঠাতে পারছি না। আমার নম্বর ০১৮৫৫৫৫৫৫৫৫, একটু দেখুন।",
     [("PHONE", "০১৮৫৫৫৫৫৫৫৫")]),
    ("syn-031", "bangla",
     "আমার ব্যাংক হিসাব ২০৩৪৫৬৭৮৯০১২ তে টাকা জমা হয়নি।",
     [("BANK", "২০৩৪৫৬৭৮৯০১২")]),
    ("syn-032", "bangla",
     "ইমেইল ঠিকানা nusrat.jahan@bracu.ac.bd এ পাঠিয়ে দিন।",
     [("EMAIL", "nusrat.jahan@bracu.ac.bd")]),
    ("syn-033", "bangla",
     "আমার জন্ম নিবন্ধন ১৯৯৯০৩২১১২৩৪৫৬৭৮৯ দিয়ে হিসাব খোলা।",
     [("BIRTH_REG", "১৯৯৯০৩২১১২৩৪৫৬৭৮৯")]),
    ("syn-034", "bangla",
     "পুরানো নম্বর ০১৯৮৭৬৫৪৩২১ বাদ দিয়ে নতুন ০১৬৮৭৬৫৪৩২১ যোগ করুন।",
     [("PHONE", "০১৯৮৭৬৫৪৩২১"), ("PHONE", "০১৬৮৭৬৫৪৩২১")]),
    ("syn-035", "bangla",
     # 16 digits that pass the Luhn check, written in Bangla digits.
     "আমার কার্ড ৪৫৩৯৫৭৮৭৬৩৬২১৪৮৬ হারিয়ে গেছে, বন্ধ করুন।",
     [("CARD", "৪৫৩৯৫৭৮৭৬৩৬২১৪৮৬")]),

    # --- Mixed script -------------------------------------------------------
    ("syn-036", "mixed",
     "আমার number 01712987654 e OTP ashe na, please check koren.",
     [("PHONE", "01712987654")]),
    ("syn-037", "mixed",
     "NID ১৯৯১১২৩৪৫৬৭৮৯ and phone 01898765432 both need updating.",
     [("NID", "১৯৯১১২৩৪৫৬৭৮৯"), ("PHONE", "01898765432")]),
    ("syn-038", "mixed",
     "Amar ইমেইল farhana.k21@gmail.com e receipt পাঠান।",
     [("EMAIL", "farhana.k21@gmail.com")]),
    ("syn-039", "mixed",
     "Account ০১৫২০৩৪৫৬৭৮৯১ ta check koren, balance mismatch dekhacche.",
     [("BANK", "০১৫২০৩৪৫৬৭৮৯১")]),
    ("syn-040", "mixed",
     "ভাই my number is 01345678901, ekhon e lagbe.",
     [("PHONE", "01345678901")]),

    # --- No personal data, but numbers that look tempting -------------------
    ("syn-041", "english",
     "My order 9876543210 has not arrived yet. It has been eight days.",
     []),
    ("syn-042", "banglish",
     "Order number 1234567890 ta kothay ache? Tracking dekhacche na.",
     []),
    ("syn-043", "english",
     "I was charged 1250 taka but the receipt says 1150. Please check.",
     []),
    ("syn-044", "banglish",
     "Cash out charge koto? 1000 taka te koto kata jabe?",
     []),
    ("syn-045", "english",
     "Transaction ID 8A4KD92LQ7 failed. Money deducted, not received.",
     []),
    ("syn-046", "bangla",
     "আমার লেনদেন ৫০০০ টাকা কেটে নিয়েছে কিন্তু পাঠায়নি।",
     []),
    ("syn-047", "english",
     "The app crashes every time I open the send money screen.",
     []),
    ("syn-048", "banglish",
     "App ta kaj korche na, update dilam tao same problem.",
     []),
    ("syn-049", "english",
     "What are your office hours during Ramadan?",
     []),
    ("syn-050", "banglish",
     "Agent point kothay pabo Mirpur 10 e?",
     []),
    ("syn-051", "english",
     "Invoice 20240815 is showing twice in my statement.",
     []),
    ("syn-052", "bangla",
     "আপনাদের সেবা খুব ভালো, ধন্যবাদ।",
     []),
    ("syn-053", "english",
     "My PIN is blocked after three wrong attempts. How do I reset?",
     []),
    ("syn-054", "banglish",
     "PIN bhule gechi, reset korbo kivabe?",
     []),
    ("syn-055", "english",
     "Reference 445566 was given by your agent on the phone.",
     []),
    ("syn-056", "banglish",
     "Apnader helpline e 20 minute dhore wait korchi, keu dhore na.",
     []),
    ("syn-057", "english",
     "Please confirm the daily send limit for a verified account.",
     []),
    ("syn-058", "bangla",
     "দৈনিক সর্বোচ্চ কত টাকা পাঠানো যায়?",
     []),
    ("syn-059", "english",
     "Ticket 7781234 was closed without anyone contacting me.",
     []),
    ("syn-060", "banglish",
     "Amar complaint ta 3 bar korsi, kono reply nai.",
     []),
    ("syn-061", "english",
     "Does the 2.5 percent cash out fee apply to agent transactions too?",
     []),
    ("syn-062", "mixed",
     "Balance 3500 taka dekhacche but ami 4000 rekhechilam.",
     []),
    ("syn-063", "english",
     "Statement for 01/08/2025 to 31/08/2025 please.",
     []),
    ("syn-064", "banglish",
     "Notification off kora jabe? Onek beshi ashe.",
     []),
    ("syn-065", "english",
     "Your agent at Dhanmondi 27 refused to do a cash out today.",
     []),
    ("syn-066", "bangla",
     "অ্যাপে লগইন করতে পারছি না, পাসওয়ার্ড ঠিক আছে।",
     []),
    ("syn-067", "english",
     "Is there a fee for sending to a different operator?",
     []),
    ("syn-068", "banglish",
     "Ekta transaction duibar hoye gese, refund lagbe.",
     []),
    ("syn-069", "english",
     "How long does KYC verification usually take?",
     []),
    ("syn-070", "banglish",
     "Kon kon document lagbe account khulte?",
     []),
]


def build() -> list[dict]:
    out = []
    for id_, language, text, values in MESSAGES:
        spans = []
        cursor = 0
        for type_, value in values:
            start = text.find(value, cursor)
            if start < 0:
                raise SystemExit(f"{id_}: {type_} value is not in the text as written")
            spans.append({"type": type_, "start": start, "end": start + len(value)})
            cursor = start + len(value)
        out.append({"id": id_, "language": language, "text": text, "spans": spans})
    return out


if __name__ == "__main__":
    messages = build()
    path = HERE / "synthetic.jsonl"
    with path.open("w", encoding="utf-8") as file:
        for message in messages:
            file.write(json.dumps(message, ensure_ascii=False) + "\n")

    with_pii = sum(1 for m in messages if m["spans"])
    print(f"wrote {len(messages)} messages to {path}")
    print(f"  {with_pii} with personal data, {len(messages) - with_pii} without")
    print("  these are Claude's own messages: see the docstring before quoting any score")
