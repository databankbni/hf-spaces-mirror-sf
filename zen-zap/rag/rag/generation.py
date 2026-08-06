from __future__ import annotations

from rag.config import SYSTEM_PROMPT
from rag.llm import LLMProvider
from rag.models import (
    Answer,
    Citation,
    GenerationRequest,
    RetrievedChunk,
)


class Generator:
    """
    Responsible for constructing prompts and generating
    grounded answers from retrieved chunks.
    """

    def __init__(
        self,
        llm_provider: LLMProvider,
    ):
        self.llm = llm_provider

    def generate(
        self,
        question: str,
        retrieved_chunks: list[RetrievedChunk],
    ) -> Answer:

        context = self._build_context(retrieved_chunks)

        prompt = self._build_prompt(
            question,
            context,
        )

        request = GenerationRequest(
            system_prompt=SYSTEM_PROMPT,
            user_prompt=prompt,
        )

        response = self.llm.generate(request)

        citations = self._extract_citations(
            retrieved_chunks,
        )

        return Answer(
            question=question,
            answer=response,
            retrieved_chunks=retrieved_chunks,
            citations=citations,
        )

    def _build_context(
        self,
        retrieved_chunks: list[RetrievedChunk],
    ) -> str:

        sections = []

        for chunk in retrieved_chunks:
            page = (
                chunk.chunk.page_number
                if chunk.chunk.page_number is not None
                else "Unknown"
            )

            sections.append(f"[Page {page}]\n{chunk.chunk.text}")

        return "\n\n".join(sections)

    def _build_prompt(
        self,
        question: str,
        context: str,
    ) -> str:

        return f"""
Context:

{context}

Question:

{question}

Answer the question ONLY using the supplied context.

If the answer cannot be determined from the context,
say that you do not have sufficient information.

Cite the page numbers whenever appropriate.
""".strip()

    def _extract_citations(
        self,
        retrieved_chunks: list[RetrievedChunk],
    ) -> list[Citation]:

        citations = []

        seen = set()

        for chunk in retrieved_chunks:
            citation = Citation(
                filename=chunk.chunk.filename,
                page_number=chunk.chunk.page_number,
                section=chunk.chunk.section,
                chunk_id=chunk.chunk.id,
                doc_id=chunk.chunk.document_id,
            )

            key = (
                citation.filename,
                citation.page_number,
                citation.section,
                citation.chunk_id,
                citation.doc_id,
            )

            if key not in seen:
                seen.add(key)
                citations.append(citation)

        return citations
