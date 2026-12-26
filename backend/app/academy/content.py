"""Academy lesson and quiz content (A1).

English-only, fictional educational examples (.example domains, invented
names). Content is calm, age-appropriate (11-17) and avoids sensationalism
and unsupported claims.

The seeded library (app.db.seed) already ships 7 English lessons and 6
questions. This module ADDS the two missing dedicated topics
(lookalike/homograph domains, URL shorteners) and 24 questions so the
library covers all eight Academy topics with 9 English lessons and 30
questions in total. Seeding is idempotent (see ``seed_content.py``):
existing rows are never modified or duplicated.
"""

from __future__ import annotations

# --- Lessons ---------------------------------------------------------------- #
# Keys mirror the Lesson model / seed spec exactly.

ACADEMY_LESSONS: list[dict] = [
    {
        "slug": "lookalike-homograph-domains-en",
        "title": "Lookalike and homograph domains: spotting fake addresses",
        "language": "en",
        "module": "lookalike_domains",
        "difficulty": 2,
        "duration_min": 8,
        "objectives": [
            "Explain what a lookalike domain is and why scammers use them.",
            "Spot common character swaps such as 1 for l or rn for m.",
            "Understand homographs: different letters that look identical.",
            "Stay calm and verify an address without clicking anything.",
        ],
        "content": (
            "## What is a lookalike domain?\n\n"
            "A lookalike domain is a web address designed to resemble a real "
            "one. Scammers register addresses like paypa1.example (with the "
            "digit 1 instead of the letter l) orEXAMPLE.example with extra "
            "words attached, then hope you glance at them too quickly to "
            "notice. The goal is almost always to steal passwords, card "
            "numbers or one-time codes.\n\n"
            "## Common tricks to watch for\n\n"
            "- Character swaps: 0 for o, 1 for l or i, rn looking like m.\n"
            "- Extra words: school-portal.example.verify-account.example — "
            "the REAL address is the part right before the final .example; "
            "everything before it is decoration.\n"
            "- Odd endings or hyphens: a numbered or hyphenated clone of "
            "the address you always use (for example an extra dash, or a "
            "digit swapped into the name).\n\n"
            "## Homographs: letters in disguise\n\n"
            "Some letters from other writing systems look identical in "
            "Latin script — for example, a Cyrillic letter shaped exactly "
            "like our letter 'a' can stand in for it. Browsers defend "
            "against this by showing punycode (xn--...) for mixed-script "
            "addresses. If you ever see a string of xn-- characters, treat "
            "the address with suspicion: you cannot read what it really "
            "says.\n\n"
            "## What to do — calmly\n\n"
            "1. Do not click, and do not reply.\n"
            "2. Type the address you already know into your browser "
            "yourself, or open the official app. Never follow the link to "
            "'check' whether it is real.\n"
            "3. Compare the address carefully, reading from the END "
            "backwards, where the true domain lives.\n"
            "4. If it looks wrong, it is wrong. Tell a trusted adult and "
            "report the message.\n\n"
            "## Key takeaways\n\n"
            "- Scammers rely on speed and small details.\n"
            "- Reading an address backwards defeats most tricks.\n"
            "- Verifying through an address you typed yourself is always "
            "safe; verifying by clicking the suspicious one is not.\n"
            "- When in doubt, do nothing until a trusted adult helps you."
        ),
    },
    {
        "slug": "shortened-links-en",
        "title": "URL shorteners: what they hide and how to stay safe",
        "language": "en",
        "module": "shortened_links",
        "difficulty": 2,
        "duration_min": 7,
        "objectives": [
            "Explain what a URL shortener does.",
            "Recognise when a shortened link is risky.",
            "Avoid 'previewing' suspicious links in unsafe ways.",
            "Know the safe steps after an accidental click.",
        ],
        "content": (
            "## What is a URL shortener?\n\n"
            "A shortener like bit.ly or tinyurl.com squeezes a long web "
            "address into a short one, for example bit.ly/3xample1. "
            "Shorteners are genuinely useful — teachers and journalists use "
            "them to share long links in small spaces. The problem is that "
            "the short form hides the real destination, so you cannot tell "
            "where a link goes before you open it.\n\n"
            "## When a short link is risky\n\n"
            "- It arrives from a stranger or an unknown group chat.\n"
            "- The message pressures you: 'open now', 'your account will "
            "close', 'claim today only'.\n"
            "- It promises prizes, leaks, exams answers or money.\n"
            "- It was 'forwarded many times' — sharing does not make a link "
            "safe.\n\n"
            "A short link in a calm message from a known teacher is very "
            "different from the same shape of link in a stranger's panic "
            "message. Context matters more than the shortening itself.\n\n"
            "## 'Can I just preview it?'\n\n"
            "Some tools claim to reveal a short link's destination. Be "
            "careful: some 'preview' services actually open the link, and "
            "some sites claim to unshorten links while logging your "
            "activity. The safest preview is no preview: do not open it. If "
            "you truly need the destination, ask the sender to share the "
            "full address, or check with a trusted adult.\n\n"
            "## If you already clicked\n\n"
            "1. Close the page. Do not enter anything.\n"
            "2. If you typed a password or code, change it from the official "
            "app or site — not from any page the link opened.\n"
            "3. Tell a trusted adult and report the message.\n"
            "4. If the page asked for money, treat it as a scam and block "
            "the sender.\n\n"
            "## Key takeaways\n\n"
            "- Short links hide their destination; that is the risk.\n"
            "- Pressure plus a short link from a stranger = do not open.\n"
            "- Never 'check' a suspicious link by clicking it.\n"
            "- Accidents happen: change credentials from official sources "
            "and tell someone."
        ),
    },
]

