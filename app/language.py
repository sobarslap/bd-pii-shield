"""Spots Banglish: Bangla written in English letters.

This exists because of something measured, not guessed. `qwen2.5:3b` answers a
Banglish request to change a phone number politely and then does nothing, four
times out of four (see `evals/compare_models.py`). A model that silently skips
the work is worse than one that says it cannot help, so when a model known to
be weak at Banglish is in use, the customer is told to write in Bangla or
English instead.

This is a word list, not a language detector. It is deliberately dull: a
cleverer guess that is sometimes wrong would annoy customers writing ordinary
English, and annoying them is the whole cost of being wrong here.
"""

import re

BANGLA_SCRIPT = re.compile(r"[\u0980-\u09FF]")
WORD = re.compile(r"[a-z]+")

# Romanised Bangla words common in support messages. Every one was checked
# against an English dictionary: a word that is also English is left out, however
# common it is in Bangla. "ache", "chai" and "din" are all missing for that
# reason, and "na", "ki" and "ar" are missing for being too short to be safe.
# A Bangladeshi writes these inside an ordinary English sentence without
# switching language at all. "why 2 taka extra on every recharge" is English,
# and at a one-word threshold these turned it into a request to write in
# Bangla or English. Dropping them costs nothing: 136 of 156 Banglish
# messages are caught either way, because none of these is ever the only
# Bangla word in a message.
NATURALISED = frozenset({"taka", "poisa", "bhai", "apa", "bondhu"})

BANGLISH_WORDS = frozenset(
    """
    amar ami amake amader amra apnar apni apnake apnader tumi tomar tomake
    kore koren korbo korte korchi korlam korun korini korbe korechi
    hobe hoyeche hocche hoyni hoye
    achhe asche ase asi aso
    nai nei
    kothay kobe keno kivabe kibhabe kemon
    notun puran purano
    taka poisa
    bolun bolen bolo bolchi janan janai jante
    chaile chacchi
    lagbe lagche lage
    bhalo valo kharap
    onek ektu kichu kisu
    ekta duita duto tinta
    kintu tahole jodi karon tai shudhu matro abar ekhon
    jonno theke porjonto shathe songe
    dhonnobad dekhun dekhi dekhte
    pathan pathiye pathate
    diyechi diyeche dilam diye
    peyechi payni pabo
    taratari aste somoy
    bhai apa bondhu
    hoilo holo chilo hoy
    """.split()
    # Added after measuring. Fifteen realistic support messages were run past
    # the list above and six were missed, all for the same reason: the message
    # was plainly Banglish but only one listed word appeared in it. These are
    # the words that were carrying those messages.
    #
    # Note the shape: these comments sit outside the string. Putting them
    # inside it fed "and", "the" and "but" into the list through .split(),
    # which flagged ordinary English on the spot.
    + """
    kaj thik bhule gechi dorkar somossa
    korche korchen korsi kortese
    parchi parchhi parbo pari parini
    cholche jacche jachche pacchi pachchi
    bujhte bujhi deri shesh ashe
    ekhono kothao kichui beshi kom
    """.split()
    # Shorthand. Bangladeshi texting drops vowels constantly and the list
    # caught none of it, so "amr number ta change koren" read as English.
    + """
    amr tmr tomr apnr
    """.split()
) - NATURALISED

# Two distinct words, not one. A single match is too easy to hit by accident:
# an English message mentioning "taka" is still English.
# One, not two. Measured on 200 collected messages: two words caught 62% of
# the Banglish ones, one catches 87%, and the only English message it then
# flags is one saying "2 taka extra" - which is why the words below came out
# of the list. A Claude-written probe had put the two-word figure at 93%,
# which is what self-written test data does.
ENOUGH = 1


def looks_banglish(message: str) -> bool:
    """True when the message reads as Bangla typed in English letters.

    Give this the MASKED message. It only counts words, so masking costs it
    nothing, and that way this never has to see a real value.
    """
    if BANGLA_SCRIPT.search(message):
        return False  # written in Bangla properly; the models handle that
    found = set(WORD.findall(message.lower())) & BANGLISH_WORDS
    return len(found) >= ENOUGH
