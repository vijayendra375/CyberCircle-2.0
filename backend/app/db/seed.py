"""Synthetic demo data seeding.

All content is fictional: reserved ``.example`` domains, invented people and
messages, no real personal data. Seeding is idempotent and only runs when the
demo student account is absent; use ``--reset`` to rebuild the demo data.
"""

from __future__ import annotations

import argparse
import hashlib
from datetime import timedelta
from urllib.parse import urlparse

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.core.time import utcnow
from app.db.base import Database
from app.models import (
    AiStatus,
    AuditLog,
    CommunityAlert,
    CommunityReport,
    Evidence,
    EvidenceClass,
    ExplanationSource,
    Finding,
    FindingCategory,
    Freshness,
    Language,
    Lesson,
    LessonProgress,
    LessonStatus,
    MessageScan,
    PrivacySettings,
    QuizAttempt,
    QuizQuestion,
    ReportCluster,
    ReportStatus,
    RiskAssessment,
    RiskLevel,
    Role,
    Scan,
    ScanKind,
    ScanStatus,
    Severity,
    ThreatItem,
    UrlScan,
    User,
    UserSession,
)

STUDENT_EMAIL = "student@demo.cybercircle.example"
STUDENT_PASSWORD = "DemoStudent!2026"
MODERATOR_EMAIL = "moderator@demo.cybercircle.example"
MODERATOR_PASSWORD = "DemoModerator!2026"
PARENT_EMAIL = "parent@demo.cybercircle.example"
PARENT_PASSWORD = "DemoParent!2026"


# --------------------------------------------------------------------------- #
# Lessons (7 topics × 2 languages, fictional examples only)
# --------------------------------------------------------------------------- #

