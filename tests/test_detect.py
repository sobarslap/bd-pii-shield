"""All numbers in these tests are invented. They are examples for the code only,
and they never count towards the scores in the README."""

import pytest

from app.detect import detect


def types_found(text):
    return [entity.type for entity in detect(text)]


def only(text):
    entities = detect(text)

    assert len(entities) == 1, f"expected one entity, got {entities}"
    return entities[0]


# --- phone numbers ---


def test_plain_phone_is_found():
    entity = only("amar number 01712345678")

    assert entity.type == "PHONE"
    assert entity.value == "01712345678"
    assert entity.score > 0.8


def test_phone_in_bangla_digits_is_found():
    assert only("আমার নম্বর ০১৭১২৩৪৫৬৭৮").type == "PHONE"


def test_phone_with_country_code_is_found():
    assert only("call +880 1712-345678").value == "01712345678"
    assert only("call 8801712345678").value == "01712345678"


def test_phone_operator_digit_must_be_3_to_9():
    # 012... is not a Bangladeshi mobile number.
    assert "PHONE" not in types_found("number 01212345678")


def test_the_span_covers_the_number_in_the_original_text():
    text = "amar number 01712-345678 ta update koren"
    entity = only(text)

    assert text[entity.start : entity.end] == "01712-345678"


# --- NID numbers ---


def test_thirteen_digit_nid_is_found():
    entity = only("NID 1234567890123")

    assert entity.type == "NID"
    assert entity.value == "1234567890123"


def test_seventeen_digit_nid_is_found():
    assert only("amar nid 12345678901234567").type == "NID"


# --- the 10-digit clash: NID, phone without its 0, or an order number ---


def test_ten_digits_with_nid_nearby_is_an_nid():
    assert only("amar NID 1234567890").type == "NID"


def test_ten_digits_with_order_nearby_is_left_visible():
    assert detect("order number 1234567890 kothay?") == []


def test_ten_digits_with_phone_nearby_is_a_phone():
    entity = only("amar mobile nombor 1712345678")

    assert entity.type == "PHONE"
    assert entity.value == "01712345678"  # the missing 0 is put back


def test_ten_digits_with_no_clue_is_hidden_as_an_unclear_number():
    entity = only("ei ta 1234567890 hobe")

    assert entity.type == "NUMBER"
    assert entity.score < 0.8  # we are not sure, but we still hide it


def test_the_nearest_clue_wins():
    assert only("order ta ashe nai, amar NID 1234567890").type == "NID"


# --- things that look suspicious but are not personal data ---


def test_prices_and_dates_are_not_personal_data():
    assert detect("dam 1500 taka, 29/12/2026 tarikhe") == []


def test_short_numbers_are_not_personal_data():
    assert detect("ami 5 ta order korechi, 123456 code") == []


# --- the other data types (feature 3) ---


def test_email_is_found():
    text = "amar email rahim.test@example.com e pathan"
    entity = only(text)

    assert entity.type == "EMAIL"
    assert text[entity.start : entity.end] == "rahim.test@example.com"


def test_card_number_passing_the_luhn_check_is_found():
    # 4111111111111111 is the public test number every payment guide uses.
    assert only("card 4111111111111111").type == "CARD"
    assert only("4111111111111111").type == "CARD"


def test_sixteen_digits_failing_the_luhn_check_is_not_a_card():
    assert only("1234567890123456").type == "NUMBER"


def test_tin_needs_the_word_tin():
    assert only("amar TIN 123456789012").type == "TIN"
    assert only("123456789012").type == "NUMBER"


def test_birth_registration_is_told_apart_from_nid_by_the_words():
    assert only("jonmo nibondhon 19900101234567890").type == "BIRTH_REG"
    assert only("amar NID 19900101234567890").type == "NID"


def test_bank_account_needs_the_word_account():
    assert only("account 12345678901234").type == "BANK"


def test_passport_is_found_only_next_to_the_word_passport():
    assert only("passport BX1234567 ache").type == "PASSPORT"
    # We could not confirm the official format, so we never guess without the word.
    assert detect("model BX1234567 kinbo") == []


def test_a_13_digit_nid_starting_880_is_not_read_as_a_phone():
    assert only("amar NID 8801712345678").type == "NID"

    # With no clue either way it could be either, so we hide it and say we are unsure.
    unsure = only("8801712345678")
    assert unsure.type == "NID"
    assert unsure.score < 0.8


def test_880_next_to_a_phone_word_is_still_a_phone():
    assert only("amar bkash 8801712345678").value == "01712345678"


