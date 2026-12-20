"""Plain-language notices (EN / HI / KN) and the regulator report draft. Owner: P2.

Everything rendered here ends with GUIDANCE_NOTICE. Alerts and the regulator draft are drafts:
a human reviews them before anything is sent. Hindi and Kannada wording is a first draft that
needs review by a fluent speaker (see docs/LIMITATIONS.md).
"""
import re
from pathlib import Path
from string import Template
from typing import Dict

from .contracts import GUIDANCE_NOTICE
from .breach_rules import _parse

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"
LANGS = ("en", "hi", "kn")

FIELD_LABELS = {
    "name": {"en": "Name", "hi": "नाम", "kn": "ಹೆಸರು"},
    "email": {"en": "Email address", "hi": "ईमेल पता", "kn": "ಇಮೇಲ್ ವಿಳಾಸ"},
    "phone": {"en": "Phone number", "hi": "फ़ोन नंबर", "kn": "ಫೋನ್ ಸಂಖ್ಯೆ"},
    "dob": {"en": "Date of birth", "hi": "जन्म तिथि", "kn": "ಜನ್ಮ ದಿನಾಂಕ"},
    "city": {"en": "City", "hi": "शहर", "kn": "ನಗರ"},
    "pincode": {"en": "PIN code", "hi": "पिन कोड", "kn": "ಪಿನ್ ಕೋಡ್"},
    "address": {"en": "Address", "hi": "पता", "kn": "ವಿಳಾಸ"},
    "ship_address": {"en": "Delivery address", "hi": "डिलीवरी का पता", "kn": "ವಿತರಣಾ ವಿಳಾಸ"},
    "ship_phone": {"en": "Delivery phone number", "hi": "डिलीवरी फ़ोन नंबर", "kn": "ವಿತರಣಾ ಫೋನ್ ಸಂಖ್ಯೆ"},
    "message": {"en": "Support message text", "hi": "सहायता संदेश का पाठ", "kn": "ಬೆಂಬಲ ಸಂದೇಶದ ಪಠ್ಯ"},
    "email (inside ticket text)": {"en": "Email address written in a support message",
                                    "hi": "सहायता संदेश में लिखा ईमेल पता",
                                    "kn": "ಬೆಂಬಲ ಸಂದೇಶದಲ್ಲಿ ಬರೆದ ಇಮೇಲ್ ವಿಳಾಸ"},
    "phone (inside ticket text)": {"en": "Phone number written in a support message",
                                    "hi": "सहायता संदेश में लिखा फ़ोन नंबर",
                                    "kn": "ಬೆಂಬಲ ಸಂದೇಶದಲ್ಲಿ ಬರೆದ ಫೋನ್ ಸಂಖ್ಯೆ"},
}


def _load(name: str, lang: str) -> Template:
    if lang not in LANGS:
        raise ValueError("unsupported language: %s" % lang)
    return Template((TEMPLATE_DIR / ("%s.%s.txt" % (name, lang))).read_text(encoding="utf-8"))


def label(field: str, lang: str) -> str:
    return FIELD_LABELS.get(field, {}).get(lang, field)


def render_alert(person: Dict, incident: Dict, lang: str, contact: str) -> str:
    """person: {"user_id", "fields", "first_name" (optional, supplied by the caller from the DB)}."""
    body = _load("alert", lang).substitute(
        first_name=person.get("first_name") or "",
        when=incident["detected_at"],
        details=", ".join(label(f, lang) for f in person["fields"]),
        contact=contact,
    ).replace("Hello ,", "Hello,").replace("नमस्ते ,", "नमस्ते,").replace("ನಮಸ್ಕಾರ ,", "ನಮಸ್ಕಾರ,")
    return body.strip() + "\n\n" + GUIDANCE_NOTICE + "\n"


def render_retention_notice(person: Dict, last_activity: str, erase_at: str, hours: int,
                            lang: str, contact: str) -> str:
    body = _load("retention", lang).substitute(
        first_name=person.get("first_name") or "", last_activity=last_activity,
        erase_at=erase_at, hours=hours, contact=contact)
    return body.strip() + "\n\n" + GUIDANCE_NOTICE + "\n"