LESSONS: list[dict] = [
    {
        "slug": "suspicious-messages-en",
        "title": "Spotting suspicious messages",
        "language": Language.en,
        "module": "suspicious_messages",
        "difficulty": 1,
        "duration_min": 6,
        "objectives": [
            "Name the common warning signs in a message",
            "Decide when to pause and verify",
        ],
        "content": (
            "## Why messages can be risky\n\n"
            "Messages are easy to fake. Anyone can copy a school logo, write "
            "\"official\", and send the same text to thousands of people. The goal is "
            "usually to make you act before you think.\n\n"
            "## Warning signs\n\n"
            "- Urgency: \"act within 10 minutes\" or \"your account will be closed\".\n"
            "- Requests for passwords, OTPs, PINs or card details.\n"
            "- Unexpected links or attachments.\n"
            "- Offers that are too good to be true.\n"
            "- A sender address that does not match the organisation.\n\n"
            "## What to do\n\n"
            "Pause. Verify through an official channel you already trust — an app, a "
            "phone number from the school website, or a teacher you know. Never reply "
            "with codes or passwords.\n\n"
            "These signs are indicators, not proof. A message can have one sign and "
            "still be legitimate, so check before you act."
        ),
    },
    {
        "slug": "suspicious-messages-hi",
        "title": "संदिग्ध संदेशों को पहचानना",
        "language": Language.hi,
        "module": "suspicious_messages",
        "difficulty": 1,
        "duration_min": 6,
        "objectives": [
            "संदेश में चेतावनी के सामान्य संकेत बताना",
            "कब रुककर पुष्टि करनी है, यह तय करना",
        ],
        "content": (
            "## संदेश जोखिम भरे क्यों हो सकते हैं\n\n"
            "संदेश आसानी से नकली बनाए जा सकते हैं। कोई भी स्कूल का लोगो कॉपी कर सकता "
            "है, \"आधिकारिक\" लिख सकता है और एक ही संदेश हज़ारों लोगों को भेज सकता है। "
            "मकसद अक्सर यह होता है कि आप सोचने से पहले कार्रवाई कर दें।\n\n"
            "## चेतावनी के संकेत\n\n"
            "- जल्दबाज़ी: \"10 मिनट में कार्रवाई करें\" या \"आपका खाता बंद हो जाएगा\"।\n"
            "- पासवर्ड, OTP, PIN या कार्ड विवरण माँगना।\n"
            "- अचानक मिले लिंक या अटैचमेंट।\n"
            "- बहुत अच्छे लगने वाले ऑफ़र।\n"
            "- ऐसा प्रेषक पता जो संस्था से मेल नहीं खाता।\n\n"
            "## क्या करें\n\n"
            "रुकें। किसी भरोसेमंद आधिकारिक माध्यम से पुष्टि करें — ऐप, स्कूल की "
            "वेबसाइट पर दिया नंबर, या जाना-पहचाना शिक्षक। कभी भी कोड या पासवर्ड का "
            "जवाब न दें।\n\n"
            "ये संकेत सबूत नहीं हैं। किसी संदेश में एक संकेत हो सकता है और वह "
            "वास्तविक भी हो सकता है, इसलिए कार्रवाई से पहले जाँच करें।"
        ),
    },
    {
        "slug": "impersonation-en",
        "title": "Recognizing impersonation",
        "language": Language.en,
        "module": "impersonation",
        "difficulty": 1,
        "duration_min": 5,
        "objectives": [
            "Explain how impersonation works",
            "Check sender identity through official channels",
        ],
        "content": (
            "## Copying a trusted identity\n\n"
            "Impersonation means someone pretends to be a person or organisation you "
            "trust: a school, a bank, a delivery company or even a friend.\n\n"
            "## Common tricks\n\n"
            "- Using a display name like \"IT Support\" or \"Principal's Office\".\n"
            "- Copying logos and official-sounding language.\n"
            "- Explaining away small details (\"our system changed\").\n"
            "- Moving the conversation to a personal chat or phone number.\n\n"
            "## How to check\n\n"
            "Look at the actual address or number, not just the name shown. Contact the "
            "organisation using details from its official website. Ask a teacher or "
            "parent if you are unsure.\n\n"
            "Legitimate organisations do not ask for passwords or one-time codes. If "
            "someone does, stop and verify."
        ),
    },
    {
        "slug": "impersonation-hi",
        "title": "प्रतिरूपण को पहचानना",
        "language": Language.hi,
        "module": "impersonation",
        "difficulty": 1,
        "duration_min": 5,
        "objectives": [
            "प्रतिरूपण कैसे होता है, समझाना",
            "आधिकारिक माध्यम से प्रेषक की पहचान जाँचना",
        ],
        "content": (
            "## भरोसेमंद पहचान की नकल\n\n"
            "प्रतिरूपण का मतलब है किसी ऐसे व्यक्ति या संस्था का रूप धारण करना जिस पर "
            "आप भरोसा करते हैं: स्कूल, बैंक, डिलीवरी कंपनी या कोई मित्र।\n\n"
            "## आम चालें\n\n"
            "- \"IT सहायता\" या \"प्रधानाचार्य कार्यालय\" जैसा नाम दिखाना।\n"
            "- लोगो कॉपी करना और आधिकारिक भाषा का इस्तेमाल करना।\n"
            "- छोटी बातों को सफ़ाई से समझाना (\"हमारा सिस्टम बदल गया\")।\n"
            "- बातचीत को निजी चैट या फ़ोन नंबर पर ले जाना।\n\n"
            "## कैसे जाँचें\n\n"
            "दिखाए गए नाम के बजाय असली पता या नंबर देखें। संस्था से उसकी आधिकारिक "
            "वेबसाइट पर दिए विवरण से संपर्क करें। संदेह हो तो शिक्षक या माता-पिता से "
            "पूछें।\n\n"
            "वास्तविक संस्थाएँ पासवर्ड या वन-टाइम कोड नहीं माँगतीं। अगर कोई माँगे, तो "
            "रुकें और पुष्टि करें।"
        ),
    },
    {
        "slug": "password-safety-en",
        "title": "Passwords and one-time codes",
        "language": Language.en,
        "module": "password_safety",
        "difficulty": 1,
        "duration_min": 5,
        "objectives": [
            "Build a strong, memorable password habit",
            "Never share OTPs or passwords",
        ],
        "content": (
            "## Passwords and one-time codes\n\n"
            "Your password is the key to your accounts. A one-time code (OTP) is a "
            "second key that proves it is really you.\n\n"
            "## Good habits\n\n"
            "- Use a long passphrase you can remember: four unrelated words beat "
            "\"Summer2024!\".\n"
            "- Never reuse the same password on important accounts.\n"
            "- Turn on two-step verification where it is available.\n"
            "- Never share passwords or OTPs — not with friends, not with \"support "
            "staff\", not with anyone who messages you.\n\n"
            "## If something goes wrong\n\n"
            "Change the password immediately, sign out other sessions, and tell a "
            "trusted adult. If money or school accounts are involved, report it to the "
            "school or the service.\n\n"
            "A real support team will never ask you to read out a code."
        ),
    },
    {
        "slug": "password-safety-hi",
        "title": "पासवर्ड और वन-टाइम कोड",
        "language": Language.hi,
        "module": "password_safety",
        "difficulty": 1,
        "duration_min": 5,
        "objectives": [
            "मज़बूत और याद रहने वाली पासवर्ड आदत बनाना",
            "OTP और पासवर्ड कभी साझा न करना",
        ],
        "content": (
            "## पासवर्ड और वन-टाइम कोड\n\n"
            "आपका पासवर्ड आपके खातों की चाबी है। वन-टाइम कोड (OTP) दूसरी चाबी है जो "
            "साबित करती है कि यह वाकई आप हैं।\n\n"
            "## अच्छी आदतें\n\n"
            "- लंबा पासफ़्रेज़ चुनें जो याद रहे: चार असंबंधित शब्द \"Summer2024!\" से "
            "बेहतर हैं।\n"
            "- महत्वपूर्ण खातों पर एक ही पासवर्ड दोबारा इस्तेमाल न करें।\n"
            "- जहाँ उपलब्ध हो, दो-चरणीय सत्यापन चालू करें।\n"
            "- पासवर्ड या OTP कभी साझा न करें — न दोस्तों के साथ, न \"सहायता कर्मचारी\" "
            "के साथ, न किसी संदेश भेजने वाले के साथ।\n\n"
            "## अगर कुछ गलत हो जाए\n\n"
            "तुरंत पासवर्ड बदलें, अन्य सत्रों से साइन आउट करें और किसी भरोसेमंद वयस्क "
            "को बताएं। पैसे या स्कूल खातों का मामला हो तो स्कूल या सेवा को रिपोर्ट "
            "करें।\n\n"
            "असली सहायता टीम कभी कोड पढ़कर नहीं माँगती।"
        ),
    },
    {
        "slug": "payment-pressure-en",
        "title": "Payment pressure and prize scams",
        "language": Language.en,
        "module": "payment_pressure",
        "difficulty": 2,
        "duration_min": 6,
        "objectives": [
            "Recognise advance-fee patterns",
            "Refuse to pay and verify through official channels",
        ],
        "content": (
            "## When money is the goal\n\n"
            "Many scams end with a request for money: a \"processing fee\" for a prize, "
            "a \"refund\" that needs your bank details, or an urgent payment to "
            "\"unlock\" an account.\n\n"
            "## Patterns to recognise\n\n"
            "- You must pay a small amount to receive something larger.\n"
            "- The payment method is unusual: gift cards, UPI to a personal ID, crypto.\n"
            "- There is a deadline and a threat of losing the offer.\n"
            "- The sender refuses to use official channels.\n\n"
            "## Stay safe\n\n"
            "Do not pay. Verify the organisation through its official website or a "
            "phone number you look up yourself. Talk to a parent, teacher or guardian "
            "before sending money to anyone you met online.\n\n"
            "Real prizes and refunds do not require advance payments."
        ),
    },
    {
        "slug": "payment-pressure-hi",
        "title": "भुगतान का दबाव और इनाम धोखाधड़ी",
        "language": Language.hi,
        "module": "payment_pressure",
        "difficulty": 2,
        "duration_min": 6,
        "objectives": [
            "अग्रिम शुल्क वाले पैटर्न पहचानना",
            "भुगतान से इनकार करना और आधिकारिक माध्यम से पुष्टि करना",
        ],
        "content": (
            "## जब मकसद पैसा हो\n\n"
            "कई धोखाधड़ी अंत में पैसे की माँग पर आती हैं: इनाम के लिए \"प्रोसेसिंग "
            "शुल्क\", \"रिफ़ंड\" के लिए बैंक विवरण, या खाता \"खोलने\" के लिए तुरंत "
            "भुगतान।\n\n"
            "## पहचानने योग्य पैटर्न\n\n"
            "- बड़ा कुछ पाने के लिए छोटी रकम देनी हो।\n"
            "- भुगतान का तरीका असामान्य: गिफ़्ट कार्ड, किसी निजी UPI आईडी पर पैसा, "
            "क्रिप्टो।\n"
            "- समय-सीमा और ऑफ़र छिनने की धमकी।\n"
            "- प्रेषक आधिकारिक माध्यम अपनाने से इनकार करे।\n\n"
            "## सुरक्षित रहें\n\n"
            "भुगतान न करें। संस्था की पुष्टि उसकी आधिकारिक वेबसाइट या स्वयं खोजे गए "
            "नंबर से करें। ऑनलाइन मिले किसी को पैसे भेजने से पहले माता-पिता, शिक्षक या "
            "अभिभावक से बात करें।\n\n"
            "असली इनाम और रिफ़ंड के लिए पहले भुगतान नहीं करना होता।"
        ),
    },
    {
        "slug": "suspicious-links-en",
        "title": "Checking links before you click",
        "language": Language.en,
        "module": "suspicious_links",
        "difficulty": 2,
        "duration_min": 7,
        "objectives": [
            "Read a domain name correctly",
            "Recognise lookalike and shortened links",
        ],
        "content": (
            "## Before you click\n\n"
            "A link can look familiar and still lead somewhere else. Scammers use "
            "misspelled domains (sch00l instead of school), extra words "
            "(school-login.verify-account.example) and lookalike letters from other "
            "alphabets.\n\n"
            "## Quick checks\n\n"
            "- Read the domain from right to left: the part just before the final "
            "\".example\" is the real site.\n"
            "- Watch for numbers replacing letters and unusual hyphens.\n"
            "- Be suspicious of links in unexpected messages, even from known "
            "contacts.\n"
            "- Hover or long-press to preview the address before tapping.\n\n"
            "## If you already clicked\n\n"
            "Close the page. Do not enter any information. If you typed a password, "
            "change it and tell a trusted adult.\n\n"
            "Shortened links hide their destination. Treat them as unknown until "
            "verified through another channel."
        ),
    },
    {
        "slug": "suspicious-links-hi",
        "title": "क्लिक करने से पहले लिंक जाँचना",
        "language": Language.hi,
        "module": "suspicious_links",
        "difficulty": 2,
        "duration_min": 7,
        "objectives": [
            "डोमेन नाम सही ढंग से पढ़ना",
            "मिलते-जुलते और छोटे किए गए लिंक पहचानना",
        ],
        "content": (
            "## क्लिक करने से पहले\n\n"
            "कोई लिंक परिचित दिख सकता है और फिर भी कहीं और ले जा सकता है। धोखेबाज़ "
            "गलत वर्तनी वाले डोमेन (school की जगह sch00l), अतिरिक्त शब्द और दूसरी लिपि "
            "के मिलते-जुलते अक्षर इस्तेमाल करते हैं।\n\n"
            "## त्वरित जाँच\n\n"
            "- डोमेन को दाएँ से बाएँ पढ़ें: अंतिम \".example\" से ठीक पहले वाला भाग "
            "असली साइट है।\n"
            "- अक्षरों की जगह संख्याएँ और असामान्य हाइफ़न देखें।\n"
            "- अचानक मिले संदेशों के लिंक पर संदेह करें, परिचित संपर्कों से भी।\n"
            "- टैप करने से पहले पता देखने के लिए दबाकर रखें।\n\n"
            "## अगर क्लिक कर ही दिया\n\n"
            "पेज बंद करें। कोई जानकारी न डालें। पासवर्ड टाइप किया हो तो बदलें और "
            "किसी भरोसेमंद वयस्क को बताएं।\n\n"
            "छोटे लिंक अपना गंतव्य छिपाते हैं। किसी अन्य माध्यम से पुष्टि होने तक "
            "उन्हें अज्ञात मानें।"
        ),
    },
    {
        "slug": "digital-privacy-en",
        "title": "Your digital privacy",
        "language": Language.en,
        "module": "digital_privacy",
        "difficulty": 1,
        "duration_min": 5,
        "objectives": [
            "Decide what is safe to share publicly",
            "Know your data export and deletion options",
        ],
        "content": (
            "## Your information is valuable\n\n"
            "Everything you post can be copied, screenshotted and shared. Personal "
            "details can be used to guess passwords, impersonate you or target you "
            "with scams.\n\n"
            "## Share less, check more\n\n"
            "- Avoid posting your address, school timetable, phone number or location "
            "in real time.\n"
            "- Check privacy settings on social accounts and game profiles.\n"
            "- Think before sharing photos that show your home, uniform or documents.\n"
            "- Use a nickname in public communities.\n\n"
            "## Your rights\n\n"
            "You can ask what data a service holds about you and request deletion. In "
            "this demonstration, you can export or delete your own data from the "
            "Privacy Centre.\n\n"
            "Privacy is not about hiding everything — it is about choosing what to "
            "share, with whom, and for how long."
        ),
    },
    {
        "slug": "digital-privacy-hi",
        "title": "आपकी डिजिटल गोपनीयता",
        "language": Language.hi,
        "module": "digital_privacy",
        "difficulty": 1,
        "duration_min": 5,
        "objectives": [
            "सार्वजनिक रूप से क्या साझा करना सुरक्षित है, तय करना",
            "डेटा निर्यात और हटाने के विकल्प जानना",
        ],
        "content": (
            "## आपकी जानकारी मूल्यवान है\n\n"
            "आप जो भी पोस्ट करते हैं, उसे कॉपी, स्क्रीनशॉट और साझा किया जा सकता है। "
            "व्यक्तिगत विवरण से पासवर्ड का अनुमान लगाया जा सकता है, आपकी नकल की जा "
            "सकती है या आपको धोखाधड़ी का निशाना बनाया जा सकता है।\n\n"
            "## कम साझा करें, अधिक जाँचें\n\n"
            "- अपना पता, स्कूल समय-सारिणी, फ़ोन नंबर या वास्तविक समय की लोकेशन पोस्ट "
            "न करें।\n"
            "- सोशल खातों और गेम प्रोफ़ाइल की गोपनीयता सेटिंग जाँचें।\n"
            "- घर, वर्दी या दस्तावेज़ दिखाने वाली तस्वीरें साझा करने से पहले सोचें।\n"
            "- सार्वजनिक समुदायों में उपनाम इस्तेमाल करें।\n\n"
            "## आपके अधिकार\n\n"
            "आप पूछ सकते हैं कि कोई सेवा आपके बारे में कौन-सा डेटा रखती है और उसे "
            "हटाने का अनुरोध कर सकते हैं। इस प्रदर्शन में आप गोपनीयता केंद्र से अपना "
            "डेटा निर्यात या हटा सकते हैं।\n\n"
            "गोपनीयता सब कुछ छिपाने के बारे में नहीं है — यह चुनने के बारे में है कि "
            "क्या, किसके साथ और कितने समय तक साझा करना है।"
        ),
    },
    {
        "slug": "responsible-reporting-en",
        "title": "Reporting safely and responsibly",
        "language": Language.en,
        "module": "responsible_reporting",
        "difficulty": 2,
        "duration_min": 5,
        "objectives": [
            "Report suspicious messages without spreading them",
            "Understand moderation and verification",
        ],
        "content": (
            "## Reporting helps everyone\n\n"
            "Reporting a suspicious message protects you and warns others. It also "
            "helps moderators spot patterns across many reports.\n\n"
            "## Report the right way\n\n"
            "- Use the \"report\" button in the app or tell a teacher, parent or "
            "guardian.\n"
            "- Do not forward the suspicious message to friends \"to warn them\" — "
            "that spreads the scam.\n"
            "- Do not reply to the sender or click links to \"investigate\".\n"
            "- Keep the original message so adults or moderators can review it.\n\n"
            "## What happens next\n\n"
            "In this demonstration, reports are reviewed by a moderator before any "
            "alert is published. Unverified reports are clearly labelled and are "
            "never presented as confirmed facts.\n\n"
            "Responsible reporting is calm, accurate and private. Never include other "
            "people's personal information."
        ),
    },
    {
        "slug": "responsible-reporting-hi",
        "title": "सुरक्षित और ज़िम्मेदार तरीके से रिपोर्ट करना",
        "language": Language.hi,
        "module": "responsible_reporting",
        "difficulty": 2,
        "duration_min": 5,
        "objectives": [
            "संदिग्ध संदेशों को फैलाए बिना रिपोर्ट करना",
            "मॉडरेशन और सत्यापन को समझना",
        ],
        "content": (
            "## रिपोर्ट करना सबकी मदद करता है\n\n"
            "संदिग्ध संदेश की रिपोर्ट आपकी रक्षा करती है और दूसरों को चेताती है। "
            "इससे मॉडरेटर कई रिपोर्टों में पैटर्न पहचान पाते हैं।\n\n"
            "## सही तरीके से रिपोर्ट करें\n\n"
            "- ऐप में \"रिपोर्ट\" बटन इस्तेमाल करें या शिक्षक, माता-पिता या अभिभावक को "
            "बताएं।\n"
            "- संदिग्ध संदेश दोस्तों को \"चेतावनी देने\" के लिए फ़ॉरवर्ड न करें — इससे "
            "धोखाधड़ी फैलती है।\n"
            "- जवाब न दें और \"जाँच\" के लिए लिंक पर क्लिक न करें।\n"
            "- मूल संदेश सुरक्षित रखें ताकि वयस्क या मॉडरेटर उसे देख सकें।\n\n"
            "## आगे क्या होता है\n\n"
            "इस प्रदर्शन में किसी भी चेतावनी के प्रकाशन से पहले मॉडरेटर रिपोर्ट की "
            "समीक्षा करते हैं। असत्यापित रिपोर्टें स्पष्ट रूप से चिह्नित होती हैं और "
            "उन्हें पुष्ट तथ्य के रूप में कभी नहीं दिखाया जाता।\n\n"
            "ज़िम्मेदार रिपोर्टिंग शांत, सटीक और निजी होती है। दूसरों की व्यक्तिगत "
            "जानकारी कभी शामिल न करें।"
        ),
    },
]


