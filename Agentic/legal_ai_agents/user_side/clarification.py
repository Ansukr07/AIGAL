"""Clarification Agent: asks for missing facts instead of answering vaguely."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

_COMMON = [
    ("when", r"\b(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|january|february|march|april|may|june|july|august|september|october|november|december|yesterday|last (week|month|year)|ago|today)\b",
     "When did this happen? Give the date or roughly how long ago."),
    ("where", r"\b(bengaluru|bangalore|mumbai|delhi|chennai|kolkata|hyderabad|pune|karnataka|maharashtra|india|state|city|district)\b",
     "Which city or state is this in?"),
    ("amount", r"(rs\.?|inr|₹)\s?\d|\d+\s?(rupees|lakh|crore|k\b)",
     "Is any money involved? If so, roughly how much?"),
]
_TOPIC_QUESTIONS = {
    "consumer": [("proof", r"receipt|invoice|bill|order (id|number)|screenshot",
                  "Do you have the bill, order ID or screenshots?"),
                 ("complaint", r"complain|email(ed)?|wrote to|customer care|support",
                  "Have you already complained to the seller or company? What did they say?")],
    "employment": [("contract", r"offer letter|contract|appointment",
                    "Do you have an offer letter or contract?")],
    "property": [("agreement", r"agreement|lease|deed|rent receipt",
                  "Do you have a written rent or sale agreement?")],
}
MAX_QUESTIONS = 3


@dataclass
class Clarification:
    needs_clarification: bool
    questions: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)


def clarify(text: str, topic: str = "other") -> Clarification:
    text = text or ""
    checks = list(_COMMON) + _TOPIC_QUESTIONS.get(topic, [])
    missing, questions = [], []
    if len(text.strip()) < 10:
        return Clarification(True, ["Please describe what happened in a sentence or two."], ["description"])
    for key, pattern, question in checks:
        if not re.search(pattern, text, flags=re.I):
            missing.append(key)
            questions.append(question)
    # Ask only the most useful few; never block when the description is already detailed.
    questions, missing = questions[:MAX_QUESTIONS], missing[:MAX_QUESTIONS]
    enough = len(text.split()) >= 40 and len(missing) <= 1
    return Clarification(bool(questions) and not enough, questions, missing)
