"""Matchmaking: rank lawyer profiles for a user's topic and city. Deterministic, explainable scores.

Profiles are supplied by the caller (the app's illustrative profiles today); nothing here
verifies an advocate or contacts anyone.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class LawyerProfile:
    name: str
    practice_areas: list[str]
    city: str = ""
    languages: list[str] = field(default_factory=list)
    years_experience: int = 0
    verified: bool = False


@dataclass
class Match:
    profile: LawyerProfile
    score: float
    reasons: list[str]


def match(topic: str, profiles: list[LawyerProfile], city: str = "", language: str = "", limit: int = 3) -> list[Match]:
    topic, city, language = topic.lower(), city.lower().strip(), language.lower().strip()
    results = []
    for p in profiles:
        score, reasons = 0.0, []
        if topic in [a.lower() for a in p.practice_areas]:
            score += 5
            reasons.append(f"practises {topic}")
        else:
            continue  # a topic mismatch is never recommended
        if city and p.city.lower() == city:
            score += 2
            reasons.append(f"based in {p.city}")
        if language and language in [l.lower() for l in p.languages]:
            score += 1.5
            reasons.append(f"speaks {language}")
        score += min(p.years_experience, 20) * 0.05
        if p.verified:
            score += 1
            reasons.append("enrolment verified")
        else:
            reasons.append("not verified: check bar enrolment yourself")
        results.append(Match(p, round(score, 2), reasons))
    results.sort(key=lambda m: (-m.score, m.profile.name))
    return results[:limit]