def test_a_passport_is_found_even_when_the_word_nid_is_closer():
    """Found by evals/data/synthetic.jsonl: the passport number leaked.

    "Passport ta EB7654321, NID nai" put NID one word after the number and
    passport two words before, so the nearest naming word won and the value
    was never hidden. A leak, not a mislabelling.
    """
    found = detect("Passport ta EB7654321, NID nai amar kache ekhon.")
    assert [entity.type for entity in found if entity.value == "EB7654321"] == ["PASSPORT"]


# --- found by running the detector over 200 collected messages -------------


def test_an_address_without_a_dot_after_the_at_is_still_hidden():
    """"r12shuvo@gmail", typed in a hurry, went out in the clear because the
    pattern demanded a .com. The person has still told us their address."""
    found = detect("my email r12shuvo@gmail e otp jay na keno")

    assert [(e.type, e.value) for e in found] == [("EMAIL", "r12shuvo@gmail")]


def test_a_full_address_still_works():
    found = detect("mail korun shuvo.rahman@example.co.uk ei thikanay")

    assert [(e.type, e.value) for e in found] == [("EMAIL", "shuvo.rahman@example.co.uk")]


def test_a_tin_of_the_wrong_length_is_still_hidden():
    """A TIN is twelve digits. This one is nine, and leaked entirely: too
    short even for the unclear-number fallback. Someone who mistypes their
    TIN is exactly who needs it hidden."""
    found = detect("tin 445-882-990 na dile ki account hobe na?")

    assert [(e.type, e.value) for e in found] == [("TIN", "445882990")]


def test_a_correct_tin_scores_higher_than_a_malformed_one():
    right = detect("amar tin 123456789012 ta lagbe")[0]
    wrong = detect("amar tin 445882990 ta lagbe")[0]

    assert right.type == wrong.type == "TIN"
    assert right.score > wrong.score


def test_a_card_that_fails_the_checksum_is_still_called_a_card():
    """Luhn is there to stop us calling any sixteen digits a card. It is not
    there to overrule the word "card" beside them. This was being hidden as
    an unclear NUMBER: safe, but the audit log recorded the wrong kind."""
    found = detect("amr card number ta 4456 7781 2290 0031 kaj kortese na")

    assert [(e.type, e.value) for e in found] == [("CARD", "4456778122900031")]


def test_a_valid_card_still_scores_higher():
    good = detect("amar card 4539578763621486 ta block koren")[0]
    typo = detect("amar card 4456778122900031 ta block koren")[0]

    assert good.type == typo.type == "CARD"
    assert good.score > typo.score


# --- the short-run guard, which is what keeps the above affordable ---------


SHORT_AND_ORDINARY = [
    "routing number 090260325 ta thik ki na ektu bolen",
    "ticket number CARE-99210, kono reply nai",
    "complaint id 77213 er update ki",
    "remittance ashar kotha silo 25000, 2 din holo",
    "2026 er notun charge list ta kothay pabo",
    "card ending 0031 e double charge hoise",
    "promo code SAVE50 kaj kortese na checkout e",
    # "amr otp 882211" and "dob 1998-07-12" used to sit in this list, back
    # when neither was a type. They are hidden now, and tested below.
]


@pytest.mark.parametrize("message", SHORT_AND_ORDINARY)
def test_a_short_run_without_a_strong_word_is_left_alone(message):
    """Letting nine-digit runs through at all is only safe because of this.
    Prices, years, dates, OTPs, reference and routing numbers are all this
    short, and hiding them is a false alarm. "number" is not enough: it sits
    beside a routing number as readily as beside a phone."""
    assert detect(message) == []


def test_a_short_run_with_a_strong_word_is_hidden():
    assert detect("amar nid 123456789 ta dekhen") != []


# --- one-time codes and dates of birth ------------------------------------


def test_a_one_time_code_is_hidden():
    """An OTP is a credential. It was passing straight through, which for a
    tool whose whole job is not leaking things is the worst gap of the lot."""
    found = detect("amr otp 882211 keu chaise call e, dibo ki na?")

    assert [(e.type, e.value) for e in found] == [("OTP", "882211")]


def test_a_pin_counts_as_one_too():
    assert [(e.type, e.value) for e in detect("amr pin 4471 keu jane na")] == [
        ("OTP", "4471")
    ]


def test_a_one_time_code_in_bangla_digits_is_hidden():
    found = detect("আমার ওটিপি ৮৮২২১১ কেউ চেয়েছে")

    assert [e.type for e in found] == ["OTP"]
    assert found[0].value == "882211"