# --- Quiz questions ---------------------------------------------------------- #
# 24 new questions (3 per Academy topic). Topics lookalike_domains and
# shortened_links are new; the rest extend the seeded topics. Keys mirror the
# QuizQuestion model / seed spec exactly.

ACADEMY_QUESTIONS: list[dict] = [
    # --- urgency / pressure (suspicious_messages) ---
    {
        "topic": "suspicious_messages",
        "difficulty": 1,
        "prompt": "A message says: 'Your account will be deleted in 10 minutes! Confirm now.' What is the smartest first step?",
        "options": [
            "Reply immediately with your details to save the account",
            "Pause — real organisations do not demand instant confirmation by message; verify through the official app",
            "Forward it to all your friends so they can confirm too",
            "Call the number in the message and give what they ask",
        ],
        "correct_option": 1,
        "explanation": "Manufactured deadlines are a pressure tactic. Genuine services do not delete accounts because you ignored a message. Pausing and verifying through an official channel removes the pressure entirely.",
    },
    {
        "topic": "suspicious_messages",
        "difficulty": 2,
        "prompt": "Why do scammers use urgent words like 'ACT NOW' and 'final warning'?",
        "options": [
            "To make the message look official and important",
            "Because urgent messages are shorter",
            "To make you think slowly and carefully",
            "Because urgent messages are always legal",
        ],
        "correct_option": 0,
        "explanation": "Urgency is designed to bypass careful thinking. When a message rushes you, that is a reason to slow down, not speed up.",
    },
    {
        "topic": "suspicious_messages",
        "difficulty": 3,
        "prompt": "Two messages: (A) 'Reminder: library books due Friday.' (B) 'URGENT: verify your OTP now or lose your account.' Which statement is true?",
        "options": [
            "Both are equally safe",
            "A is a normal reminder; B uses urgency and asks for a one-time code — a classic scam pattern",
            "B is safe because banks send OTP messages",
            "A is a scam because it mentions a deadline",
        ],
        "correct_option": 1,
        "explanation": "Deadlines alone are not proof of a scam, but urgency combined with a request for credentials or codes is. Real banks never ask for OTPs by message.",
    },
    # --- credentials (password_safety) ---
    {
        "topic": "password_safety",
        "difficulty": 1,
        "prompt": "Someone messaging you asks for your OTP (one-time code). What should you do?",
        "options": [
            "Share it — they say they are from support",
            "Share it only if they know your name",
            "Never share it; no legitimate support team asks for OTPs",
            "Share a different code each time to be safe",
        ],
        "correct_option": 2,
        "explanation": "An OTP proves that YOU are logging in. Sharing it hands over your account, no matter how friendly or official the sender seems.",
    },
    {
        "topic": "password_safety",
        "difficulty": 2,
        "prompt": "A 'support' chat asks you to type your password so they can 'fix a bug'. What is the safest response?",
        "options": [
            "Type it — bugs need fixing",
            "Refuse, end the chat, and reach support through the official website or app",
            "Type a fake password",
            "Ask them to confirm your password back to you",
        ],
        "correct_option": 1,
        "explanation": "No real support team needs your password. Reaching support through a channel you chose yourself — not one they gave you — is the safe path.",
    },
    {
        "topic": "password_safety",
        "difficulty": 3,
        "prompt": "You reused the same password for a game site and your school email. The game site is hacked. Why is this dangerous?",
        "options": [
            "It is not dangerous; games and email are unrelated",
            "Attackers try stolen password combinations on other sites (credential stuffing)",
            "The game site will email your school about it",
            "Only administrators can be affected",
        ],
        "correct_option": 1,
        "explanation": "Reused passwords let one breach unlock many accounts. Unique passwords (or a password manager) and two-factor authentication limit the damage.",
    },
    # --- payment pressure (payment_pressure) ---
    {
        "topic": "payment_pressure",
        "difficulty": 1,
        "prompt": "You win a 'free laptop' but must pay a small shipping fee. What is this most likely to be?",
        "options": [
            "A genuine prize — small fees are normal",
            "A scam: advance-fee prize scams use tiny fees to collect payments and often more data",
            "A lottery you must claim within an hour",
            "A school discount",
        ],
        "correct_option": 1,
        "explanation": "'Pay a little to unlock a lot' is the classic advance-fee pattern. Legitimate prizes do not require payment to claim, and genuine contests you never entered do not exist.",
    },
    {
        "topic": "payment_pressure",
        "difficulty": 2,
        "prompt": "A message offers a scholarship you never applied for, if you pay a 'processing fee' of Rs 99. What is the best action?",
        "options": [
            "Pay it — Rs 99 is a small price for a scholarship",
            "Ignore and report it; scholarships do not charge processing fees to strangers",
            "Pay and ask for a refund later",
            "Send the fee to a different account instead",
        ],
        "correct_option": 1,
        "explanation": "Real scholarships never require fees paid to personal accounts, and you cannot win something you never applied for. A small fee also lowers your guard for bigger requests later.",
    },
    {
        "topic": "payment_pressure",
        "difficulty": 3,
        "prompt": "A 'friend' messages: 'My card is blocked abroad. Wire money to my friend's account, I'll repay double.' What is the safest response?",
        "options": [
            "Send the money — friends help friends",
            "Verify by calling the friend on a number you already have; the account may be compromised",
            "Send half now and half later",
            "Ask for their account details and send money to yourself",
        ],
        "correct_option": 1,
        "explanation": "Compromised or impersonated accounts commonly ask for urgent money. Verifying through a channel you control — a known phone number, in person — defeats impersonation.",
    },
    # --- impersonation ---
    {
        "topic": "impersonation",
        "difficulty": 1,
        "prompt": "A message claims to be from your bank and asks you to confirm your card number. What should you check first?",
        "options": [
            "Whether the message has correct spelling",
            "Whether the sender is really the bank — contact the bank through its official app or website, never through the message",
            "Whether other people received it",
            "Nothing; banks always message customers",
        ],
        "correct_option": 1,
        "explanation": "Impersonation thrives on assumed trust. Spelling proves nothing. Only an official channel you initiated yourself can confirm who is really speaking.",
    },
    {
        "topic": "impersonation",
        "difficulty": 2,
        "prompt": "The 'principal' messages students: 'Submit your fee to this UPI id within the hour or face detention.' What is the safest interpretation?",
        "options": [
            "Pay quickly to avoid detention",
            "A likely impersonation — schools do not demand instant fee payments via personal UPI ids in panic messages; confirm with the school office",
            "Ask classmates to pay too",
            "Forward the message to parents immediately and pay for everyone",
        ],
        "correct_option": 1,
        "explanation": "Authority plus urgency plus a personal payment id is a textbook impersonation pattern. Confirming through the school's known office contact resolves it safely.",
    },
    {
        "topic": "impersonation",
        "difficulty": 3,
        "prompt": "Why can a sender's display name be untrustworthy?",
        "options": [
            "Display names are easy to set to anything; they prove nothing about identity",
            "Display names are always verified by platforms",
            "Only teachers can change display names",
            "Display names expire after 24 hours",
        ],
        "correct_option": 0,
        "explanation": "Anyone can type 'Bank Security' or a teacher's name as a display name. Identity must be confirmed through verified channels, not labels.",
    },
    # --- URL structure (suspicious_links) ---
    {
        "topic": "suspicious_links",
        "difficulty": 1,
        "prompt": "In the address https://school-portal.example/login, which part is the actual website domain?",
        "options": [
            "school-portal.example",
            "login",
            "https",
            "The whole string",
        ],
        "correct_option": 0,
        "explanation": "The domain is the part that identifies the site (here school-portal.example); paths like /login just say which page. Always read addresses from the end backwards.",
    },
    {
        "topic": "suspicious_links",
        "difficulty": 2,
        "prompt": "What is suspicious about https://secure@example.example.login-verify.example/account?",
        "options": [
            "It uses https, which is unsafe",
            "The word 'secure' is decoration; the real domain is login-verify.example, and 'example.example' is just a subdomain-like decoy",
            "It has no path",
            "It is too short",
        ],
        "correct_option": 1,
        "explanation": "Only the segment immediately before the final dot-com/domain ending is the real domain. Decorative words like 'secure' or 'verify' before it mean nothing.",
    },
    {
        "topic": "suspicious_links",
        "difficulty": 3,
        "prompt": "A link's address is http://192.0.2.44/verify-account instead of a normal name. Why is an IP-address link riskier?",
        "options": [
            "IP addresses are always blocked by browsers",
            "Names let you recognise the organisation; raw IPs hide who really owns the site and are common in phishing",
            "IP links load faster, which is dangerous",
            "There is nothing unusual about it",
        ],
        "correct_option": 1,
        "explanation": "Legitimate services usually use recognizable domains. A bare IP gives no identity to check, so treat it as untrusted unless you fully expected it.",
    },
    # --- lookalike / homograph (lookalike_domains, NEW topic) ---
    {
        "topic": "lookalike_domains",
        "difficulty": 1,
        "prompt": "Which address is the lookalike: paypa1.example or paypal.example?",
        "options": [
            "paypal.example — real sites avoid numbers",
            "paypa1.example — the digit 1 replaces the letter l",
            "Both are identical",
            "Neither — numbers are never allowed",
        ],
        "correct_option": 1,
        "explanation": "Swapping similar-looking characters (1 for l, 0 for o) creates fake domains that glance-alike the real one. Compare carefully, reading from the end.",
    },
    {
        "topic": "lookalike_domains",
        "difficulty": 2,
        "prompt": "What is a homograph attack?",
        "options": [
            "A photo shared twice",
            "Using letters from different alphabets that look identical (a Cyrillic letter shaped like a Latin one) to fake a familiar domain",
            "A website with too many images",
            "An expired domain",
        ],
        "correct_option": 1,
        "explanation": "Homographs are same-looking characters from different scripts. Browsers show such addresses as xn--... punycode; if you see that, be suspicious.",
    },
    {
        "topic": "lookalike_domains",
        "difficulty": 3,
        "prompt": "You see https://school-portal.example.verify-account.example/login. What is the real domain?",
        "options": [
            "school-portal.example",
            "verify-account.example",
            "The real domain is the part before the final .example — here it is a decoy chain; treat the whole address as untrusted",
            "portal.example",
        ],
        "correct_option": 2,
        "explanation": "Multi-level addresses hide the true owner in the middle. When the structure looks like a chain of decoys, do not try to guess the 'real' part — treat it as untrusted and verify independently.",
    },
    # --- shorteners (shortened_links, NEW topic) ---
    {
        "topic": "shortened_links",
        "difficulty": 1,
        "prompt": "What is the main risk of a bit.ly/3xample1-style link from a stranger?",
        "options": [
            "It loads too slowly",
            "It hides the real destination, so you cannot judge safety before opening",
            "It is always a virus",
            "It costs money to open",
        ],
        "correct_option": 1,
        "explanation": "Shorteners legitimately compress long links, but that also hides where you are going. From a stranger, with pressure, it is a red flag.",
    },
    {
        "topic": "shortened_links",
        "difficulty": 2,
        "prompt": "A class group shares a short link for homework with no pressure and a known sender. What is reasonable?",
        "options": [
            "Treat every short link as a scam, always",
            "Use normal caution — context (known sender, no urgency, expected content) matters more than the shortening itself",
            "Open it in a hurry so as not to miss homework",
            "Ask the sender to type the full address manually",
        ],
        "correct_option": 1,
        "explanation": "Shorteners are not inherently malicious. Calm, expected, verified-source links are a different risk class than panicked stranger links — but basic caution still applies.",
    },
    {
        "topic": "shortened_links",
        "difficulty": 3,
        "prompt": "You accidentally opened a suspicious short link but entered nothing. What is the best next step?",
        "options": [
            "Enter a fake password to test the page",
            "Close the page, tell a trusted adult, and change any credentials from official apps if you had entered them anywhere on similar pages",
            "Reply to the sender asking why",
            "Keep the page open so it does not happen again",
        ],
        "correct_option": 1,
        "explanation": "With no data entered, closing and reporting is usually enough. Never 'test' a suspicious page, and change credentials only through official sources.",
    },
    # --- what to do (responsible_reporting) ---
    {
        "topic": "responsible_reporting",
        "difficulty": 1,
        "prompt": "You received a suspicious message from an unknown number. What is the safest sequence?",
        "options": [
            "Reply asking if it is a scam, then decide",
            "Do not click or reply; show a trusted adult; block and report the sender",
            "Forward it to everyone you know",
            "Click carefully to see what it is",
        ],
        "correct_option": 1,
        "explanation": "Engagement (replying, clicking) tells scammers the number is alive. Freeze, involve a trusted adult, then block and report.",
    },
    {
        "topic": "responsible_reporting",
        "difficulty": 2,
        "prompt": "Why is it useful to report a scam message even if it did not work on you?",
        "options": [
            "Reports earn rewards",
            "Platforms and authorities can act on patterns; your report may protect others and help takedown",
            "It embarrasses the sender",
            "There is no reason",
        ],
        "correct_option": 1,
        "explanation": "Scams are campaigns. Each report adds signal that helps platforms detect and remove the same infrastructure from others.",
    },
    {
        "topic": "responsible_reporting",
        "difficulty": 3,
        "prompt": "You think a classmate's account was used to send scam messages. What is the most responsible action?",
        "options": [
            "Confront them publicly in the group chat",
            "Tell a trusted adult or the platform so they can verify — the account may be compromised, and only the owner or officials can fix it safely",
            "Ignore it; it is not your account",
            "Send the same scam to test it",
        ],
        "correct_option": 1,
        "explanation": "Compromised accounts send scams without the owner's knowledge. Involving a trusted adult or platform protects everyone, including your classmate.",
    },
]