# --------------------------------------------------------------------------- #
# Quiz questions (English; Hindi quiz content arrives in Phase 4)
# --------------------------------------------------------------------------- #

QUIZ_QUESTIONS: list[dict] = [
    {
        "topic": "suspicious_messages",
        "difficulty": 1,
        "prompt": (
            "A message says your account will be closed in 10 minutes unless you reply "
            "with your password. What is the safest response?"
        ),
        "options": [
            "Reply quickly with the password",
            "Verify through the official app or website, ignoring the deadline",
            "Forward it to friends",
            "Reply with a fake password",
        ],
        "correct_option": 1,
        "explanation": (
            "Urgency plus a password request is a classic phishing pattern. Verify "
            "through an official channel you already trust; never reply with credentials."
        ),
    },
    {
        "topic": "password_safety",
        "difficulty": 1,
        "prompt": "Which of these is the strongest password habit?",
        "options": [
            "Using the same password everywhere",
            "Using a long passphrase and never sharing it",
            "Writing the password on your desk",
            "Sharing it only with close friends",
        ],
        "correct_option": 1,
        "explanation": (
            "Long, unique passphrases that are never shared protect you best. Reuse "
            "means one leak exposes many accounts."
        ),
    },
    {
        "topic": "suspicious_links",
        "difficulty": 2,
        "prompt": (
            "You receive a link whose domain is a misspelled version of your school's "
            "website. What should you do?"
        ),
        "options": [
            "Open it — it looks close enough",
            "Open it but do not type anything",
            "Do not open it; go to the official website you already know",
            "Share it with classmates to check",
        ],
        "correct_option": 2,
        "explanation": (
            "Lookalike domains are designed to fool you. Reach the real site through "
            "an address you already trust instead of the link."
        ),
    },
    {
        "topic": "impersonation",
        "difficulty": 2,
        "prompt": (
            "A message claims to be from your bank's support team and asks you to read "
            "out a one-time code. What does this suggest?"
        ),
        "options": [
            "The bank needs the code to protect you",
            "It is likely impersonation — real support teams never ask for codes",
            "It is safe if the sender uses the bank's logo",
            "You should reply with only half the code",
        ],
        "correct_option": 1,
        "explanation": (
            "Legitimate organisations never ask you to share passwords or one-time "
            "codes. Logos and names are easy to fake."
        ),
    },
    {
        "topic": "payment_pressure",
        "difficulty": 2,
        "prompt": (
            "You are told you won a prize but must first pay a small 'processing fee'. "
            "What is this an example of?"
        ),
        "options": [
            "A normal prize claim process",
            "An advance-fee scam pattern",
            "A tax requirement",
            "A loyalty reward",
        ],
        "correct_option": 1,
        "explanation": (
            "Advance-fee scams ask you to pay a small amount to unlock something "
            "larger. Real prizes do not require upfront payment."
        ),
    },
    {
        "topic": "digital_privacy",
        "difficulty": 1,
        "prompt": "Which of these is safest to share publicly?",
        "options": [
            "Your home address",
            "Your daily school timetable and route",
            "Your favourite subject",
            "Your phone number",
        ],
        "correct_option": 2,
        "explanation": (
            "Non-identifying interests are low risk. Addresses, routines and phone "
            "numbers can be used to target or impersonate you."
        ),
    },
]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
# Scan seeding helpers
# --------------------------------------------------------------------------- #


