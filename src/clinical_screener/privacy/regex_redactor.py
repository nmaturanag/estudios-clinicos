"""Regex-based redactor for structured PII (RUT, email, and phone)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from clinical_screener.schemas.note import PiiEntityType, PiiMatch


@dataclass(frozen=True)
class _RegexRule:
    """Pattern definition mapping a regex match to a PII entity type."""

    entity_type: PiiEntityType
    pattern: re.Pattern[str]
    group: int = 0


_DEFAULT_RULES: tuple[_RegexRule, ...] = (
    _RegexRule(
        entity_type=PiiEntityType.EMAIL,
        pattern=re.compile(
            r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
        ),
    ),
    _RegexRule(
        entity_type=PiiEntityType.RUT,
        pattern=re.compile(r"\b(?:\d{1,2}\.\d{3}\.\d{3}|\d{7,8})-[\dkK]\b"),
    ),
    # Contextual RUT/RUN without hyphen (e.g., "RUT: 12345678K")
    _RegexRule(
        entity_type=PiiEntityType.RUT,
        pattern=re.compile(r"(?i)\b(?:rut|run)[\s:#.-]+(\d{7,8}[\dkK])\b"),
        group=1,
    ),
    # Chilean mobile (+56 9 / 9) and Santiago landline (+56 2 / 2) formats
    _RegexRule(
        entity_type=PiiEntityType.PHONE,
        pattern=re.compile(
            r"(?<!\d)(?:\+?56[\s.-]*)?"
            r"(?:\(?[29]\)?[\s.-]*\d{4}[\s.-]*\d{4})(?!\d)"
        ),
    ),
    # Contextual fallback for non-standard phone formatting
    _RegexRule(
        entity_type=PiiEntityType.PHONE,
        pattern=re.compile(
            r"(?i)\b(?:tel(?:[eé]fono)?|fono|cel(?:ular)?|contacto)"
            r"[\s:.-]+(\+?[\d\s().-]{7,16}\d)"
        ),
        group=1,
    ),
)


class RegexRedactor:
    """Detects and masks structured PII spans using regex rules."""

    def __init__(self, rules: tuple[_RegexRule, ...] = _DEFAULT_RULES) -> None:
        """Initialize the redactor with an ordered tuple of regex rules."""
        self._rules = rules

    def find_matches(self, text: str) -> list[PiiMatch]:
        """Return non-overlapping PII matches sorted by text position."""
        candidates: list[tuple[int, int, int, PiiEntityType]] = []

        for priority, rule in enumerate(self._rules):
            for match in rule.pattern.finditer(text):
                start, end = match.span(rule.group)
                if start < end:
                    candidates.append((start, end, priority, rule.entity_type))

        # Prefer earlier spans, longer matches, then higher rule priority
        candidates.sort(
            key=lambda item: (item[0], -(item[1] - item[0]), item[2])
        )

        resolved: list[PiiMatch] = []
        last_end = -1
        for start, end, _, entity_type in candidates:
            if start < last_end:
                continue
            resolved.append(
                PiiMatch(
                    entity_type=entity_type,
                    start=start,
                    end=end,
                    placeholder=f"[{entity_type.value}]",
                    source="regex",
                )
            )
            last_end = end

        return resolved

    def redact(self, text: str) -> tuple[str, list[PiiMatch]]:
        """Replace detected PII spans with typed placeholders."""
        matches = self.find_matches(text)
        if not matches:
            return text, []

        chunks: list[str] = []
        cursor = 0
        for match in matches:
            chunks.append(text[cursor : match.start])
            chunks.append(match.placeholder)
            cursor = match.end
        chunks.append(text[cursor:])

        return "".join(chunks), matches