NOTICE_PURPOSES = [
    ("marketing_sms", "Marketing text messages", ["name", "phone number"], "Send you promotional text messages.", True),
    ("marketing_email", "Marketing emails", ["name", "email address"], "Send you promotional emails.", True),
    ("analytics", "Usage analytics", ["user ID", "counts of your orders and activity"], "Count how the shop is used. Never done for anyone under 18.", True),
    ("order_fulfilment", "Orders and delivery", ["name", "phone number", "delivery address", "items and amounts"], "Deliver what you ordered and keep order records for accounting and tax.", False),
    ("support", "Support", ["name", "phone number or email", "the text of your messages"], "Answer your support requests.", False),
    ("security_logging", "Security records", ["user ID", "time and type of each request"], "Detect misuse and keep an audit trail. No name or phone is stored here.", False),
]


def consent_notice(cfg: Dict) -> Dict:
    """Draft privacy notice shaped on DPDP Rule 3 (itemised data, purposes, withdrawal, rights, complaint). Pure."""
    contact = cfg.get("privacy_contact", "")
    days = int(cfg.get("grievance_response_days", 30))
    return {
        "language": "en",
        "title": "How this shop uses your personal data",
        "purposes": [{"purpose": p, "label": lab, "data": data, "why": why, "optional": opt}
                     for p, lab, data, why, opt in NOTICE_PURPOSES],
        "withdraw": "Press Stop next to a choice on the Consent page. It takes one click, the same as Allow. "
                    "To remove the details needed to run the service, ask for deletion on the Data and deletion page.",
        "rights": "Deletion: use the Data and deletion page. Seeing a copy of your data, correcting it, or naming someone to act for you "
                  "are not built into this demo; ask at %s." % contact,
        "grievance": "Write to %s. We aim to answer within %d days (the Rules cap the published period at 90 days)." % (contact, days),
        "complaint": "You may also complain to the Data Protection Board of India. This demo does not file complaints for you.",
        "kept_by_law": "Order records stay for accounting and tax without your name, phone or address. Security records hold only IDs.",
        "grievance_days": days,
        "contact": contact,
        "other_languages": "Only English is written out here. Hindi and Kannada versions of this notice still need to be drafted and reviewed.",
        "status": "DRAFT shaped on Rule 3 of the DPDP Rules 2025. Rule 3 is not in force until about 13 May 2027 and the wording was read from a third-party copy.",
        "guidance": GUIDANCE_NOTICE,
    }


def render_regulator_draft(incident: Dict, contact: str) -> Dict:
    """Structured draft plus a markdown rendering. Stamped DRAFT / GUIDANCE ONLY."""
    categories = sorted({label(f, "en") for f in incident["fields"]})
    draft = {
        "stamp": "DRAFT - GUIDANCE ONLY",
        "incident_id": incident["id"],
        "nature_of_breach": "Unauthorised or unexpected bulk read of the %s table through %s by actor %s."
                            % (incident.get("table", "customer"), incident["endpoint"], incident["actor"]),
        "detected_at": incident["detected_at"],
        "time_window": {"start": incident["detected_at"], "end": incident["detected_at"]},
        "data_categories": categories,
        "number_of_people_affected": incident["people_count"],
        "likely_consequences": "Unwanted contact or fraud attempts using the exposed details. Misuse not confirmed.",
        "rules_fired": [r["rule"] for r in incident["rules_fired"]],
        "measures_taken": [
            "Incident recorded in the tamper-evident ledger.",
            "Per-person plain-language alerts drafted and stored in English; Hindi and Kannada versions render on request. All need human review before sending.",
            "Recommended next step: review the actor's access. The tool does not block or flag the actor on its own unless export blocking is switched on.",
        ],
        "board_intimation": {
            "step_1": "Without delay after becoming aware: describe the breach (nature, extent, timing, location, likely impact). This draft covers it.",
            "step_2": "Within 72 hours of becoming aware (longer only if the Board allows it on a written request): the updated details below.",
        },
        "location_of_occurrence": "%s table of the shop database, read through %s" % (incident.get("table", "customer"), incident["endpoint"]),
        "broad_facts_and_reasons": "A single actor read far more rows than normal in a short time. The reason is not yet known and needs human review.",
        "findings_about_person_responsible": "To be completed by a person. Actor recorded in the logs: %s." % incident["actor"],
        "remedial_measures_to_prevent_recurrence": "To be completed by a person after review. Options this tool offers: block exports above a set size, review who may read the customer table.",
        "intimations_to_data_principals": {"drafted": incident["people_count"], "sent": 0,
                                           "note": "This tool drafts the per-person messages and sends none. Update this once they are sent."},
        "no_risk_threshold": "The DPDP Act has no 'low risk' exception: every personal data breach is reportable once the Rules are in force.",
        "contact": contact,
        "detailed_report_due": incident["board_report_due"],
        "report_window_hours": 72,
        "countdown": "72-hour window starts at detection (%s) and ends %s" % (
            incident["detected_at"], incident["board_report_due"]),
        "guidance": GUIDANCE_NOTICE,
    }
    draft["markdown"] = _markdown(draft)
    return draft


