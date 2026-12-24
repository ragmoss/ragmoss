"""Recursive structural chunking.

Hierarchy: headings -> paragraphs -> sentences -> hard character split
(last resort, only for a piece that overflows after all structural
levels). Heading context is prepended to the *embedded* text, while
the stored text stays clean.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_SENTENCE_RE = re.compile(r"(?<=[.!?…])\s+")


@dataclass(frozen=True)
class Chunk:
    """Chunk."""

    text: str
    heading_path: tuple[str, ...] = field(default_factory=tuple)
    page: int | None = None

    @property
    def embed_text(self) -> str:
        """Embed Text."""
        if self.heading_path:
            return f"# {' > '.join(self.heading_path)}\n{self.text}"
        return self.text


def _split_by_heading(text: str) -> list[tuple[tuple[str, ...], str]]:
    """Split into (heading_path, body) sections, tracking the heading stack."""
    sections: list[tuple[tuple[str, ...], str]] = []
    stack: list[tuple[int, str]] = []
    current_lines: list[str] = []

    def flush() -> None:
        """Flush."""
        body = "\n".join(current_lines).strip()
        if body:
            sections.append((tuple(title for _, title in stack), body))

    for line in text.splitlines():
        match = _HEADING_RE.match(line)
        if match:
            flush()
            current_lines = []
            level = len(match.group(1))
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, match.group(2).strip()))
        else:
            current_lines.append(line)
    flush()
    return sections


def _hard_split(text: str, max_chars: int, overlap: int) -> list[str]:
    """Hard Split."""
    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        # Prefer a word boundary when the cut lands mid-word.
        if end < len(text) and not text[end].isspace():
            boundary = text.rfind(" ", start, end)
            if boundary > start:
                end = boundary + 1
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
    return pieces


def _split_sentences(text: str, max_chars: int, overlap: int) -> list[str]:
    """Accumulate sentences into chunks; hard-split over-long sentences."""
    chunks: list[str] = []
    current = ""
    for sentence in _SENTENCE_RE.split(text):
        sentence = sentence.strip()
        if not sentence:
            continue
        candidate = f"{current} {sentence}".strip() if current else sentence
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = ""
        if len(sentence) > max_chars:
            chunks.extend(_hard_split(sentence, max_chars, overlap))
        else:
            current = sentence
    if current:
        chunks.append(current)
    return chunks


def _split_paragraphs(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split Paragraphs."""
    chunks: list[str] = []
    current = ""
    for paragraph in re.split(r"\n\s*\n", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        candidate = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if len(candidate) <= max_chars:
            current = candidate
            continue
        if current:
            chunks.append(current)
            current = ""
        if len(paragraph) > max_chars:
            chunks.extend(_split_sentences(paragraph, max_chars, overlap))
        else:
            current = paragraph
    if current:
        chunks.append(current)
    return chunks


def chunk_text(text: str, *, chunk_chars: int = 800, overlap_chars: int = 120) -> list[Chunk]:
    """Split *text* into chunks, keeping headings as context, not content."""
    if chunk_chars <= 0:
        raise ValueError("chunk_chars must be positive")
    if overlap_chars >= chunk_chars:
        raise ValueError("overlap_chars must be smaller than chunk_chars")
    chunks: list[Chunk] = []
    for heading_path, body in _split_by_heading(text):
        for piece in _split_paragraphs(body, chunk_chars, overlap_chars):
            chunks.append(Chunk(text=piece, heading_path=heading_path))
    return chunks
