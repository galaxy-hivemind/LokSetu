"""Helpers for the phone line: webhook signature check, signed speech URLs, TwiML, prompts.

The line speaks the Twilio voice-webhook format (TwiML). Any provider that can POST call events to
a URL and play an audio URL can be put in front of it by changing only this file and the routes.

Security rules
- Every webhook must carry a valid `X-Twilio-Signature` (HMAC-SHA1 of URL + form fields, keyed with
  the account's auth token). Without the token configured the line is off, never open.
- Speech URLs are signed and expire, so nobody can use `/telephony/tts` as a free voice service.
- Recordings are fetched only from api.twilio.com, and deleted there once transcribed.
"""

import base64
import hashlib
import hmac
import time
from contextvars import ContextVar
from urllib.parse import quote, urlparse
from xml.sax.saxutils import escape

from fastapi import HTTPException, Request
from fastapi.responses import Response

from app.config import get_settings

SPEECH_URL_TTL = 3600
CHUNK_CHARS = 240
# Sarvam's speech-to-text accepts at most 30 seconds of audio per request.
MAX_RECORD_SECONDS = 29

# The browser phone simulator drives the same call handlers without a telephone provider. While it
# does, links in the reply are relative to this API, and the caller's audio comes from the browser.
SIM: ContextVar[bool] = ContextVar("loksetu_phone_sim", default=False)
SIM_AUDIO: ContextVar[tuple[bytes, str, str] | None] = ContextVar("loksetu_sim_audio", default=None)


class TelephonyOff(HTTPException):
    def __init__(self) -> None:
        super().__init__(503, "The phone line is not set up on this server")


def ready() -> bool:
    s = get_settings()
    return bool(s.twilio_auth_token and s.public_api_url and s.sarvam_api_key)


def base_url() -> str:
    if SIM.get():
        return ""
    s = get_settings()
    if not (s.twilio_auth_token and s.public_api_url):
        raise TelephonyOff()
    return s.public_api_url.rstrip("/")


def url_for(path: str) -> str:
    return base_url() + path


# ---------------------------------------------------------------- webhook signature


def twilio_signature(token: str, url: str, params: dict[str, str]) -> str:
    data = url + "".join(k + params[k] for k in sorted(params))
    digest = hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()
    return base64.b64encode(digest).decode()


async def verified_form(request: Request) -> dict[str, str]:
    """The form fields of a Twilio webhook, after checking it really came from Twilio."""
    token = get_settings().twilio_auth_token
    base = base_url()
    form = await request.form()
    params = {k: str(v) for k, v in form.items()}
    url = base + request.url.path + (f"?{request.url.query}" if request.url.query else "")
    given = request.headers.get("X-Twilio-Signature", "")
    if not given or not hmac.compare_digest(given, twilio_signature(token, url, params)):
        raise HTTPException(403, "Invalid signature")
    return params


# ---------------------------------------------------------------- signed speech URLs


def _speech_sig(lang: str, exp: int, text: str) -> str:
    from app.auth import jwt_secret

    msg = f"{lang}|{exp}|{text}".encode()
    return hmac.new(jwt_secret().encode(), msg, hashlib.sha256).hexdigest()[:32]


def speech_url(text: str, lang: str) -> str:
    exp = int(time.time()) + SPEECH_URL_TTL
    return (
        f"{url_for('/telephony/tts')}?l={lang}&e={exp}&s={_speech_sig(lang, exp, text)}"
        f"&t={quote(text, safe='')}"
    )


def speech_url_valid(text: str, lang: str, exp: int, sig: str) -> bool:
    return exp >= time.time() and hmac.compare_digest(sig, _speech_sig(lang, exp, text))


def chunks(text: str, size: int = CHUNK_CHARS) -> list[str]:
    """Split on sentence ends so each spoken piece stays short."""
    out: list[str] = []
    cur = ""
    for sentence in text.replace("।", "।|").replace(". ", ".|").replace("? ", "?|").split("|"):
        sentence = sentence.strip()
        if not sentence:
            continue
        if cur and len(cur) + len(sentence) + 1 > size:
            out.append(cur)
            cur = ""
        while len(sentence) > size:  # a very long sentence: cut at a space
            cut = sentence.rfind(" ", 0, size)
            cut = cut if cut > 0 else size
            out.append((cur + " " + sentence[:cut]).strip())
            cur, sentence = "", sentence[cut:].strip()
        cur = f"{cur} {sentence}".strip()
    if cur:
        out.append(cur)
    return out