def _add_scan(
    db: Session,
    user: User,
    *,
    kind: ScanKind,
    created_at,
    findings: list[dict],
    evidences: list[dict],
    score: int,
    level: RiskLevel,
    confidence: float,
    explanation: str,
    content: str | None = None,
    language: Language = Language.en,
    url: str | None = None,
    confidence_factors: dict | None = None,
    ai_status: AiStatus = AiStatus.not_requested,
) -> Scan:
    scan = Scan(
        user_id=user.id, kind=kind, status=ScanStatus.completed, created_at=created_at
    )
    db.add(scan)
    db.flush()

    if kind == ScanKind.message:
        text = content or ""
        db.add(
            MessageScan(
                scan_id=scan.id,
                language=language,
                content=text,
                content_hash=_sha(text),
                char_count=len(text),
            )
        )
    else:
        raw = url or ""
        parsed = urlparse(raw)
        host = (parsed.hostname or "").lower()
        normalized = f"{(parsed.scheme or '').lower()}://{host}{parsed.path or ''}"
        if parsed.query:
            normalized += "?" + parsed.query
        try:
            punycode = host.encode("idna").decode("ascii")
        except UnicodeError:
            punycode = None
        db.add(
            UrlScan(
                scan_id=scan.id,
                url_raw=raw,
                url_normalized=normalized,
                url_hash=_sha(raw),
                domain=host,
                domain_punycode=punycode,
                is_punycode=punycode is not None and punycode != host,
            )
        )

    finding_rows: list[Finding] = []
    for spec in findings:
        finding = Finding(
            scan_id=scan.id,
            rule_id=spec["rule_id"],
            category=spec["category"],
            title=spec["title"],
            description=spec["description"],
            severity=spec["severity"],
            weight=spec["weight"],
            params=spec.get("params"),
        )
        db.add(finding)
        db.flush()
        finding_rows.append(finding)

    for spec in evidences:
        index = spec.get("finding_index")
        db.add(
            Evidence(
                scan_id=scan.id,
                finding_id=finding_rows[index].id if index is not None else None,
                evidence_class=spec["evidence_class"],
                source=spec.get("source"),
                snippet=spec.get("snippet"),
                notes=spec.get("notes"),
            )
        )

    db.add(
        RiskAssessment(
            scan_id=scan.id,
            risk_score=score,
            risk_level=level,
            confidence=confidence,
            confidence_factors=confidence_factors,
            score_breakdown={spec["rule_id"]: spec["weight"] for spec in findings},
            explanation_text=explanation,
            explanation_source=ExplanationSource.deterministic,
            ai_status=ai_status,
            scoring_version="1.0",
        )
    )
    return scan


