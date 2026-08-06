from __future__ import annotations

import uuid
from abc import ABC, abstractmethod

from rag.config import CHUNK_OVERLAP, CHUNK_SIZE
from rag.models import Chunk, Document


class Chunker(ABC):
    """
    Base class for every chunking strategy.
    """

    chunk_size: int
    overlap: int

    @abstractmethod
    def chunk(self, document: Document) -> list[Chunk]:
        """
        Abstract method to be implemented by concrete chunking strategies.
        """
        ...


class CharacterChunker(Chunker):
    def __init__(
        self,
        chunk_size: int = CHUNK_SIZE,
        overlap: int = CHUNK_OVERLAP,
    ):
        if overlap >= chunk_size:
            raise ValueError("Overlap must be smaller than chunk_size.")

        self.chunk_size = chunk_size
        self.overlap = overlap

    def chunk(self, document: Document) -> list[Chunk]:
        chunks = []
        chunk_index = 0
        step = self.chunk_size - self.overlap

        for page in document.pages:
            text = page.text
            start = 0

            while start < len(text):
                end = start + self.chunk_size
                chunk_text = text[start:end].strip()

                if chunk_text:
                    chunks.append(
                        Chunk(
                            id=str(uuid.uuid4()),
                            filename=document.filename,
                            document_id=document.id,
                            text=chunk_text,
                            chunk_index=chunk_index,
                            page_number=page.number,
                        )
                    )
                    chunk_index += 1

                start += step

        return chunks


class RecursiveCharacterChunker(Chunker):
    def __init__(
        self,
        chunk_size: int = CHUNK_SIZE,
        overlap: int = CHUNK_OVERLAP,
        separators: list[str] | None = None,
    ):
        if chunk_size <= 0:
            raise ValueError("chunk_size must be greater than 0.")
        if overlap < 0:
            raise ValueError("overlap cannot be negative.")
        if overlap >= chunk_size:
            raise ValueError("overlap must be smaller than chunk_size.")

        self.chunk_size = chunk_size
        self.overlap = overlap
        self.separators = (
            separators if separators is not None else ["\n\n", "\n", ". ", " ", ""]
        )

        if not self.separators:
            raise ValueError("separators cannot be empty.")
        if self.separators[-1] != "":
            raise ValueError(
                "The final separator must be an empty string to guarantee character fallback."
            )

    def chunk(self, document: Document) -> list[Chunk]:
        chunks: list[Chunk] = []
        all_pieces: list[tuple[str, int]] = []

        # Step 1: Flatten all pages into a unified stream of structural pieces
        # Each piece is stored as a tuple: (piece_text, original_page_number)
        for page in document.pages:
            if not page.text:
                continue

            page_pieces = self._split_recursive(
                text=page.text, separators=self.separators
            )
            for piece in page_pieces:
                all_pieces.append((piece, page.number))

        # Step 2: Merge the global stream using structural-piece overlaps
        merged_chunks = self._merge_pieces(all_pieces)

        # Step 3: Map back to the final Chunk models with stable sequential indexing
        for chunk_index, (chunk_text, page_number) in enumerate(merged_chunks):
            normalized_text = chunk_text.strip()
            if not normalized_text:
                continue

            chunks.append(
                Chunk(
                    id=str(uuid.uuid4()),
                    filename=document.filename,
                    document_id=document.id,
                    text=normalized_text,
                    chunk_index=chunk_index,
                    page_number=page_number,
                )
            )

        return chunks

    def _split_recursive(self, text: str, separators: list[str]) -> list[str]:
        if not text:
            return []
        if len(text) <= self.chunk_size:
            return [text]

        separator_index = self._find_separator(text=text, separators=separators)
        separator = separators[separator_index]

        # Character fallback if no structural delimiters fit
        if separator == "":
            return [
                text[start : start + self.chunk_size]
                for start in range(0, len(text), self.chunk_size)
            ]

        remaining_separators = separators[separator_index + 1 :]
        raw_parts = text.split(separator)
        pieces: list[str] = []

        for index, part in enumerate(raw_parts):
            if index == len(raw_parts) - 1 and not part:
                continue

            if len(part) <= self.chunk_size:
                sub_pieces = [part] if part else []
            else:
                sub_pieces = self._split_recursive(part, remaining_separators)

            # Keep separator attached to the text piece it structuralizes
            if index < len(raw_parts) - 1:
                if (
                    sub_pieces
                    and len(sub_pieces[-1]) + len(separator) <= self.chunk_size
                ):
                    sub_pieces[-1] += separator
                else:
                    if len(separator) <= self.chunk_size:
                        sub_pieces.append(separator)
                    else:
                        sub_pieces.extend(
                            [
                                separator[i : i + self.chunk_size]
                                for i in range(0, len(separator), self.chunk_size)
                            ]
                        )

            pieces.extend(sub_pieces)

        return pieces

    def _find_separator(self, text: str, separators: list[str]) -> int:
        for index, separator in enumerate(separators):
            if separator == "" or separator in text:
                return index
        raise ValueError(
            "No usable separator found. Ensure list ends with empty string."
        )

    def _merge_pieces(self, pieces: list[tuple[str, int]]) -> list[tuple[str, int]]:
        if not pieces:
            return []

        chunks: list[tuple[str, int]] = []
        current_pieces: list[tuple[str, int]] = []
        current_len = 0

        for piece_text, page_num in pieces:
            if len(piece_text) > self.chunk_size:
                raise ValueError(f"Piece length {len(piece_text)} exceeds chunk_size.")

            if current_len + len(piece_text) <= self.chunk_size:
                current_pieces.append((piece_text, page_num))
                current_len += len(piece_text)
            else:
                # Flush the accumulated chunk text along with the starting page number
                if current_pieces:
                    chunk_text = "".join(p[0] for p in current_pieces)
                    chunk_start_page = current_pieces[0][1]
                    chunks.append((chunk_text, chunk_start_page))

                overlap_pieces = []
                overlap_len = 0

                if self.overlap > 0:
                    # Walk backward across entire structural blocks, not characters
                    for p in reversed(current_pieces):
                        if (
                            overlap_len + len(p[0]) <= self.overlap
                            or not overlap_pieces
                        ):
                            overlap_pieces.insert(0, p)
                            overlap_len += len(p[0])
                        else:
                            break

                    # Guardrail: Strip oldest overlap elements if new token pushes it over max size
                    while overlap_pieces and (
                        overlap_len + len(piece_text) > self.chunk_size
                    ):
                        removed = overlap_pieces.pop(0)
                        overlap_len -= len(removed[0])

                current_pieces = overlap_pieces + [(piece_text, page_num)]
                current_len = sum(len(p[0]) for p in current_pieces)

        if current_pieces:
            chunk_text = "".join(p[0] for p in current_pieces)
            chunk_start_page = current_pieces[0][1]
            chunks.append((chunk_text, chunk_start_page))

        return chunks
