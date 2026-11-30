"""Every sentence the app says. Hinglish is shown in Roman and spoken from the Hindi text."""

from datetime import date
from typing import Any

from ..domain.models import FieldSpec, FieldType, LocalText

LANGUAGES = ("hi", "en", "hinglish")


def _t(hi: str, en: str, hinglish: str) -> LocalText:
    return {"hi": hi, "en": en, "hinglish": hinglish}


CATALOG: dict[str, LocalText] = {
    # Conversation
    "greeting_hi": _t(*["नमस्ते! बोलकर में आपका स्वागत है। आप हिंदी, अंग्रेज़ी या हिंग्लिश में से कौन सी भाषा बोलेंगे?"] * 3),
    "greeting_en": _t(*["Welcome to Bolkar. Please say your language: Hindi, English or Hinglish."] * 3),
    "ask_scheme": _t("आप किस योजना के लिए अप्लाई करना चाहते हैं?", "Which scheme would you like to apply for?",
                     "Aap kis yojana ke liye apply karna chahte hain?"),
    "no_schemes": _t("अभी कोई योजना उपलब्ध नहीं है।", "No schemes are available right now.", "Abhi koi yojana available nahi hai."),
    "confirm_scheme": _t("आप {name} के लिए आवेदन करना चाहते हैं, सही है?", "You want to apply for {name}. Is that right?",
                         "Aap {name} ke liye apply karna chahte hain, sahi hai?"),
    "ask_field": _t("कृपया अपना {item} बताइए।", "Please tell me your {item}.", "Kripya apna {item} bataiye."),
    "confirm_field": _t("{item}: {value}। सही है?", "{item}: {value}. Is that right?", "{item}: {value}. Sahi hai?"),
    "confirm_age": _t("आपकी उम्र {value} साल, सही है?", "You are {value} years old. Is that right?",
                      "Aapki umar {value} saal, sahi hai?"),
    "confirm_money": _t("पूरे साल की आय {value}, सही है?", "Your yearly income is {value}. Is that right?",
                        "Poore saal ki income {value}, sahi hai?"),
    "confirm_name": _t("आपका नाम {value}, सही है?", "Your name is {value}. Is that right?", "Aapka naam {value}, sahi hai?"),
    "partial": _t("मैंने सुना: {value}। आगे के नंबर बोलिए।", "I heard {value}. Please say the next digits.",
                  "Maine suna: {value}. Aage ke number boliye."),
    "unclear": _t("मुझे ठीक से सुनाई नहीं दिया, कृपया दोबारा बोलिए।", "Sorry, I could not hear you clearly. Please say it again.",
                  "Mujhe theek se sunai nahi diya, kripya dobara boliye."),
    "use_taps": _t("कोई बात नहीं। आप बड़े बटन दबाकर भी जवाब दे सकते हैं।", "No problem. You can also answer with the large buttons.",
                   "Koi baat nahi. Aap bade button dabakar bhi jawab de sakte hain."),
    "invalid": _t("यह {item} सही नहीं लग रहा।", "That does not look like a valid {item}.", "Yeh {item} sahi nahi lag raha."),
    "need_exact": _t("कृपया सही रकम बताइए। पूरे साल की आय कितने रुपये है?",
                     "Please tell me the exact amount. What is the yearly income in rupees?",
                     "Kripya exact amount bataiye. Poore saal ki income kitne rupaye hai?"),
    "retry": _t("ठीक है, फिर से बताइए।", "All right, please tell me again.", "Theek hai, phir se bataiye."),
    # Documents
    "ask_document": _t("अब {item} चाहिए। डिजिलॉकर से लाएँ, फोटो अपलोड करें, या कागज़ कैमरे को दिखाएँ?",
                       "Now I need your {item}. Fetch from DigiLocker, upload a photo, or show the paper to the camera?",
                       "Ab {item} chahiye. DigiLocker se laayen, photo upload karein, ya kagaz camera ko dikhayen?"),
    "digilocker_consent": _t("क्या आप डिजिलॉकर से {item} लाने की अनुमति देते हैं?",
                             "Do you allow Bolkar to fetch your {item} from DigiLocker?",
                             "Kya aap DigiLocker se {item} laane ki anumati dete hain?"),
    "ask_upload": _t("{item} की साफ़ फोटो चुनिए।", "Please choose a clear photo of your {item}.", "{item} ki saaf photo chuniye."),
    "ask_camera": _t("{item} कैमरे के सामने रखिए। मैं आपको बताती रहूँगी।", "Hold your {item} in front of the camera. I will guide you.",
                     "{item} camera ke saamne rakhiye. Main aapko batati rahungi."),
    "document_unreadable": _t("कागज़ ठीक से पढ़ा नहीं गया। साफ़ फोटो दोबारा दीजिए।",
                              "I could not read the paper. Please give a clearer photo.",
                              "Kagaz theek se padha nahi gaya. Saaf photo dobara dijiye."),
    "confirm_document": _t("{item} में लिखा है: {value}। सही है?", "Your {item} says: {value}. Is that right?",
                           "{item} mein likha hai: {value}. Sahi hai?"),
    "mismatch": _t("{document} में {item} {shown} है, और आपने {spoken} बताया था। कोई बात नहीं, कौन सा सही है?",
                   "Your {document} shows {item} as {shown}, and you told me {spoken}. No problem, which one is correct?",
                   "{document} mein {item} {shown} hai, aur aapne {spoken} bataya tha. Koi baat nahi, kaun sa sahi hai?"),
    # Rules
    "mismatch_kept": _t("{item}, {document} से मेल नहीं खाता। दोनों में एक जैसी जानकारी होनी चाहिए।",
                        "Your {item} does not match your {document}. Both should show the same information.",
                        "{item}, {document} se match nahi karta. Dono mein ek jaisi jaankari honi chahiye."),
    "missing_fact": _t("{item} की ज़रूरी जानकारी नहीं मिली। कृपया दोबारा दीजिए।",
                       "Some required information in your {item} is missing. Please provide it again.",
                       "{item} ki zaroori jaankari nahi mili. Kripya dobara dijiye."),
    "missing_document": _t("{item} नहीं मिला। कृपया यह कागज़ दीजिए।", "Your {item} is missing. Please add it.",
                           "{item} nahi mila. Kripya yeh kagaz dijiye."),
    "rule_failed": _t("{item} योजना के नियम के अनुसार नहीं है।", "Your {item} does not meet the scheme's rule.",
                      "{item} yojana ke niyam ke anusaar nahi hai."),
    "problems": _t("मैंने नियम जाँचे। {value} अभी ठीक करें, या ऐसे ही आगे बढ़ें?",
                   "I checked the rules. {value} Shall we fix it now, or continue anyway?",
                   "Maine niyam check kiye. {value} Abhi theek karein, ya aise hi aage badhein?"),
    "eligible": _t("अच्छी खबर! आपकी जानकारी नियमों के अनुसार है।", "Good news! Your details meet the rules.",
                   "Achhi khabar! Aapki jaankari niyamon ke anusaar hai."),
    # Review and submit
    "review": _t("{section}। {value}। सही है तो हाँ बोलिए।", "{section}. {value}. Say yes if this is right.",
                 "{section}. {value}. Sahi hai to haan boliye."),
    "review_shown": _t("{section}। सही है तो हाँ बोलिए।", "{section}. Say yes if this is right.", "{section}. Sahi hai to haan boliye."),
    "digilocker_mock": _t("डिजिलॉकर (डेमो)", "DigiLocker (demo)", "DigiLocker (demo)"),
    "ask_change": _t("क्या बदलना है? जैसे बोलिए: उम्र।", "What should I change? For example, say: age.",
                     "Kya badalna hai? Jaise boliye: umar."),
    "submit": _t("आपका फॉर्म तैयार है। जमा करने के लिए बोलिए: हाँ, सबमिट करो।", "Your form is ready. To send it, say: yes, submit.",
                 "Aapka form taiyaar hai. Jama karne ke liye boliye: haan, submit karo."),
    "otp": _t("आपके फोन पर चार अंकों का ओटीपी आया है। वह नंबर बोलिए।", "A four digit OTP was sent to your phone. Please say the number.",
              "Aapke phone par chaar ank ka OTP aaya hai. Woh number boliye."),
    "otp_wrong": _t("यह ओटीपी सही नहीं है।", "That OTP is not correct.", "Yeh OTP sahi nahi hai."),
    "submitted": _t("बधाई हो! आपका आवेदन जमा हो गया। आपका नंबर है {value}। अधिकारी जाँच करेंगे, फिर यहीं आकर नतीजा सुनिए।",
                    "Your application has been sent. Your number is {value}. An officer will check it. Come back here to hear the result.",
                    "Badhai ho! Aapka application jama ho gaya. Aapka number hai {value}. Officer check karenge, phir yahin aakar result suniye."),
    # Status
    "status_submitted": _t("आपका {name} का आवेदन अधिकारी के पास है। जाँच चल रही है। अभी आपको कुछ नहीं करना है।",
                           "Your {name} application is with the officer and is being checked. You do not need to do anything now.",
                           "Aapka {name} ka application officer ke paas hai. Check chal raha hai. Abhi aapko kuch nahi karna hai."),
    "status_approved": _t("बधाई हो! आपका {name} का आवेदन मंज़ूर हो गया। {value} अगला कदम: पैसा आपके बैंक खाते में आएगा।",
                          "Congratulations! Your {name} application is approved. {value} Next step: the money will come to your bank account.",
                          "Badhai ho! Aapka {name} ka application manzoor ho gaya. {value} Agla kadam: paisa aapke bank account mein aayega."),
    "status_rejected": _t("माफ़ कीजिए, आपका {name} का आवेदन मंज़ूर नहीं हुआ। कारण: {value} अगला कदम: सवाल हो तो ब्लॉक ऑफिस जाइए।",
                          "Sorry, your {name} application was not approved. Reason: {value} Next step: visit the block office if you have questions.",
                          "Maaf kijiye, aapka {name} ka application manzoor nahi hua. Kaaran: {value} Agla kadam: sawaal ho to block office jaiye."),
    "status_correction": _t("आपके {name} के आवेदन में एक सुधार चाहिए। कारण: {value} अगला कदम: क्या अभी ठीक करें?",
                            "Your {name} application needs a correction. Reason: {value} Next step: shall we fix it now?",
                            "Aapke {name} ke application mein ek sudhaar chahiye. Kaaran: {value} Agla kadam: kya abhi theek karein?"),
    # Buttons
    "yes": _t("हाँ, सही है", "Yes, correct", "Haan, sahi hai"),
    "no": _t("नहीं, बदलें", "No, change", "Nahi, badlein"),
    "allow": _t("हाँ, अनुमति है", "Yes, allow", "Haan, allow"),
    "deny": _t("नहीं", "No", "Nahi"),
    "digilocker": _t("डिजिलॉकर", "DigiLocker", "DigiLocker"),
    "upload": _t("फोटो अपलोड", "Upload photo", "Photo upload"),
    "camera": _t("कैमरा", "Camera", "Camera"),
    "document": _t("कागज़ वाला: {value}", "In document: {value}", "Kagaz wala: {value}"),
    "spoken": _t("मेरा बताया: {value}", "What I said: {value}", "Mera bataya: {value}"),
    "fix": _t("अभी ठीक करें", "Fix now", "Abhi theek karein"),
    "continue": _t("ऐसे ही आगे बढ़ें", "Continue anyway", "Aise hi aage badhein"),
    "submit_button": _t("हाँ, सबमिट करो", "Yes, submit", "Haan, submit karo"),
    "new": _t("नया आवेदन", "New application", "Naya application"),
    "refresh": _t("स्थिति सुनें", "Hear status", "Status suniye"),
    # Form preview
    "personal": _t("आपकी जानकारी", "Your details", "Aapki jaankari"),
    "bank": _t("आय और बैंक", "Income and bank", "Income aur bank"),
    "documents": _t("कागज़", "Documents", "Kagaz"),
    "attached": _t("जुड़ा है", "Attached", "Attached hai"),
    "full_name": _t("नाम", "name", "naam"),
    "date_of_birth": _t("जन्म तारीख", "date of birth", "janm tareekh"),
    "income": _t("आय", "income", "income"),
    "issue_date": _t("जारी तारीख", "issue date", "jaari tareekh"),
    "number": _t("नंबर", "number", "number"),
    "ifsc": _t("आईएफएससी", "IFSC", "IFSC"),
    "state": _t("राज्य", "state", "rajya"),
    # Camera guidance
    "frame_ok": _t("बहुत अच्छा, ऐसे ही रखिए।", "Very good, hold still.", "Bahut achha, aise hi rakhiye."),
    "frame_dark": _t("रोशनी कम है।", "There is too little light.", "Roshni kam hai."),
    "frame_bright": _t("रोशनी बहुत तेज़ है।", "The light is too bright.", "Roshni bahut tez hai."),
    "frame_far": _t("थोड़ा पास लाइए।", "Please bring it closer.", "Thoda paas laiye."),
    "frame_blur": _t("थोड़ा स्थिर रखिए।", "Please hold it steady.", "Thoda sthir rakhiye."),
}


