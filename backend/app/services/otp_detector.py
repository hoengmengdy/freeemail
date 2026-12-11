"""Heuristic one-time-password detection.

Not every number in an email is an OTP. Each numeric candidate is scored on:

* keyword context in the subject and near the number (configurable keywords),
* layout (code on its own line, "code: 123456", "code is 123456"),
* sender rules (trusted senders boost, ignored senders are skipped),
* negative signals: currency, phone numbers, order/invoice/reference numbers,
  years, dates, times, percentages and parts of longer numbers.

Only the best candidate above ``THRESHOLD`` is reported.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

THRESHOLD = 50
_PROXIMITY_BEFORE = 90
_PROXIMITY_AFTER = 45

_CANDIDATE = re.compile(
    r"(?<![\w@$€£¥#/.:+\-])"            # not glued to other tokens
    r"(\d{3,4}[ \-]\d{3,4}|\d{4,8})"     # 123456, 123 456, 123-456
    r"(?![\w%$€£/@:]|[.,]\d|-\d)"        # not followed by units/decimals/dates
)

_NEGATIVE_BEFORE = re.compile(
    r"((zip|postal|area|promo|discount|coupon|voucher|country)\s+code|\$|€|£|¥|usd|eur|vnd|price|total|amount|order|invoice|ref|reference|ticket|"
    r"tel|phone|call|fax|zip|postal|suite|street|st\.|no\.|#|id|account|acct|tracking|"
    r"\+\d*)\s*[:.#]?\s*$",
    re.I,
)
_NEGATIVE_AFTER = re.compile(r"^\s*(usd|eur|vnd|đ|dollars|px|pt|%|kb|mb|gb|items?|days?|hours?|"
                             r"minutes?|mins?|seconds?|secs?|am|pm)\b", re.I)
_MONTHS = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\b|©|copyright",
                     re.I)
_INTRO = re.compile(r"(code|otp|pin|passcode|password)\s*(is|:|=|-)?\s*$", re.I)


@dataclass
class OTPResult:
    code: str
    confidence: int


def _sender_matches(sender: str, patterns: list[str]) -> bool:
    sender = (sender or "").lower()
    for pattern in patterns or []:
        pattern = pattern.strip().lower()
        if pattern and (sender == pattern or sender.endswith("@" + pattern.lstrip("@"))
                        or sender.endswith("." + pattern.lstrip("@"))):
            return True
    return False


def _keyword_positions(text_lower: str, keywords: list[str]) -> list[int]:
    positions: list[int] = []
    for kw in keywords:
        kw = kw.strip().lower()
        if not kw:
            continue
        pattern = r"(?<![a-z])" + re.escape(kw) + r"(?![a-z])"
        positions.extend(m.start() for m in re.finditer(pattern, text_lower))
    return positions


def detect_otp(
    subject: str,
    body_text: str,
    sender: str = "",
    *,
    keywords: list[str],
    min_length: int = 4,
    max_length: int = 8,
    trusted_senders: list[str] | None = None,
    ignored_senders: list[str] | None = None,
) -> OTPResult | None:
    if _sender_matches(sender, ignored_senders or []):
        return None

    subject = subject or ""
    body = (body_text or "")[:20_000]
    subject_lower = subject.lower()
    subject_has_kw = bool(_keyword_positions(subject_lower, keywords))
    trusted = _sender_matches(sender, trusted_senders or [])

    base = (25 if subject_has_kw else 0) + (20 if trusted else 0)
    best: OTPResult | None = None

    for source, text in (("subject", subject), ("body", body)):
        lower = text.lower()
        kw_positions = _keyword_positions(lower, keywords)
        for match in _CANDIDATE.finditer(text):
            raw = match.group(1)
            code = re.sub(r"\D", "", raw)
            if not (min_length <= len(code) <= max_length):
                continue
            start, end = match.span(1)
            before = text[max(0, start - 30):start]
            after = text[end:end + 12]
            score = base

            # Keyword proximity: the closer, the stronger.
            distances = [start - p for p in kw_positions if 0 <= start - p <= _PROXIMITY_BEFORE]
            distances += [p - end for p in kw_positions if 0 <= p - end <= _PROXIMITY_AFTER]
            if distances:
                score += 45 - min(20, min(distances) // 5)
            elif not subject_has_kw:
                continue  # no context anywhere: never guess

            line_start = text.rfind("\n", 0, start) + 1
            line_end = text.find("\n", end)
            line = text[line_start:line_end if line_end != -1 else len(text)].strip()
            if line == raw:
                score += 20
            if _INTRO.search(before):
                score += 15
            if source == "subject":
                score += 10
            if len(code) == 6:
                score += 10
            elif len(code) == 4:
                score -= 5

            # Negative signals.
            if _NEGATIVE_BEFORE.search(before) or _NEGATIVE_AFTER.search(after):
                score -= 60
            if len(code) == 4 and re.fullmatch(r"(19|20)\d\d", code):
                window = text[max(0, start - 25):end + 25]
                if _MONTHS.search(window) or re.search(r"\d{1,2}[/.]\d{1,2}[/.]?$", before):
                    score -= 60
                else:
                    score -= 15
            if len(set(code)) == 1 and len(code) >= 6:
                score -= 10  # 000000 style placeholders

            if score >= THRESHOLD and (best is None or score > best.confidence):
                best = OTPResult(code=code, confidence=min(100, score))
    return best