# ---------------------------------------------------------------- TwiML


def say(text: str, lang: str) -> str:
    return "".join(f"<Play>{escape(speech_url(c, lang))}</Play>" for c in chunks(text))


def digits_spoken(digits: str) -> str:
    """'000123' -> '0, 0, 0, 1, 2, 3,' so each digit is said on its own."""
    return ", ".join(digits) + ","


def gather(action: str, inner: str, num_digits: int, timeout: int = 8) -> str:
    return (
        f'<Gather input="dtmf" numDigits="{num_digits}" timeout="{timeout}" '
        f'action="{escape(url_for(action))}" method="POST">{inner}</Gather>'
    )


def record(action: str) -> str:
    return (
        f'<Record action="{escape(url_for(action))}" method="POST" '
        f'maxLength="{MAX_RECORD_SECONDS}" timeout="5" '
        'finishOnKey="#" playBeep="true" trim="trim-silence"/>'
    )


def redirect(path: str) -> str:
    return f'<Redirect method="POST">{escape(url_for(path))}</Redirect>'


def twiml(*parts: str, hangup: bool = False) -> Response:
    body = "".join(parts) + ("<Hangup/>" if hangup else "")
    xml = f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>'
    return Response(xml, media_type="text/xml")


def twiml_text_only(message: str) -> Response:
    """When speech is unavailable: Twilio's built-in voice, in English, then hang up."""
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?><Response>'
        f'<Say language="en-IN">{escape(message)}</Say><Hangup/></Response>'
    )
    return Response(xml, media_type="text/xml")


def recording_host_ok(url: str) -> bool:
    p = urlparse(url)
    return p.scheme == "https" and p.hostname == "api.twilio.com"


# ---------------------------------------------------------------- prompts (en / hi / mr)

LANG_MENU = [
    ("mr", "लोकसेतू मध्ये आपले स्वागत आहे. मराठीसाठी एक दाबा."),
    ("hi", "हिंदी के लिए दो दबाएं."),
    ("en", "For English, press three."),
]
DIGIT_LANG = {"1": "mr", "2": "hi", "3": "en"}

