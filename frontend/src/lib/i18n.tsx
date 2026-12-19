"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import type { Language } from "./types";

export const LANGUAGES: Language[] = ["en", "hi"];
const STORAGE_KEY = "cybercircle.language";

/**
 * English strings are the source of truth for key names. The Hindi dictionary is
 * typed as Record<TranslationKey, string>, so a missing translation fails typecheck.
 */
export const en = {
  "brand.name": "CyberCircle",
  "brand.tagline": "Spot the warning signs. Understand the risk. Stay safer online.",
  "brand.demoNote": "Demonstration platform · Synthetic data only · Not a certified service",

  "nav.section.overview": "Overview",
  "nav.section.scanners": "Scanners",
  "nav.section.learn": "Learn",
  "nav.section.community": "Community",
  "nav.section.account": "Account",
  "nav.dashboard": "Dashboard",
  "nav.activity": "Activity",
  "nav.search": "Search",
  "nav.scanMessage": "Scan Message",
  "nav.scanUrl": "Scan URL",
  "nav.compare": "Compare",
  "nav.academy": "Cyber Academy",
  "nav.community": "Community",
  "nav.threats": "Threats",
  "nav.moderation": "Moderation",
  "nav.profile": "Profile",
  "nav.privacy": "Privacy Centre",
  "nav.soon": "Soon",
  "nav.openMenu": "Open navigation menu",
  "nav.closeMenu": "Close navigation menu",
  "nav.primary": "Primary navigation",
  "nav.skipToContent": "Skip to main content",

  "topbar.signedInAs": "Signed in as",
  "topbar.signOut": "Sign out",
  "topbar.signingOut": "Signing out…",
  "topbar.language": "Language",
  "role.student": "Student",
  "role.parent": "Parent",
  "role.teacher": "Teacher",
  "role.moderator": "Moderator",
  "role.admin": "Admin",

  "common.loading": "Loading…",
  "common.retry": "Try again",
  "common.cancel": "Cancel",
  "common.save": "Save changes",
  "common.saving": "Saving…",
  "common.errorTitle": "Something went wrong",
  "common.errorBody": "We could not load this right now. Please try again.",
  "common.backToDashboard": "Back to dashboard",
  "common.close": "Close",
  "common.demoData": "Synthetic demo data",

  "auth.login.title": "Welcome back",
  "auth.login.subtitle": "Sign in to your CyberCircle workspace.",
  "auth.register.title": "Create your account",
  "auth.register.subtitle": "Join the CyberCircle demo workspace. New accounts are always students.",
  "auth.email": "Email",
  "auth.password": "Password",
  "auth.passwordHint": "At least 10 characters, with a letter and a number. Avoid common passwords.",
  "auth.displayName": "Display name",
  "auth.login.submit": "Sign in",
  "auth.login.submitting": "Signing in…",
  "auth.register.submit": "Create account",
  "auth.register.submitting": "Creating account…",
  "auth.noAccount": "New to CyberCircle?",
  "auth.haveAccount": "Already have an account?",
  "auth.goRegister": "Create an account",
  "auth.goLogin": "Sign in instead",
  "auth.demoTitle": "Demo accounts (synthetic data)",
  "auth.demoStudent": "Student",
  "auth.demoParent": "Parent",
  "auth.demoModerator": "Moderator",
  "auth.demoNote": "These accounts exist only in the local demo database.",
  "auth.demoUse": "Use",
  "auth.deletedBanner": "Your account and personal data were deleted.",
  "auth.sessionChecking": "Checking your session…",

  "dash.greeting": "Hello, {name}",
  "dash.title": "Your safety dashboard",
  "dash.subtitle": "A quick view of your scans, alerts and learning progress.",
  "dash.stat.scans7d": "Scans (7 days)",
  "dash.stat.scans30d": "Scans (30 days)",
  "dash.stat.avgRisk": "Average risk score (30 days)",
  "dash.stat.learning": "Academy progress",
  "dash.stat.alerts": "Active alerts",
  "dash.stat.noScore": "No scans yet",
  "dash.chart.weeklyTitle": "Scans this week",
  "dash.chart.weeklySubtitle": "Scans per day over the last 7 days (UTC)",
  "dash.chart.riskTitle": "Risk mix",
  "dash.chart.riskSubtitle": "Assessment levels over the last 30 days",
  "dash.chart.riskEmpty": "Risk levels appear after your first scan.",
  "dash.chart.sparse": "Only a few scans so far — the numbers still count every one.",
  "dash.chart.count": "{count} scans",
  "dash.chart.date": "Date",
  "dash.recent.title": "Recent scans",
  "dash.recent.emptyTitle": "No scans yet",
  "dash.recent.emptyBody":
    "When scans arrive, your latest results will appear here with their risk level. Scanners open in Phase 2.",
  "dash.recent.tryScan": "Scan a message (coming soon)",
  "dash.recent.startLearning": "Start a lesson (coming soon)",
  "dash.alerts.title": "Verified community alerts",
  "dash.alerts.empty": "No active community alerts right now.",
  "dash.alerts.verified": "Verified alert",
  "dash.learning.title": "Cyber Academy",
  "dash.learning.progress": "{completed} of {total} lessons completed",
  "dash.learning.empty": "No lessons available yet.",
  "dash.learning.cta": "Open Cyber Academy",
  "dash.empty.title": "Welcome to CyberCircle",
  "dash.empty.body":
    "Your dashboard is ready. Scans and lessons are empty for now — here is how to get started.",
  "dash.loading": "Loading your dashboard…",
  "dash.error": "We could not load your dashboard.",

  "risk.low": "Low",
  "risk.medium": "Medium",
  "risk.high": "High",
  "risk.critical": "Critical",
  "risk.unknown": "Unrated",
  "severity.info": "Info",
  "severity.low": "Low",
  "severity.medium": "Medium",
  "severity.high": "High",
  "kind.message": "Message",
  "kind.url": "Link",
  "status.completed": "Completed",
  "status.failed": "Failed",
  "time.unknown": "Unknown time",

  "activity.title": "Activity timeline",
  "activity.subtitle": "Every scan you have run, newest first.",
  "activity.loading": "Loading your activity…",
  "activity.emptyTitle": "No activity yet",
  "activity.emptyBody":
    "Your scans will appear here in chronological order. Scanners arrive in Phase 2.",
  "activity.loadMore": "Load more",
  "activity.loadingMore": "Loading more…",
  "activity.end": "You have reached the end of your activity.",
  "activity.loadError": "We could not load more activity.",
  "activity.open": "Open scan result",
  "activity.count": "{count} scans shown",

  "search.title": "Global search",
  "search.subtitle": "Search your scans, Cyber Academy lessons and verified community alerts.",
  "search.label": "Search query",
  "search.placeholder": "Try “password”, “scholarship” or “OTP”",
  "search.hint": "Type at least 2 characters. Results update as you type.",
  "search.loading": "Searching…",
  "search.results": "{count} results for “{query}”",
  "search.noResultsTitle": "No matches found",
  "search.noResultsBody": "Nothing matched “{query}”. Try a shorter or different term.",
  "search.idleTitle": "What are you looking for?",
  "search.idleBody": "Search lessons, your scan history and verified alerts.",
  "search.error": "Search is unavailable right now.",
  "search.filter.label": "Result type",
  "search.filter.all": "All",
  "search.filter.lessons": "Lessons",
  "search.filter.scans": "My scans",
  "search.filter.alerts": "Alerts",
  "search.section.lessons": "Lessons",
  "search.section.scans": "Your scans",
  "search.section.alerts": "Verified alerts",
  "search.alertLink": "Open community radar",
  "search.lessonLink": "Open lesson",
  "search.difficulty": "Level {level}",
  "search.language.en": "English",
  "search.language.hi": "हिन्दी",
  "search.planNote":
    "Lesson pages and alerts open as their modules arrive (Phase 4 and Phase 5).",

  "profile.title": "Personal safety profile",
  "profile.subtitle": "Your display preferences, learning progress and privacy at a glance.",
  "profile.accountTitle": "Account",
  "profile.email": "Email",
  "profile.role": "Role",
  "profile.memberSince": "Member since",
  "profile.editTitle": "Display settings",
  "profile.displayName": "Display name",
  "profile.language": "Preferred language",
  "profile.languageHint": "Saved to your profile and applied to this workspace immediately.",
  "profile.saved": "Profile saved.",
  "profile.error": "We could not save your profile.",
  "profile.loading": "Loading your profile…",
  "profile.loadError": "We could not load your profile.",
  "profile.learningTitle": "Learning progress",
  "profile.learningCompleted": "Lessons completed",
  "profile.learningInProgress": "In progress",
  "profile.learningTotal": "Lessons in your language",
  "profile.learningPercent": "Course progress",
  "profile.quizAccuracy": "Quiz accuracy",
  "profile.quizNoAttempts": "No quiz attempts yet",
  "profile.learningNote": "Progress counts lessons in your preferred language.",
  "profile.privacyTitle": "Privacy controls",
  "profile.privacyLink": "Open Privacy Centre",
  "profile.privacyAi": "AI explanations",
  "profile.privacyCommunity": "Community sharing",
  "profile.privacyRetention": "Scan retention",
  "profile.retentionMonths": "{months} months",
  "profile.on": "On",
  "profile.off": "Off",

  "privacy.title": "Privacy and Security Centre",
  "privacy.subtitle": "What CyberCircle stores, how long it keeps it, and the controls you have.",
  "privacy.loading": "Loading your privacy settings…",
  "privacy.loadError": "We could not load your privacy settings.",
  "privacy.whatTitle": "What is stored",
  "privacy.whatScans": "Stored scans",
  "privacy.whatScansHint": "Message and link scans linked to your account.",
  "privacy.whatReports": "Community reports",
  "privacy.whatReportsHint": "Reports you submitted through the community radar.",
  "privacy.whatSessions": "Active sessions",
  "privacy.whatSessionsHint": "Signed-in browsers that can access your account.",
  "privacy.controlsTitle": "Your controls",
  "privacy.aiLabel": "AI explanations",
  "privacy.aiHint":
    "Allow optional AI wording for explanations when configured (Phase 3). Deterministic explanations always work without AI, and scores never depend on AI.",
  "privacy.communityLabel": "Community sharing",
  "privacy.communityHint":
    "Opt in to share anonymized reports with the community radar (Phase 5). Off by default.",
  "privacy.retentionLabel": "Scan retention (months)",
  "privacy.retentionHint":
    "Scans older than this are removed when retention cleanup runs. In this demonstration cleanup is run manually (see README).",
  "privacy.retentionNote": "Retention note: {note}",
  "privacy.save": "Save privacy settings",
  "privacy.saved": "Privacy settings saved.",
  "privacy.saveError": "We could not save your privacy settings.",
  "privacy.exportTitle": "Export your data",
  "privacy.exportBody":
    "Download a JSON copy of your account details, privacy settings, scans and lesson progress. Exports are audit-logged and never include your password or session tokens.",
  "privacy.exportButton": "Export my data",
  "privacy.exporting": "Preparing export…",
  "privacy.exported": "Your export has been downloaded.",
  "privacy.exportError": "We could not export your data.",
  "privacy.deleteTitle": "Delete your data",
  "privacy.deleteBody":
    "Permanently delete your account and everything linked to it: scans, findings, lesson progress, quiz attempts, community reports and active sessions. An audit entry without your email is kept for accountability.",
  "privacy.deleteButton": "Delete my account and data",
  "privacy.modalTitle": "Delete your account and data?",
  "privacy.modalBody":
    "This cannot be undone. Your account, scans, learning progress, quiz attempts, community reports and sessions will be permanently removed.",
  "privacy.modalConfirm": "Yes, delete everything",
  "privacy.modalCancel": "Cancel, keep my data",
  "privacy.modalWorking": "Deleting…",
  "privacy.deleteError": "We could not delete your data.",
  "privacy.securityTitle": "Account security guidance",
  "privacy.securityPasswordTitle": "Use a unique passphrase",
  "privacy.securityPasswordBody":
    "Use at least 10 characters with letters and numbers, never reuse it on other sites, and never share one-time codes (OTPs).",
  "privacy.securitySessionsTitle": "Sign out when finished",
  "privacy.securitySessionsBody":
    "Signing out revokes this browser session on the server. Sessions also expire after 24 hours idle or 7 days in total.",
  "privacy.securityHttpsTitle": "HTTPS matters in production",
  "privacy.securityHttpsBody":
    "Locally the demo runs over plain HTTP. A real deployment must use HTTPS-only cookies and HSTS; the API already sends HSTS when secure cookies are enabled.",
  "privacy.securityDemoTitle": "This is a demonstration",
  "privacy.securityDemoBody":
    "CyberCircle 2.0 stores its synthetic demo data in a local SQLite file. It is an educational project, not a certified or audited safety service.",

  "scanDetail.title": "Scan result",
  "scanDetail.loading": "Loading scan result…",
  "scanDetail.notFoundTitle": "Scan not found",
  "scanDetail.notFoundBody": "This scan does not exist or is not available for your account.",
  "scanDetail.loadError": "We could not load this scan.",
  "scanDetail.back": "Back to activity",
  "scanDetail.score": "Risk score",
  "scanDetail.scoreValue": "{score} / 100",
  "scanDetail.level": "Level",
  "scanDetail.confidence": "Confidence",
  "scanDetail.confidenceValue": "{percent}%",
  "scanDetail.explanation": "Explanation",
  "scanDetail.deterministicNote":
    "Deterministic explanation — generated from documented rules, not from AI.",
  "scanDetail.aiStatus": "AI status: {status}",
  "scanDetail.contentTitle": "Submitted message",
  "scanDetail.urlTitle": "Submitted link",
  "scanDetail.urlSafetyNote":
    "Shown as plain text only. CyberCircle never opens or fetches links you submit.",
  "scanDetail.urlRaw": "Link as submitted",
  "scanDetail.domain": "Domain",
  "scanDetail.punycode": "Punycode form",
  "scanDetail.punycodeYes": "Mixed-script host (punycode detected)",
  "scanDetail.findingsTitle": "Findings ({count})",
  "scanDetail.findingsEmpty": "No warning signs were triggered for this scan.",
  "scanDetail.findingsWeight": "+{weight} points",
  "scanDetail.evidenceTitle": "Evidence",
  "scanDetail.evidenceNone": "No evidence recorded.",
  "scanDetail.findingEvidence": "Supporting evidence",
  "scanDetail.generalEvidence": "Other evidence",
  "scanDetail.rule": "Rule",
  "scanDetail.scoringVersion": "Scoring version {version}",
  "scanDetail.demoNote":
    "Demo data: findings for seeded scans are illustrative samples created before the Phase 2 rule engine exists.",
  "scanDetail.findingCategory": "Category",
  "scanDetail.severity": "Severity",

  "evidence.verified_intelligence": "Verified intelligence",
  "evidence.direct_observation": "Direct observation",
  "evidence.heuristic_indicator": "Heuristic indicator",
  "evidence.unverified_information": "Unverified information",
  "evidence.contradictory_evidence": "Contradictory evidence",

  "ai.not_requested": "Not requested",
  "ai.succeeded": "AI wording used",
  "ai.failed": "AI failed — deterministic text shown",
  "ai.unconfigured": "Not configured — deterministic text shown",
  "ai.timeout": "Timed out — deterministic text shown",

  "comingSoon.phase": "Planned for {phase}",
  "comingSoon.badge": "Not built yet",
  "comingSoon.title": "This module is not available yet",
  "comingSoon.body":
    "Nothing on this page runs scans, stores data or calls an AI service. It is a labelled placeholder so the workspace navigation is complete.",
  "comingSoon.back": "Back to dashboard",
  "comingSoon.availableNow":
    "Available now: Dashboard, Activity timeline, Scan results for demo data, Global search, Profile and Privacy Centre.",
  "comingSoon.moderationDeniedTitle": "Moderator access only",
  "comingSoon.moderationDeniedBody":
    "Your account does not have permission to open the moderation workspace. Role checks are enforced by the API server, not only by the navigation.",

  "notFound.title": "Page not found",
  "notFound.body": "The page you were looking for does not exist.",
  "notFound.home": "Go to dashboard",
} as const;

