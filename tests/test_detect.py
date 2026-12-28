"""All numbers in these tests are invented. They are examples for the code only,
and they never count towards the scores in the README."""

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
