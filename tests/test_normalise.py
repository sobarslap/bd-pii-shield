from app.normalise import normalise


def test_bangla_digits_become_english():
    assert normalise("আমার নম্বর ০১৭১২৩৪৫৬৭৮").text.endswith("01712345678")


def test_separators_inside_a_number_are_removed():
    assert normalise("01712-345678").text == "01712345678"
    assert normalise("017 1234 5678").text == "01712345678"
    assert normalise("+880 1712-345678").text == "+8801712345678"


def test_separators_outside_a_number_are_kept():
    assert normalise("call me - please").text == "call me - please"


def test_position_maps_back_to_the_original_text():
    original = "nid ০১৭-১২৩৪৫৬৭৮ done"
    result = normalise(original)

    start = result.text.index("01712345678")
    end = start + len("01712345678")

    # The normalised digits start and end at the Bangla digits in the original.
    assert original[result.source_index[start]] == "০"
    assert original[result.source_index[end - 1]] == "৮"


def test_an_empty_message_is_handled():
    result = normalise("")

    assert result.text == ""
    assert result.source_index == []