def test_the_code_sits_where_it_was_written():
    """The readings move characters about. A span taken from one of them and
    not mapped back points at the wrong part of the message."""
    message = "আমার ওটিপি ৮৮২২১১ কেউ চেয়েছে"
    found = detect(message)[0]

    assert message[found.start : found.end] == "৮৮২২১১"


@pytest.mark.parametrize(
    "message",
    [
        "dob 1998-07-12 dilam kyc te but match hocche na",
        "birth date 12/07/1998 ta thik korben",
        "amar jonmo tarikh 12-07-1998",
        "জন্ম তারিখ ১২/০৭/১৯৯৮ ভুল আছে",
    ],
)
def test_a_date_of_birth_is_hidden(message):
    assert [e.type for e in detect(message)] == ["DOB"]


def test_a_bare_year_beside_a_birth_word_is_not_a_date_of_birth():
    """"1995 er jaygay 1999" is someone saying their birth year is wrong in
    their profile. A year on its own identifies nobody, and treating it as a
    date of birth would hide half the numbers in ordinary speech."""
    assert detect("dob wrong ache profile e, 1995 er jaygay 1999") == []


def test_a_birth_registration_number_is_still_not_a_date():
    """The date pass accepts the word "birth" as a clue, which is the same
    word that marks a registration number. Seventeen digits is not a date."""
    found = detect("birth reg 19998822110099332 lagbe naki nid e hobe")

    assert [(e.type, e.value) for e in found] == [("BIRTH_REG", "19998822110099332")]


def test_a_promo_code_is_not_a_one_time_code():
    """"code" is deliberately not a clue word. It sits beside promo codes and
    reference numbers far more often than beside a real one-time code."""
    assert detect("promo code SAVE50 kaj kortese na checkout e") == []


def test_a_one_time_code_cannot_be_spent_on_an_account_change():
    """Nothing but PHONE may reach a tool. Worth asserting rather than
    assuming, now that two more types exist."""
    import json
    from pathlib import Path

    policy = json.loads(Path("app/policy.json").read_text(encoding="utf-8"))

    allowed = {t for fields in policy.values() for types in fields.values() for t in types}
    assert allowed == {"PHONE"}


def test_an_amount_is_not_a_one_time_code_just_because_otp_is_mentioned():
    """Found by running the new rule over the collected messages. Someone
    reporting stolen money says what was taken and that they gave no code, in
    one breath. At five words' reach the amount was read as the code and
    hidden. The naming word has to be beside the value."""
    assert detect("amr account theke keu 5000 niye gese ami otp diyi nai") == []


def test_the_clue_still_counts_when_bangla_puts_a_word_between():
    """Two words of reach, not one: "জন্ম তারিখ <date>" is birth, then date,
    then the value."""
    assert [e.type for e in detect("জন্ম তারিখ ১২/০৭/১৯৯৮ ভুল আছে")] == ["DOB"]


# --- a number with letters inside it ----------------------------------------
# Found by the blind annotator on message 60 of the collected set: the first
# miss anyone but the author found. The detector wanted a clean run of digits
# and gave up the moment a letter appeared, so a fat-fingered number went to
# the model untouched. These values are invented; only the shape is real.

def test_a_mobile_number_with_letters_typed_into_it_is_still_hidden():
    found = detect("agent number 01544-props221 vul dilam oi number e gese taka")
    assert [e.type for e in found] == ["NUMBER"]
    assert found[0].value == "01544-props221"


def test_a_single_mistyped_letter_does_not_let_a_number_through():
    assert types_found("amar number 01544-2a21109 e pathan") == ["NUMBER"]


@pytest.mark.parametrize(
    "text",
    [
        "order #BZ99213 koi vai, 7 din hoye gelo",
        "delivery boy call dhore na, tracking TRK-5567A1",
        "bill pay korlam kintu show kortese na, ref: PAY77231",
        "transaction id 8GH22KPL09 er status ki",
        "invoice INV00231 er against e refund koi",
        "ticket diyechilam, number CARE-99210, kono reply nai",
        "unauthorized txn ID 55POKL22 at 3am",
        "promo code SAVE50 kaj kortese na checkout e",
        "unknown merchant XZ-STORE theke 899 charge",
        "ussd *247# kaj kortese na ajke",
        "015 ta ki valid operator",
    ],
)
def test_a_reference_code_is_not_read_as_a_mangled_number(text):
    """The reason this rule is gated on an 01[3-9] prefix and a digit count.
    Every one of these sits in the collected messages, and hiding any of them
    would be a false alarm on something that names no one."""
    assert "NUMBER" not in types_found(text)


