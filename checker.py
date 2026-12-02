"""Check whether policy passages support the claims in an answer."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
from typing import TypedDict


class ClaimResult(TypedDict):
    claim: str
    verdict: str
    evidence: list[str]
    explanation: str


ALIASES = {
    "can": "may", "cannot": "may not", "can't": "may not",
    "mustn't": "must not", "shall": "must", "returned": "return",
    "returns": "return",
}
MODALS = {"may", "must", "should", "will"}
FINITE_VERBS = MODALS | {
    "am", "is", "are", "was", "were", "has", "have",
    "receive", "receives",
}
RETRIEVAL_STOP = MODALS | {
    "a", "an", "the", "be", "is", "are", "not", "all", "only", "and", "or",
}
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
CONDITIONAL = re.compile(
    r"\b(?:if|unless|only|except|provided|when|without|before|after|as long as)\b"
)
CLAUSE_GUARD = re.compile(r"\b(?:or|nor|neither|either|that|which|who|whether|because)\b")
DURATION_UNITS = {
    "minute", "minutes", "hour", "hours", "day", "days", "week", "weeks",
}
SCOPE_BOUNDARIES = {
    "within", "for", "with", "without", "before", "after", "only", "if",
    "unless", "when", "except", "provided", "as", ",",
}
REQUIREMENT_VERBS = {"require", "requires"}


def passages(text: str) -> list[str]:
    """Split sentences and list items while retaining the passage wording."""
    result = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", line).strip()
        result.extend(
            part.strip() for part in re.split(r"(?<=[.!?])\s+", line) if part.strip()
        )
    return result


def tokens(text: str) -> tuple[str, ...]:
    words = re.findall(
        r"[a-z]+(?:'[a-z]+)?|\d+(?:[.,]\d+)*|[%$€£]|[,;:/+<>—–-]",
        text.lower().replace("’", "'"),
    )
    return tuple(
        word for token in words for word in ALIASES.get(token, token).split()
    )


def components(claim: str) -> list[str]:
    """Split explicit conjunctions with recognizable finite verbs and subjects."""
    if CONDITIONAL.search(claim.lower()) or CLAUSE_GUARD.search(claim.lower()):
        return [claim]
    parts = re.split(r"\s*,?\s+(?:and|but)\s+|;\s*", claim, flags=re.I)
    for part in parts:
        words = tokens(part)
        positions = [i for i, word in enumerate(words) if word in FINITE_VERBS]
        if not positions:
            return [claim]
        verb = positions[0]
        if not 0 < verb < len(words) - 1 or words[verb - 1] in {"a", "an", "the"}:
            return [claim]
        # A second finite verb can signal an embedded clause. Allow common auxiliaries.
        if len(positions) > 1 and not (
            len(positions) == 2
            and words[verb] in MODALS | {"has", "have"}
            and positions[1] == verb + 1
        ):
            return [claim]
    return parts


def content(words: tuple[str, ...]) -> set[str]:
    return {word for word in words if word.isalpha() and word not in RETRIEVAL_STOP}


def relevant_passages(
    claim: tuple[str, ...], policy: list[tuple[str, tuple[str, ...]]]
) -> list[tuple[str, tuple[str, ...]]]:
    keywords = content(claim)
    ranked = []
    for passage, words in policy:
        overlap = len(keywords & content(words))
        if overlap >= min(2, len(keywords)) and overlap:
            ranked.append((overlap, passage, words))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [(passage, words) for _, passage, words in ranked]


def polarity(words: tuple[str, ...]) -> tuple[tuple[str, ...], bool]:
    for index, word in enumerate(words[:-1]):
        if word in MODALS and words[index + 1] == "not":
            return words[:index + 1] + words[index + 2:], True
    return words, False


def number_pattern(words: tuple[str, ...]) -> tuple[str, ...]:
    return tuple("#" if NUMBER.fullmatch(word) else word for word in words)


def normalize_duration(words: tuple[str, ...]) -> tuple[str, ...]:
    """Move a leading 'for N units,' to the end of a simple positive permission."""
    if len(words) < 8 or words[0] != "for" or words[3] != ",":
        return words
    body = words[4:]
    if (
        NUMBER.fullmatch(words[1])
        and words[2] in DURATION_UNITS
        and body.count("may") == 1
        and 0 < body.index("may") < len(body) - 1
        and all(word.isalpha() and word not in SCOPE_BOUNDARIES for word in body)
        and not {"not", "never", "no", "and", "or", "that", "which", "who"} & set(body)
    ):
        return body + words[:3]
    return words


def modal_scope(
    words: tuple[str, ...], modal: str
) -> tuple[tuple[str, ...], str, tuple[str, ...]] | None:
    if words.count(modal) != 1:
        return None
    index = words.index(modal)
    subject = words[:index]
    predicate = words[index + 1:]
    if predicate[:1] == ("only",):
        predicate = predicate[1:]
    if not subject or not predicate or predicate[0] == "not":
        return None
    if predicate[0] == "be":
        predicate = predicate[1:]
    if not predicate or not predicate[0].isalpha():
        return None
    action, *rest = predicate
    end = next((i for i, word in enumerate(rest) if word in SCOPE_BOUNDARIES), len(rest))
    return subject, action, tuple(rest[:end])


def separate_restriction(
    claim: tuple[str, ...], words: tuple[str, ...]
) -> bool:
    """Require matching scope, or an unqualified action-wide requirement."""
    scope = modal_scope(claim, "may")
    if scope is None or words == claim:
        return False
    if modal_scope(words, "must") == scope:
        return True
    if CONDITIONAL.search(" ".join(words)) and modal_scope(words, "may") == scope:
        return True
    subject, action, object_words = scope
    for index, word in enumerate(words):
        if word in REQUIREMENT_VERBS:
            requirement_scope = words[:index]
            if requirement_scope in {(action,), ("all", action)}:
                return True
            return not object_words and requirement_scope == (*subject, action)
    return False


def assess_component(
    component: str, policy: list[tuple[str, tuple[str, ...]]]
) -> tuple[str, list[str], str]:
    claim = normalize_duration(tokens(component))
    if not content(claim):
        return "unverified", [], "No factual statement could be matched."
    matches = relevant_passages(claim, policy)
    base_claim, claim_negative = polarity(claim)
    for passage, words in matches:
        base_evidence, evidence_negative = polarity(words)
        if base_claim == base_evidence and claim_negative != evidence_negative:
            return "conflict", [passage], "The policy states the opposite permission or obligation."
        if claim != words and number_pattern(claim) == number_pattern(words):
            return "conflict", [passage], "The policy gives a different number in the same wording and unit."

    exact = next((passage for passage, words in matches if words == claim), None)
    restriction = next(
        (passage for passage, words in policy if separate_restriction(claim, words)),
        None,
    )
    if exact and restriction:
        return "unverified", [exact, restriction], "A separate policy passage may limit this permission."
    if exact:
        return "supported", [exact], "The policy states this component with matching wording and qualifiers."
    if matches or restriction:
        evidence = [passage for passage, _ in matches[:2]]
        if restriction and restriction not in evidence:
            evidence.append(restriction)
        return "unverified", evidence, "Related passages do not verify the full statement, including its scope and conditions."
    return "unverified", [], "No relevant policy passage was found."


def check_answer(policy: str, answer: str) -> list[ClaimResult]:
    """Return one result per sentence or bullet, with evidence in policy wording."""
    policy_parts = []
    for passage in passages(policy):
        policy_parts.extend(
            (passage, normalize_duration(tokens(part))) for part in components(passage)
        )
    results: list[ClaimResult] = []
    for claim in passages(answer):
        parts = components(claim)
        assessments = [assess_component(part, policy_parts) for part in parts]
        outcomes = {status for status, _, _ in assessments}
        if outcomes == {"supported"}:
            verdict = "SUPPORTED"
        elif "supported" in outcomes and "conflict" not in outcomes:
            verdict = "PARTIALLY_SUPPORTED"
        else:
            verdict = "UNSUPPORTED"
        evidence = list(dict.fromkeys(item for _, excerpts, _ in assessments for item in excerpts))
        explanation = " ".join(
            f"Component {index}: {reason}" if len(parts) > 1 else reason
            for index, (_, _, reason) in enumerate(assessments, start=1)
        )
        results.append(ClaimResult(claim=claim, verdict=verdict, evidence=evidence,
                                   explanation=explanation))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("policy", type=Path, help="UTF-8 policy text file")
    parser.add_argument("answer", type=Path, help="UTF-8 answer text file")
    args = parser.parse_args()
    try:
        policy = args.policy.read_text(encoding="utf-8")
        answer = args.answer.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        parser.error(str(error))
    print(json.dumps(check_answer(policy, answer), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
