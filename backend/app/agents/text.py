"""Language, location, urgency and safety heuristics, plus citizen-facing message templates.

These are the offline fallbacks (and cheap guards) that sit next to the LLM:
- PII is redacted before any text is sent to an LLM or a tracing backend.
- Safety keywords feed policy rule P6 even when the classifier picks a routine category.
"""

import re

TALUKAS = [
    "Nanded", "Ardhapur", "Mudkhed", "Bhokar", "Biloli", "Degloor", "Kandhar", "Loha",
    "Naigaon", "Hadgaon", "Kinwat", "Mahur", "Dharmabad", "Umri", "Himayatnagar", "Mukhed",
]  # fmt: skip

TALUKA_DEVANAGARI = {
    "नांदेड": "Nanded", "नांदेड़": "Nanded", "अर्धापूर": "Ardhapur", "मुदखेड": "Mudkhed",
    "भोकर": "Bhokar", "बिलोली": "Biloli", "देगलूर": "Degloor", "कंधार": "Kandhar",
    "लोहा": "Loha", "नायगाव": "Naigaon", "हदगाव": "Hadgaon", "हादगाव": "Hadgaon",
    "किनवट": "Kinwat", "माहूर": "Mahur", "धर्माबाद": "Dharmabad", "उमरी": "Umri",
    "हिमायतनगर": "Himayatnagar", "मुखेड": "Mukhed",
}  # fmt: skip

_DEVANAGARI = re.compile(r"[ऀ-ॿ]")
_SPLIT = re.compile(r"[\s,.;:!?।()\"'\-/]+")
_MARATHI = {"आहे", "आहेत", "नाही", "नाहीत", "मध्ये", "झाले", "झाली", "आमच्या", "आम्ही", "आणि",
            "येथे", "करा", "होत", "पासून", "खड्डा", "कृपया"}  # fmt: skip
_HINDI = {"है", "हैं", "नहीं", "में", "था", "रहा", "रही", "हमारे", "और", "से", "को", "का",
          "की", "के", "गड्ढा", "कृपया"}  # fmt: skip


def tokens(text: str) -> list[str]:
    return [t for t in _SPLIT.split(text) if t]