def _markdown(d: Dict) -> str:
    lines = ["# Incident report (%s)" % d["stamp"], "",
             "Incident: %s" % d["incident_id"], "",
             "- **Nature of the breach:** %s" % d["nature_of_breach"],
             "- **Detected at:** %s" % d["detected_at"],
             "- **Data categories:** %s" % ", ".join(d["data_categories"]),
             "- **People affected:** %d" % d["number_of_people_affected"],
             "- **Likely consequences:** %s" % d["likely_consequences"],
             "- **Rules fired:** %s" % ", ".join(d["rules_fired"]),
             "- **Measures taken:**"]
    lines += ["  - %s" % m for m in d["measures_taken"]]
    bi = d["board_intimation"]
    iw = d["intimations_to_data_principals"]
    lines += ["- **Location of the breach:** %s" % d["location_of_occurrence"],
              "- **Broad facts and reasons:** %s" % d["broad_facts_and_reasons"],
              "- **Findings about the person responsible:** %s" % d["findings_about_person_responsible"],
              "- **Remedial measures to prevent a repeat:** %s" % d["remedial_measures_to_prevent_recurrence"],
              "- **Messages to affected people:** %d drafted, %d sent. %s" % (iw["drafted"], iw["sent"], iw["note"]),
              "- **Telling the Board, step 1:** %s" % bi["step_1"],
              "- **Telling the Board, step 2:** %s" % bi["step_2"],
              "- **Note:** %s" % d["no_risk_threshold"]]
    lines += ["- **Contact:** %s" % d["contact"],
              "- **Detailed report due:** %s (72 hours after detection)" % d["detailed_report_due"],
              "- **Countdown:** %s" % d["countdown"],
              "", d["guidance"], ""]
    return "\n".join(lines)