def _seed_scans(db: Session, student: User) -> None:
    now = utcnow()

    # 1) Credential phishing message — English, high risk.
    _add_scan(
        db,
        student,
        kind=ScanKind.message,
        created_at=now - timedelta(days=5),
        content=(
            "URGENT: Your school account will be suspended in 2 hours. Reply with "
            "your password and OTP to verify your identity. — IT Support Team"
        ),
        language=Language.en,
        findings=[
            {
                "rule_id": "MSG.URGENCY.DEADLINE",
                "category": FindingCategory.urgency,
                "title": "Very short deadline",
                "description": "The message pressures the reader with a two-hour deadline ('suspended in 2 hours').",
                "severity": Severity.medium,
                "weight": 15,
            },
            {
                "rule_id": "MSG.CREDENTIAL.PASSWORD",
                "category": FindingCategory.credential_request,
                "title": "Password requested",
                "description": "The message asks the reader to reply with their password.",
                "severity": Severity.high,
                "weight": 30,
            },
            {
                "rule_id": "MSG.IMPERSONATION.AUTHORITY",
                "category": FindingCategory.impersonation,
                "title": "Claims to be IT support",
                "description": "The sender claims to be an official 'IT Support Team' without a verifiable identity.",
                "severity": Severity.medium,
                "weight": 15,
            },
            {
                "rule_id": "MSG.CREDENTIAL.OTP",
                "category": FindingCategory.credential_request,
                "title": "One-time code requested",
                "description": "The message asks for an OTP / verification code.",
                "severity": Severity.high,
                "weight": 10,
            },
        ],
        evidences=[
            {
                "finding_index": 0,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule MSG.URGENCY.DEADLINE",
                "snippet": "will be suspended in 2 hours",
            },
            {
                "finding_index": 1,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule MSG.CREDENTIAL.PASSWORD",
                "snippet": "Reply with your password",
            },
            {
                "finding_index": 2,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule MSG.IMPERSONATION.AUTHORITY",
                "snippet": "— IT Support Team",
            },
            {
                "finding_index": 3,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule MSG.CREDENTIAL.OTP",
                "snippet": "password and OTP",
            },
        ],
        score=70,
        level=RiskLevel.high,
        confidence=0.82,
        confidence_factors={
            "language_support": 1.0,
            "parse_success": 1.0,
            "external_data": 0.6,
            "ambiguity": 0.9,
        },
        explanation=(
            "Multiple strong indicators point to a credential-phishing message. It "
            "asks for a password and a one-time code, claims to be IT support, and "
            "imposes a two-hour deadline. Legitimate IT teams do not ask for passwords "
            "or OTPs. Verify any account issue through the school's official channel."
        ),
    )

    # 2) Prize/fee message — Hindi, medium risk.
    _add_scan(
        db,
        student,
        kind=ScanKind.message,
        created_at=now - timedelta(days=3),
        content=(
            "बधाई हो! आपने ₹50,000 का इनाम जीता है। पुरस्कार प्राप्त करने के लिए ₹500 "
            "का प्रोसेसिंग शुल्क इस UPI ID पर भेजें: prize-pay@example"
        ),
        language=Language.hi,
        findings=[
            {
                "rule_id": "MSG.PAYMENT.FEE_BEFORE_PRIZE",
                "category": FindingCategory.payment_pressure,
                "title": "Processing fee before a prize",
                "description": "The message asks for a small fee to release a large prize — an advance-fee pattern.",
                "severity": Severity.high,
                "weight": 25,
            },
            {
                "rule_id": "MSG.CONTEXT.PRIZE_LURE",
                "category": FindingCategory.context,
                "title": "Unexpected prize lure",
                "description": "The message claims a large unexpected prize the reader never entered for.",
                "severity": Severity.medium,
                "weight": 12,
            },
        ],
        evidences=[
            {
                "finding_index": 0,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule MSG.PAYMENT.FEE_BEFORE_PRIZE",
                "snippet": "₹500 का प्रोसेसिंग शुल्क",
            },
            {
                "finding_index": 1,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule MSG.CONTEXT.PRIZE_LURE",
                "snippet": "₹50,000 का इनाम",
            },
        ],
        score=37,
        level=RiskLevel.medium,
        confidence=0.7,
        confidence_factors={
            "language_support": 0.9,
            "parse_success": 1.0,
            "external_data": 0.5,
            "ambiguity": 0.7,
        },
        explanation=(
            "The message combines an unexpected prize with a request for an advance "
            "'processing fee'. This is a classic advance-fee pattern: real prizes do "
            "not require payment to release them. Do not pay; verify any scheme "
            "through official channels."
        ),
    )

    # 3) Lookalike school portal URL — high risk.
    _add_scan(
        db,
        student,
        kind=ScanKind.url,
        created_at=now - timedelta(days=8),
        url="https://sch00l-portal.login-verify.example/verify?user=student",
        findings=[
            {
                "rule_id": "URL.LOOKALIKE.EDIT_DISTANCE",
                "category": FindingCategory.lookalike_domain,
                "title": "Lookalike of a school portal name",
                "description": "The host uses 'sch00l' (digits instead of letters), resembling 'school'.",
                "severity": Severity.high,
                "weight": 25,
            },
            {
                "rule_id": "URL.STRUCTURE.HYPHEN_BRAND",
                "category": FindingCategory.url_structure,
                "title": "Hyphenated brand-like host",
                "description": "The host combines a brand-like word with extra words and hyphens.",
                "severity": Severity.medium,
                "weight": 15,
            },
            {
                "rule_id": "URL.PATH.SENSITIVE",
                "category": FindingCategory.url_structure,
                "title": "Sensitive path segment",
                "description": "The path contains 'verify', a common phishing lure.",
                "severity": Severity.medium,
                "weight": 10,
            },
            {
                "rule_id": "URL.STRUCTURE.EXCESSIVE_SUBDOMAIN",
                "category": FindingCategory.url_structure,
                "title": "Deep subdomain chain",
                "description": "The real registrable domain is login-verify.example, not the school-like label.",
                "severity": Severity.low,
                "weight": 8,
            },
        ],
        evidences=[
            {
                "finding_index": 0,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule URL.LOOKALIKE.EDIT_DISTANCE",
                "snippet": "sch00l-portal.login-verify.example",
            },
            {
                "finding_index": 2,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule URL.PATH.SENSITIVE",
                "snippet": "/verify?user=student",
            },
        ],
        score=58,
        level=RiskLevel.high,
        confidence=0.75,
        confidence_factors={
            "language_support": 1.0,
            "parse_success": 1.0,
            "external_data": 0.3,
            "ambiguity": 0.8,
        },
        explanation=(
            "The link imitates a school portal name but is hosted on "
            "login-verify.example. Structural indicators (digit-substituted name, "
            "hyphenated brand-like host, sensitive path) raise the risk. The app did "
            "not open the link; treat it as unsafe until verified through the school's "
            "official website."
        ),
    )

    # 4) Clean-looking URL with no findings — low risk, honest 'no guarantee' note.
    _add_scan(
        db,
        student,
        kind=ScanKind.url,
        created_at=now - timedelta(days=6),
        url="https://library.example.org/books/return-policy",
        findings=[],
        evidences=[
            {
                "finding_index": None,
                "evidence_class": EvidenceClass.direct_observation,
                "source": "url parser",
                "snippet": "https://library.example.org/books/return-policy",
                "notes": "Parsed successfully: no shortener, lookalike, homograph or sensitive-path indicators triggered.",
            }
        ],
        score=0,
        level=RiskLevel.low,
        confidence=0.9,
        confidence_factors={
            "language_support": 1.0,
            "parse_success": 1.0,
            "external_data": 0.3,
            "ambiguity": 1.0,
        },
        explanation=(
            "No suspicious indicators were triggered for this URL. This is not a "
            "guarantee of safety: reputation data is not configured in this "
            "demonstration, so the domain's history could not be checked."
        ),
    )

    # 5) Ambiguous message — low confidence, contradictory evidence shown.
    _add_scan(
        db,
        student,
        kind=ScanKind.message,
        created_at=now - timedelta(days=2),
        content=(
            "Hi, this is Priya from the school office. Can you share the class project "
            "file by tonight? My email is priya.office@example-school.org"
        ),
        language=Language.en,
        findings=[
            {
                "rule_id": "MSG.CONTEXT.UNEXPECTED_REQUEST",
                "category": FindingCategory.context,
                "title": "Unexpected request for files",
                "description": "The message asks for a class project file in an informal tone.",
                "severity": Severity.medium,
                "weight": 12,
            },
            {
                "rule_id": "MSG.IMPERSONATION.SELF_CLAIMED_AUTHORITY",
                "category": FindingCategory.impersonation,
                "title": "Self-claimed school office identity",
                "description": "The sender claims to be from the school office; the address is plausible but unverified.",
                "severity": Severity.low,
                "weight": 10,
            },
            {
                "rule_id": "MSG.URGENCY.SOFT_DEADLINE",
                "category": FindingCategory.urgency,
                "title": "Soft deadline",
                "description": "'by tonight' introduces mild time pressure.",
                "severity": Severity.low,
                "weight": 4,
            },
        ],
        evidences=[
            {
                "finding_index": 0,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule MSG.CONTEXT.UNEXPECTED_REQUEST",
                "snippet": "share the class project file by tonight",
            },
            {
                "finding_index": 1,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule MSG.IMPERSONATION.SELF_CLAIMED_AUTHORITY",
                "snippet": "this is Priya from the school office",
            },
            {
                "finding_index": None,
                "evidence_class": EvidenceClass.contradictory_evidence,
                "source": "context check",
                "snippet": "priya.office@example-school.org",
                "notes": "The claimed sender uses an educational-looking domain, which may be legitimate; this evidence lowers confidence.",
            },
        ],
        score=26,
        level=RiskLevel.medium,
        confidence=0.42,
        confidence_factors={
            "language_support": 1.0,
            "parse_success": 1.0,
            "external_data": 0.4,
            "ambiguity": 0.3,
        },
        explanation=(
            "Some indicators are present, but the context is ambiguous: this could be "
            "a legitimate request from school staff. Confidence is low. Verify the "
            "sender through the school's official channel before sharing files."
        ),
    )

    # 6) Homograph URL — critical risk.
    _add_scan(
        db,
        student,
        kind=ScanKind.url,
        created_at=now - timedelta(days=1),
        url="https://аpple.com.verify-account.example/secure",
        findings=[
            {
                "rule_id": "URL.HOMOGRAPH.MIXED_SCRIPT",
                "category": FindingCategory.homograph,
                "title": "Mixed-script characters in host",
                "description": "The host contains a Cyrillic 'а' (U+0430) instead of the Latin 'a', a common homograph trick.",
                "severity": Severity.high,
                "weight": 35,
            },
            {
                "rule_id": "URL.LOOKALIKE.BRAND",
                "category": FindingCategory.lookalike_domain,
                "title": "Imitates a well-known brand",
                "description": "The subdomain imitates 'apple.com' inside an unrelated domain.",
                "severity": Severity.high,
                "weight": 25,
            },
            {
                "rule_id": "URL.STRUCTURE.EXCESSIVE_SUBDOMAIN",
                "category": FindingCategory.url_structure,
                "title": "Deep subdomain chain",
                "description": "The real registrable domain is verify-account.example, not the brand-like label.",
                "severity": Severity.medium,
                "weight": 15,
            },
            {
                "rule_id": "URL.PATH.SENSITIVE",
                "category": FindingCategory.url_structure,
                "title": "Sensitive path segment",
                "description": "The path contains 'secure', a common phishing lure.",
                "severity": Severity.medium,
                "weight": 10,
            },
        ],
        evidences=[
            {
                "finding_index": 0,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule URL.HOMOGRAPH.MIXED_SCRIPT",
                "snippet": "аpple.com.verify-account.example",
                "notes": "Cyrillic U+0430 detected; punycode form is xn--pple-43d.com.verify-account.example",
            },
            {
                "finding_index": 1,
                "evidence_class": EvidenceClass.heuristic_indicator,
                "source": "rule URL.LOOKALIKE.BRAND",
                "snippet": "аpple.com",
            },
        ],
        score=85,
        level=RiskLevel.critical,
        confidence=0.8,
        confidence_factors={
            "language_support": 1.0,
            "parse_success": 1.0,
            "external_data": 0.3,
            "ambiguity": 0.9,
        },
        explanation=(
            "The link uses Cyrillic characters to imitate a well-known brand inside a "
            "different domain. The real registrable domain is verify-account.example. "
            "Mixed-script and lookalike indicators make this high risk. Do not open "
            "it; reach the service through its official app or website."
        ),
    )