def say(key: str, lang: str, **values: Any) -> str:
    local = {k: pick(v, lang) if isinstance(v, dict) else v for k, v in values.items()}
    return pick(CATALOG[key], lang).format(**local)


def all_languages(key: str, **values: Any) -> LocalText:
    return {lang: say(key, lang, **values) for lang in LANGUAGES}


def pick(text: LocalText, lang: str) -> str:
    return text.get(lang) or text.get("en") or next(iter(text.values()), "")


def voice(lang: str) -> str:
    """Language whose text is read aloud: Hinglish is spoken from Devanagari."""
    return "en" if lang == "en" else "hi"


def field_value(field: FieldSpec, value: Any, lang: str, spoken: bool = False) -> str:
    match field.type:
        case FieldType.DIGITS:
            return digit_groups(str(value), spoken)
        case FieldType.MONEY:
            return money(value, lang, spoken)
        case FieldType.CHOICE:
            return next((pick(c.label, lang) for c in field.choices if c.value == value), str(value))
        case FieldType.IFSC:
            return " ".join(value) if spoken else value
    return str(value)


def document_value(key: str, value: Any, lang: str, spoken: bool = False) -> str:
    if key == "income":
        return money(int(value), lang, spoken)
    if key == "number":
        return digit_groups(str(value), spoken)
    if key in ("date_of_birth", "issue_date"):
        return full_date(str(value), lang)
    if key == "ifsc" and spoken:
        return " ".join(str(value))
    return str(value)