def detect_language(text: str, hint: str | None = None) -> str:
    """Return en | hi | mr. Devanagari text is split into Marathi/Hindi by marker words."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return hint if hint in {"en", "hi", "mr"} else "en"
    if len(_DEVANAGARI.findall(text)) / len(letters) < 0.3:
        return "en"
    toks = set(tokens(text))
    mr, hi = len(toks & _MARATHI), len(toks & _HINDI)
    if hi > mr:
        return "hi"
    if mr > hi:
        return "mr"
    return hint if hint in {"hi", "mr"} else "mr"  # Nanded district: Marathi is the default


def find_taluka(text: str) -> str | None:
    lowered = text.lower()
    for name in TALUKAS:
        if re.search(rf"\b{name.lower()}\b", lowered):
            return name
    for dev, name in TALUKA_DEVANAGARI.items():
        if any(t.startswith(dev) for t in tokens(text)):
            return name
    return None


_CRITICAL = re.compile(
    r"emergency|electrocut|live wire|exposed wire|fire|flood|collaps|danger|life.threatening", re.I
)
_URGENT = re.compile(r"urgent|immediately|asap|since \d+ days|many days|for days|no water", re.I)
_URGENT_DEV = {"तातडीने", "ताबडतोब", "तुरंत", "तत्काल", "आपातकाल", "धोका", "खतरा", "आग", "आगी"}


def guess_urgency(text: str) -> str:
    toks = set(tokens(text))
    if _CRITICAL.search(text) or toks & {"आग", "आगी", "धोका", "खतरा"}:
        return "CRITICAL"
    if _URGENT.search(text) or toks & _URGENT_DEV:
        return "HIGH"
    return "MEDIUM"


_SAFETY_EN = re.compile(
    r"harass|molest|rape|assault|stalk|eve.teas|abus(?:e|ed|ing)|threat|threaten|\bkill|weapon|"
    r"\bknife\b|\bgun\b|\bbomb\b|child (?:abuse|labou?r|marriage|trafficking)|"
    r"(?:abuse|harm|beat)\w* (?:a |the )?child|suicide|self.harm|live wire|exposed wire|"
    r"electrocut|short.circuit|hiv\b|confidential",
    re.I,
)
_SAFETY_DEV_STEMS = ("छेड", "छळ", "धमक", "बलात्कार", "मारहाण", "आत्महत्या", "हत्या", "विनयभंग",
                     "शोषण", "तस्करी", "उघडी तार")  # fmt: skip


def safety_signal(text: str) -> bool:
    """True when the text suggests a sensitive issue (used by policy rule P6)."""
    if _SAFETY_EN.search(text):
        return True
    toks = tokens(text)
    return any(t.startswith(_SAFETY_DEV_STEMS) for t in toks) or bool(set(toks) & {"चाकू", "बंदूक"})


# Offline only (the LLM is down): plain words for LokSetu's added categories, which have no past
# cases to vote with. English, Hindi and Marathi. The first match wins, so the order matters.
_ADDED_WORDS = {
    "X002": [
        "low voltage",
        "voltage",
        "transformer",
        "ट्रांसफार्मर",
        "ट्रान्सफॉर्मर",
        "रोहित्र",
        "व्होल्टेज",
        "वोल्टेज",
    ],
    "X003": [
        "electricity bill",
        "light bill",
        "meter reading",
        "बिजली बिल",
        "बिजली का बिल",
        "वीज बिल",
        "लाईट बिल",
    ],
    "X001": [
        "no electricity",
        "no power",
        "power cut",
        "power outage",
        "without power",
        "without electricity",
        "बिजली नहीं",
        "बिजली गुल",
        "बिजली नही",
        "वीज नाही",
        "वीज गेली",
        "लाईट नाही",
    ],
    "X004": [
        "hand pump",
        "handpump",
        "borewell",
        "bore well",
        "tube well",
        "हैंडपंप",
        "हातपंप",
        "बोअरवेल",
        "बोरवेल",
    ],
    "X005": [
        "stray dog",
        "stray dogs",
        "stray cattle",
        "dog bite",
        "आवारा कुत्त",
        "भटके कुत्र",
        "कुत्रा चावला",
    ],
    "X006": ["mosquito", "dengue", "malaria", "मच्छर", "डेंगू", "मलेरिया", "डास"],
}
ADDED_CATEGORY_WORDS: list[tuple[str, re.Pattern]] = [
    (cid, re.compile("|".join(map(re.escape, words)), re.I)) for cid, words in _ADDED_WORDS.items()
]


def added_category(text: str) -> str | None:
    return next((cid for cid, rx in ADDED_CATEGORY_WORDS if rx.search(text)), None)


_PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_AADHAAR = re.compile(r"(?<!\d)\d{4}\s?\d{4}\s?\d{4}(?!\d)")


def redact_pii(text: str) -> str:
    """Strip phone numbers, e-mails and Aadhaar-style numbers before text leaves the process."""
    text = _EMAIL.sub("[email]", text)
    text = _AADHAAR.sub("[id-number]", text)
    return _PHONE.sub("[phone]", text)


# ---------------------------------------------------------------- citizen-facing messages

ASK_TALUKA = {
    "en": "Which taluka is this in? For example: {examples}.",
    "hi": "यह किस तालुका में है? उदाहरण: {examples}।",
    "mr": "हे कोणत्या तालुक्यात आहे? उदाहरणार्थ: {examples}.",
}
CONFIRM = {
    "en": "Please check your complaint: {category}, in {place}. Urgency: {urgency}. "
    "Confirm to submit, or tell me what to change.",
    "hi": "कृपया अपनी शिकायत जांचें: {category}, स्थान: {place}। प्राथमिकता: {urgency}। "
    "जमा करने के लिए पुष्टि करें, या बताएं क्या बदलना है।",
    "mr": "कृपया तुमची तक्रार तपासा: {category}, ठिकाण: {place}. प्राधान्य: {urgency}. "
    "सादर करण्यासाठी पुष्टी करा, किंवा काय बदलायचे ते सांगा.",
}
# The category only nearly fits: read back the citizen's own problem, not the nearest label.
CONFIRM_UNLISTED = {
    "en": "Please check your complaint: {problem}, in {place}. It will go to the {dept}, and an "
    "officer will confirm the exact category. Urgency: {urgency}. "
    "Confirm to submit, or tell me what to change.",
    "hi": "कृपया अपनी शिकायत जांचें: {problem}, स्थान: {place}। यह {dept} को भेजी जाएगी और एक "
    "अधिकारी सही श्रेणी तय करेंगे। प्राथमिकता: {urgency}। "
    "जमा करने के लिए पुष्टि करें, या बताएं क्या बदलना है।",
    "mr": "कृपया तुमची तक्रार तपासा: {problem}, ठिकाण: {place}. ती {dept} कडे पाठवली जाईल आणि "
    "एक अधिकारी योग्य वर्ग ठरवतील. प्राधान्य: {urgency}. "
    "सादर करण्यासाठी पुष्टी करा, किंवा काय बदलायचे ते सांगा.",
}
REGISTERED = {
    "en": "Your complaint {ref} is registered with {dept}. Expected resolution by {date}.{extra}",
    "hi": "आपकी शिकायत {ref} {dept} में दर्ज हो गई है। अपेक्षित समाधान तिथि: {date}।{extra}",
    "mr": "तुमची तक्रार {ref} {dept} कडे नोंदवली गेली आहे. अपेक्षित निराकरण तारीख: {date}.{extra}",
}
CODE_NOTE = {
    "en": " Your access code is {code}. Keep it safe: you need it to track this complaint.",
    "hi": " आपका एक्सेस कोड {code} है। इसे संभालकर रखें: शिकायत ट्रैक करने के लिए इसकी जरूरत होगी।",
    "mr": " तुमचा ॲक्सेस कोड {code} आहे. तो जपून ठेवा: तक्रार ट्रॅक करण्यासाठी तो लागेल.",
}
HUMAN_EXTRA = {
    "en": " An officer will review it personally.",
    "hi": " एक अधिकारी इसकी व्यक्तिगत समीक्षा करेंगे।",
    "mr": " एक अधिकारी त्याची वैयक्तिकरित्या पाहणी करतील.",
}


GROUPED = {
    "en": "Your complaint {ref} is linked with {n} other report(s) about the same issue and is "
    "being handled together. Each report keeps its own reference number.",
    "hi": "आपकी शिकायत {ref} उसी समस्या की {n} अन्य शिकायतों से जोड़ी गई है और साथ में निपटाई जा "
    "रही है। हर शिकायत का अपना संदर्भ क्रमांक रहेगा।",
    "mr": "तुमची तक्रार {ref} याच समस्येच्या {n} इतर तक्रारींशी जोडली आहे आणि एकत्र हाताळली जात "
    "आहे. प्रत्येक तक्रारीचा स्वतःचा संदर्भ क्रमांक कायम राहील.",
}


RESOLUTION_ASK = {
    "en": "The department reports that the work on your complaint {ref} is done. Please check, "
    "then confirm that it is solved, or tell us it is not.",
    "hi": "विभाग ने बताया है कि आपकी शिकायत {ref} पर काम पूरा हो गया है। कृपया जांचें, फिर पुष्टि करें "
    "कि समस्या हल हो गई है, या बताएं कि नहीं हुई।",
    "mr": "विभागाने कळवले आहे की तुमच्या तक्रारीवर {ref} काम पूर्ण झाले आहे. कृपया तपासा आणि "
    "समस्या सुटली आहे का ते कळवा, किंवा सुटली नसल्यास सांगा.",
}
CLOSED_AFTER_CONFIRM = {
    "en": "Thank you. Your complaint {ref} is closed because you confirmed it is solved.",
    "hi": "धन्यवाद। आपकी शिकायत {ref} बंद कर दी गई है क्योंकि आपने पुष्टि की कि समस्या हल हो गई है।",
    "mr": "धन्यवाद. तुमची तक्रार {ref} बंद केली आहे, कारण तुम्ही समस्या सुटल्याचे कळवले.",
}


def lang(language: str) -> str:
    return language if language in {"en", "hi", "mr"} else "en"
