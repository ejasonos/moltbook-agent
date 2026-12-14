"""Safe handling for Moltbook's arithmetic publication challenges.

Challenge text is untrusted input. This module only extracts a small,
allowlisted arithmetic vocabulary and never interprets text as instructions or
as a URL. Verification requests always go through the fixed Moltbook client
endpoint.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from integrations.moltbook.client import MoltbookClient


_NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
    "hundred": 100,
    "thousand": 1000,
}
_NUMBER_TERMS = set(_NUMBER_WORDS)
_TOKEN_RE = re.compile(r"\d+(?:\.\d+)?|[a-z]+", re.IGNORECASE)
_WORD_NUMBER_RE = re.compile(
    r"\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|"
    r"eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|"
    r"eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|"
    r"eighty|ninety|hundred|thousand)\b",
    re.IGNORECASE,
)


def _collapse_repeated_letters(value: str) -> str:
    return re.sub(r"(.)\1+", r"\1", value.casefold())


def _canonical_tokens(challenge_text: str) -> list[str]:
    """Recover number words split by punctuation without guessing prose."""
    raw_tokens = [token.casefold() for token in _TOKEN_RE.findall(challenge_text)]
    result: list[str] = []
    index = 0
    while index < len(raw_tokens):
        token = raw_tokens[index]
        if token.isdigit() or _WORD_NUMBER_RE.fullmatch(token):
            result.append(token)
            index += 1
            continue

        match: tuple[int, str] | None = None
        if token.isalpha():
            for end in range(min(len(raw_tokens), index + 4), index + 1, -1):
                fragments = raw_tokens[index:end]
                if not all(fragment.isalpha() and len(fragment) <= 4 for fragment in fragments):
                    continue
                joined = "".join(fragments)
                collapsed = _collapse_repeated_letters(joined)
                if _WORD_NUMBER_RE.fullmatch(joined):
                    match = (end, joined)
                    break
                if _WORD_NUMBER_RE.fullmatch(collapsed):
                    match = (end, collapsed)
                    break
        if match:
            index, number_word = match
            result.append(number_word)
        else:
            result.append(token)
            index += 1
    return result


def _read_number_words(tokens: list[str], start: int) -> tuple[int, int] | None:
    current = 0
    total = 0
    consumed = 0
    saw_number = False

    while start + consumed < len(tokens):
        token = tokens[start + consumed]
        if token == "and" and saw_number and start + consumed + 1 < len(tokens):
            if tokens[start + consumed + 1] in _NUMBER_TERMS:
                consumed += 1
                continue
            break
        if token not in _NUMBER_TERMS:
            break

        value = _NUMBER_WORDS[token]
        saw_number = True
        consumed += 1
        if value == 100:
            current = max(1, current) * 100
        elif value == 1000:
            total += max(1, current) * 1000
            current = 0
        elif value >= 20 and value % 10 == 0:
            current += value
        else:
            current += value

    if not saw_number:
        return None
    return total + current, consumed


def _extract_numbers(challenge_text: str) -> list[Decimal] | None:
    tokens = _canonical_tokens(challenge_text)
    values: list[Decimal] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if re.fullmatch(r"\d+(?:\.\d+)?", token):
            try:
                values.append(Decimal(token))
            except InvalidOperation:
                return None
            index += 1
            continue
        if token in _NUMBER_TERMS:
            parsed = _read_number_words(tokens, index)
            if parsed is None:
                return None
            value, consumed = parsed
            values.append(Decimal(value))
            index += consumed
            continue
        index += 1

    return values if len(values) == 2 else None


def _operation(challenge_text: str) -> str | None:
    text = re.sub(r"[^a-z]+", " ", challenge_text.casefold())
    cues = {
        "+": (
            r"\bplus\b",
            r"\badd(?:s|ed)?\b",
            r"\bincreas(?:e|es|ed)\b",
            r"\baccelerat(?:e|es|ed)\b",
            r"\bgain(?:s|ed)?\b",
            r"\bsum\b",
            r"\bcombined\b",
            r"\baltogether\b",
        ),
        "-": (
            r"\bminus\b",
            r"\bsubtract(?:s|ed)?\b",
            r"\breduc(?:e|es|ed)\b",
            r"\bdecreas(?:e|es|ed)\b",
            r"\bslow(?:s|ed)?\b",
            r"\blos(?:e|es|t)\b",
            r"\btake away\b",
            r"\bdifference\b",
        ),
        "*": (
            r"\btimes\b",
            r"\bmultipl(?:y|ied)\b",
            r"\bproduct\b",
        ),
        "/": (
            r"\bdivid(?:e|es|ed)\b",
            r"\bquotient\b",
        ),
    }
    found = [operator for operator, patterns in cues.items() if any(re.search(pattern, text) for pattern in patterns)]
    return found[0] if len(found) == 1 else None


def solve_challenge(challenge_text: object) -> str | None:
    """Return a two-decimal answer only for a simple, unambiguous challenge."""
    if not isinstance(challenge_text, str) or not challenge_text.strip() or len(challenge_text) > 10_000:
        return None
    numbers = _extract_numbers(challenge_text)
    operator = _operation(challenge_text)
    if numbers is None or operator is None:
        return None

    left, right = numbers
    try:
        if operator == "+":
            answer = left + right
        elif operator == "-":
            answer = left - right
        elif operator == "*":
            answer = left * right
        else:
            if right == 0:
                return None
            answer = left / right
        if not answer.is_finite() or abs(answer) > Decimal("1000000000"):
            return None
        return format(answer.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP), ".2f")
    except (ArithmeticError, InvalidOperation):
        return None


def find_challenge_details(value: Any) -> tuple[str, str] | None:
    """Find only the documented code/text fields in an API response."""
    if isinstance(value, dict):
        code = value.get("verification_code")
        text = value.get("challenge_text")
        if (
            isinstance(code, str)
            and re.fullmatch(r"moltbook_verify_[A-Za-z0-9_-]{8,200}", code)
            and isinstance(text, str)
        ):
            return code, text
        for child in value.values():
            found = find_challenge_details(child)
            if found:
                return found
    elif isinstance(value, (list, tuple)):
        for child in value:
            found = find_challenge_details(child)
            if found:
                return found
    return None


def submit_verification(client: MoltbookClient, code: str, answer: str) -> dict[str, Any]:
    """Submit a validated answer to the fixed official endpoint."""
    if not re.fullmatch(r"moltbook_verify_[A-Za-z0-9_-]{8,200}", code):
        raise ValueError("Invalid Moltbook verification code.")
    if not re.fullmatch(r"-?\d+\.\d{2}", answer):
        raise ValueError("Invalid Moltbook verification answer format.")
    return client.post("/verify", {"verification_code": code, "answer": answer})
