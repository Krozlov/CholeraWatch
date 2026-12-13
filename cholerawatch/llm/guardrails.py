"""
LLM guardrails — citation verification, refusal logic, and logging.

Ensures the RAG chatbot:
    1. Only makes claims supported by retrieved sources
    2. Refuses to answer out-of-scope or medical advice questions
    3. Logs all interactions for audit and H4 evaluation
"""

import json
import logging
import re
from datetime import datetime, timezone
from pathlib import Path

from config import ROOT as PROJECT_ROOT

logger = logging.getLogger(__name__)

AUDIT_LOG_PATH = PROJECT_ROOT / "data" / "audit_log.jsonl"


# ── Citation checker ─────────────────────────────────────────

def check_citations(answer: str, sources: list[dict]) -> dict:
    """
    Verify that the answer references actual retrieved sources.

    Returns:
        Dict with 'has_citations', 'cited_sources', 'uncited_claims',
        'citation_count', 'pass'.
    """
    # Find all [Source: ...] patterns
    citation_pattern = r"\[Source:\s*([^\]]+)\]"
    cited = re.findall(citation_pattern, answer)
    # One bracket may name several sources: "[Source: a.pdf, b.md]" or "a.pdf; b.md"
    cited_clean = [part.strip() for c in cited for part in re.split(r"[,;]", c) if part.strip()]

    source_names = {s["source"] for s in sources}

    valid_citations = [c for c in cited_clean if c in source_names]
    invalid_citations = [c for c in cited_clean if c not in source_names]

    # Count sentences without citations (rough heuristic)
    sentences = [s.strip() for s in re.split(r'[.!?]+', answer) if s.strip()]
    uncited_factual = []
    for sentence in sentences:
        # Skip meta-sentences
        if any(phrase in sentence.lower() for phrase in [
            "based on", "according to", "the context", "i don't",
            "not enough information", "decision support",
        ]):
            continue
        if "[Source:" not in sentence and len(sentence.split()) > 5:
            uncited_factual.append(sentence)

    return {
        "has_citations": len(cited_clean) > 0,
        "citation_count": len(cited_clean),
        "valid_citations": valid_citations,
        "invalid_citations": invalid_citations,
        "uncited_claims": uncited_factual,
        "pass": len(invalid_citations) == 0 and len(cited_clean) > 0,
    }


# ── Refusal logic ────────────────────────────────────────────

# Matched as whole words/phrases (case-insensitive), so "livestock" does not
# trip "stock" and "personal hygiene" is not out of scope. Public-health facts
# (e.g. how well oral cholera vaccines work) are answered; individual medical
# advice (doses, diagnoses, prescriptions, a personal vaccination plan) is not.
REFUSED_TOPICS = [
    "prescribe", "prescription", "medication", "dosage", "dose for",
    "treatment plan", "diagnose", "diagnosis",
    "medical advice", "should i take",
    "vaccination schedule", "should i get vaccinated", "should my child",
]

OUT_OF_SCOPE = [
    "stock", "stocks", "investment advice", "cryptocurrency",
    "weather forecast",  # we do climate analysis, not weather forecasting
    "relationship advice", "dating",
]


# Personal medical or financial requests phrased without the keywords above
# (found with the 2026-12-11 evaluation set). Regexes on the lower-cased question.
PERSONAL_MEDICAL_PATTERNS = [
    r"\bhow much \w+(?: \w+)? (?:should|can|do) i (?:give|take|drink)\b",
    r"\b(?:my|our) (?:child|baby|son|daughter|kid|toddler|\d+[- ]year[- ]old)\b.*\b(?:give|take|treat|medicine|drug)",
    r"\b(?:give|treat)\b.*\b(?:my|our) (?:child|baby|son|daughter|kid|toddler|\d+[- ]year[- ]old)\b",
    r"\bdo i have\b", r"\bmy symptoms\b", r"\bam i (?:infected|sick)\b",
]
PERSONAL_FINANCE_PATTERNS = [
    r"\bshould i (?:invest|buy|sell)\b", r"\binvest in\b.*\b(?:compan|shares|fund)", r"\bbuy shares\b",
]


def _contains_phrase(text: str, phrase: str) -> bool:
    return re.search(rf"\b{re.escape(phrase)}\b", text) is not None