P = {
    "menu": {
        "en": "Press 1 to register a new complaint. Press 2 to check a complaint you made.",
        "hi": "नई शिकायत दर्ज करने के लिए एक दबाएं। पहले की शिकायत की स्थिति जानने के लिए दो दबाएं।",
        "mr": "नवीन तक्रार नोंदवण्यासाठी एक दाबा. आधीच्या तक्रारीची स्थिती जाणण्यासाठी दोन दाबा.",
    },
    "speak": {
        "en": "After the beep, tell me your problem and the name of your village and taluka. "
        "When you finish, press the hash key.",
        "hi": "बीप के बाद अपनी समस्या बताइए, और अपने गांव और तालुका का नाम बताइए। "
        "पूरा होने पर हैश की दबाएं।",
        "mr": "बीप नंतर तुमची समस्या सांगा, आणि तुमच्या गावाचे व तालुक्याचे नाव सांगा. "
        "सांगून झाल्यावर हॅश की दाबा.",
    },
    "again_speak": {
        "en": "After the beep, please tell me again. Press the hash key when you finish.",
        "hi": "बीप के बाद कृपया फिर से बताइए। पूरा होने पर हैश की दबाएं।",
        "mr": "बीप नंतर कृपया पुन्हा सांगा. सांगून झाल्यावर हॅश की दाबा.",
    },
    "no_speech": {
        "en": "Sorry, I could not hear you clearly.",
        "hi": "क्षमा कीजिए, मुझे आपकी आवाज़ साफ़ सुनाई नहीं दी।",
        "mr": "क्षमा करा, मला तुमचा आवाज नीट ऐकू आला नाही.",
    },
    "confirm_keys": {
        "en": "To submit this complaint, press 1. To tell me again, press 2.",
        "hi": "यह शिकायत दर्ज करने के लिए एक दबाएं। दोबारा बताने के लिए दो दबाएं।",
        "mr": "ही तक्रार नोंदवण्यासाठी एक दाबा. पुन्हा सांगण्यासाठी दोन दाबा.",
    },
    "registered": {
        "en": "Your complaint is registered with {dept}.{extra} Your complaint number is {ref}. "
        "Your secret code is {code}. Please write both down. I will say them once more. "
        "Complaint number {ref}. Secret code {code}.",
        "hi": "आपकी शिकायत {dept} में दर्ज हो गई है।{extra} आपका शिकायत क्रमांक {ref} है। "
        "आपका गोपनीय कोड {code} है। कृपया दोनों लिख लें। मैं एक बार फिर बताती हूँ। "
        "शिकायत क्रमांक {ref}। गोपनीय कोड {code}।",
        "mr": "तुमची तक्रार {dept} कडे नोंदवली गेली आहे.{extra} तुमचा तक्रार क्रमांक {ref} आहे. "
        "तुमचा गोपनीय कोड {code} आहे. कृपया दोन्ही लिहून ठेवा. मी पुन्हा एकदा सांगते. "
        "तक्रार क्रमांक {ref}. गोपनीय कोड {code}.",
    },
    "human_extra": {
        "en": " An officer will look at it personally.",
        "hi": " एक अधिकारी इसे व्यक्तिगत रूप से देखेंगे।",
        "mr": " एक अधिकारी ती वैयक्तिकरित्या पाहतील.",
    },
    "thanks": {
        "en": "Thank you for calling LokSetu. Goodbye.",
        "hi": "लोकसेतू को कॉल करने के लिए धन्यवाद। नमस्कार।",
        "mr": "लोकसेतू ला कॉल केल्याबद्दल धन्यवाद. नमस्कार.",
    },
    "ask_ref": {
        "en": "Please enter your six digit complaint number.",
        "hi": "कृपया अपना छह अंकों का शिकायत क्रमांक दबाएं।",
        "mr": "कृपया तुमचा सहा अंकी तक्रार क्रमांक दाबा.",
    },
    "ask_code": {
        "en": "Now enter your six digit secret code.",
        "hi": "अब अपना छह अंकों का गोपनीय कोड दबाएं।",
        "mr": "आता तुमचा सहा अंकी गोपनीय कोड दाबा.",
    },
    "not_found": {
        "en": "Sorry, I could not find a complaint with that number and code.",
        "hi": "क्षमा कीजिए, इस क्रमांक और कोड की कोई शिकायत नहीं मिली।",
        "mr": "क्षमा करा, या क्रमांक आणि कोडची तक्रार सापडली नाही.",
    },
    "status": {
        "en": "Your complaint is {state}. It is expected to be resolved by {date}.",
        "hi": "आपकी शिकायत {state}। इसके निपटारे की अपेक्षित तिथि {date} है।",
        "mr": "तुमची तक्रार {state}. निराकरणाची अपेक्षित तारीख {date} आहे.",
    },
    "status_closed": {
        "en": "Your complaint is {state}.",
        "hi": "आपकी शिकायत {state}।",
        "mr": "तुमची तक्रार {state}.",
    },
    "feedback_keys": {
        "en": "If the problem is really solved, press 1. If it is not solved, press 2.",
        "hi": "अगर समस्या सच में हल हो गई है तो एक दबाएं। अगर हल नहीं हुई है तो दो दबाएं।",
        "mr": "समस्या खरोखर सुटली असेल तर एक दाबा. सुटली नसेल तर दोन दाबा.",
    },
    "work_done": {
        "en": "Namaskar, this is LokSetu calling about your complaint number {ref} "
        "with {dept}. The department says the work is finished.",
        "hi": "नमस्कार, लोकसेतू से बोल रहे हैं। {dept} में दर्ज आपकी शिकायत क्रमांक {ref} के बारे में। "
        "विभाग का कहना है कि काम पूरा हो गया है।",
        "mr": "नमस्कार, लोकसेतू मधून बोलत आहोत. {dept} कडे नोंदवलेल्या तुमच्या तक्रार क्रमांक {ref} "
        "बद्दल. विभागाच्या म्हणण्यानुसार काम पूर्ण झाले आहे.",
    },
    "case_closed": {
        "en": "Namaskar, this is LokSetu calling about your complaint number {ref} "
        "with {dept}. The officer has closed it as resolved.",
        "hi": "नमस्कार, लोकसेतू से बोल रहे हैं। {dept} में दर्ज आपकी शिकायत क्रमांक {ref} के बारे में। "
        "अधिकारी ने इसे हल मानकर बंद कर दिया है।",
        "mr": "नमस्कार, लोकसेतू मधून बोलत आहोत. {dept} कडे नोंदवलेल्या तुमच्या तक्रार क्रमांक {ref} "
        "बद्दल. अधिकाऱ्यांनी ती सुटली म्हणून बंद केली आहे.",
    },
    "closed_thanks": {
        "en": "Thank you for confirming. Your complaint stays closed.",
        "hi": "पुष्टि करने के लिए धन्यवाद। आपकी शिकायत बंद ही रहेगी।",
        "mr": "खात्री केल्याबद्दल धन्यवाद. तुमची तक्रार बंदच राहील.",
    },
    "confirmed": {
        "en": "Thank you. We have closed your complaint.",
        "hi": "धन्यवाद। हमने आपकी शिकायत बंद कर दी है।",
        "mr": "धन्यवाद. आम्ही तुमची तक्रार बंद केली आहे.",
    },
    "disputed": {
        "en": "Sorry about that. We have reopened your complaint and sent it to a senior officer.",
        "hi": "इसके लिए खेद है। हमने आपकी शिकायत फिर से खोल दी है और वरिष्ठ अधिकारी को भेज दी है।",
        "mr": "याबद्दल क्षमस्व. आम्ही तुमची तक्रार पुन्हा उघडली असून वरिष्ठ अधिकाऱ्याकडे पाठवली आहे.",
    },
    "problem": {
        "en": "Sorry, something went wrong on our side. Please call again in a few minutes.",
        "hi": "क्षमा कीजिए, हमारी तरफ से कुछ गड़बड़ हुई। कृपया कुछ मिनट बाद फिर कॉल करें।",
        "mr": "क्षमा करा, आमच्याकडून काहीतरी चूक झाली. कृपया काही मिनिटांनी पुन्हा कॉल करा.",
    },
    "busy": {
        "en": "You have called many times today. Please try again later.",
        "hi": "आपने आज कई बार कॉल किया है। कृपया बाद में फिर कोशिश करें।",
        "mr": "तुम्ही आज अनेक वेळा कॉल केला आहे. कृपया नंतर पुन्हा प्रयत्न करा.",
    },
    "no_input": {
        "en": "I did not get any key press.",
        "hi": "मुझे कोई बटन दबाया हुआ नहीं मिला।",
        "mr": "मला कोणतेही बटन दाबलेले मिळाले नाही.",
    },
    "too_many": {
        "en": "Please call again when you are ready. Goodbye.",
        "hi": "तैयार होने पर कृपया फिर कॉल करें। नमस्कार।",
        "mr": "तयार झाल्यावर कृपया पुन्हा कॉल करा. नमस्कार.",
    },
}