export type TranslationKey = keyof typeof en;

export const hi: Record<TranslationKey, string> = {
  "brand.name": "CyberCircle",
  "brand.tagline": "चेतावनी के संकेत पहचानें। जोखिम समझें। ऑनलाइन सुरक्षित रहें।",
  "brand.demoNote": "प्रदर्शन प्लेटफ़ॉर्म · केवल कृत्रिम डेटा · प्रमाणित सेवा नहीं",

  "nav.section.overview": "अवलोकन",
  "nav.section.scanners": "स्कैनर",
  "nav.section.learn": "सीखें",
  "nav.section.community": "समुदाय",
  "nav.section.account": "खाता",
  "nav.dashboard": "डैशबोर्ड",
  "nav.activity": "गतिविधि",
  "nav.search": "खोज",
  "nav.scanMessage": "संदेश स्कैन करें",
  "nav.scanUrl": "लिंक स्कैन करें",
  "nav.compare": "तुलना करें",
  "nav.academy": "साइबर अकादमी",
  "nav.community": "समुदाय",
  "nav.threats": "खतरे",
  "nav.moderation": "मॉडरेशन",
  "nav.profile": "प्रोफ़ाइल",
  "nav.privacy": "प्राइवेसी केंद्र",
  "nav.soon": "जल्द",
  "nav.openMenu": "नेविगेशन मेनू खोलें",
  "nav.closeMenu": "नेविगेशन मेनू बंद करें",
  "nav.primary": "मुख्य नेविगेशन",
  "nav.skipToContent": "मुख्य सामग्री पर जाएँ",

  "topbar.signedInAs": "साइन इन:",
  "topbar.signOut": "साइन आउट",
  "topbar.signingOut": "साइन आउट हो रहा है…",
  "topbar.language": "भाषा",
  "role.student": "विद्यार्थी",
  "role.parent": "अभिभावक",
  "role.teacher": "शिक्षक",
  "role.moderator": "मॉडरेटर",
  "role.admin": "एडमिन",

  "common.loading": "लोड हो रहा है…",
  "common.retry": "फिर कोशिश करें",
  "common.cancel": "रद्द करें",
  "common.save": "बदलाव सहेजें",
  "common.saving": "सहेजा जा रहा है…",
  "common.errorTitle": "कुछ गलत हो गया",
  "common.errorBody": "हम इसे अभी लोड नहीं कर सके। कृपया फिर कोशिश करें।",
  "common.backToDashboard": "डैशबोर्ड पर वापस जाएँ",
  "common.close": "बंद करें",
  "common.demoData": "कृत्रिम डेमो डेटा",

  "auth.login.title": "वापसी पर स्वागत है",
  "auth.login.subtitle": "अपने CyberCircle कार्यक्षेत्र में साइन इन करें।",
  "auth.register.title": "अपना खाता बनाएँ",
  "auth.register.subtitle": "CyberCircle डेमो में शामिल हों। नए खाते हमेशा विद्यार्थी होते हैं।",
  "auth.email": "ईमेल",
  "auth.password": "पासवर्ड",
  "auth.passwordHint": "कम से कम 10 अक्षर, एक अक्षर और एक अंक के साथ। आम पासवर्ड न चुनें।",
  "auth.displayName": "प्रदर्शित नाम",
  "auth.login.submit": "साइन इन करें",
  "auth.login.submitting": "साइन इन हो रहा है…",
  "auth.register.submit": "खाता बनाएँ",
  "auth.register.submitting": "खाता बन रहा है…",
  "auth.noAccount": "CyberCircle पर नए हैं?",
  "auth.haveAccount": "पहले से खाता है?",
  "auth.goRegister": "खाता बनाएँ",
  "auth.goLogin": "साइन इन करें",
  "auth.demoTitle": "डेमो खाते (कृत्रिम डेटा)",
  "auth.demoStudent": "विद्यार्थी",
  "auth.demoParent": "अभिभावक",
  "auth.demoModerator": "मॉडरेटर",
  "auth.demoNote": "ये खाते केवल स्थानीय डेमो डेटाबेस में मौजूद हैं।",
  "auth.demoUse": "चुनें",
  "auth.deletedBanner": "आपका खाता और व्यक्तिगत डेटा हटा दिया गया है।",
  "auth.sessionChecking": "आपका सत्र जाँचा जा रहा है…",

  "dash.greeting": "नमस्ते, {name}",
  "dash.title": "आपका सुरक्षा डैशबोर्ड",
  "dash.subtitle": "आपके स्कैन, अलर्ट और सीखने की प्रगति पर एक नज़र।",
  "dash.stat.scans7d": "स्कैन (7 दिन)",
  "dash.stat.scans30d": "स्कैन (30 दिन)",
  "dash.stat.avgRisk": "औसत जोखिम स्कोर (30 दिन)",
  "dash.stat.learning": "अकादमी प्रगति",
  "dash.stat.alerts": "सक्रिय अलर्ट",
  "dash.stat.noScore": "अभी कोई स्कैन नहीं",
  "dash.chart.weeklyTitle": "इस सप्ताह के स्कैन",
  "dash.chart.weeklySubtitle": "पिछले 7 दिनों में प्रति दिन स्कैन (UTC)",
  "dash.chart.riskTitle": "जोखिम मिश्रण",
  "dash.chart.riskSubtitle": "पिछले 30 दिनों के मूल्यांकन स्तर",
  "dash.chart.riskEmpty": "आपके पहले स्कैन के बाद जोखिम स्तर दिखेंगे।",
  "dash.chart.sparse": "अभी कुछ ही स्कैन हैं — संख्याएँ हर स्कैन गिनती हैं।",
  "dash.chart.count": "{count} स्कैन",
  "dash.chart.date": "तारीख",
  "dash.recent.title": "हाल के स्कैन",
  "dash.recent.emptyTitle": "अभी कोई स्कैन नहीं",
  "dash.recent.emptyBody":
    "स्कैन आने पर आपके नवीनतम परिणाम और उनका जोखिम स्तर यहाँ दिखेंगे। स्कैनर चरण 2 में खुलेंगे।",
  "dash.recent.tryScan": "संदेश स्कैन करें (जल्द)",
  "dash.recent.startLearning": "पाठ शुरू करें (जल्द)",
  "dash.alerts.title": "सत्यापित समुदाय अलर्ट",
  "dash.alerts.empty": "अभी कोई सक्रिय समुदाय अलर्ट नहीं है।",
  "dash.alerts.verified": "सत्यापित अलर्ट",
  "dash.learning.title": "साइबर अकादमी",
  "dash.learning.progress": "{total} में से {completed} पाठ पूरे",
  "dash.learning.empty": "अभी कोई पाठ उपलब्ध नहीं है।",
  "dash.learning.cta": "साइबर अकादमी खोलें",
  "dash.empty.title": "CyberCircle में आपका स्वागत है",
  "dash.empty.body":
    "आपका डैशबोर्ड तैयार है। अभी स्कैन और पाठ खाली हैं — शुरुआत ऐसे करें।",
  "dash.loading": "आपका डैशबोर्ड लोड हो रहा है…",
  "dash.error": "हम आपका डैशबोर्ड लोड नहीं कर सके।",

  "risk.low": "कम",
  "risk.medium": "मध्यम",
  "risk.high": "उच्च",
  "risk.critical": "गंभीर",
  "risk.unknown": "बिना स्तर",
  "severity.info": "जानकारी",
  "severity.low": "कम",
  "severity.medium": "मध्यम",
  "severity.high": "उच्च",
  "kind.message": "संदेश",
  "kind.url": "लिंक",
  "status.completed": "पूरा",
  "status.failed": "विफल",
  "time.unknown": "अज्ञात समय",

  "activity.title": "गतिविधि टाइमलाइन",
  "activity.subtitle": "आपके सभी स्कैन, नवीनतम पहले।",
  "activity.loading": "आपकी गतिविधि लोड हो रही है…",
  "activity.emptyTitle": "अभी कोई गतिविधि नहीं",
  "activity.emptyBody": "आपके स्कैन यहाँ समय के क्रम में दिखेंगे। स्कैनर चरण 2 में आएँगे।",
  "activity.loadMore": "और दिखाएँ",
  "activity.loadingMore": "और लोड हो रहा है…",
  "activity.end": "आप अपनी गतिविधि के अंत तक पहुँच गए हैं।",
  "activity.loadError": "हम और गतिविधि लोड नहीं कर सके।",
  "activity.open": "स्कैन परिणाम खोलें",
  "activity.count": "{count} स्कैन दिख रहे हैं",

  "search.title": "वैश्विक खोज",
  "search.subtitle": "अपने स्कैन, साइबर अकादमी पाठ और सत्यापित समुदाय अलर्ट खोजें।",
  "search.label": "खोज शब्द",
  "search.placeholder": "जैसे “password”, “scholarship” या “OTP”",
  "search.hint": "कम से कम 2 अक्षर लिखें। परिणाम टाइप करते ही अपडेट होते हैं।",
  "search.loading": "खोजा जा रहा है…",
  "search.results": "“{query}” के लिए {count} परिणाम",
  "search.noResultsTitle": "कोई मेल नहीं मिला",
  "search.noResultsBody": "“{query}” से कुछ मेल नहीं मिला। छोटा या अलग शब्द आज़माएँ।",
  "search.idleTitle": "आप क्या ढूँढ रहे हैं?",
  "search.idleBody": "पाठ, अपना स्कैन इतिहास और सत्यापित अलर्ट खोजें।",
  "search.error": "खोज अभी उपलब्ध नहीं है।",
  "search.filter.label": "परिणाम प्रकार",
  "search.filter.all": "सभी",
  "search.filter.lessons": "पाठ",
  "search.filter.scans": "मेरे स्कैन",
  "search.filter.alerts": "अलर्ट",
  "search.section.lessons": "पाठ",
  "search.section.scans": "आपके स्कैन",
  "search.section.alerts": "सत्यापित अलर्ट",
  "search.alertLink": "समुदाय रडार खोलें",
  "search.lessonLink": "पाठ खोलें",
  "search.difficulty": "स्तर {level}",
  "search.language.en": "English",
  "search.language.hi": "हिन्दी",
  "search.planNote": "पाठ पृष्ठ और अलर्ट अपने मॉड्यूल आने पर खुलेंगे (चरण 4 और चरण 5)।",

  "profile.title": "व्यक्तिगत सुरक्षा प्रोफ़ाइल",
  "profile.subtitle": "आपकी प्रदर्शन प्राथमिकताएँ, सीखने की प्रगति और प्राइवेसी एक नज़र में।",
  "profile.accountTitle": "खाता",
  "profile.email": "ईमेल",
  "profile.role": "भूमिका",
  "profile.memberSince": "सदस्यता शुरू",
  "profile.editTitle": "प्रदर्शन सेटिंग्स",
  "profile.displayName": "प्रदर्शित नाम",
  "profile.language": "पसंदीदा भाषा",
  "profile.languageHint": "आपकी प्रोफ़ाइल में सहेजी जाती है और तुरंत इस कार्यक्षेत्र पर लागू होती है।",
  "profile.saved": "प्रोफ़ाइल सहेजी गई।",
  "profile.error": "हम आपकी प्रोफ़ाइल सहेज नहीं सके।",
  "profile.loading": "आपकी प्रोफ़ाइल लोड हो रही है…",
  "profile.loadError": "हम आपकी प्रोफ़ाइल लोड नहीं कर सके।",
  "profile.learningTitle": "सीखने की प्रगति",
  "profile.learningCompleted": "पूरे किए पाठ",
  "profile.learningInProgress": "जारी",
  "profile.learningTotal": "आपकी भाषा के पाठ",
  "profile.learningPercent": "कोर्स प्रगति",
  "profile.quizAccuracy": "क्विज़ सटीकता",
  "profile.quizNoAttempts": "अभी कोई क्विज़ प्रयास नहीं",
  "profile.learningNote": "प्रगति आपकी पसंदीदा भाषा के पाठ गिनती है।",
  "profile.privacyTitle": "प्राइवेसी नियंत्रण",
  "profile.privacyLink": "प्राइवेसी केंद्र खोलें",
  "profile.privacyAi": "AI व्याख्याएँ",
  "profile.privacyCommunity": "समुदाय साझाकरण",
  "profile.privacyRetention": "स्कैन अवधारण",
  "profile.retentionMonths": "{months} महीने",
  "profile.on": "चालू",
  "profile.off": "बंद",

  "privacy.title": "प्राइवेसी और सुरक्षा केंद्र",
  "privacy.subtitle": "CyberCircle क्या संग्रहीत करता है, कितने समय तक रखता है, और आपके पास कौन से नियंत्रण हैं।",
  "privacy.loading": "आपकी प्राइवेसी सेटिंग्स लोड हो रही हैं…",
  "privacy.loadError": "हम आपकी प्राइवेसी सेटिंग्स लोड नहीं कर सके।",
  "privacy.whatTitle": "क्या संग्रहीत है",
  "privacy.whatScans": "संग्रहीत स्कैन",
  "privacy.whatScansHint": "आपके खाते से जुड़े संदेश और लिंक स्कैन।",
  "privacy.whatReports": "समुदाय रिपोर्ट",
  "privacy.whatReportsHint": "समुदाय रडार के माध्यम से भेजी गई आपकी रिपोर्ट।",
  "privacy.whatSessions": "सक्रिय सत्र",
  "privacy.whatSessionsHint": "साइन-इन ब्राउज़र जो आपके खाते का उपयोग कर सकते हैं।",
  "privacy.controlsTitle": "आपके नियंत्रण",
  "privacy.aiLabel": "AI व्याख्याएँ",
  "privacy.aiHint":
    "कॉन्फ़िगर होने पर वैकल्पिक AI शब्दावली की अनुमति दें (चरण 3)। नियम-आधारित व्याख्याएँ हमेशा काम करती हैं और स्कोर AI पर निर्भर नहीं करते।",
  "privacy.communityLabel": "समुदाय साझाकरण",
  "privacy.communityHint":
    "समुदाय रडार के साथ अनाम रिपोर्ट साझा करने की अनुमति दें (चरण 5)। डिफ़ॉल्ट रूप से बंद।",
  "privacy.retentionLabel": "स्कैन अवधारण (महीने)",
  "privacy.retentionHint":
    "इससे पुराने स्कैन अवधारण सफ़ाई चलने पर हटा दिए जाते हैं। इस डेमो में सफ़ाई मैन्युअली चलाई जाती है (README देखें)।",
  "privacy.retentionNote": "अवधारण नोट: {note}",
  "privacy.save": "प्राइवेसी सेटिंग्स सहेजें",
  "privacy.saved": "प्राइवेसी सेटिंग्स सहेजी गईं।",
  "privacy.saveError": "हम आपकी प्राइवेसी सेटिंग्स सहेज नहीं सके।",
  "privacy.exportTitle": "अपना डेटा निर्यात करें",
  "privacy.exportBody":
    "अपने खाते के विवरण, प्राइवेसी सेटिंग्स, स्कैन और पाठ प्रगति की JSON प्रति डाउनलोड करें। निर्यात ऑडिट-लॉग होते हैं और उनमें कभी आपका पासवर्ड या सत्र टोकन नहीं होता।",
  "privacy.exportButton": "मेरा डेटा निर्यात करें",
  "privacy.exporting": "निर्यात तैयार हो रहा है…",
  "privacy.exported": "आपका निर्यात डाउनलोड हो गया है।",
  "privacy.exportError": "हम आपका डेटा निर्यात नहीं कर सके।",
  "privacy.deleteTitle": "अपना डेटा हटाएँ",
  "privacy.deleteBody":
    "अपना खाता और उससे जुड़ी हर चीज़ स्थायी रूप से हटाएँ: स्कैन, निष्कर्ष, पाठ प्रगति, क्विज़ प्रयास, समुदाय रिपोर्ट और सक्रिय सत्र। जवाबदेही के लिए आपके ईमेल के बिना एक ऑडिट प्रविष्टि रखी जाती है।",
  "privacy.deleteButton": "मेरा खाता और डेटा हटाएँ",
  "privacy.modalTitle": "अपना खाता और डेटा हटाएँ?",
  "privacy.modalBody":
    "इसे पूर्ववत नहीं किया जा सकता। आपका खाता, स्कैन, सीखने की प्रगति, क्विज़ प्रयास, समुदाय रिपोर्ट और सत्र स्थायी रूप से हटा दिए जाएँगे।",
  "privacy.modalConfirm": "हाँ, सब कुछ हटाएँ",
  "privacy.modalCancel": "रद्द करें, मेरा डेटा रखें",
  "privacy.modalWorking": "हटाया जा रहा है…",
  "privacy.deleteError": "हम आपका डेटा हटा नहीं सके।",
  "privacy.securityTitle": "खाता सुरक्षा मार्गदर्शन",
  "privacy.securityPasswordTitle": "अलग पासफ़्रेज़ इस्तेमाल करें",
  "privacy.securityPasswordBody":
    "कम से कम 10 अक्षरों के साथ अक्षर और अंक मिलाएँ, इसे दूसरी साइटों पर दोहराएँ नहीं, और वन-टाइम कोड (OTP) कभी साझा न करें।",
  "privacy.securitySessionsTitle": "काम पूरा होने पर साइन आउट करें",
  "privacy.securitySessionsBody":
    "साइन आउट करने से सर्वर पर यह ब्राउज़र सत्र रद्द हो जाता है। सत्र 24 घंटे निष्क्रिय या कुल 7 दिन बाद समाप्त होते हैं।",
  "privacy.securityHttpsTitle": "प्रोडक्शन में HTTPS ज़रूरी है",
  "privacy.securityHttpsBody":
    "स्थानीय रूप से डेमो सादे HTTP पर चलता है। असली तैनाती में HTTPS-केवल कुकीज़ और HSTS होना चाहिए; सुरक्षित कुकीज़ सक्षम होने पर API पहले से HSTS भेजता है।",
  "privacy.securityDemoTitle": "यह एक प्रदर्शन है",
  "privacy.securityDemoBody":
    "CyberCircle 2.0 अपना कृत्रिम डेमो डेटा स्थानीय SQLite फ़ाइल में रखता है। यह एक शैक्षिक परियोजना है, प्रमाणित या ऑडिटेड सुरक्षा सेवा नहीं।",

  "scanDetail.title": "स्कैन परिणाम",
  "scanDetail.loading": "स्कैन परिणाम लोड हो रहा है…",
  "scanDetail.notFoundTitle": "स्कैन नहीं मिला",
  "scanDetail.notFoundBody": "यह स्कैन मौजूद नहीं है या आपके खाते के लिए उपलब्ध नहीं है।",
  "scanDetail.loadError": "हम यह स्कैन लोड नहीं कर सके।",
  "scanDetail.back": "गतिविधि पर वापस जाएँ",
  "scanDetail.score": "जोखिम स्कोर",
  "scanDetail.scoreValue": "{score} / 100",
  "scanDetail.level": "स्तर",
  "scanDetail.confidence": "विश्वसनीयता",
  "scanDetail.confidenceValue": "{percent}%",
  "scanDetail.explanation": "व्याख्या",
  "scanDetail.deterministicNote": "नियम-आधारित व्याख्या — दर्ज नियमों से बनी, AI से नहीं।",
  "scanDetail.aiStatus": "AI स्थिति: {status}",
  "scanDetail.contentTitle": "भेजा गया संदेश",
  "scanDetail.urlTitle": "भेजा गया लिंक",
  "scanDetail.urlSafetyNote":
    "केवल सादे टेक्स्ट के रूप में दिखाया गया। CyberCircle आपके भेजे लिंक कभी नहीं खोलता या फ़ेच करता।",
  "scanDetail.urlRaw": "भेजा गया लिंक",
  "scanDetail.domain": "डोमेन",
  "scanDetail.punycode": "पुनिकोड रूप",
  "scanDetail.punycodeYes": "मिश्रित-स्क्रिप्ट होस्ट (पुनिकोड पाया गया)",
  "scanDetail.findingsTitle": "निष्कर्ष ({count})",
  "scanDetail.findingsEmpty": "इस स्कैन के लिए कोई चेतावनी संकेत नहीं मिला।",
  "scanDetail.findingsWeight": "+{weight} अंक",
  "scanDetail.evidenceTitle": "साक्ष्य",
  "scanDetail.evidenceNone": "कोई साक्ष्य दर्ज नहीं।",
  "scanDetail.findingEvidence": "समर्थक साक्ष्य",
  "scanDetail.generalEvidence": "अन्य साक्ष्य",
  "scanDetail.rule": "नियम",
  "scanDetail.scoringVersion": "स्कोरिंग संस्करण {version}",
  "scanDetail.demoNote":
    "डेमो डेटा: बीज स्कैन के निष्कर्ष उदाहरण हैं जो चरण 2 के नियम इंजन से पहले बनाए गए थे।",
  "scanDetail.findingCategory": "श्रेणी",
  "scanDetail.severity": "गंभीरता",

  "evidence.verified_intelligence": "सत्यापित सूचना",
  "evidence.direct_observation": "प्रत्यक्ष अवलोकन",
  "evidence.heuristic_indicator": "अनुमानित संकेत",
  "evidence.unverified_information": "असत्यापित जानकारी",
  "evidence.contradictory_evidence": "विरोधाभासी साक्ष्य",

  "ai.not_requested": "अनुरोध नहीं",
  "ai.succeeded": "AI शब्दावली प्रयुक्त",
  "ai.failed": "AI विफल — नियम-आधारित पाठ दिखाया गया",
  "ai.unconfigured": "कॉन्फ़िगर नहीं — नियम-आधारित पाठ दिखाया गया",
  "ai.timeout": "समय समाप्त — नियम-आधारित पाठ दिखाया गया",

  "comingSoon.phase": "चरण {phase} के लिए नियोजित",
  "comingSoon.badge": "अभी नहीं बना",
  "comingSoon.title": "यह मॉड्यूल अभी उपलब्ध नहीं है",
  "comingSoon.body":
    "इस पृष्ठ पर कुछ भी स्कैन, डेटा संग्रह या AI सेवा कॉल नहीं करता। यह एक चिह्नित प्लेसहोल्डर है ताकि कार्यक्षेत्र नेविगेशन पूरा दिखे।",
  "comingSoon.back": "डैशबोर्ड पर वापस जाएँ",
  "comingSoon.availableNow":
    "अभी उपलब्ध: डैशबोर्ड, गतिविधि टाइमलाइन, डेमो डेटा के स्कैन परिणाम, वैश्विक खोज, प्रोफ़ाइल और प्राइवेसी केंद्र।",
  "comingSoon.moderationDeniedTitle": "केवल मॉडरेटर के लिए",
  "comingSoon.moderationDeniedBody":
    "आपके खाते को मॉडरेशन कार्यक्षेत्र खोलने की अनुमति नहीं है। भूमिका जाँच API सर्वर लागू करता है, केवल नेविगेशन नहीं।",

  "notFound.title": "पृष्ठ नहीं मिला",
  "notFound.body": "आप जो पृष्ठ ढूँढ रहे थे वह मौजूद नहीं है।",
  "notFound.home": "डैशबोर्ड पर जाएँ",
};