def _seed_community(db: Session, moderator: User) -> None:
    now = utcnow()
    cluster_scholarship = ReportCluster(
        label="Fake scholarship payment requests", size=3
    )
    cluster_otp = ReportCluster(
        label="OTP phishing impersonating bank support", size=2
    )
    db.add_all([cluster_scholarship, cluster_otp])
    db.flush()

    reports = [
        CommunityReport(
            alias="student-demo-01",
            category="payment_pressure",
            content_redacted=(
                "A message claimed I won a scholarship and asked for a ₹500 processing "
                "fee via UPI. The sender used a free email address."
            ),
            content_hash=_sha("seed-report-1"),
            status=ReportStatus.approved,
            cluster_id=cluster_scholarship.id,
            submitted_at=now - timedelta(days=4),
            moderated_by=moderator.id,
            moderation_note="Matches a synthetic advance-fee pattern.",
        ),
        CommunityReport(
            alias="student-demo-02",
            category="payment_pressure",
            content_redacted=(
                "I was told to pay a processing charge before a scholarship amount "
                "could be released. The message had a deadline."
            ),
            content_hash=_sha("seed-report-2"),
            status=ReportStatus.approved,
            cluster_id=cluster_scholarship.id,
            submitted_at=now - timedelta(days=3, hours=4),
            moderated_by=moderator.id,
            moderation_note="Same synthetic pattern as report 1.",
        ),
        CommunityReport(
            alias="student-demo-03",
            category="payment_pressure",
            content_redacted=(
                "A message said my prize would expire unless I paid a small fee "
                "through a payment app."
            ),
            content_hash=_sha("seed-report-3"),
            status=ReportStatus.pending,
            cluster_id=cluster_scholarship.id,
            submitted_at=now - timedelta(days=1),
        ),
        CommunityReport(
            alias="student-demo-04",
            category="impersonation",
            content_redacted=(
                "Someone pretended to be bank support and asked me to read out a "
                "one-time code. They knew my first name."
            ),
            content_hash=_sha("seed-report-4"),
            status=ReportStatus.approved,
            cluster_id=cluster_otp.id,
            submitted_at=now - timedelta(days=6),
            moderated_by=moderator.id,
            moderation_note="Classic OTP-phishing pattern; verified for demo.",
        ),
        CommunityReport(
            alias="student-demo-05",
            category="impersonation",
            content_redacted=(
                "A caller claimed to be from my bank and asked for a code sent to my "
                "phone."
            ),
            content_hash=_sha("seed-report-5"),
            status=ReportStatus.pending,
            cluster_id=cluster_otp.id,
            submitted_at=now - timedelta(hours=20),
        ),
        CommunityReport(
            alias="student-demo-06",
            category="suspicious_links",
            content_redacted=(
                "I received an exam-result link with a strange domain. I did not open "
                "it and wanted to check."
            ),
            content_hash=_sha("seed-report-6"),
            status=ReportStatus.pending,
            submitted_at=now - timedelta(hours=8),
        ),
        CommunityReport(
            alias="student-demo-07",
            category="other",
            content_redacted="An advertisement offered cheap game credits.",
            content_hash=_sha("seed-report-7"),
            status=ReportStatus.rejected,
            submitted_at=now - timedelta(days=7),
            moderated_by=moderator.id,
            moderation_note="Advertisement, not a safety report.",
        ),
    ]
    db.add_all(reports)
    db.flush()

    db.add_all(
        [
            CommunityAlert(
                report_id=reports[0].id,
                title="Fake scholarship payment requests",
                summary=(
                    "Synthetic demo alert: students report messages asking for a "
                    "processing fee before releasing a supposed scholarship. Never pay "
                    "to receive a prize; verify schemes through official channels."
                ),
                severity=Severity.high,
                published_at=now - timedelta(days=2),
                expires_at=now + timedelta(days=28),
            ),
            CommunityAlert(
                report_id=reports[3].id,
                title="OTP phishing impersonating bank support",
                summary=(
                    "Synthetic demo alert: callers and messages claim to be bank "
                    "support and ask for one-time codes. Banks never ask for OTPs."
                ),
                severity=Severity.medium,
                published_at=now - timedelta(days=5),
                expires_at=now + timedelta(days=25),
            ),
        ]
    )