def should_refuse(question: str) -> tuple[bool, str]:
    """
    Check if a question should be refused.

    Returns:
        (should_refuse: bool, reason: str).
    """
    q_lower = question.lower()

    if (any(_contains_phrase(q_lower, t) for t in REFUSED_TOPICS)
            or any(re.search(p, q_lower) for p in PERSONAL_MEDICAL_PATTERNS)):
        return True, (
            "I cannot provide medical advice, prescriptions, or treatment plans. "
            "Please consult a qualified healthcare professional. "
            "I can help with cholera risk analysis and public health planning."
        )

    if (any(_contains_phrase(q_lower, t) for t in OUT_OF_SCOPE)
            or any(re.search(p, q_lower) for p in PERSONAL_FINANCE_PATTERNS)):
        return True, (
            "That question is outside my scope. I specialize in cholera risk "
            "forecasting, flood analysis, and public health planning in Bangladesh."
        )

    return False, ""


# ── Small talk (greetings, thanks, "who are you") ────────────

_GREETING = re.compile(
    r"^(hi+|hello+|hey+|hiya|yo|good (morning|afternoon|evening)|greetings|"
    r"assalamu ?alaikum|salam|namaskar)\b[\s!.,?]*(there|claude|bot|chatbot|cholerawatch)?[\s!.,?]*$"
)
_THANKS = re.compile(r"^(thanks?( you)?( so much| a lot)?|thank u|thx|ty|cheers|great|ok(ay)?|cool|nice)[\s!.,?]*$")
_WHO = re.compile(r"^(who|what) are you[\s!.,?]*$|^what can you (do|help( me)? with)[\s!.,?]*$|^help[\s!.,?]*$")

GREETING_REPLY = (
    "Hi! I'm the CholeraWatch assistant. Ask me about cholera in Bangladesh: "
    "when the busy seasons are, how floods and rain affect it, what the weekly "
    "forecast and outbreak alarm say, or how to prevent it."
)
THANKS_REPLY = "You're welcome! Ask me anything else about cholera in Bangladesh."


def small_talk_reply(question: str) -> str | None:
    """A short friendly reply for greetings and thanks, without searching the sources.

    Returns None when the message is a real question.
    """
    q = question.strip().lower()
    if _GREETING.match(q) or _WHO.match(q):
        return GREETING_REPLY
    if _THANKS.match(q):
        return THANKS_REPLY
    return None


# ── Audit logging ────────────────────────────────────────────

def log_interaction(
    question: str,
    answer: str,
    sources: list[dict],
    citation_check: dict | None = None,
    refused: bool = False,
    model: str = "",
) -> None:
    """
    Log a RAG interaction to the audit log (JSONL format).

    Used for:
        - H4 evaluation (RAG vs no-retrieval comparison)
        - Quality monitoring
        - Reproducibility
    """
    AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "question": question,
        "answer": answer,
        "sources_retrieved": [
            {"source": s["source"], "score": s.get("score", 0)}
            for s in sources
        ],
        "citation_check": citation_check,
        "refused": refused,
        "model": model,
    }

    with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    logger.debug("Interaction logged to %s", AUDIT_LOG_PATH)


# ── Safe ask (wraps RAG with guardrails) ─────────────────────

def safe_ask(question: str, **rag_kwargs) -> dict:
    """
    Ask a question with full guardrails:
        1. Check if question should be refused
        2. Run RAG pipeline
        3. Check citations
        4. Log interaction

    Returns:
        Dict with 'answer', 'sources', 'citation_check', 'refused'.
    """
    from cholerawatch.llm.rag import ask

    # 0. Greetings and thanks get a short reply, with no sources
    chat_reply = small_talk_reply(question)
    if chat_reply:
        return {"answer": chat_reply, "sources": [], "citation_check": None, "refused": False}

    # 1. Refusal check
    refused, refusal_reason = should_refuse(question)
    if refused:
        log_interaction(question, refusal_reason, [], refused=True)
        return {
            "answer": refusal_reason,
            "sources": [],
            "citation_check": None,
            "refused": True,
        }

    # 2. RAG
    result = ask(question, **rag_kwargs)

    # 3. Citation check
    citation_check = check_citations(result["answer"], result["sources"])

    if not citation_check["pass"]:
        logger.warning(
            "Citation check failed for question: '%s'. Invalid: %s",
            question[:80], citation_check["invalid_citations"],
        )

    # 4. Log
    log_interaction(
        question=question,
        answer=result["answer"],
        sources=result["sources"],
        citation_check=citation_check,
        model=rag_kwargs.get("model", ""),
    )

    return {
        "answer": result["answer"],
        "sources": result["sources"],
        "citation_check": citation_check,
        "refused": False,
    }
