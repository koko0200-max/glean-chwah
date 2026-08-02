"""TextSplitter — intelligent document chunking.

Supports three strategies:
1. heading — split by markdown headings (preserves document structure)
2. semantic — split by sentence boundaries with size control
3. delimiter — split by custom separators
"""

from __future__ import annotations

import logging
import re
import uuid
from typing import Any

from gleanchwah.rag.types import Chunk, SplitOptions

logger = logging.getLogger(__name__)


class TextSplitter:
    """Intelligent text chunking engine."""

    def __init__(self, options: SplitOptions | None = None) -> None:
        self.options = options or SplitOptions()

    def split(self, text: str, metadata: dict[str, Any] | None = None) -> list[Chunk]:
        """Split text into chunks using configured strategy."""
        if self.options.split_by == "heading":
            chunks = self._split_by_headings(text)
        elif self.options.split_by == "semantic":
            chunks = self._split_semantic(text)
        else:
            chunks = self._split_by_delimiter(text)

        # Apply metadata & trim
        meta = metadata or {}
        result: list[Chunk] = []
        for i, chunk_text in enumerate(chunks):
            if len(chunk_text.strip()) < 10:
                continue
            result.append(
                Chunk(
                    id=f"chk_{uuid.uuid4().hex[:12]}",
                    text=chunk_text.strip(),
                    metadata={
                        **meta,
                        "chunk_index": i,
                        "chunk_total": len(chunks),
                        "char_count": len(chunk_text.strip()),
                    },
                )
            )
            if len(result) >= self.options.max_chunks:
                break

        return result

    def _split_by_headings(self, text: str) -> list[str]:
        """Split by markdown headings."""
        # Pattern matches # through ###### headings
        heading_pattern = re.compile(r"^(#{1,6})\s+(.+)$", re.MULTILINE)
        sections: list[str] = []
        current_start = 0
        prev_heading_end = 0

        for match in heading_pattern.finditer(text):
            if current_start > 0:
                # Emit section from previous heading to this heading
                section = text[prev_heading_end : match.start()].strip()
                if section:
                    sections.append(section)

            current_start = match.start()
            prev_heading_end = match.end()

        # Last section
        if prev_heading_end < len(text):
            remaining = text[prev_heading_end:].strip()
            if remaining:
                sections.append(remaining)

        # If no headings found, fall back to paragraph split
        if not sections:
            sections = self._split_by_paragraphs(text)

        # Merge small sections
        merged = self._merge_small_chunks(sections)
        return merged or sections

    def _split_by_paragraphs(self, text: str) -> list[str]:
        """Split by paragraphs."""
        paragraphs = re.split(r"\n\s*\n", text)
        return [p.strip() for p in paragraphs if p.strip()]

    def _split_semantic(self, text: str) -> list[str]:
        """Split by sentence boundaries, respecting chunk size."""
        # Chinese + English sentence endings
        sentences = re.split(
            r"(?<=[。！？.!?\n])\s*",
            text,
        )
        sentences = [s.strip() for s in sentences if s.strip()]

        chunks: list[str] = []
        current = ""
        for sent in sentences:
            if len(current) + len(sent) <= self.options.chunk_size:
                current += sent
            else:
                if current:
                    chunks.append(current)
                current = sent
        if current:
            chunks.append(current)

        return chunks

    def _split_by_delimiter(self, text: str) -> list[str]:
        """Split by custom delimiters."""
        separators = self.options.separators
        chunks = [text]

        for sep in separators:
            new_chunks = []
            for chunk in chunks:
                if len(chunk) > self.options.chunk_size:
                    parts = chunk.split(sep)
                    new_chunks.extend(parts)
                else:
                    new_chunks.append(chunk)
            chunks = new_chunks

        # Merge small pieces
        merged = self._merge_small_chunks(chunks)
        return merged or chunks

    def _merge_small_chunks(self, chunks: list[str]) -> list[str]:
        """Merge chunks smaller than half the target size."""
        if not chunks:
            return chunks

        merged: list[str] = []
        buffer = ""
        min_size = self.options.chunk_size // 2

        for chunk in chunks:
            if not buffer:
                buffer = chunk
            elif len(buffer) + len(chunk) <= self.options.chunk_size:
                buffer += "\n" + chunk
            else:
                if len(buffer) >= min_size or not merged:
                    merged.append(buffer)
                else:
                    # Merge with previous
                    merged[-1] += "\n" + buffer
                buffer = chunk

        if buffer:
            if merged and len(buffer) < min_size:
                merged[-1] += "\n" + buffer
            else:
                merged.append(buffer)

        return merged

    def split_by_headings_with_content(
        self,
        text: str,
        metadata: dict[str, Any] | None = None,
    ) -> list[Chunk]:
        """Split maintaining heading hierarchy."""
        lines = text.split("\n")
        chunks: list[Chunk] = []
        current_heading = ""
        current_text = ""
        meta = metadata or {}

        for line in lines:
            heading_match = re.match(r"^(#{1,6})\s+(.+)$", line)
            if heading_match:
                if current_text.strip():
                    chunks.append(
                        Chunk(
                            id=f"chk_{uuid.uuid4().hex[:12]}",
                            text=f"{current_heading}\n{current_text}".strip(),
                            metadata={**meta, "heading": current_heading.strip("# ")},
                        )
                    )
                current_heading = line
                current_text = ""
            else:
                current_text += line + "\n"

        if current_text.strip():
            chunks.append(
                Chunk(
                    id=f"chk_{uuid.uuid4().hex[:12]}",
                    text=f"{current_heading}\n{current_text}".strip(),
                    metadata={**meta, "heading": current_heading.strip("# ")},
                )
            )

        return chunks