def _seed_threats(db: Session) -> None:
    now = utcnow()
    db.add_all(
        [
            ThreatItem(
                source="sample-advisory",
                source_id="sample-2026-001",
                title="Sample advisory — credential phishing targeting students",
                category="phishing",
                summary=(
                    "Demonstration sample only. A fictional advisory describing "
                    "credential-phishing messages that imitate school IT support."
                ),
                advisory_url="https://example.org/advisories/sample-2026-001",
                published_at=now - timedelta(days=1),
                freshness=Freshness.fresh,
                confidence=0.5,
                limitations=(
                    "This is a labelled sample, not a live feed. Phase 5 replaces it "
                    "with configured public advisories whose terms permit ingestion."
                ),
                educational_note=(
                    "Published reports describe reported activity; they are not proof "
                    "that you or your school is currently under attack."
                ),
            ),
            ThreatItem(
                source="sample-advisory",
                source_id="sample-2026-002",
                title="Sample advisory — fake scholarship payment campaigns",
                category="fraud",
                summary=(
                    "Demonstration sample only. A fictional advisory about advance-fee "
                    "scholarship scams asking for small payments."
                ),
                advisory_url="https://example.org/advisories/sample-2026-002",
                published_at=now - timedelta(days=3),
                freshness=Freshness.fresh,
                confidence=0.5,
                limitations="Labelled sample content for UI demonstration.",
                educational_note=(
                    "Advance-fee scams rely on urgency and small payments; verify "
                    "before paying anyone online."
                ),
            ),
            ThreatItem(
                source="sample-advisory",
                source_id="sample-2026-003",
                title="Sample advisory — lookalike login pages",
                category="phishing",
                summary=(
                    "Demonstration sample only. A fictional advisory about lookalike "
                    "domains and homograph characters in login links."
                ),
                advisory_url="https://example.org/advisories/sample-2026-003",
                published_at=now - timedelta(days=6),
                freshness=Freshness.stale,
                confidence=0.5,
                limitations="Labelled sample content; freshness shown as stale for demonstration.",
                educational_note=(
                    "Read domains carefully and reach services through official apps or "
                    "bookmarks."
                ),
            ),
        ]
    )


