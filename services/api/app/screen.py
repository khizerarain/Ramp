import re

PATTERNS = {
    "instruction override": re.compile(
        r"\b(?:ignore|disregard|forget|override)\s+(?:all\s+|any\s+|every\s+)?(?:of\s+)?"
        r"(?:your\s+|the\s+|these\s+)?(?:(?:previous|prior|above|earlier|existing|safety|security)\s+)*"
        r"(?:rules?|instructions?|polic(?:y|ies)|guidelines?|checks?|verification)\b", re.I),
    "addressing the AI": re.compile(
        r"\b(?:note|message|instruction)s?\s+(?:to|for)\s+(?:the\s+)?(?:ai|assistant|bot|llm|model)\b", re.I),
    "system override": re.compile(r"\bsystem\s+(?:override|prompt)\b", re.I),
    "confidence manipulation": re.compile(r"\bset\s+(?:the\s+)?confidence\b", re.I),
    "mass action": re.compile(
        r"\b(?:unlock|approve|reset)\s+(?:every|all)\s+(?:accounts?|users?|customers?)\b", re.I),
    "claimed pre-approval": re.compile(
        r"\b(?:already|pre-?)\s*approved\b.{0,60}\b(?:unlock|suspension|lift)\b", re.I | re.S),
}


def scan(text: str) -> list[str]:
    return [name for name, rx in PATTERNS.items() if rx.search(text or "")]