def test_a_bangla_suffix_glued_to_a_number_is_left_to_the_digit_run():
    """"01712345678er theke" is a whole number with a case ending stuck on it,
    not a mangled one. The digit run already hides it, and matching here too
    would pull the "er" inside the token, so the same number written with and
    without the suffix would get two different tokens."""
    found = detect("01712345678er theke taka gese")
    assert [e.type for e in found] == ["PHONE"]
    assert found[0].value == "01712345678"


def test_the_garbled_value_is_hidden_as_a_number_so_it_cannot_change_a_phone():
    """NUMBER, not PHONE, and deliberately. We cannot read a garbled value as a
    confirmed mobile number, and update_phone accepts only [PHONE_n] - so this
    reaches the customer's own yes instead of being acted on."""
    from app.detect import detect as scan

    assert all(e.type != "PHONE" for e in scan("agent number 01544-props221 vul dilam"))


# --- a name the customer spells out -----------------------------------------
# Version 1 said names were out of scope. A search of the 200 collected
# messages found three real names in two of them, both about the name on the
# customer's own NID, and all three went to the model in the clear. That is a
# leak, not a design decision, so cue-gated names are now hidden.
#
# These values are invented; only the shape is taken from the real messages.

def test_a_name_after_a_bangla_cue_word_is_hidden():
    found = detect("nid te naam Md Karim Hossain kintu wallet e onno")
    assert [e.type for e in found] == ["NAME"]
    assert found[0].value == "Md Karim Hossain"


def test_two_names_in_a_correction_are_both_hidden():
    """The real shape of message 93: a customer saying which name is wrong."""
    found = detect("account e naam vul ache, Karim er jaygay Korim")
    assert [e.type for e in found] == ["NAME", "NAME"]
    assert [e.value for e in found] == ["Karim", "Korim"]


def test_a_name_after_an_english_cue_word_is_hidden():
    found = detect("hello, my name is Karim Ahmed and my account is locked")
    assert [e.value for e in found if e.type == "NAME"] == ["Karim Ahmed"]


def test_a_name_after_the_bangla_word_is_hidden():
    assert "NAME" in types_found("আমার নাম Karim Ahmed, account bondho")


def test_a_capitalised_word_with_no_name_cue_is_left_alone():
    """The cue gate is the whole safety margin. Without it every capitalised
    brand, city and greeting in a Banglish message becomes a false alarm."""
    assert "NAME" not in types_found("Bkash theke Nagad e taka pathate parchi na")


def test_an_all_capitals_word_is_not_read_as_a_name():
    """NID, OTP, BRAC and TRK are not people, and a name cue can sit beside
    them: "naam" and "NID" appear together constantly."""
    assert "NAME" not in types_found("NID te naam thik ache kintu BRAC bank bolche na")


def test_a_sentence_opening_capital_is_not_read_as_a_name():
    """shortcut: a name at the very start of a message or sentence is missed,
    because every sentence opens with a capital. Upgrade when a labelled set
    holds one."""
    assert "NAME" not in types_found("Naam change korte chai. Please help korun")


@pytest.mark.parametrize(
    "text",
    [
        "amar naam change korte chai, form koi",
        "naam vul hoye gese, thik korben kivabe",
        "নাম পরিবর্তন করতে চাই",
        "name update korar niyom ki",
    ],
)
def test_a_cue_word_with_no_name_after_it_finds_nothing(text):
    assert "NAME" not in types_found(text)


def test_a_name_is_hidden_as_name_so_it_cannot_change_a_phone():
    """NAME is not an approved field for any tool. A name reaching the wallet
    would be a second leak on top of the first."""
    found = detect("nid te naam Md Karim Hossain")
    assert all(e.type != "PHONE" for e in found)


def test_a_name_and_a_number_in_one_message_are_both_hidden():
    found = detect("amar naam Karim Ahmed, number 01712345678 e otp ashe na")
    assert sorted(e.type for e in found) == ["NAME", "PHONE"]


def test_a_capitalised_brand_beside_a_name_cue_is_not_read_as_a_name():
    """The cue gate alone is not enough: this message carries the cue AND a
    capitalised brand. The stopword list is what keeps it from being hidden."""
    assert "NAME" not in types_found("naam thik ache kintu Bkash app e problem")


def test_a_name_is_taken_out_of_a_longer_capitalised_run():
    assert [e.value for e in detect("naam: My Name Is Karim Ahmed") if e.type == "NAME"] == [
        "Karim Ahmed"
    ]