_MONTHS = {
    "hi": "जनवरी फरवरी मार्च अप्रैल मई जून जुलाई अगस्त सितंबर अक्टूबर नवंबर दिसंबर".split(),
    "en": "January February March April May June July August September October November December".split(),
}


def full_date(iso: str, lang: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day.day} {_MONTHS.get(lang, _MONTHS['en'])[day.month - 1]} {day.year}"


def digit_groups(digits: str, spoken: bool = False) -> str:
    groups = [digits[i:i + 4] for i in range(0, len(digits), 4)]
    return ", ".join(" ".join(g) for g in groups) if spoken else " ".join(groups)


def money(amount: int, lang: str, spoken: bool = False) -> str:
    if not spoken:
        return "₹" + indian_commas(amount)
    crore, rest = divmod(amount, 10_000_000)
    lakh, rest = divmod(rest, 100_000)
    thousand, rest = divmod(rest, 1_000)
    names = ("crore", "lakh", "thousand", "rupees") if lang == "en" else ("करोड़", "लाख", "हज़ार", "रुपये")
    parts = [f"{n} {name}" for n, name in zip((crore, lakh, thousand), names) if n]
    if rest or not parts:
        parts.append(str(rest))
    return " ".join([*parts, names[3]])


def indian_commas(amount: int) -> str:
    head, tail = str(amount)[:-3], str(amount)[-3:]
    while head:
        head, tail = head[:-2], f"{head[-2:]},{tail}"
    return tail