# ---- plain-words summary shown to the person after erasure --------------------------------------------
PLACE_NAMES = {
    "shop.db:users": {"en": "Customer account", "hi": "ग्राहक खाता", "kn": "ಗ್ರಾಹಕ ಖಾತೆ"},
    "shop.db:orders": {"en": "Orders (delivery address and phone)", "hi": "ऑर्डर (डिलीवरी पता और फ़ोन)", "kn": "ಆರ್ಡರ್‌ಗಳು (ವಿತರಣಾ ವಿಳಾಸ ಮತ್ತು ಫೋನ್)"},
    "shop.db:tickets": {"en": "Support messages", "hi": "सहायता संदेश", "kn": "ಬೆಂಬಲ ಸಂದೇಶಗಳು"},
    "shop.db:marketing_list": {"en": "Marketing list", "hi": "मार्केटिंग सूची", "kn": "ಮಾರ್ಕೆಟಿಂಗ್ ಪಟ್ಟಿ"},
    "logs/app.log": {"en": "Application log", "hi": "एप्लिकेशन लॉग", "kn": "ಅಪ್ಲಿಕೇಶನ್ ಲಾಗ್"},
    "data/exports/orders_export_2026-11.json": {"en": "November orders export", "hi": "नवंबर का ऑर्डर एक्सपोर्ट", "kn": "ನವೆಂಬರ್ ಆರ್ಡರ್ ಎಕ್ಸ್‌ಪೋರ್ಟ್"},
    "data/cache/session_cache.json": {"en": "Login session cache", "hi": "लॉगिन सेशन कैश", "kn": "ಲಾಗಿನ್ ಸೆಷನ್ ಕ್ಯಾಶ್"},
    "data/backups/users_backup_2026-10-31.json": {"en": "Customer backup file", "hi": "ग्राहक बैकअप फ़ाइल", "kn": "ಗ್ರಾಹಕ ಬ್ಯಾಕಪ್ ಫೈಲ್"},
    "data/analytics/events_*.json": {"en": "Analytics events", "hi": "एनालिटिक्स इवेंट", "kn": "ಅನಾಲಿಟಿಕ್ಸ್ ಈವೆಂಟ್‌ಗಳು"},
}
VENDOR_LINES = {
    "acknowledged": {"en": "The SMS provider confirmed it deleted your number.",
                     "hi": "एसएमएस प्रदाता ने पुष्टि की कि उसने आपका नंबर मिटा दिया है।",
                     "kn": "ಎಸ್‌ಎಂಎಸ್ ಪೂರೈಕೆದಾರರು ನಿಮ್ಮ ಸಂಖ್ಯೆಯನ್ನು ಅಳಿಸಿದ್ದಾರೆ ಎಂದು ದೃಢಪಡಿಸಿದ್ದಾರೆ."},
    "pending": {"en": "We asked the SMS provider to delete your number. They have not confirmed yet, so we are trying again.",
                "hi": "हमने एसएमएस प्रदाता से आपका नंबर मिटाने को कहा है। उन्होंने अभी पुष्टि नहीं की है, इसलिए हम फिर कोशिश कर रहे हैं।",
                "kn": "ನಿಮ್ಮ ಸಂಖ್ಯೆಯನ್ನು ಅಳಿಸಲು ನಾವು ಎಸ್‌ಎಂಎಸ್ ಪೂರೈಕೆದಾರರನ್ನು ಕೇಳಿದ್ದೇವೆ. ಅವರು ಇನ್ನೂ ದೃಢಪಡಿಸಿಲ್ಲ, ಆದ್ದರಿಂದ ಮತ್ತೆ ಪ್ರಯತ್ನಿಸುತ್ತಿದ್ದೇವೆ."},
    "none": {"en": "Your number was never shared with the SMS provider.",
             "hi": "आपका नंबर एसएमएस प्रदाता को कभी नहीं दिया गया।",
             "kn": "ನಿಮ್ಮ ಸಂಖ್ಯೆಯನ್ನು ಎಸ್‌ಎಂಎಸ್ ಪೂರೈಕೆದಾರರಿಗೆ ಎಂದಿಗೂ ನೀಡಿಲ್ಲ."},
}
NOT_COVERED_PLAIN = {
    "en": ["Copies outside our systems, such as screenshots or files saved elsewhere.", "Backups other than the one backup file we found."],
    "hi": ["हमारे सिस्टम के बाहर की कॉपियाँ, जैसे स्क्रीनशॉट या कहीं और सहेजी फ़ाइलें।", "हमें मिली एक बैकअप फ़ाइल के अलावा दूसरे बैकअप।"],
    "kn": ["ನಮ್ಮ ವ್ಯವಸ್ಥೆಯ ಹೊರಗಿನ ಪ್ರತಿಗಳು, ಉದಾಹರಣೆಗೆ ಸ್ಕ್ರೀನ್‌ಶಾಟ್ ಅಥವಾ ಬೇರೆಡೆ ಉಳಿಸಿದ ಫೈಲ್‌ಗಳು.", "ನಮಗೆ ಸಿಕ್ಕ ಒಂದು ಬ್ಯಾಕಪ್ ಫೈಲ್ ಹೊರತಾದ ಬೇರೆ ಬ್ಯಾಕಪ್‌ಗಳು."],
}