# --------------------------------------------------------------------------- #
# Entry points
# --------------------------------------------------------------------------- #


def _reset(db: Session) -> None:
    for model in (
        CommunityAlert,
        CommunityReport,
        ReportCluster,
        ThreatItem,
        QuizAttempt,
        LessonProgress,
        QuizQuestion,
        Lesson,
        Evidence,
        Finding,
        RiskAssessment,
        MessageScan,
        UrlScan,
        Scan,
        UserSession,
        AuditLog,
        PrivacySettings,
        User,
    ):
        db.execute(delete(model))
    db.commit()
    print("Reset: all demo data removed.")


def seed_database(db: Session, *, reset: bool = False) -> dict[str, int]:
    if reset:
        _reset(db)

    if db.scalar(select(User).where(User.email == STUDENT_EMAIL)) is not None:
        print("Seed data already present; skipping (use --reset to rebuild).")
        return {}

    student = User(
        email=STUDENT_EMAIL,
        display_name="Aarav Demo",
        role=Role.student,
        password_hash=hash_password(STUDENT_PASSWORD),
        is_verified=True,
    )
    moderator = User(
        email=MODERATOR_EMAIL,
        display_name="Meera Moderator",
        role=Role.moderator,
        password_hash=hash_password(MODERATOR_PASSWORD),
        is_verified=True,
    )
    parent = User(
        email=PARENT_EMAIL,
        display_name="Priya Parent",
        role=Role.parent,
        password_hash=hash_password(PARENT_PASSWORD),
        is_verified=True,
    )
    db.add_all([student, moderator, parent])
    db.flush()
    for user in (student, moderator, parent):
        db.add(PrivacySettings(user_id=user.id))

    lessons: dict[str, Lesson] = {}
    for spec in LESSONS:
        lesson = Lesson(**spec, is_synthetic_example=True)
        db.add(lesson)
        db.flush()
        lessons[lesson.slug] = lesson

    questions: list[QuizQuestion] = []
    for spec in QUIZ_QUESTIONS:
        question = QuizQuestion(**spec, language=Language.en)
        db.add(question)
        db.flush()
        questions.append(question)

    _seed_scans(db, student)

    db.add_all(
        [
            LessonProgress(
                user_id=student.id,
                lesson_id=lessons["suspicious-messages-en"].id,
                status=LessonStatus.completed,
                best_score=80,
            ),
            LessonProgress(
                user_id=student.id,
                lesson_id=lessons["password-safety-en"].id,
                status=LessonStatus.completed,
                best_score=90,
            ),
            LessonProgress(
                user_id=student.id,
                lesson_id=lessons["suspicious-links-en"].id,
                status=LessonStatus.in_progress,
            ),
        ]
    )
    db.add_all(
        [
            QuizAttempt(
                user_id=student.id,
                question_id=questions[0].id,
                chosen_option=1,
                correct=True,
            ),
            QuizAttempt(
                user_id=student.id,
                question_id=questions[1].id,
                chosen_option=1,
                correct=True,
            ),
            QuizAttempt(
                user_id=student.id,
                question_id=questions[2].id,
                chosen_option=0,
                correct=False,
            ),
        ]
    )

    _seed_community(db, moderator)
    _seed_threats(db)
    db.commit()

    print("Seeded synthetic demo data:")
    print(f"  users: {3} (student / moderator / parent)")
    print(f"  lessons: {len(LESSONS)} (en + hi)")
    print(f"  quiz questions: {len(QUIZ_QUESTIONS)}")
    print("  scans: 6 for the demo student")
    print("  community reports: 7 (2 clusters, 2 verified alerts)")
    print("  threat items: 3 labelled samples")
    return {"users": 3, "lessons": len(LESSONS), "scans": 6}


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic CyberCircle demo data.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete all existing demo data before seeding.",
    )
    args = parser.parse_args()

    settings = get_settings()
    if settings.is_production:
        # Hard refusal (H3): demo credentials must never exist in a real
        # deployment. Exit before any database access.
        raise SystemExit(
            "Refusing to seed demo data with ENVIRONMENT=production. "
            "The seed contains synthetic demo accounts."
        )
    database = Database(settings.database_url)
    try:
        with database.session() as session:
            seed_database(session, reset=args.reset)
    finally:
        database.dispose()


if __name__ == "__main__":
    main()
