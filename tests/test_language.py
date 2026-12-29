"""Tests for spotting Banglish.

The expensive mistake here is the false alarm: telling a customer writing
ordinary English to write in English. Most of these tests are about that.
"""

import pytest

from app.language import looks_banglish

BANGLISH = [
    "Amar notun number [PHONE_1], update kore den.",
    "Ki vabe amar number change korbo? Ekhon [PHONE_1] ache.",
    "Apnar service onek bhalo, dhonnobad.",
    "Ami taka pathate chaile kemon kore pathabo?",
    "Amar account e kichu problem hoyeche, dekhun please.",
]

NOT_BANGLISH = [
    "Hello, what are your opening hours?",
    "Please change my phone number to [PHONE_1].",
    "My payment failed twice. Can you check the account?",
    "I sent 500 taka yesterday and it has not arrived.",  # one word only
    "Thanks for your help with the refund last week.",
    "",
    "[PHONE_1]",
    "1234567890",
]

BANGLA = [
    "আমার নতুন নম্বর [PHONE_1], পরিবর্তন করে দিন।",
    "আপনাদের সার্ভিস অনেক ভালো।",
]


@pytest.mark.parametrize("message", BANGLISH)
def test_banglish_is_spotted(message):
    assert looks_banglish(message) is True, message


@pytest.mark.parametrize("message", NOT_BANGLISH)
def test_english_is_left_alone(message):
    """A false alarm here nags a customer who did nothing wrong."""
    assert looks_banglish(message) is False, message


@pytest.mark.parametrize("message", BANGLA)
def test_real_bangla_is_left_alone(message):
    """Bangla in its own script is handled fine by both models, so saying
    anything would be wrong as well as rude."""
    assert looks_banglish(message) is False, message


def test_one_word_is_never_enough():
    assert looks_banglish("I need to send taka abroad") is False
    assert looks_banglish("amar") is False


def test_a_mixed_message_with_bangla_script_counts_as_bangla():
    assert looks_banglish("amar notun number আমার") is False