export const dictionaries: Record<Language, Record<TranslationKey, string>> = {
  en,
  hi,
};

export type TranslateVars = Record<string, string | number>;

/** Pure translation helper (exported for unit tests). */
export function translate(
  language: Language,
  key: TranslationKey,
  vars?: TranslateVars,
): string {
  const dictionary = dictionaries[language] ?? en;
  const template = dictionary[key] ?? en[key] ?? key;
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in vars ? String(vars[name]) : match,
  );
}

interface I18nContextValue {
  language: Language;
  setLanguage: (language: Language) => void;
  t: (key: TranslationKey, vars?: TranslateVars) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export function I18nProvider({
  children,
  initialLanguage = "en",
}: {
  children: ReactNode;
  initialLanguage?: Language;
}) {
  const [language, setLanguageState] = useState<Language>(initialLanguage);

  useEffect(() => {
    try {
      const stored = window.localStorage.getItem(STORAGE_KEY);
      if (stored === "en" || stored === "hi") {
        // localStorage is only readable after hydration; reading it during the
        // first render would cause a server/client markup mismatch.
        // eslint-disable-next-line react-hooks/set-state-in-effect
        setLanguageState(stored);
      }
    } catch {
      // storage may be unavailable (private mode); the in-memory default is fine
    }
  }, []);

  // Keep the document language attribute in sync for screen readers.
  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  const setLanguage = useCallback((next: Language) => {
    setLanguageState(next);
    try {
      window.localStorage.setItem(STORAGE_KEY, next);
    } catch {
      // ignore storage failures
    }
  }, []);

  const t = useCallback(
    (key: TranslationKey, vars?: TranslateVars) => translate(language, key, vars),
    [language],
  );

  const value = useMemo(
    () => ({ language, setLanguage, t }),
    [language, setLanguage, t],
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  const context = useContext(I18nContext);
  if (!context) {
    throw new Error("useI18n must be used inside <I18nProvider>.");
  }
  return context;
}
