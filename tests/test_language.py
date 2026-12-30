"""Tests for spotting Banglish.

The expensive mistake here is the false alarm: telling a customer writing
ordinary English to write in English. Most of these tests are about that.
"""

import pytest

from app.language import BANGLISH_WORDS, WORD, looks_banglish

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


def test_a_naturalised_word_on_its_own_is_not_banglish():
    """This half of the old "one word is never enough" test still holds, and
    is now the thing doing the work. "taka" is how a Bangladeshi says the
    currency in an English sentence; it is not a switch of language."""
    assert looks_banglish("I need to send taka abroad") is False
    assert looks_banglish("why 2 taka extra on every recharge??") is False
    assert looks_banglish("thanks bhai, got it") is False


def test_one_clear_bangla_word_is_now_enough():
    """The other half of that test no longer holds, on purpose. Measured over
    200 collected messages, a two-word threshold caught 62% of the Banglish
    ones and a one-word threshold catches 87%, for one wrongly flagged
    English message - which is the "2 taka" case above, now handled by the
    naturalised list instead of by the threshold."""
    assert looks_banglish("amar") is True
    assert looks_banglish("number ta update kore den") is True


def test_a_mixed_message_with_bangla_script_counts_as_bangla():
    assert looks_banglish("amar notun number আমার") is False


# --- the list itself --------------------------------------------------------


def test_every_entry_can_actually_be_matched():
    """`chai_na` sat in the list for weeks and could never fire: the word
    pattern is [a-z]+, so an underscore split it in two. A dead entry looks
    like coverage and is not."""
    unmatchable = [word for word in BANGLISH_WORDS if not WORD.fullmatch(word)]

    assert unmatchable == []


def test_no_english_glue_word_is_in_the_list():
    """These got in once, through a comment written inside the string the list
    is built from. .split() does not care that a line starts with #, so "and",
    "the" and "but" became Banglish and ordinary English was flagged at once.
    """
    for word in ("and", "the", "but", "it", "is", "to", "a", "my", "was", "for"):
        assert word not in BANGLISH_WORDS, word


def test_the_list_holds_no_duplicates_hiding_a_typo():
    """A frozenset would swallow a repeat silently."""
    from app.language import BANGLISH_WORDS as words

    assert len(words) == len(set(words))


# --- messages that used to be missed ---------------------------------------


MISSED_BEFORE = [
    "kaj korche na, thik korun",
    "pin bhule gechi, reset dorkar",
    "apnar app ta kaj kortese na",
    "balance check korte parchi na",
    "amr number ta change koren",
]


@pytest.mark.parametrize("message", MISSED_BEFORE)
def test_banglish_that_the_old_list_let_through(message):
    """Each of these is plainly Banglish and each read as English, because
    only one listed word appeared in it."""
    assert looks_banglish(message)


ORDINARY_ENGLISH = [
    "My account has a problem",
    "I sent 500 taka but it did not arrive",
    "The payment is pending and the app shows an error",
    "Can you check the balance on my account?",
    "I need help with a refund, the amount is wrong",
    "Is there a fee for sending money to another account?",
]


@pytest.mark.parametrize("message", ORDINARY_ENGLISH)
def test_english_is_never_called_banglish(message):
    """The cost of a false alarm is telling a customer writing perfectly good
    English to go away and write it again. This side matters more."""
    assert not looks_banglish(message)