HOLD_TEXT = {
    "en": {"title": "Your data has been removed from our working systems", "head": "What we removed from our working systems",
           "block": "Locked for a year, then deleted: the personal details on your orders and log lines (%(n)d items) are held in a locked store "
                    "from now until %(first)s to %(last)s (one year after each transaction), because the DPDP Rules ask shops to keep "
                    "the records of each transaction for a year. They are not used for anything else, and they are deleted automatically."},
    "hi": {"title": "आपका डेटा हमारे कामकाजी सिस्टम से हटा दिया गया है", "head": "हमने अपने कामकाजी सिस्टम से क्या हटाया",
           "block": "एक साल के लिए बंद, फिर मिटाया जाएगा: आपके ऑर्डर और लॉग की निजी जानकारी (%(n)d प्रविष्टियाँ) एक बंद भंडार में %(first)s से %(last)s तक "
                    "रखी जाएगी (हर लेन-देन के एक साल बाद तक), क्योंकि डीपीडीपी नियम दुकानों से हर लेन-देन का रिकॉर्ड एक साल रखने को कहते हैं। "
                    "इसका किसी और काम में उपयोग नहीं होता और यह अपने-आप मिट जाएगी।"},
    "kn": {"title": "ನಿಮ್ಮ ಡೇಟಾವನ್ನು ನಮ್ಮ ಕಾರ್ಯನಿರತ ವ್ಯವಸ್ಥೆಗಳಿಂದ ತೆಗೆದುಹಾಕಲಾಗಿದೆ", "head": "ನಾವು ನಮ್ಮ ಕಾರ್ಯನಿರತ ವ್ಯವಸ್ಥೆಗಳಿಂದ ಏನು ತೆಗೆದುಹಾಕಿದ್ದೇವೆ",
           "block": "ಒಂದು ವರ್ಷ ಲಾಕ್, ನಂತರ ಅಳಿಸಲಾಗುತ್ತದೆ: ನಿಮ್ಮ ಆರ್ಡರ್ ಮತ್ತು ಲಾಗ್‌ಗಳಲ್ಲಿನ ವೈಯಕ್ತಿಕ ವಿವರಗಳು (%(n)d ನಮೂದುಗಳು) %(first)s ರಿಂದ %(last)s "
                    "ವರೆಗೆ ಲಾಕ್ ಮಾಡಿದ ಸಂಗ್ರಹದಲ್ಲಿ ಇರುತ್ತವೆ (ಪ್ರತಿ ವಹಿವಾಟಿನ ಒಂದು ವರ್ಷದ ನಂತರ), ಏಕೆಂದರೆ ಡಿಪಿಡಿಪಿ ನಿಯಮಗಳು ಪ್ರತಿ ವಹಿವಾಟಿನ ದಾಖಲೆಯನ್ನು "
                    "ಒಂದು ವರ್ಷ ಇಡಲು ಅಂಗಡಿಗಳಿಗೆ ಹೇಳುತ್ತವೆ. ಇದನ್ನು ಬೇರೆ ಯಾವುದಕ್ಕೂ ಬಳಸುವುದಿಲ್ಲ ಮತ್ತು ತಾನಾಗಿಯೇ ಅಳಿಸಲಾಗುತ್ತದೆ."},
}


KEPT_IN_SUMMARY = {"shop.db:orders"}   # records kept with personal fields blanked; explained under "What we kept"


def render_erasure_summary(cert_body: Dict, lang: str, vendor_status: str, hold_years: int, contact: str) -> str:
    """Plain-words summary of what was deleted and kept. Built from counts and place names only: no personal values."""
    # Order rows are kept (only the delivery address and phone are blanked), and the "What we kept"
    # section already says so. Listing them under "What we deleted" too told the person the opposite.
    changed = [l for l in cert_body["locations"]
               if l["found"] > 0 and l["action"] != "retain" and l["location"] not in KEPT_IN_SUMMARY]
    places = "\n".join("- %s (%d)" % (PLACE_NAMES.get(l["location"], {}).get(lang, l["location"]), l["found"]) for l in changed)
    vendor_key = vendor_status if vendor_status in VENDOR_LINES else "none"
    body = _load("erasure_summary", lang).substitute(
        count=sum(l["found"] for l in changed), places_n=len(changed), places=places, years=hold_years,
        vendor_line=VENDOR_LINES[vendor_key][lang],
        hold_block="$HOLD$", not_covered="\n".join("- " + x for x in NOT_COVERED_PLAIN[lang]), contact=contact)
    h = cert_body.get("rule_8_3_hold")
    if h:
        t = HOLD_TEXT[lang]
        lines = body.split("\n")
        lines[0] = t["title"]
        if " (" in lines[2]:
            lines[2] = t["head"] + " (" + lines[2].split(" (", 1)[1]
        body = "\n".join(lines).replace("$HOLD$", t["block"] % {"n": h["items"], "first": h["first_delete_after"], "last": h["last_delete_after"]})
    else:
        body = body.replace("$HOLD$", "")
    body = re.sub(r"\n{3,}", "\n\n", body)
    return body.strip() + "\n\n" + GUIDANCE_NOTICE + "\n"
