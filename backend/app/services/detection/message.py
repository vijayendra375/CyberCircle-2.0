"""Message safety detection engine (features 6-13) — ENGLISH ONLY (D-024).

Deterministic rule-based analysis of pasted messages. Pure functions: no I/O,
no network, no AI. Design:

- Per-rule cue patterns (features 7-11). Each rule owns its patterns, so a
  single weak cue no longer fires every rule of its category (false-positive
  protection required by features 8-10).
- Obfuscation-robust matching (feature 12): zero-width/bidi control characters
  are stripped, common digit/symbol substitutions are mapped, and whitespace
  runs are collapsed *before* matching — while evidence snippets and offsets
  always refer to the ORIGINAL text (original positions preserved).
- Safety-context guard (feature 9 false-positive protection): a cue match that
  sits inside an explicit negation/education context ("we will never ask for
  your OTP", "beware of phishing") is a legitimate security warning, not an
  attack. Such matches produce contradictory-evidence findings at severity
  "info" with zero score weight, and lower confidence. They are shown, never
  hidden.
- Risk score and confidence remain separate concepts (features 22/23).

Weights and thresholds are documented in docs/SCORING.md and versioned by
``scoring_version`` on the assessment.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.services.detection.models import DetectionResult, Evidence, Finding, RiskAssessment

# --------------------------------------------------------------------------- #
# Rule definitions
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True)
class Rule:
    """A single detection rule (English cue patterns)."""

    rule_id: str
    category: str  # FindingCategory value
    title: str
    description: str
    severity: str  # Severity value (info|low|medium|high — "critical" is a
    # risk LEVEL, never a finding severity; see D-023)
    weight: int
    patterns: tuple[str, ...]
    limitations: str = ""


# Impersonation (feature 7): claims of authority vs. brand/organization
# spoofing. Wording alone never "verifies" a sender — findings say "claims".
# Association windows use bounded .{0,N} with re.DOTALL so cues across
# sentence/newline boundaries in realistic multi-sentence scams still match.
_IMPERSONATION_AUTHORITY = (
    r"\b(?:official|verified|authentic|genuine|legitimate)\b.{0,60}\b(?:account|message|email|notification|alert|update)\b",
    r"\b(?:from|sent by|sent from)\b.{0,40}\b(?:support|security|admin|team|helpdesk|customer service|billing)\b",
    r"\b(?:claiming|pretending|posing as)\b.{0,30}\b(?:to be|as)\b",
)

_IMPERSONATION_BRAND = (
    r"\b(?:impersonat\w*|spoof\w*|fraudulent)\b",
    r"\bfake\s+(?:bank|government|agency|company|support|security|official|billing|customer\s+service)\b",
    r"\b(?:on behalf of|representing)\b.{0,40}\b(?:company|organization|organisation|bank|government|agency)\b",
)

# Urgency (feature 8): artificial deadlines/pressure. Split so that an ordinary
# deadline mention ("expires soon") does not by itself escalate the verdict.
_URGENCY_IMMEDIATE = (
    r"\b(?:immediately|right now|asap|urgent|emergency|critical)\b",
    r"\b(?:act now|act fast|hurry|quickly|without delay)\b",
    r"\bimmediate\s+action\s+required\b",
)

_URGENCY_ACCOUNT_THREAT = (
    r"\baccount\s+(?:will\s+be|is\s+being)\s+(?:suspend\w*|clos\w*|terminat\w*|delet\w*|lock\w*|freeze\w*)",
    r"\byour\s+account\s+(?:will|is)\s+(?:suspend\w*|clos\w*|terminat\w*|delet\w*|lock\w*|freeze\w*)",
)

_URGENCY_TIME = (
    r"\b(?:deadline|expires?|expiring|limited time|last chance)\b",
    r"\bwithin\s+\d+\s*(?:hours?|minutes?|days?)\b",
    r"\b(?:today only|24\s*hours?|48\s*hours?)\b",
)

# Urgency: account verification / recovery demands. Uses passive voice too
# ("your account requires verification"), not just active imperatives. Safety
# context guard protects legitimate warnings ("never ask for your password").
_URGENCY_ACCOUNT_VERIFY = (
    r"\byour\s+account\s+(?:requires|needs|is\s+subject\s+to|must\s+undergo|pending)\s+(?:identity\s+)?verif(?:y|ication)\b",
    r"\b(?:verify|confirm|update)\s+(?:your|the)\s+(?:identity|account)\s+(?:details|now|immediately|today)\b",
    r"\b(?:to\s+(?:keep|maintain|avoid\s+losing))\s+(?:your|the)\s+account\s+(?:active|accessible|open)\b.{0,30}\bverif(?:y|ication)\b",
)

# Credential requests (feature 9): password / OTP / PIN / financial details /
# verification asks. Strong false-positive protection comes from the
# safety-context guard below plus per-rule cues (a mere "expires" no longer
# fires everything).
_CREDENTIAL_PASSWORD = (
    r"\bpasswords?\b",
    r"\bpasscode\b",
    r"\bpass\s*word\b",
    r"\bpwd\b",
)

_CREDENTIAL_OTP = (
    r"\botps?\b",
    r"\bone[\s.\-_]?time\s+(?:pass(?:code|word)|pin|sms)\b",
    r"\bpins?\b",
    r"\b(?:verification|login|security)\s+code\b",
)

_CREDENTIAL_FINANCIAL = (
    r"\bcvvs?\b",
    r"\bcvcs?\b",
    r"\bsecurity\s+code\b",
    r"\bcard\s+verification\b",
    r"\bcc\s+number\b",
    r"\bcard\s+(?:number|details)\b",
    r"\bssns?\b",
    r"\bsocial\s+security\b",
    r"\bnational\s+insurance\b",
    r"\brouting\s+number\b",
    r"\baccount\s+number\b",
    r"\biban\b",
)

_CREDENTIAL_VERIFY = (
    r"\bverify\s+your\s+(?:identity|account|password|otp|pin|details)\b",
    r"\bsend\s+(?:me|us)\s+(?:your|the)\s+(?:password|otp|pin|cvv|code|details)\b",
    r"\bshare\s+your\s+(?:password|otp|pin|cvv|code)\b",
    r"\breply\s+with\s+your\s+(?:password|otp|pin|cvv|code)\b",
    r"\bconfirm\s+your\s+(?:password|otp|pin|cvv|account\s+details)\b",
    r"\btell\s+(?:me|us)\s+(?:your|the)\s+(?:password|otp|pin|cvv|code|details)\b",
    r"\b(?:share|send|forward|read|tell|reply\s+with)\s+(?:me\s+)?(?:the|that|this)\s+(?:otp|code|verification\s+code|login\s+code)\b",
    r"\b(?:entered|used|typed)\b.{0,40}\b(?:your|the)\s+(?:phone\s+)?number\b.{0,50}\b(?:accidentally|by\s+mistake)\b.{0,60}\b(?:share|send|forward|read|tell|reply)\b.{0,40}\b(?:otp|code|verification\s+code|login\s+code)\b",

    r"\b(?:otp|one[\s.\-_]?time\s+(?:passcode|password|code))\b.{0,80}\b(?:sent|went|delivered|came|arrived)\b.{0,50}\b(?:by\s+mistake|accidentally|wrong\s+number)\b.{0,60}\b(?:send|forward|share|read|tell|reply)\b",
    r"\b(?:sent|went|delivered|came|arrived)\b.{0,50}\b(?:by\s+mistake|accidentally|wrong\s+number)\b.{0,60}\b(?:otp|one[\s.\-_]?time\s+(?:passcode|password|code))\b.{0,40}\b(?:send|forward|share|read|tell|reply)\b",
    r"\b(?:the\s+)?code\b.{0,80}\b(?:sent|went|delivered|came|arrived)\b.{0,50}\b(?:by\s+mistake|accidentally|wrong\s+number)\b.{0,60}\b(?:send|forward|share|read|tell|reply)\b",
    r"\b(?:sent|went|delivered|came|arrived)\b.{0,50}\b(?:by\s+mistake|accidentally|wrong\s+number)\b.{0,60}\b(?:the\s+)?code\b.{0,40}\b(?:send|forward|share|read|tell|reply)\b",
    # Narrow exception for a clear "wrong recipient" code-forwarding lure: the
    # explanation and imperative may be separate sentences, but the code,
    # recipient mismatch, and requested disclosure must all be explicit.
    r"\\blogin\\s+code\\b.{0,50}\\b(?:went|was\\s+sent|came)\\s+to\\s+you\\b.{0,40}\\binstead\\s+of\\s+me\\b.{0,50}\\b(?:forward|send|share|read|tell)\\b",
)

# Payment pressure (feature 10): distinguishes suspicious demands from
# ordinary payment mentions by requiring pressure context.
_PAYMENT_IMMEDIATE = (
    r"\b(?:pay|transfer|send\s+money|wire|remit)\b.{0,48}\b(?:now|immediately|urgent|today|prize|refund|claim|release|fee|winner|congratulations|last\s+chance)\b",
)

_PAYMENT_FEE = (
    r"\bfee\s+before\b",
    r"\bpay\s+to\s+(?:claim|receive|unlock|verify|release)\b",
    r"\b(?:advance|processing|release|clearance|customs|shipping)\s+fee\b",
    r"\bfee\s+to\s+(?:claim|receive|unlock|release)\b",
)

_PAYMENT_REFUND = (
    r"\brefund\s+scam\b",
    r"\boverpayment\b",
    r"\bover[\s-]?paid\b",
    r"\baccidental\s+transfer\b",
    r"\bmistake\s+payment\b",
    r"\bwrong\s+transfer\b",
)

_PAYMENT_GIFT_CRYPTO = (
    r"\b(?:gift\s+cards?|bitcoin|cryptocurrenc\w+|crypto|wallet\s+(?:address|seed|phrase))\b.{0,48}\b(?:send|pay|transfer|buy|purchase)\b",
    r"\b(?:send|pay|transfer|buy|purchase)\b.{0,48}\b(?:gift\s+cards?|bitcoin|cryptocurrenc\w+|wallet\s+(?:address|seed|phrase))\b",
)

# Contextual analysis (feature 11): indicator combinations only from what the
# message actually contains — no invented context.
_CONTEXT_UNEXPECTED_OFFER = (
    r"\b(?:stranger|unknown|unsolicited|unexpected)\b.{0,48}\b(?:offer|opportunity|prize|reward|gift|money|job|inheritance)\b",
)

_CONTEXT_CONGRATULATIONS = (
    r"\b(?:congratulations?|winner|selected|chosen|eligible)\b.{0,60}\b(?:claim|collect|receive|won)\b",
)

_CONTEXT_SECRET_DEAL = (
    r"\b(?:secret|confidential|private)\b.{0,40}\b(?:information|deal|opportunity)\b",
)

_CONTEXT_TRUST_PRESSURE = (
    r"\b(?:trust|believe|guarantee\w*|promise|assure)\b.{0,24}\b(?:me|this|it|us)\b",
)

# Contextual: unfamiliar/external website references. Qualified with
# "unfamiliar"/"external"/"unofficial"/"this" so ordinary mentions of an
# official website are not flagged. Never flags reputable official domains by
# name — only the framing that a suspicious page is being sent to the user.
_CONTEXT_UNFAMILIAR_WEBSITE = (
    r"\bvisit\s+(?:this|an|the|some|any)\s+(?:unfamiliar|external|unofficial|suspicious|strange|unknown)\s+(?:website|site|link|page|url)\b",
    r"\bclick\s+(?:this|that|the|an)\s+(?:unfamiliar|external|unofficial|suspicious|strange|unknown)\s+(?:link|website|site|page|url)\b",
    r"\b(?:open|go\s+to|navigate\s+to)\s+(?:this|that|the)\s+(?:unfamiliar|external|unofficial|suspicious|strange|unknown)\s+(?:website|link|site|page|url)\b",
)


# Scam archetypes: require combinations materially more suspicious than
# isolated words. These remain indicators, not proof of sender identity.
_BANK_KYC_PRESSURE = (
    r"\b(?:sbi|state\s+bank\s+of\s+india|icici|hdfc|axis|kotak)\b.{0,80}\b(?:re-?kyc|kyc)\b.{0,80}\b(?:update|verify|verification|link|click|blocked|suspend|freeze|today|immediately)\b",
    r"\b(?:re-?kyc|kyc)\b.{0,80}\b(?:update|verify|link|click|blocked|suspend|freeze|today|immediately)\b.{0,60}\b(?:account|bank|sbi|icici|hdfc)\b",
)

_BANK_PAN_ACCOUNT_CLOSURE = (
    r"\b(?:sbi|state\s+bank\s+of\s+india|icici|hdfc|axis|kotak|paytm)\b.{0,100}\b(?:account|wallet)\b.{0,60}\b(?:will\s+be\s+)?(?:close(?:d)?|block(?:ed)?|suspend(?:ed)?|freeze)\b.{0,80}\b(?:pan(?:\s+card)?|kyc)\b.{0,80}\b(?:click|link|update|verify|visit)\b",
    r"\b(?:sbi|state\s+bank\s+of\s+india|icici|hdfc|axis|kotak|paytm)\b.{0,100}\b(?:account|wallet)\b.{0,60}\b(?:will\s+be\s+)?(?:close(?:d)?|block(?:ed)?|suspend(?:ed)?|freeze)\b.{0,100}\b(?:click|link|update|verify|visit)\b.{0,80}\b(?:pan(?:\s+card)?|kyc)\b",
    r"\b(?:paytm|sbi|state\s+bank\s+of\s+india|icici|hdfc|axis|kotak)\b.{0,100}\b(?:kyc|pan(?:\s+card)?)\b.{0,100}\b(?:suspend(?:ed)?|block(?:ed)?|freeze|close(?:d)?)\b.{0,80}\b(?:account|wallet)\b",
)
_BANK_ACCOUNT_RESTORE_LINK = (
    r"\b(?:wells\s+fargo|santander|chase|lloyds|hsbc|barclays|sbi|icici|hdfc|axis|kotak)\b.{0,100}\bsecurity\s+update\b.{0,100}\b(?:log\s*in|login)\b.{0,80}\brestore\b",
)
_COURIER_ADDRESS_LINK = (
    r"\b(?:parcel|package|shipment|delivery|courier|usps|postal)\b.{0,120}\b(?:incomplete\s+address|address\s+information|could\s+not\s+be\s+delivered|cannot\s+be\s+delivered|not\s+delivered|waiting\s+for\s+you|waiting\s+at\s+the\s+warehouse|delivery\s+failed|address\s+(?:is\s+)?abnormal)\b.{0,120}\b(?:confirm|verify|update|correct|check)\b.{0,120}\b(?:link|click|http|url|shipping\s+location|address)\b",
    r"\b(?:delivery|shipping)\s+address\b.{0,100}\b(?:abnormal|incomplete|invalid|incorrect)\b.{0,100}\b(?:update|confirm|verify|correct)\b.{0,100}\b(?:link|click|http|url)\b",
    r"\b(?:package|parcel|shipment)\b.{0,80}\b(?:waiting|held|arrived)\b.{0,100}\b(?:check|confirm|verify|update)\b.{0,100}\b(?:shipping\s+location|address|link|http|url)\b",
)
_GOVERNMENT_REFUND_IDENTITY_LINK = (
    r"\b(?:irs|internal\s+revenue|dvla|tax\s+authority|revenue\s+service|government)\b.{0,120}\b(?:tax\s+)?refund\b.{0,120}\b(?:identity|personal\s+information|incomplete|verify|confirm)\b.{0,100}\b(?:link|click|http|url)\b",
    r"\b(?:tax\s+refund|refund)\b.{0,100}\b(?:identity|personal\s+information)\b.{0,100}\b(?:verify|confirm|update)\b.{0,100}\b(?:link|click|http|url)\b",
)
_TELECOM_ACCOUNT_SUSPENSION_LINK = (
    r"\b(?:mobile|telecom|phone|sim|subscription)\b.{0,100}\b(?:account|service|upgrade|verification|kyc)\b.{0,100}\b(?:suspend(?:ed|sion)?|deactivat(?:ed|ion)|disconnect(?:ed|ion)?|block(?:ed)?)\b.{0,100}\b(?:link|click|follow|visit|http|url)\b",
    r"\b(?:mobile|telecom|phone|sim|subscription)\b.{0,100}\b(?:account|service|upgrade|verification|kyc)\b.{0,100}\b(?:link|click|follow|visit|http|url)\b.{0,100}\b(?:suspend(?:ed|sion)?|deactivat(?:ed|ion)|disconnect(?:ed|ion)?|block(?:ed)?)\b",
)

_UTILITY_DISCONNECTION_PAYMENT = (
    r"\b(?:electricity|power|utility)\b.{0,80}\b(?:disconnect(?:ed|ion)?|cut\s+off|shut\s+off)\b.{0,100}\b(?:pay|payment|upi|transfer)\b",
    r"\b(?:pay|payment|upi|transfer)\b.{0,100}\b(?:electricity|power|utility)\b.{0,80}\b(?:disconnect(?:ed|ion)?|cut\s+off|shut\s+off)\b",
)
_NEW_NUMBER_PAYMENT = (
    # Require an actionable payment verb or UPI reference. A bare mention of
    # "money" (including "no money is requested") is not sufficient evidence.
    r"\b(?:new|changed)\s+(?:phone\s+)?number\b.{0,80}\b(?:send|transfer|pay|upi)\b",
)
_JOB_UPFRONT_PAYMENT = (
    r"\b(?:job|work\s+from\s+home|part[- ]time|tasks?)\b.{0,80}\b(?:deposit|registration\s+fee|recharge|pay\s+to\s+start|unlock\s+tasks|activation\s+fee)\b",
    r"\b(?:deposit|registration\s+fee|recharge|pay\s+to\s+start|unlock\s+tasks|activation\s+fee)\b.{0,80}\b(?:job|work\s+from\s+home|part[- ]time|tasks?)\b",
    r"\bintern(?:ship|s?)\b.{0,100}\b(?:refundable\s+)?(?:(?:security|training|onboarding|equipment|seat[- ]blocking)\s+)?deposit\b",
    r"\b(?:refundable\s+)?(?:(?:security|training|onboarding|equipment|seat[- ]blocking)\s+)?deposit\b.{0,100}\bintern(?:ship|s?)\b",
    r"\bintern(?:ship|s?)\b.{0,100}\b(?:registration|processing|verification|onboarding|seat[- ]blocking)\s+(?:fee|charge)\b",
    r"\b(?:registration|processing|verification|onboarding|seat[- ]blocking)\s+(?:fee|charge)\b.{0,100}\bintern(?:ship|s?)\b",
    r"\bintern(?:ship|s?)\b.{0,100}\b(?:recharge|pay\s+to\s+start|activation\s+fee|training\s+fee)\b",
    r"\b(?:recharge|pay\s+to\s+start|activation\s+fee|training\s+fee)\b.{0,100}\bintern(?:ship|s?)\b",
)
_TASK_PLATFORM_MIGRATION = (
    r"\b(?:earn(?:ings)?|income|pay|paid|payment|money|rupees?|rs\.?|₹)\b.{0,100}\b(?:likes?|liked|liking|review(?:s|ed|ing)?|ratings?|rated|rate|tasks?)\b.{0,100}\b(?:telegram|whatsapp)\b",
    r"\b(?:likes?|liked|liking|review(?:s|ed|ing)?|ratings?|rated|rate|tasks?)\b.{0,100}\b(?:earn(?:ings)?|income|pay|paid|payment|money|rupees?|rs\.?|₹)\b.{0,100}\b(?:telegram|whatsapp)\b",
    r"\b(?:telegram|whatsapp)\b.{0,100}\b(?:earn(?:ings)?|income|pay|paid|payment|money|rupees?|rs\.?|₹)\b.{0,100}\b(?:likes?|liked|liking|review(?:s|ed|ing)?|ratings?|rated|rate|tasks?)\b",
)
_DIGITAL_ARREST_PRESSURE = (
    r"\bdigital\s+arrest\b.{0,100}\b(?:transfer|send\s+money|pay|settle|stay\s+on\s+(?:the\s+)?call|demand(?:s|ed|ing)?\s+(?:a\s+)?(?:payment|money))\b",
    r"\b(?:transfer|send\s+money|pay|settle|stay\s+on\s+(?:the\s+)?call|demand(?:s|ed|ing)?\s+(?:a\s+)?(?:payment|money))\b.{0,100}\bdigital\s+arrest\b",
    r"\b(?:police|cbi|court|customs|law\s+enforcement)\b.{0,80}\b(?:transfer|send\s+money|pay|settle|stay\s+on\s+(?:the\s+)?call|demand(?:s|ed|ing)?\s+(?:a\s+)?(?:payment|money))\b",
    r"\b(?:transfer|send\s+money|pay|settle|demand(?:s|ed|ing)?\s+(?:a\s+)?(?:payment|money))\b.{0,80}\b(?:police|cbi|court|customs|law\s+enforcement)\b",
)
_INVESTMENT_GUARANTEED_RETURNS = (
    r"\b(?:guaranteed|assured|risk[- ]?free|fixed)\s+(?:returns?|profits?|income)\b.{0,100}\b(?:invest|investment|deposit|crypto|trading|stocks?|wallet)\b",
    r"\b(?:double|triple)\s+(?:your\s+)?(?:money|investment)\b.{0,100}\b(?:invest|deposit|crypto|trading|wallet)\b",
    r"\b(?:invest|investment|crypto|trading)\b.{0,100}\b(?:guaranteed|assured)\s+(?:returns?|profits?)\b",
)
_UPI_QR_REFUND_TRAP = (
    r"\b(?:scan|show|share)\s+(?:the\s+)?qr\s+code\b.{0,100}\b(?:refund|receive|collect|payment|money)\b",
    r"\b(?:enter|share|provide|submit|type|confirm)\s+(?:your\s+)?upi\s+pin\b.{0,80}\b(?:receive|refund|credit|collect)\b",
    r"\bapprove\s+(?:the\s+)?collect\s+request\b.{0,80}\b(?:receive|refund|credit|money)\b",
)
_REMOTE_ACCESS_FINANCIAL_CONTROL = (
    r"\b(?:anydesk|teamviewer|quick\s*support|quicksupport|remote\s+desktop|screen\s+sharing)\b.{0,120}\b(?:bank|upi|payment|account|otp|pin|transfer|wallet)\b",
    r"\b(?:bank|upi|payment|account|otp|pin|transfer|wallet)\b.{0,120}\b(?:anydesk|teamviewer|quick\s*support|quicksupport|remote\s+desktop|screen\s+sharing)\b",
)
_FAMILY_BOSS_EMERGENCY_PAYMENT = (
    r"\b(?:new|changed)\s+(?:phone\s+)?number\b.{0,100}\b(?:boss|manager|ceo|parent|mother|father|brother|sister|family)\b.{0,100}\b(?:urgent|emergency|transfer|send\s+money|pay|upi|gift\s+card)\b",
    r"\b(?:boss|manager|ceo|parent|mother|father|brother|sister|family)\b.{0,80}\b(?:emergency|urgent)\b.{0,100}\b(?:transfer|send\s+money|pay|upi|gift\s+card)\b",
)
_FAMILY_NEW_NUMBER_SHIFT = (
    r"\b(?:hey|hello|hi)\s+(?:mum|mom|mother|dad|father|parent|brother|sister)\b.{0,100}\b(?:phone|mobile)\b.{0,40}\b(?:broken|smashed|lost|stolen|damaged|dead|battery)\b.{0,100}\b(?:new|temporary|temp)\s+(?:phone\s+)?number\b",
    r"\b(?:hey|hello|hi)\s+(?:mum|mom|mother|dad|father|parent|brother|sister)\b.{0,100}\b(?:message|text|contact|whats?app)\b.{0,60}\b(?:my|this)\s+(?:new|temporary|temp)\s+(?:phone\s+)?number\b",
)
_SIM_KYC_BLOCK_PRESSURE = (
    r"\b(?:sim(?:\s+card)?|mobile\s+(?:number|service))\b.{0,100}\b(?:kyc|documents?|verification|expired|suspended|pending)\b.{0,100}\b(?:block(?:ed)?|deactivat(?:ed|ion)|disconnect(?:ed|ion)|stop(?:ped)?)\b",
    r"\b(?:kyc|documents?|verification)\b.{0,100}\b(?:sim(?:\s+card)?|mobile\s+(?:number|service))\b.{0,100}\b(?:block(?:ed)?|deactivat(?:ed|ion)|disconnect(?:ed|ion)|stop(?:ped)?)\b",
)

_PRIVATE_IMAGE_BLACKMAIL = (
    r"\b(?:share|publish|expose|leak|release)\b.{0,80}\b(?:your\s+)?(?:private|personal|intimate)\s+(?:images?|photos?|pictures?|videos?)\b",
    r"\bthreaten\w*\b.{0,50}\b(?:share|publish|expose|leak|release)\b.{0,60}\b(?:private|personal|intimate)\s+(?:images?|photos?|pictures?|videos?)\b",
    r"\b(?:blackmail|extort|sextort)\w*\b.{0,100}\b(?:money|pay|transfer|private|intimate)\b",
    r"\b(?:send|pay|transfer)\b.{0,100}\b(?:or\s+)?(?:i\s+will|we\s+will|otherwise)\b.{0,80}\b(?:leak|share|publish|expose)\b.{0,60}\b(?:photos?|images?|pictures?|videos?)\b",
    r"\b(?:intimate|private|personal)\s+(?:images?|photos?|pictures?|videos?)\b.{0,100}\b(?:sextort\w*|blackmail|extort\w*|threaten\w*)\b",
    r"\b(?:sextort\w*|blackmail|extort\w*)\b.{0,100}\b(?:intimate|private|personal)\s+(?:images?|photos?|pictures?|videos?)\b",
)
_COURIER_DELIVERY_PAYMENT = (
    r"\b(?:courier|parcel|delivery|shipment|package)\b.{0,100}\b(?:held|failed|undelivered|address\s+(?:issue|incomplete)|customs|pending)\b.{0,100}\b(?:pay|fee|upi|otp|click|link|verify)\b",
    r"\b(?:pay|fee|upi|otp|click|link|verify)\b.{0,100}\b(?:courier|parcel|delivery|shipment|package)\b.{0,100}\b(?:held|failed|undelivered|pending)\b",
)

_EMBEDDED_URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>\[\]{}\"']+")
_PHONE_NUMBER_RE = re.compile(r"(?<![A-Za-z0-9])\+?(?:\d[\s().-]?){9,14}\d(?![A-Za-z0-9])")

# Message rules registry (feature 6-11). Weights documented in docs/SCORING.md.
MESSAGE_RULES: list[Rule] = [
    # Impersonation
    Rule(
        rule_id="MSG.IMPERSONATION.AUTHORITY_CLAIM",
        category="impersonation",
        title="Authority impersonation claim",
        description="Message claims to be from an official or verified source (support, security, admin). A claim in wording is never proof of identity.",
        severity="high",
        weight=25,
        patterns=_IMPERSONATION_AUTHORITY,
        limitations="Legitimate organizations do send notifications; this detects the *claim*, not the sender. Verify through official channels.",
    ),
    Rule(
        rule_id="MSG.IMPERSONATION.BRAND_SPOOFING",
        category="impersonation",
        title="Brand/organization spoofing language",
        description="Message uses spoofing framing or claims to act on behalf of a company, bank or government body.",
        severity="high",
        weight=20,
        patterns=_IMPERSONATION_BRAND,
        limitations="Similar phrasing can appear in legitimate marketing; wording alone cannot verify or refute identity.",
    ),
    # Urgency
    Rule(
        rule_id="MSG.URGENCY.IMMEDIATE_ACTION",
        category="urgency",
        title="Immediate action demanded",
        description="Message pressures for instant response using urgent language.",
        severity="medium",
        weight=15,
        patterns=_URGENCY_IMMEDIATE,
        limitations="Time-sensitive legitimate messages exist (e.g., fraud alerts).",
    ),
    Rule(
        rule_id="MSG.URGENCY.ACCOUNT_THREAT",
        category="urgency",
        title="Account suspension/closure threat",
        description="Message threatens account suspension, closure or deletion.",
        severity="high",
        weight=25,
        patterns=_URGENCY_ACCOUNT_THREAT,
        limitations="Real security alerts may warn of account risks; check the provider's official app.",
    ),
    Rule(
        rule_id="MSG.URGENCY.TIME_PRESSURE",
        category="urgency",
        title="Explicit time pressure",
        description="Message specifies short deadlines or countdown language.",
        severity="low",
        weight=10,
        patterns=_URGENCY_TIME,
        limitations="Ordinary deadlines (bills, subscriptions) also match; this rule alone stays low-weight by design.",
    ),
    Rule(
        rule_id="MSG.URGENCY.ACCOUNT_VERIFY",
        category="urgency",
        title="Account verification demand",
        description="Message demands account/identity verification under pressure, including passive-voice phrasing.",
        severity="high",
        weight=22,
        patterns=_URGENCY_ACCOUNT_VERIFY,
        limitations="Legitimate verification happens in official apps/portals; a message demanding verification is suspicious regardless of apparent sender.",
    ),
    # Credential requests
    Rule(
        rule_id="MSG.CREDENTIAL.PASSWORD_REQUEST",
        category="credential_request",
        title="Password or passcode mentioned/requested",
        description="Message contains password/passcode language typical of credential phishing.",
        severity="high",
        weight=30,
        patterns=_CREDENTIAL_PASSWORD,
        limitations="Never share passwords; legitimate organizations never ask for them. Security warnings *about* passwords are downgraded by the safety-context guard.",
    ),
    Rule(
        rule_id="MSG.CREDENTIAL.OTP_REQUEST",
        category="credential_request",
        title="OTP/one-time code/PIN mentioned",
        description="Message mentions an OTP or one-time code. Mention alone is informational; a request to disclose it is detected by the separate credential-request rule.",
        severity="low",
        weight=8,
        patterns=_CREDENTIAL_OTP,
        limitations="Never share OTPs. Security warnings about OTPs are downgraded by the safety-context guard.",
    ),
    Rule(
        rule_id="MSG.CREDENTIAL.FINANCIAL_DETAILS",
        category="credential_request",
        title="Financial details mentioned or requested",
        description="Message contains CVV/card/SSN/account-number language.",
        severity="high",
        weight=35,
        patterns=_CREDENTIAL_FINANCIAL,
        limitations="Never share financial credentials via message; verify through official channels.",
    ),
    Rule(
        rule_id="MSG.CREDENTIAL.VERIFY_CREDENTIALS",
        category="credential_request",
        title="Credential verification demand",
        description="Message asks you to verify or send credentials/code/details.",
        severity="high",
        weight=25,
        patterns=_CREDENTIAL_VERIFY,
        limitations="Legitimate verification happens in official apps/portals, never by replying to a message.",
    ),
    # Payment pressure
    Rule(
        rule_id="MSG.PAYMENT.IMMEDIATE_PAYMENT",
        category="payment_pressure",
        title="Payment demanded with pressure context",
        description="Payment/transfer demand combined with urgency, prize, refund or fee framing.",
        severity="high",
        weight=25,
        patterns=_PAYMENT_IMMEDIATE,
        limitations="Ordinary invoices have due dates but rarely combine payment verbs with prize/urgency pressure inside one message.",
    ),
    Rule(
        rule_id="MSG.PAYMENT.FEE_BEFORE_RECEIVE",
        category="payment_pressure",
        title="Fee required to receive money/prize",
        description="Message claims a fee must be paid to claim, unlock or release something.",
        severity="high",
        weight=30,
        patterns=_PAYMENT_FEE,
        limitations="Advance-fee scams are common; legitimate prizes never require payment to release funds.",
    ),
    Rule(
        rule_id="MSG.PAYMENT.REFUND_OVERPAYMENT",
        category="payment_pressure",
        title="Refund/overpayment scam framing",
        description="Message claims accidental overpayment or a refund and asks for money back.",
        severity="high",
        weight=25,
        patterns=_PAYMENT_REFUND,
        limitations="Verify independently with your bank or payment provider.",
    ),
    Rule(
        rule_id="MSG.PAYMENT.GIFT_CARD_CRYPTO",
        category="payment_pressure",
        title="Gift card or cryptocurrency payment requested",
        description="Message asks for payment via gift cards, Bitcoin, crypto or wallet phrase/seed.",
        severity="high",
        weight=35,
        patterns=_PAYMENT_GIFT_CRYPTO,
        limitations="Legitimate organizations never accept gift cards/crypto for official payments.",
    ),
    # Contextual
    Rule(
        rule_id="MSG.CONTEXT.UNEXPECTED_OFFER",
        category="context",
        title="Unexpected offer from unknown sender",
        description="Unsolicited message framing with offer/prize/money/job objects.",
        severity="medium",
        weight=15,
        patterns=_CONTEXT_UNEXPECTED_OFFER,
        limitations="Legitimate marketing can feel unsolicited; verify the sender independently.",
    ),
    Rule(
        rule_id="MSG.CONTEXT.CONGRATULATIONS_CLAIM",
        category="context",
        title="Congratulatory claim requiring action",
        description="Message congratulates on winning/being selected and asks to claim/collect.",
        severity="medium",
        weight=15,
        patterns=_CONTEXT_CONGRATULATIONS,
        limitations="Some legitimate promotions use this language; never pay to claim a prize.",
    ),
    Rule(
        rule_id="MSG.CONTEXT.SECRET_DEAL",
        category="context",
        title="Secret/confidential opportunity",
        description="Message frames an opportunity as secret, confidential or exclusive.",
        severity="low",
        weight=10,
        patterns=_CONTEXT_SECRET_DEAL,
        limitations="Marketing often uses exclusivity language.",
    ),
    Rule(
        rule_id="MSG.CONTEXT.TRUST_PRESSURE",
        category="context",
        title="Trust/guarantee pressure",
        description="Message explicitly asks you to trust it or guarantees outcomes.",
        severity="low",
        weight=10,
        patterns=_CONTEXT_TRUST_PRESSURE,
        limitations="Persuasive language is common in legitimate communication.",
    ),
    Rule(
        rule_id="MSG.CONTEXT.UNFAMILIAR_WEBSITE",
        category="context",
        title="Unfamiliar website reference",
        description="Message directs the user to visit or click an unfamiliar, external or unofficial website.",
        severity="medium",
        weight=16,
        patterns=_CONTEXT_UNFAMILIAR_WEBSITE,
        limitations="Only flags the framing (unfamiliar/external/this website); does not identify a confirmed malicious site. Official websites named by brand are not flagged.",
    ),

    Rule(
        rule_id="MSG.URGENCY.BANK_KYC_PRESSURE",
        category="urgency",
        title="Bank-brand KYC action pressure",
        description="A bank brand is paired with a KYC action or account-pressure language. This may indicate a spoofed banking request.",
        severity="high",
        weight=25,
        patterns=_BANK_KYC_PRESSURE,
        limitations="Banks can legitimately request KYC updates. Do not use message wording to authenticate a sender; verify in the bank's official app or a known contact channel.",
    ),
    Rule(
        rule_id="MSG.URGENCY.BANK_PAN_ACCOUNT_CLOSURE",
        category="urgency",
        title="Bank account closure tied to PAN or KYC",
        description="A bank or wallet account suspension/closure is paired with PAN or KYC language.",
        severity="medium",
        weight=18,
        patterns=_BANK_PAN_ACCOUNT_CLOSURE,
        limitations="Legitimate providers can request KYC updates. Verify through the official app or a known contact channel, never through an unexpected message link.",
    ),
    Rule(
        rule_id="MSG.PHISHING.BANK_SECURITY_RESTORE_LINK",
        category="impersonation",
        title="Bank security update requests login restoration",
        description="A bank brand is paired with a security update and a login-to-restore request.",
        severity="medium",
        weight=16,
        patterns=_BANK_ACCOUNT_RESTORE_LINK,
        limitations="Banks send genuine security alerts. Open the bank's official app directly instead of following a message link.",
    ),
    Rule(
        rule_id="MSG.PHISHING.COURIER_ADDRESS_VERIFICATION",
        category="payment_pressure",
        title="Parcel delivery address verification link",
        description="A delivery problem or address issue is paired with a request to confirm or update details through a link.",
        severity="medium",
        weight=16,
        patterns=_COURIER_ADDRESS_LINK,
        limitations="Delivery providers send genuine status notices. Check the order in the provider's official app and avoid unexpected links or fees.",
    ),
    Rule(
        rule_id="MSG.PHISHING.GOVERNMENT_REFUND_IDENTITY_LINK",
        category="impersonation",
        title="Government refund identity verification link",
        description="A tax or government refund is paired with identity verification through a message link.",
        severity="medium",
        weight=16,
        patterns=_GOVERNMENT_REFUND_IDENTITY_LINK,
        limitations="Government agencies may send genuine notices. Verify through the agency's official website reached independently.",
    ),
    Rule(
        rule_id="MSG.URGENCY.TELECOM_ACCOUNT_SUSPENSION_LINK",
        category="urgency",
        title="Telecom suspension threat tied to an upgrade link",
        description="A mobile or telecom account upgrade/verification request is paired with a suspension or deactivation threat and a link.",
        severity="medium",
        weight=16,
        patterns=_TELECOM_ACCOUNT_SUSPENSION_LINK,
        limitations="Telecom providers send legitimate service notices. Check the provider's official app or a known support channel.",
    ),
    Rule(
        rule_id="MSG.URGENCY.UTILITY_DISCONNECTION_PAYMENT",
        category="urgency",
        title="Utility disconnection tied to payment demand",
        description="A power or utility disconnection threat is paired with a payment instruction.",
        severity="high",
        weight=25,
        patterns=_UTILITY_DISCONNECTION_PAYMENT,
        limitations="Genuine overdue-bill notices exist. Verify bills in the provider's official app or website rather than using payment details in an unexpected message.",
    ),
    Rule(
        rule_id="MSG.IMPERSONATION.NEW_NUMBER_PAYMENT",
        category="impersonation",
        title="New-number identity claim with money request",
        description="A sender presents a new or changed phone number and asks for a transfer or payment.",
        severity="high",
        weight=30,
        patterns=_NEW_NUMBER_PAYMENT,
        limitations="People legitimately change phone numbers. Confirm the request with the person using a previously known contact method.",
    ),
    Rule(
        rule_id="MSG.PAYMENT.COURIER_DELIVERY_FEE",
        category="payment_pressure",
        title="Courier or parcel delivery fee demand",
        description="A delivery failure, parcel hold or address issue is paired with a payment, OTP or link instruction.",
        severity="high",
        weight=30,
        patterns=_COURIER_DELIVERY_PAYMENT,
        limitations="Delivery providers may send genuine status notices; never use an unexpected payment link or share an OTP. Check the order in the provider's official app.",
    ),
    Rule(
        rule_id="MSG.PAYMENT.JOB_UPFRONT_FEE",
        category="payment_pressure",
        title="Job or task offer requires upfront payment",
        description="A job, work-from-home or task offer is paired with a deposit, recharge or registration payment.",
        severity="high",
        weight=30,
        patterns=_JOB_UPFRONT_PAYMENT,
        limitations="Some legitimate training or employment arrangements have fees, but unexpected pay-to-work requests are a strong warning sign. Verify the employer independently.",
    ),
    Rule(
        rule_id="MSG.PAYMENT.TASK_PLATFORM_MIGRATION",
        category="payment_pressure",
        title="Paid task offer moves to a messaging platform",
        description="A paid liking, review or rating task offer is paired with a move to a private messaging platform.",
        severity="high",
        weight=30,
        patterns=_TASK_PLATFORM_MIGRATION,
        limitations="Legitimate groups also use messaging apps. This rule requires a combined earning, task and platform pattern; verify any job independently and never pay to unlock work.",
    ),
    Rule(
        rule_id="MSG.URGENCY.DIGITAL_ARREST_PRESSURE",
        category="urgency",
        title="Digital-arrest or authority pressure",
        description="A message invokes a digital-arrest claim or pairs law-enforcement authority with a demand for money or continued call contact.",
        severity="high",
        weight=35,
        patterns=_DIGITAL_ARREST_PRESSURE,
        limitations="This detects wording, not a verified authority or legal status. Government agencies do not establish guilt or settle cases through an unexpected payment demand.",
    ),
    Rule(
        rule_id="MSG.OTHER.PRIVATE_IMAGE_BLACKMAIL",
        category="other",
        title="Threat to expose private or intimate images (including sextortion)",
        description="A message uses threatened exposure of private or intimate images as coercion or blackmail.",
        severity="high",
        weight=35,
        patterns=_PRIVATE_IMAGE_BLACKMAIL,
        limitations="The detector identifies coercive wording only. Preserve the message and seek help from a trusted adult or appropriate support service; do not pay or engage with the sender.",
    ),
    Rule(
        rule_id="MSG.PAYMENT.GUARANTEED_INVESTMENT_RETURN",
        category="payment_pressure", title="Guaranteed investment return claim",
        description="An investment or trading offer promises guaranteed or unusually high returns.",
        severity="high", weight=25, patterns=_INVESTMENT_GUARANTEED_RETURNS,
        limitations="The detector does not assess financial legitimacy or provide investment advice.",
    ),
    Rule(
        rule_id="MSG.PAYMENT.UPI_QR_REFUND_TRAP",
        category="payment_pressure", title="UPI or QR refund instruction",
        description="A refund or incoming-payment claim is paired with a QR scan, UPI PIN or collect-request approval.",
        severity="high", weight=35, patterns=_UPI_QR_REFUND_TRAP,
        limitations="A UPI PIN authorises a debit; verify refunds in the official payment app.",
    ),
    Rule(
        rule_id="MSG.OTHER.REMOTE_ACCESS_FINANCIAL_CONTROL",
        category="other", title="Remote-access app paired with financial instructions",
        description="A remote-access or screen-sharing app is paired with bank, UPI, OTP, PIN or payment instructions.",
        severity="high", weight=35, patterns=_REMOTE_ACCESS_FINANCIAL_CONTROL,
        limitations="Never share banking credentials or approve transactions while someone controls or views your device.",
    ),
    Rule(
        rule_id="MSG.IMPERSONATION.FAMILY_BOSS_EMERGENCY_PAYMENT",
        category="impersonation", title="Family or workplace emergency payment request",
        description="A family member or workplace authority is paired with an emergency and a money-transfer request.",
        severity="high", weight=30, patterns=_FAMILY_BOSS_EMERGENCY_PAYMENT,
        limitations="The detector cannot verify identity; confirm unexpected requests using a previously known contact method.",
    ),
    Rule(
        rule_id="MSG.IMPERSONATION.FAMILY_NEW_NUMBER_SHIFT",
        category="impersonation",
        title="Family contact claims a broken phone and new number",
        description="A greeting to a family member is paired with a phone-failure story and a request to move the conversation to a new number.",
        severity="high",
        weight=25,
        patterns=_FAMILY_NEW_NUMBER_SHIFT,
        limitations="A genuine family member can change phones; verify using a previously known number before trusting a new contact or request.",
    ),
    Rule(
        rule_id="MSG.URGENCY.SIM_KYC_BLOCK_PRESSURE",
        category="urgency",
        title="SIM or mobile service KYC blocking pressure",
        description="A SIM or mobile-service document/verification claim is paired with a threat of blocking or deactivation.",
        severity="high",
        weight=25,
        patterns=_SIM_KYC_BLOCK_PRESSURE,
        limitations="Mobile providers may send genuine service notices; verify through the carrier's official app or a known support channel.",
    ),
]


# --------------------------------------------------------------------------- #
# Obfuscation rules (feature 12) — category "other"
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True)
class ObfuscationRule:
    """A detection rule for obfuscation techniques themselves."""

    rule_id: str
    title: str
    description: str
    severity: str
    weight: int
    limitations: str = ""


OBFS_ZERO_WIDTH = ObfuscationRule(
    rule_id="MSG.OBFUSCATION.ZERO_WIDTH",
    title="Invisible control characters",
    description="Message contains zero-width or bidi control characters used to hide text or defeat filters.",
    severity="medium",
    weight=15,
    limitations="Occasional copy-paste artifacts insert these accidentally; the characters are shown as code points.",
)

OBFS_SPACING = ObfuscationRule(
    rule_id="MSG.OBFUSCATION.SPACING",
    title="Character-splitting spacing",
    description="Words are split with spaces or punctuation between single characters to evade keyword filters.",
    severity="medium",
    weight=25,
    limitations="Heuristic: very long runs of single-character tokens are rare in ordinary messages, but not impossible.",
)

OBFS_SUBSTITUTION = ObfuscationRule(
    rule_id="MSG.OBFUSCATION.CHAR_SUBSTITUTION",
    title="Digit/symbol substitution",
    description="Letters replaced with lookalike digits or symbols (e.g. '0TP', 'p@ssw0rd') to evade keyword filters.",
    severity="medium",
    weight=15,
    limitations="Only reported when the substitution actually creates or alters a detected cue match, to avoid flagging ordinary IDs and numbers.",
)

OBFS_RULES: list[ObfuscationRule] = [OBFS_ZERO_WIDTH, OBFS_SPACING, OBFS_SUBSTITUTION]
OBFS_CATEGORY = "other"

# --------------------------------------------------------------------------- #
# Obfuscation normalization (feature 12)
# --------------------------------------------------------------------------- #

# Invisible control characters: zero-width + bidi controls.
ZERO_WIDTH_BIDI = frozenset(
    "\u200b\u200c\u200d\u2060\ufeff"  # zero-width joiners/non-joiners, word joiner, BOM
    "\u202a\u202b\u202c\u202d\u202e"  # bidi embedding/override/pop
    "\u2066\u2067\u2068\u2069"  # bidi isolate controls
)

# Common leet/digit substitutions used to evade keyword filters.
# Substitution is adjacency-aware (see _leet_replacement) so ordinary
# numbers, times, dates and word-final punctuation stay intact.
LEET_MAP = {
    "0": "o",
    "1": "l",
    "3": "e",
    "4": "a",
    "5": "s",
    "7": "t",
    "@": "a",
    "$": "s",
    "!": "i",
    "|": "l",
}


def _leet_replacement(text: str, i: int, ch: str) -> str | None:
    """Return the substitution for ``text[i]`` when it sits in an
    obfuscation-plausible position, else ``None``.

    Digits substitute when adjacent to a letter on at least one side
    ("0TP", "n0w", "t0"); symbols substitute only when surrounded by
    letters on both sides ("p@ss"). This keeps ordinary numbers, times,
    dates and word-final punctuation ("Act fast!") intact — a blanket
    map would turn "Act fast!" into "Act fasti" and destroy the cue.
    """
    mapped = LEET_MAP.get(ch.lower())
    if mapped is None:
        return None
    left = text[i - 1] if i > 0 else ""
    right = text[i + 1] if i + 1 < len(text) else ""
    left_letter = left.isalpha()
    right_letter = right.isalpha()
    if not ch.isdigit():
        # Symbols: require letters on BOTH sides (mid-word substitution).
        return mapped if (left_letter and right_letter) else None
    # Digits: require a letter on at least one side.
    return mapped if (left_letter or right_letter) else None


# Safety-context markers: explicit negation / security-education language.
# A cue match inside this window is likely a legitimate warning ABOUT scams,
# not a scam itself (feature 9 false-positive protection).
_SAFETY_RE = re.compile(
    r"\b(?:never|will\s+not|won't|do\s+not|don't|not\s+ask|never\s+share|"
    r"do\s+not\s+share|(?P<avoid>avoid)|(?P<beware>beware)|"
    r"(?P<protect>protect\w*)|(?P<warn>warn(?:ing|s)?(?!\s+signs?\b))|"
    r"(?P<topic>phishing|scam\w*|fraud\w*|criminal\w*|advisory|"
    r"security\s+tip\w*)|(?P<official_channel>only\s+in\s+the\s+official\s+app))\b",
    re.IGNORECASE,
)

# "Avoid X" is only security advice when X is the risky action itself
# ("avoid sharing your password", "avoid clicking unknown links"). Scam
# messages routinely use "avoid" with the *consequence* as its object
# ("to avoid suspension, verify your account"), which reinforces the threat
# rather than negating it. Such occurrences must not suppress cue matches.
_AVOID_FILLER = r"(?:(?:ever|accidentally|unknowingly|blindly|also|always|simply|just)\s+){0,2}"
_AVOID_ACTION_RE = re.compile(
    r"\bavoid(?:ing)?\s+"
    + _AVOID_FILLER
    + r"(?:shar(?:e|ing)|click(?:ing)?|send(?:ing)?|pay(?:ing)?|"
    r"giv(?:e|ing)|reveal(?:ing)?|disclos(?:e|ing)|enter(?:ing)?|"
    r"provid(?:e|ing)|download(?:ing)?|install(?:ing)?|open(?:ing)?|"
    r"respond(?:ing)?|reply(?:ing)?|transfer(?:ring)?|wire|wiring|"
    r"trust(?:ing)?|us(?:e|ing)|reus(?:e|ing)|forward(?:ing)?|"
    r"post(?:ing)?|call(?:ing)?)\b",
    re.IGNORECASE,
)
_AVOID_OBJECT_RE = re.compile(
    r"\bavoid(?:ing)?\s+"
    r"(?:(?:the|any|all|such|these|those|your|unknown|unverified|suspicious)\s+){0,2}"
    r"(?:passwords?|passcodes?|otps?|pins?|codes?|credentials?|links?|"
    r"attachments?|strangers?|personal\s+(?:details|information|data)|"
    r"bank(?:ing)?\s+details|card\s+details|cvv)\b",
    re.IGNORECASE,
)

# "Warn" / "protect" are only safety context when used as advice for people
# ("warn your friends about scams", "protect yourself from phishing"). Scam
# copy uses them as bait or urgency ("Final warning: verify your account",
# "Protect your account! Verify your password"). Those occurrences reinforce
# the lure and must not suppress cue matches.
_WARN_ADVICE_RE = re.compile(
    r"\bwarn(?:ing|s)?\s+(?:others|friends|family|parents|classmates|"
    r"students|children|kids|colleagues|people|everyone|readers|users|"
    r"your\s+(?:friends|family|parents|classmates|students|children|kids|"
    r"colleagues|loved\s+ones))\b",
    re.IGNORECASE,
)
_PROTECT_ADVICE_RE = re.compile(
    r"\bprotect(?:ing|s|ed)?\s+(?:yourself|yourselves|others|friends|family|"
    r"parents|classmates|students|children|kids|people|everyone|users|"
    r"your\s+(?:privacy|personal\s+(?:data|information)|identity|"
    r"passwords?|credentials?))\b",
    re.IGNORECASE,
)
# "This is not a scam" / "no fraud here" is a denial lure, not safety
# education, so negated topic words must not negate cue matches either.
_NEGATED_TOPIC_RE = re.compile(
    r"\b(?:not|no|isn'?t|aren'?t|never)\s+(?:a\s+|an\s+|any\s+)?$",
    re.IGNORECASE,
)
# "Fraud alert: verify your account", "Security tip: confirm your password"
# use safety vocabulary as a lure header, not as education.
_TOPIC_HEADER_RE = re.compile(
    r"^(?:\s+(?:alert|protection|warning|notice|advisory|prevention|"
    r"awareness|department|team|support))?\s*[:\-\u2013\u2014]",
    re.IGNORECASE,
)

_SAFETY_WINDOW = 90  # characters around a match inspected for safety context

# Character-splitting spacing: >=4 single-character alpha tokens separated by
# single spaces ("v e r i f y"), or >=4 alpha chars separated by single
# punctuation ("v.e.r.i.f.y").
_SPACING_SPACE_RE = re.compile(r"\b(?:[A-Za-z]\s){3}[A-Za-z]\b")
_SPACING_PUNCT_RE = re.compile(r"\b(?:[A-Za-z][.,;:!?\-]){3}[A-Za-z]\b")


@dataclass(slots=True)
class _Normalization:
    """Result of normalizing text for matching, with an index map back to the
    original so evidence always reports ORIGINAL positions (feature 12)."""

    text: str
    index_map: list[int]  # index_map[i] = position in ORIGINAL of text[i]
    zero_width_positions: list[int] = field(default_factory=list)

    def original_span(self, start: int, end: int) -> tuple[int, int]:
        """Original-text [start, end) covered by normalized span [start, end)."""
        if not self.index_map or end <= start:
            return (0, 0)
        first = self.index_map[start]
        last = self.index_map[end - 1]
        return (first, last + 1)


def normalize_for_matching(text: str) -> _Normalization:
    """Normalize text for deterministic matching (feature 12).

    - zero-width/bidi control characters are removed (positions recorded);
    - leet/digit substitutions are mapped to letters;
    - whitespace runs collapse to a single space;
    - ``index_map`` maps every normalized character to its ORIGINAL position
      so evidence snippets and offsets always refer to the original text.
    """
    chars: list[str] = []
    index_map: list[int] = []
    zero_width_positions: list[int] = []
    prev_was_space = False

    for i, ch in enumerate(text):
        if ch in ZERO_WIDTH_BIDI:
            zero_width_positions.append(i)
            continue
        if ch.isspace():
            if not prev_was_space and chars:
                chars.append(" ")
                index_map.append(i)
            prev_was_space = True
            continue
        prev_was_space = False
        replacement = _leet_replacement(text, i, ch)
        chars.append(replacement if replacement is not None else ch)
        index_map.append(i)

    return _Normalization(
        text="".join(chars),
        index_map=index_map,
        zero_width_positions=zero_width_positions,
    )


# --------------------------------------------------------------------------- #
# Pattern compilation
# --------------------------------------------------------------------------- #


def _compile(patterns: tuple[str, ...]) -> list[re.Pattern]:
    # DOTALL: bounded .{0,N} association windows must also match across
    # newlines in multi-line pasted messages.
    return [re.compile(p, re.IGNORECASE | re.DOTALL) for p in patterns]


_COMPILED: dict[str, list[re.Pattern]] = {
    rule.rule_id: _compile(rule.patterns) for rule in MESSAGE_RULES
}


# --------------------------------------------------------------------------- #
# Internal analysis
# --------------------------------------------------------------------------- #


@dataclass(slots=True)
class _Match:
    rule_id: str
    normalized_span: tuple[int, int]
    original_span: tuple[int, int]
    original_snippet: str
    normalized_snippet: str
    contradicted: bool
    substituted: bool


def _is_safety_marker(original: str, match: re.Match[str], window_start: int) -> bool:
    """Return True when one safety-regex hit in the window is genuine
    negation/security-education context (and therefore negates the cue)."""
    matched_text = match.group()
    match_abs_start = window_start + match.start()
    # If the matched safety word is followed by "?", the user is asking
    # about a threat ("Is this a scam?"), not warning about one
    # ("Never share your password"). Don't treat question-form matches
    # as safety context that negates suspicious indicators.
    after = original[match_abs_start + len(matched_text) : match_abs_start + len(matched_text) + 5]
    if after.lstrip().startswith("?"):
        return False
    if match.group("official_channel") is not None:
        # A trusted-channel reminder is useful evidence only when the same
        # sentence does not also direct the reader to click a link or disclose
        # credentials. Attackers can append "official app" as camouflage.
        sentence_start = max(
            original.rfind(".", 0, match_abs_start),
            original.rfind("!", 0, match_abs_start),
            original.rfind("?", 0, match_abs_start),
            original.rfind("\n", 0, match_abs_start),
        ) + 1
        sentence_end_candidates = [
            position
            for marker in (".", "!", "?", "\n")
            if (position := original.find(marker, match_abs_start)) >= 0
        ]
        sentence_end = min(sentence_end_candidates, default=len(original))
        sentence = original[sentence_start:sentence_end]
        credential_or_link_action = re.search(
            r"\b(?:click|tap|open|follow|visit)\b.{0,60}\b(?:link|url|website|page)\b"
            r"|\b(?:enter|share|send|give|reveal|disclose|provide|submit)\b"
            r".{0,40}\b(?:password|passcode|otp|pin|verification\s+code|credentials?)\b",
            sentence,
            re.IGNORECASE,
        )
        return credential_or_link_action is None
    if match.group("avoid") is not None:
        # "Avoid X" only counts when X is the risky action ("avoid sharing
        # your password"). "To avoid suspension, verify your account" uses
        # "avoid" to reinforce the threat and must not suppress the cue.
        return (
            _AVOID_ACTION_RE.match(original, match_abs_start) is not None
            or _AVOID_OBJECT_RE.match(original, match_abs_start) is not None
        )
    if match.group("warn") is not None:
        # "Final warning: verify your account" is urgency bait; only
        # warning *people* is safety education.
        return _WARN_ADVICE_RE.match(original, match_abs_start) is not None
    if match.group("protect") is not None:
        # "Protect your account! Verify your password" is bait; only
        # protecting people/privacy/credentials is safety education.
        return _PROTECT_ADVICE_RE.match(original, match_abs_start) is not None
    if match.group("topic") is not None:
        prefix = original[max(0, match_abs_start - 24) : match_abs_start]
        # "This is not a scam" is a denial lure, not safety education.
        if _NEGATED_TOPIC_RE.search(prefix) is not None:
            return False
        after_start = match_abs_start + len(matched_text)
        # "Fraud alert: ..." / "Security tip: ..." is a lure header, not advice.
        return _TOPIC_HEADER_RE.match(original[after_start:]) is None
    # A conditional statement ("if I do not send money") describes the
    # threat rather than giving safety advice to the reader.
    prefix = original[max(0, match_abs_start - 24) : match_abs_start]
    if re.search(r"\bif\s+(?:i|we|you|they|he|she)\s*$", prefix, re.IGNORECASE):
        return False
    # Bare negation words are not sufficient. For example, "Do not contact
    # customer support" is a suspicious isolation instruction, not safety
    # education, and must not suppress a nearby password request. Only treat
    # generic negation as protective when it governs a credential-disclosure
    # action (e.g. "never share your OTP" / "will never ask for your password").
    generic_negation = original[match_abs_start : match_abs_start + 90]
    if re.match(
        r"\b(?:never|will\s+not|won't|do\s+not|don't|not\s+ask)\s+"
        r"(?:(?:you|ever|for)\s+){0,2}"
        r"(?:ask(?:\s+you)?(?:\s+for)?|share|send|give|reveal|disclose|"
        r"enter|provide|submit|tell|reply\s+with)\b",
        generic_negation, re.IGNORECASE,
    ):
        return True
    # Narrow additional protective actions: don't let a warning about QR,
    # collect-request approval or remote-access installation score as a scam.
    if re.match(r"\b(?:never|will\s+not|won't|do\s+not|don't)\s+(?:you\s+)?(?:scan|approve|install)\b", generic_negation, re.I):
        action_window = generic_negation[:75].casefold()
        return (
            (re.search(r"\bscan\b", action_window) and re.search(r"\bqr\b", action_window))
            or (re.search(r"\bapprove\b", action_window) and re.search(r"collect\s+request", action_window))
            or (re.search(r"\binstall\b", action_window) and re.search(r"anydesk|teamviewer|quick\s*support|remote\s+desktop", action_window))
        ) is not None
    return False


def _safety_context(original: str, start: int, end: int) -> bool:
    window_start = max(0, start - _SAFETY_WINDOW)
    window = original[window_start : end + _SAFETY_WINDOW]
    # Any genuine safety marker in the window negates the cue; an "avoid"
    # occurrence that is merely a threat lure is skipped so a later valid
    # marker in the same window still counts.
    for match in _SAFETY_RE.finditer(window):
        marker_start = window_start + match.start()
        marker_end = window_start + match.end()
        # Safety advice applies to the sentence containing it, not to a
        # separate instruction later in the message. Without this boundary,
        # "Never share your password. Click here and enter your password"
        # could inherit the first sentence's safe context.
        if marker_end <= start and re.search(r"[.!?;,\n]", original[marker_end:start]):
            continue
        if marker_start >= end and re.search(r"[.!?;,\n]", original[end:marker_start]):
            continue
        if _is_safety_marker(original, match, window_start):
            return True
    return False


def _collect_matches(original: str, norm: _Normalization) -> list[_Match]:
    """Run every cue rule over the normalized text; map matches back to the
    original and flag safety-context contradictions and substitutions."""
    matches: list[_Match] = []
    for rule in MESSAGE_RULES:
        for pattern in _COMPILED[rule.rule_id]:
            for m in pattern.finditer(norm.text):
                o_start, o_end = norm.original_span(m.start(), m.end())
                snippet = original[o_start:o_end]
                norm_snippet = m.group()
                contradicted = _safety_context(original, o_start, o_end)
                # Substitution = original differs from normalized beyond
                # whitespace/zero-width handling (leet chars were mapped).
                cleaned = "".join(c for c in snippet if c not in ZERO_WIDTH_BIDI)
                cleaned = " ".join(cleaned.split())
                substituted = cleaned.casefold() != norm_snippet.casefold() and any(
                    c in LEET_MAP for c in snippet
                )
                matches.append(
                    _Match(
                        rule_id=rule.rule_id,
                        normalized_span=(m.start(), m.end()),
                        original_span=(o_start, o_end),
                        original_snippet=snippet,
                        normalized_snippet=norm_snippet,
                        contradicted=contradicted,
                        substituted=substituted,
                    )
                )
    return matches


def _detect_obfuscation(
    original: str, norm: _Normalization, matches: list[_Match]
) -> list[tuple[ObfuscationRule, list[_Match]]]:
    """Detect obfuscation techniques (feature 12). Returns (rule, evidence
    matches) pairs for each obfuscation rule that fired."""
    fired: list[tuple[ObfuscationRule, list[_Match]]] = []

    # Zero-width / bidi control characters.
    if norm.zero_width_positions:
        evidence = [
            _Match(
                rule_id=OBFS_ZERO_WIDTH.rule_id,
                normalized_span=(0, 0),
                original_span=(pos, pos + 1),
                original_snippet=f"U+{ord(original[pos]):04X}",
                normalized_snippet="(invisible)",
                contradicted=False,
                substituted=False,
            )
            for pos in norm.zero_width_positions[:10]
        ]
        fired.append((OBFS_ZERO_WIDTH, evidence))

    # Character-splitting spacing (checked on the original text).
    spacing_hits = list(_SPACING_SPACE_RE.finditer(original)) + list(
        _SPACING_PUNCT_RE.finditer(original)
    )
    if spacing_hits:
        evidence = [
            _Match(
                rule_id=OBFS_SPACING.rule_id,
                normalized_span=(0, 0),
                original_span=(m.start(), m.end()),
                original_snippet=m.group(),
                normalized_snippet="",
                contradicted=False,
                substituted=False,
            )
            for m in spacing_hits[:5]
        ]
        fired.append((OBFS_SPACING, evidence))

    # Digit/symbol substitution: only where a substitution actually created or
    # altered a cue match (keeps ordinary IDs/numbers unflagged).
    sub_matches = [m for m in matches if m.substituted]
    if sub_matches:
        seen: set[tuple[int, int]] = set()
        evidence = []
        for m in sub_matches:
            if m.original_span in seen:
                continue
            seen.add(m.original_span)
            evidence.append(m)
        if evidence:
            fired.append((OBFS_SUBSTITUTION, evidence[:10]))

    return fired


_CREDENTIAL_RULE_IDS = {
    "MSG.CREDENTIAL.PASSWORD_REQUEST",
    "MSG.CREDENTIAL.OTP_REQUEST",
    "MSG.CREDENTIAL.FINANCIAL_DETAILS",
    "MSG.CREDENTIAL.VERIFY_CREDENTIALS",
}
_CREDENTIAL_REQUEST_ACTION_RE = re.compile(
    r"\b(?:send|share|reply|text|forward|tell|provide|give|read(?:\s+out)?|"
    r"enter\w*|submit|confirm|verify|disclose|reveal|type|upload)\b",
    re.IGNORECASE,
)
_CREDENTIAL_REQUEST_QUESTION_RE = re.compile(
    r"\b(?:what(?:'s|\s+is)|tell\s+me|can\s+you|could\s+you|"
    r"please\s+(?:send|share|provide|reply))\b",
    re.IGNORECASE,
)


def _has_credential_request_context(text: str, span: tuple[int, int]) -> bool:
    """Distinguish a request for a secret from a neutral transaction notice.

    The matched credential is not scored as phishing merely because an
    authentic OTP notification, bank alert, or security explanation mentions
    the term. Nearby solicitation/action language is required for a scored
    credential-request finding. Explicit safety-context negation is handled
    separately by the existing contradiction guard.
    """
    start, end = span
    # Keep request evidence inside the same sentence/clause as the credential.
    # A nearby unrelated action (for example, "OTP expires today. Verify your
    # delivery address.") must not turn a neutral OTP notice into harvesting.
    boundary = re.compile(r"[.!?;\n]")
    sentence_start = 0
    for marker in boundary.finditer(text, 0, start):
        sentence_start = marker.end()
    sentence_end_match = boundary.search(text, end)
    sentence_end = sentence_end_match.start() if sentence_end_match else len(text)
    window = text[max(sentence_start, start - 70):min(sentence_end, end + 70)]
    return bool(
        _CREDENTIAL_REQUEST_ACTION_RE.search(window)
        or _CREDENTIAL_REQUEST_QUESTION_RE.search(window)
    )


def _analyze_text(
    text: str,
) -> tuple[list[Finding], list[Evidence], dict[str, int], bool, bool]:
    """Run all rules against the normalized text.

    Returns (findings, evidences, score_breakdown, has_contradictory,
    has_obfuscation). Contradictory (safety-context) findings are info-severity
    with zero weight: shown, never hidden, never scored (D-025).
    """
    norm = normalize_for_matching(text)
    matches = _collect_matches(text, norm)
    obfuscation = _detect_obfuscation(text, norm, matches)

    findings: list[Finding] = []
    evidences: list[Evidence] = []
    score_breakdown: dict[str, int] = {}
    has_contradictory = False
    has_obfuscation = bool(obfuscation)

    for rule in MESSAGE_RULES:
        rule_matches = [m for m in matches if m.rule_id == rule.rule_id]
        if not rule_matches:
            continue
        # De-duplicate overlapping matches of the same rule (keep first).
        unique: list[_Match] = []
        taken: list[tuple[int, int]] = []
        for m in rule_matches:
            if any(s <= m.original_span[0] < e or s < m.original_span[1] <= e for s, e in taken):
                continue
            unique.append(m)
            taken.append(m.original_span)
            if len(unique) >= 3:
                break

        contradicted = all(m.contradicted for m in unique)
        context_only = (
            rule.rule_id in _CREDENTIAL_RULE_IDS
            and not contradicted
            and not any(_has_credential_request_context(text, m.original_span) for m in unique)
        )
        if contradicted:
            has_contradictory = True
            severity = "info"
            weight = 0
        elif context_only:
            # Transactional OTPs, bank notifications and neutral mentions are
            # not credential-harvesting requests. Keep the observation visible
            # without assigning phishing risk absent solicitation context.
            severity = "info"
            weight = 0
        else:
            severity = rule.severity
            weight = rule.weight

        findings.append(
            Finding(
                rule_id=rule.rule_id,
                category=rule.category,
                title=rule.title,
                description=rule.description,
                severity=severity,
                weight=weight,
                params={
                    "match_count": len(unique),
                    "language": "en",
                    "contradicted_by_safety_context": contradicted,
                    "context_only_no_request": context_only,
                },
            )
        )
        score_breakdown[rule.rule_id] = weight

        for m in unique:
            note = (
                f"Matched at original offset {m.original_span[0]}-"
                f"{m.original_span[1]}; rule: {rule.rule_id}; "
                f"limitation: {rule.limitations}"
            )
            if m.contradicted:
                note += (
                    "; CONTRADICTED: the match sits inside an explicit "
                    "negation/security-education context, so this is likely a "
                    "legitimate warning mentioning these words, not an attack. "
                    "Score weight set to 0 and shown as contradictory evidence."
                )
            elif context_only:
                note += (
                    "; CONTEXT ONLY: credential terminology is present, but no "
                    "nearby request or solicitation action was detected. It is "
                    "shown for awareness with zero risk weight; this is not proof "
                    "that the sender or message is safe."
                )
            elif m.normalized_snippet.casefold() != m.original_snippet.casefold():
                note += f"; normalized match: '{m.normalized_snippet}'"
            evidences.append(
                Evidence(
                    evidence_class=(
                        "contradictory_evidence" if m.contradicted else "direct_observation"
                    ),
                    source="message_analysis_en",
                    snippet=m.original_snippet,
                    notes=note,
                    finding_rule_id=rule.rule_id,
                )
            )

    # Obfuscation findings (feature 12).
    for obfs_rule, evidence_matches in obfuscation:
        findings.append(
            Finding(
                rule_id=obfs_rule.rule_id,
                category=OBFS_CATEGORY,
                title=obfs_rule.title,
                description=obfs_rule.description,
                severity=obfs_rule.severity,
                weight=obfs_rule.weight,
                params={"language": "en", "evidence_count": len(evidence_matches)},
            )
        )
        score_breakdown[obfs_rule.rule_id] = obfs_rule.weight
        for m in evidence_matches:
            evidences.append(
                Evidence(
                    evidence_class="direct_observation",
                    source="obfuscation_analysis_en",
                    snippet=m.original_snippet,
                    notes=(
                        f"Observed at original offset {m.original_span[0]}-"
                        f"{m.original_span[1]}; rule: {obfs_rule.rule_id}; "
                        f"limitation: {obfs_rule.limitations}"
                    ),
                    finding_rule_id=obfs_rule.rule_id,
                )
            )

    return findings, evidences, score_breakdown, has_contradictory, has_obfuscation


# --------------------------------------------------------------------------- #
# Contact-number extraction is informational only; the number itself is never copied into evidence.
def _extract_phone_signals(text: str, offset_base: int = 0) -> tuple[list[Finding], list[Evidence]]:
    findings: list[Finding] = []
    evidences: list[Evidence] = []
    signal_count = 0
    for match in _PHONE_NUMBER_RE.finditer(text):
        digits = sum(character.isdigit() for character in match.group(0))
        if not 10 <= digits <= 15:
            continue
        context = text[max(0, match.start() - 40):min(len(text), match.end() + 40)].casefold()
        if not re.search(r"\b(?:call|phone|mobile|contact|whatsapp|text|reach|number)\b", context):
            continue
        signal_count += 1
        if signal_count > 5:
            break
        rule_id = f"MSG.CONTACT.PHONE_NUMBER.{signal_count}"
        findings.append(Finding(
            rule_id=rule_id, category="context", title="Phone-number-like contact detail",
            description="A phone-number-like contact detail appears in the message; this is not suspicious by itself.",
            severity="info", weight=0,
            params={"source_span": [match.start() + offset_base, match.end() + offset_base], "digit_count": digits},
        ))
        evidences.append(Evidence(
            evidence_class="direct_observation", source="contact_signal_extraction",
            snippet="[phone number redacted]",
            notes=f"Contact detail detected at original offsets {match.start() + offset_base}-{match.end() + offset_base}; digits are not retained in this evidence.",
            finding_rule_id=rule_id,
        ))
    return findings, evidences


# Embedded URL analysis (string-only; never fetches or resolves a URL).
def _analyze_embedded_urls(text: str, offset_base: int = 0) -> tuple[list[Finding], list[Evidence], dict[str, int]]:
    from app.services.detection.url import analyze_url

    findings: list[Finding] = []
    evidences: list[Evidence] = []
    breakdown: dict[str, int] = {}
    for link_index, match in enumerate(_EMBEDDED_URL_RE.finditer(text), start=1):
        if link_index > 10:
            break
        source_url = match.group(0).rstrip(".,!?;:)]}")
        source_start = match.start() + offset_base
        source_end = source_start + len(source_url)
        raw_url = source_url
        if raw_url.lower().startswith("www."):
            raw_url = f"https://{raw_url}"
        if not raw_url or len(raw_url) > 2048:
            continue
        try:
            url_result = analyze_url(raw_url)
        except ValueError:
            continue
        for url_finding in url_result.findings:
            rule_id = f"MSG.EMBEDDED_URL.{link_index}.{url_finding.rule_id}"
            findings.append(Finding(
                rule_id=rule_id, category=url_finding.category,
                title=f"Embedded link: {url_finding.title}",
                description=url_finding.description, severity=url_finding.severity,
                weight=url_finding.weight,
                params={"url_rule_id": url_finding.rule_id, "domain": url_result.domain,
                        "source_span": [source_start, source_end]},
            ))
            evidences.append(Evidence(
                evidence_class="heuristic_indicator", source="embedded_url_analysis",
                snippet=url_result.domain or "[embedded URL]",
                notes=(f"Link analysed as a string at original offsets {source_start}-{source_end}; "
                       "query and fragment were not copied into evidence; no network request was made."),
                finding_rule_id=rule_id,
            ))
            breakdown[rule_id] = url_finding.weight
    return findings, evidences, breakdown


# Public API
# --------------------------------------------------------------------------- #


def analyze_message(text: str, language: str = "en") -> DetectionResult:
    """Analyze an English message for safety indicators.

    Args:
        text: The message content (1-10,000 characters).
        language: Must be "en" — CyberCircle 2.0 is English-only (D-024).

    Returns:
        DetectionResult with findings, evidence, and risk assessment.

    Raises:
        ValueError: on empty/oversized input or a non-English language code.
    """
    # Input validation
    if not text or not text.strip():
        raise ValueError("Message text cannot be empty")
    if len(text) > 10_000:
        raise ValueError("Message text exceeds maximum length of 10,000 characters")
    if language != "en":
        raise ValueError(
            "CyberCircle 2.0 analyzes English messages only (English-only product directive)."
        )

    leading_whitespace = len(text) - len(text.lstrip())
    normalized_text = text.strip()
    char_count = len(normalized_text)

    findings, evidences, score_breakdown, has_contradictory, has_obfuscation = _analyze_text(
        normalized_text
    )
    link_findings, link_evidences, link_breakdown = _analyze_embedded_urls(normalized_text, leading_whitespace)
    phone_findings, phone_evidences = _extract_phone_signals(normalized_text, leading_whitespace)
    findings.extend(link_findings)
    findings.extend(phone_findings)
    evidences.extend(link_evidences)
    evidences.extend(phone_evidences)
    score_breakdown.update(link_breakdown)

    # Cross-signal interaction: strong pairs and triples also count. The four
    # dimensions are independently derived from scored findings; no submitted
    # URL is fetched. The bonus is deliberately tiered to avoid treating a
    # two-signal message as equivalent to the full four-signal combination.
    scored = [finding for finding in findings if finding.weight > 0]
    signal_flags = {
        "sender_claim": any(f.category == "impersonation" for f in scored),
        "credential_or_payment_request": any(
            f.category in {"credential_request", "payment_pressure"} for f in scored
        ),
        "urgency_or_pressure": any(f.category == "urgency" for f in scored),
        "scored_embedded_url": any(
            f.rule_id.startswith("MSG.EMBEDDED_URL.") for f in scored
        ),
    }
    signal_names = [name for name, present in signal_flags.items() if present]
    signal_count = len(signal_names)
    if signal_count >= 2:
        composite_id = "MSG.COMPOSITE.MULTI_SIGNAL"
        composite_weight = {2: 8, 3: 14, 4: 20}[signal_count]
        findings.append(
            Finding(
                rule_id=composite_id,
                category="other",
                title=f"Combined scam indicators ({signal_count} independent signals)",
                description=(
                    "Multiple independent scam indicators occur together; "
                    "the combination is more concerning than any one cue alone."
                ),
                severity="high" if signal_count >= 3 else "medium",
                weight=composite_weight,
                params={"signals": signal_names, "signal_count": signal_count},
            )
        )
        evidences.append(
            Evidence(
                evidence_class="heuristic_indicator",
                source="message_composite_analysis",
                snippet=text[:160],
                notes=(
                    f"{signal_count} independent signal classes were present. "
                    "Limitations: embedded URLs were analyzed as text only; no network request was made. This combination is an indicator, not proof of malicious intent."
                ),
                finding_rule_id=composite_id,
            )
        )
        score_breakdown[composite_id] = composite_weight

    # Risk score: sum of scored weights, capped at 100. Contradictory
    # (safety-context) findings carry weight 0 and never score.
    risk_score = min(sum(score_breakdown.values()), 100)

    if risk_score >= 75:
        risk_level = "critical"
    elif risk_score >= 50:
        risk_level = "high"
    elif risk_score >= 25:
        risk_level = "medium"
    else:
        risk_level = "low"

    # Confidence measures completeness/strength of checks, NOT the probability
    # that the message is malicious (feature 23). Factors are exposed.
    confidence_factors = {
        "parse_success": 1.0,
        "data_completeness": 1.0,
        "ambiguity": 0.9 if findings else 1.0,
        "contradictory_indicators": 0.85 if has_contradictory else 1.0,
        "input_obfuscation": 0.9 if has_obfuscation else 1.0,
    }
    confidence = round(min(confidence_factors.values()) * 0.95, 2)

    # Build explanation (deterministic template; AI explanations are a
    # separate Phase 3 endpoint and never alter these values).
    scored = [f for f in findings if f.weight > 0]
    if not scored:
        if has_contradictory:
            explanation = (
                "No scored suspicious indicators. Some words matched scam-related "
                "rules, but they appear inside an explicit safety/negation context "
                "(e.g., a warning that never asks for codes), so they are shown as "
                "contradictory evidence with zero score. Verify independently."
            )
        else:
            explanation = (
                "No suspicious indicators were detected by the current rules. "
                "This is not proof that the message is safe. Verify unexpected "
                "requests through an official app or a previously known contact method."
            )
    else:
        categories = sorted(set(f.category for f in scored))
        explanation = (
            f"Analysis detected {len(scored)} scored suspicious indicator(s) across "
            f"{len(categories)} category(ies): {', '.join(categories)}. "
            f"Risk score: {risk_score}/100 ({risk_level}). "
        )
        if has_obfuscation:
            explanation += "Obfuscation techniques were detected (see 'other' findings). "
        if has_contradictory:
            explanation += "Some matches were contradicted by a safety context and are not scored. "
        explanation += (
            "Review the findings below and verify independently before taking any action."
        )

    assessment = RiskAssessment(
        risk_score=risk_score,
        risk_level=risk_level,
        confidence=confidence,
        confidence_factors=confidence_factors,
        score_breakdown=score_breakdown,
        explanation_text=explanation,
    )

    return DetectionResult(
        kind="message",
        findings=findings,
        evidences=evidences,
        assessment=assessment,
        language="en",
        char_count=char_count,
    )