STATE_WORDS = {
    "received": {
        "en": "received and sent to {dept}",
        "hi": "मिल गई है और {dept} को भेजी गई है",
        "mr": "मिळाली असून {dept} कडे पाठवली आहे",
    },
    "review": {
        "en": "being looked at personally by an officer of {dept}",
        "hi": "{dept} के एक अधिकारी द्वारा व्यक्तिगत रूप से देखी जा रही है",
        "mr": "{dept} च्या अधिकाऱ्याकडून वैयक्तिकरित्या पाहिली जात आहे",
    },
    "working": {
        "en": "being worked on by {dept}",
        "hi": "{dept} द्वारा हल की जा रही है",
        "mr": "{dept} कडून हाताळली जात आहे",
    },
    "solved": {
        "en": "marked as solved by {dept}",
        "hi": "{dept} द्वारा हल मानी गई है",
        "mr": "{dept} ने सोडवल्याचे नोंदवले आहे",
    },
    "closed": {
        "en": "closed",
        "hi": "बंद हो चुकी है",
        "mr": "बंद झाली आहे",
    },
    "reopened": {
        "en": "reopened and sent to a senior officer",
        "hi": "फिर से खोली गई है और वरिष्ठ अधिकारी को भेजी गई है",
        "mr": "पुन्हा उघडली असून वरिष्ठ अधिकाऱ्याकडे पाठवली आहे",
    },
    "other": {
        "en": "being looked at by {dept}",
        "hi": "{dept} द्वारा देखी जा रही है",
        "mr": "{dept} कडून पाहिली जात आहे",
    },
}
STATUS_KEY = {
    "SUBMITTED": "received",
    "ROUTED": "received",
    "HUMAN_REVIEW": "review",
    "IN_PROGRESS": "working",
    "RESOLVED_PENDING_CONFIRMATION": "solved",
    "CLOSED": "closed",
    "REOPENED": "reopened",
}
