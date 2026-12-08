"""Intent Router: deterministic keyword routing for public-user messages. No LLM, no network."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

INTENTS = ("guidance", "document", "triage", "find_lawyer", "clarify")

_TOPIC_WORDS = {
    "consumer": r"रिफंड|वापसी|दोषपूर्ण|खराब सामान|उपभोक्ता|ग्राहक|ರಿಫಂಡ್|ಗ್ರಾಹಕ|ದೋಷ|refund|defective|warranty|e-?commerce|product|seller|delivery|overcharg|consumer|service deficiency|insurance claim",
    "property": r"किराया|मकान मालिक|किरायेदार|जमीन|ಬಾಡಿಗೆ|ಮನೆ ಮಾಲೀಕ|landlord|tenant|rent|deposit|eviction|property|flat|builder|rera",
    "employment": r"वेतन|तनख्वाह|नौकरी|ಸಂಬಳ|ಕೆಲಸ|salary|wages|fired|terminat|employer|resign|notice period|pf|gratuity|harass",
    "family": r"तलाक|विवाह|ವಿಚ್ಛೇದನ|ಮದುವೆ|divorce|custody|maintenance|alimony|marriage|dowry|domestic",
    "criminal": r"पुलिस|गिरफ्तार|ಪೊಲೀಸ್|police|fir|arrest|bail|theft|assault|fraud|cheat|threat",
}
_INTENT_WORDS = {
    "document": r"upload|document|notice|contract|agreement|pdf|letter|summon|summarize|simplif",
    "triage": r"do i need a lawyer|should i hire|need an? (lawyer|advocate)|is it worth|can i handle",
    "find_lawyer": r"find (me )?an? (lawyer|advocate)|recommend (a )?(lawyer|advocate)|connect me|lawyer near",
}


@dataclass
class RoutedIntent:
    intent: str
    topic: str
    confidence: float
    reasons: list[str] = field(default_factory=list)


def suggest_topic(text: str) -> str:
    """Mirror of the frontend ``suggestTopic``: the topic with most keyword hits, else Other."""
    best, best_hits = "other", 0
    for topic, pattern in _TOPIC_WORDS.items():
        hits = len(re.findall(pattern, text, flags=re.I))
        if hits > best_hits:
            best, best_hits = topic, hits
    return best


def is_english_only_gap(text: str) -> bool:
    """True when the text has non-Latin letters (e.g. Hindi, Kannada). Sources are indexed in English."""
    return any(ch.isalpha() and ord(ch) > 0x24F for ch in text or "")


def route(text: str) -> RoutedIntent:
    text = (text or "").strip()
    if len(text) < 10:
        return RoutedIntent("clarify", "other", 1.0, ["message shorter than 10 characters"])
    topic = suggest_topic(text)
    for intent in ("find_lawyer", "triage", "document"):
        if re.search(_INTENT_WORDS[intent], text, flags=re.I):
            return RoutedIntent(intent, topic, 0.8, [f"matched {intent} keywords"])
    if topic == "other":
        return RoutedIntent("clarify", topic, 0.5, ["no topic keywords found"])
    return RoutedIntent("guidance", topic, 0.7, [f"topic keywords: {topic}"])
