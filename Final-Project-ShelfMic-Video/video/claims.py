"""Rule-based claim checker — copied from ShelfMic (MIT).

Checks video narration and on-screen text against the approved product facts.
Flags patterns that look like invented claims (certifications, superlatives,
false urgency, numbers not in the facts). The same input always gives the same
verdict; nothing is rewritten silently.
"""

import re

CLAIM_PATTERNS = [
    ("Unverified claim", r"\b[a-z]+-?proof\b"),
    ("Unverified claim", r"\bwater[- ]?resistant\b"),
    ("Unverified claim", r"\bslip[- ]?resistant\b|\bnon[- ]?slip\b"),
    ("Unverified claim", r"\bguarantee[sd]?\b"),
    ("Unverified claim", r"\bwarrant(?:y|ies)\b"),
    ("Unverified claim", r"\bcertifi(?:ed|cation)\b"),
    ("Unverified claim", r"\b(?:fda|ul|ce)[- ]?(?:approved|listed)\b"),
    ("Unverified claim", r"\bclinically\b|\bproven\b|\bdermatologist\b|\bdoctor[- ]recommended\b"),
    ("Unverified claim", r"\blifetime\b"),
    ("Unverified claim", r"\beco[- ]?friendly\b|\bsustainabl[ey]\b|\borganic\b|\brecycled\b|\bbiodegradable\b"),
    ("Unverified claim", r"\bhypoallergenic\b|\bnon[- ]?toxic\b|\bbpa[- ]?free\b"),
    ("Unverified claim", r"\bunbreakable\b|\bindestructible\b|\bmilitary[- ]grade\b"),
    ("Hype or urgency", r"\bbest(?:[- ]selling)?\b|#\s?1\b|\bnumber one\b|\baward[- ]winning\b|\b100\s?%"),
    ("Hype or urgency", r"\blimited[- ]time\b|\bhurry\b|\bwhile supplies last\b|\bonly \d+ left\b|\bact now\b"),
]

STOPWORDS = {"and", "the", "for", "with", "from", "that", "this", "your", "into", "are"}
WORD_RE = re.compile(r"[A-Za-z0-9]+(?:[''-][A-Za-z0-9]+)*")


def _norm(text):
    return re.sub(r"[^a-z0-9%#]+", "", text.lower())


def _context(text, start, end, width=40):
    left = max(0, start - width)
    right = min(len(text), end + width)
    return " ".join(text[left:right].split())


def _keyword_used(keyword, lower_text, words):
    k = keyword.lower()
    if k in lower_text:
        return True
    tokens = [t for t in re.findall(r"[a-z0-9]+", k) if (len(t) > 2 or t.isdigit()) and t not in STOPWORDS]
    if not tokens:
        return False
    found = 0
    for token in tokens:
        if token.isdigit():
            found += token in words
        else:
            stem = token[: max(4, len(token) - 2)]
            found += any(w.startswith(stem) for w in words)
    needed = len(tokens) - 1 if len(tokens) >= 3 else len(tokens)
    return found >= needed


def check_narration(narration_text, product_name, fact_texts):
    """Check combined narration for invented claims. Returns a report dict."""
    facts_text = " ".join([product_name, *fact_texts])
    facts_norm = _norm(facts_text)
    lower = narration_text.lower()

    flags, seen = [], set()
    for category, pattern in CLAIM_PATTERNS:
        for match in re.finditer(pattern, lower):
            term = match.group(0).strip()
            key = _norm(term)
            if key in seen or key in facts_norm:
                continue
            seen.add(key)
            flags.append({"type": category, "term": term,
                          "context": _context(narration_text, match.start(), match.end())})

    fact_numbers = set(re.findall(r"\d+(?:\.\d+)?", facts_text))
    for match in re.finditer(r"\d+(?:\.\d+)?", narration_text):
        number = match.group(0)
        if number in fact_numbers or number in seen or any(number in f["term"] for f in flags):
            continue
        seen.add(number)
        flags.append({"type": "Number not in facts", "term": number,
                      "context": _context(narration_text, match.start(), match.end())})

    words = [w.lower() for w in re.findall(r"[a-z0-9]+", lower)]
    missing = [f for f in fact_texts if not _keyword_used(f, lower, words)]

    return {
        "flags": flags,
        "facts_missing_from_narration": missing,
    }
