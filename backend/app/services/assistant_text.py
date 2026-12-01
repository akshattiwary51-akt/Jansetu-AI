"""English and Hindi wording. Policy passages are quoted in their original language.
The Hindi strings need review by a fluent speaker before public use."""
from typing import Any

# Order matters: "why was my application rejected" is a reason, not a status question.
INTENTS = [
    ("reason", r"\bwhy\b.*(reject|correct|return|application)|rejection|reason for|"
               r"क्यों.*(अस्वीकार|आवेदन)|अस्वीकृ|अस्वीकार"),
    ("status", r"\bstatus\b|track|my applications?\b|स्थिति"),
    ("eligibility", r"eligib|qualify|can i get|am i able|पात्र|योग्य"),
    ("documents", r"\bdocuments?\b|\bpapers\b|दस्तावेज|दस्तावेज़|काग"),
    ("apply", r"how (do|can|to).*(apply|get)|\bapply\b|procedure|आवेदन कैसे|कैसे.*आवेदन"),
    ("greeting", r"^\s*(hi|hello|hey|namaste|नमस्ते|help)\b"),
]
ALIASES = {
    "income-certificate": ["आय प्रमाण पत्र", "आय प्रमाण"],
    "residence-certificate": ["domicile certificate", "निवास प्रमाण पत्र", "निवास प्रमाण"],
    "birth-certificate": ["जन्म प्रमाण पत्र", "जन्म प्रमाण"],
    "caste-certificate": ["community certificate", "जाति प्रमाण पत्र", "जाति प्रमाण"],
    "business-licence": ["business license", "trade licence", "व्यापार लाइसेंस"],
    "welfare-scheme": ["welfare scheme", "welfare", "कल्याण योजना"],
}
YES = {"yes", "y", "true", "हाँ", "हां", "जी हाँ"}
NO = {"no", "n", "false", "नहीं"}
CATEGORY_NAMES = {
    "en": {"identity": "Identity proof", "address": "Address proof", "income": "Income proof",
           "birth": "Birth proof", "supporting": "Supporting document",
           "education": "Educational certificate"},
    "hi": {"identity": "पहचान प्रमाण", "address": "पता प्रमाण", "income": "आय प्रमाण",
           "birth": "जन्म प्रमाण", "supporting": "सहायक दस्तावेज़",
           "education": "शैक्षिक प्रमाण पत्र"},
}
_STATUSES = ["DRAFT", "SUBMITTED", "AI_VERIFICATION", "OFFICER_REVIEW", "CORRECTION_REQUIRED",
             "RESUBMITTED", "APPROVED", "REJECTED", "COMPLETED"]
STATUS_NAMES = {
    "en": dict(zip(_STATUSES, ["Draft", "Submitted", "Automated pre-check", "With an officer",
                               "Correction needed", "Resubmitted", "Approved", "Rejected",
                               "Completed"], strict=True)),
    "hi": dict(zip(_STATUSES, ["मसौदा", "जमा किया गया", "स्वचालित जाँच", "अधिकारी के पास",
                               "सुधार आवश्यक", "दोबारा जमा", "स्वीकृत", "अस्वीकृत", "पूर्ण"],
                   strict=True)),
}
TEXT: dict[str, dict[str, Any]] = {
    "en": {
        "hello": "Hello. Ask me about a service, eligibility, documents or application status.",
        "which_service": "Which service do you mean?",
        "documents": "Documents listed for {service}:",
        "apply": "How to apply for {service}. Open the service page to start a draft.",
        "ask": "To check eligibility: {label}?",
        "yes": "Yes", "no": "No",
        "not_understood": "I did not understand that.",
        "outcome": {"conditions_met": "Your answers meet the configured conditions.",
                    "conditions_not_met": "At least one configured condition is not met.",
                    "more_information_needed": "More information is needed.",
                    "no_rules_configured": "No rules are configured."},
        "check": {"met": "Met", "not_met": "Not met", "not_answered": "Not answered",
                  "needs_review": "Needs review"},
        "guidance": "This is guidance only. An authorised officer makes the decision.",
        "status": "Your applications:",
        "no_applications": "You have no applications yet.",
        "no_decision": "No officer rejection or correction request is recorded for your "
                       "applications.",
        "recorded_reason": "Recorded by the officer:",
        "no_information": "I could not find reliable information about this in the sources "
                          "loaded here. Please check with the department.",
        "quoting": "These passages from the loaded sources may answer your question:",
        "what_next": "What would you like to know?",
        "q_eligibility": "Am I eligible?", "q_documents": "Which documents?",
        "q_apply": "How to apply?",
    },
    "hi": {
        "hello": "नमस्ते। सेवा, पात्रता, दस्तावेज़ या आवेदन की स्थिति के बारे में पूछें।",
        "which_service": "आप किस सेवा के बारे में पूछ रहे हैं?",
        "documents": "{service} के लिए सूचीबद्ध दस्तावेज़:",
        "apply": "{service} के लिए आवेदन। मसौदा शुरू करने के लिए सेवा पृष्ठ खोलें।",
        "ask": "पात्रता जाँचने के लिए: {label}?",
        "yes": "हाँ", "no": "नहीं",
        "not_understood": "मैं समझ नहीं पाया।",
        "outcome": {"conditions_met": "आपके उत्तर निर्धारित शर्तें पूरी करते हैं।",
                    "conditions_not_met": "कम से कम एक निर्धारित शर्त पूरी नहीं होती।",
                    "more_information_needed": "और जानकारी चाहिए।",
                    "no_rules_configured": "कोई नियम निर्धारित नहीं है।"},
        "check": {"met": "पूरी", "not_met": "पूरी नहीं", "not_answered": "उत्तर नहीं",
                  "needs_review": "समीक्षा आवश्यक"},
        "guidance": "यह केवल मार्गदर्शन है। निर्णय अधिकृत अधिकारी करता है।",
        "status": "आपके आवेदन:",
        "no_applications": "आपका अभी कोई आवेदन नहीं है।",
        "no_decision": "आपके आवेदनों पर अधिकारी का कोई अस्वीकृति या सुधार अनुरोध दर्ज नहीं है।",
        "recorded_reason": "अधिकारी द्वारा दर्ज:",
        "no_information": "यहाँ उपलब्ध स्रोतों में इसकी विश्वसनीय जानकारी नहीं मिली। "
                          "कृपया विभाग से पुष्टि करें।",
        "quoting": "उपलब्ध स्रोतों के ये अंश आपके प्रश्न से संबंधित हो सकते हैं:",
        "what_next": "आप क्या जानना चाहेंगे?",
        "q_eligibility": "क्या मैं पात्र हूँ?", "q_documents": "कौन से दस्तावेज़?",
        "q_apply": "आवेदन कैसे करें?",
    },
}
