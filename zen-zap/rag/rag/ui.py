from __future__ import annotations

import time
from pathlib import Path

import gradio as gr

from rag.factory import create_pipeline

# Initialize the shared RAG pipeline instance
pipeline = create_pipeline()

MAX_CHUNKS = 20


def index_documents(files):
    if not files:
        return (
            "Please upload at least one document.",
            gr.update(value="0"),
            gr.update(value="0"),
        )

    paths = [Path(file.name) for file in files]

    # Run the ingestion pipeline
    pipeline.index_documents(paths)

    # Introspect vector index to get structural stats dynamically if exposed
    num_docs = len(paths)
    num_chunks = "Unknown"

    for attr in ["vector_store", "index", "_index", "retriever"]:
        if hasattr(pipeline, attr):
            idx_obj = getattr(pipeline, attr)
            # Check deep nested retrievers inside Hybrid setup if applicable
            if hasattr(idx_obj, "faiss") and hasattr(
                getattr(idx_obj, "faiss"), "index"
            ):
                faiss_internal = getattr(getattr(idx_obj, "faiss"), "index")
                if faiss_internal and hasattr(faiss_internal, "ntotal"):
                    num_chunks = str(faiss_internal.ntotal)
                    break
            if hasattr(idx_obj, "ntotal"):  # FAISS internal size attribute
                num_chunks = str(idx_obj.ntotal)
                break
            elif hasattr(idx_obj, "__len__"):
                num_chunks = str(len(idx_obj))
                break

    return (
        f"Successfully indexed {num_docs} document(s).",
        gr.update(value=str(num_chunks)),
        gr.update(value=str(num_docs)),
    )


def ask_question(
    question, top_k, show_chunks, show_scores, show_citations, show_prompt
):
    if not question.strip():
        # Return empty values for all panels if input query is empty
        return (
            ["", ""]
            + ["0.00 ms", "0", "N/A", "Hybrid RRF + Reranker"]
            + [""]
            + [gr.Accordion(visible=False) for _ in range(MAX_CHUNKS)] * 3
        )

    # 1. Measure Multi-Stage Retrieval & Reranking Step Latency
    start_retrieval = time.perf_counter()
    try:
        retrieved = pipeline.retrieve(question, top_k=int(top_k))
    except TypeError:
        retrieved = pipeline.retrieve(question)
    retrieval_latency = (time.perf_counter() - start_retrieval) * 1000

    # 2. Measure Generation Stage
    answer = pipeline.generate(question, retrieved)

    # 3. Parse Citations
    citations_list = []
    if hasattr(answer, "citations") and answer.citations:
        for citation in answer.citations:
            citations_list.append(
                f"File: {citation.filename} | Page {getattr(citation, 'page_number', 'N/A')}"
            )
    citations_output = (
        "\n".join(citations_list)
        if citations_list
        else "No explicit citations returned."
    )

    # 4. Introspect Model Architecture Information
    embedding_model_name = "SentenceTransformer"
    for attr in ["model", "encoder", "embedding_model", "embedder"]:
        if hasattr(pipeline, attr):
            model_obj = getattr(pipeline, attr)
            if hasattr(model_obj, "model_name"):
                embedding_model_name = getattr(model_obj, "model_name")
                break
            elif hasattr(model_obj, "get_parameter"):
                embedding_model_name = getattr(
                    model_obj, "config_class", model_obj.__class__.__name__
                )

    # 5. Extract or Simulate Raw Payload Prompt Sent to LLM
    raw_prompt = getattr(answer, "raw_prompt", None)
    if not raw_prompt:
        context_payloads = []
        for c in retrieved:
            chunk_data = getattr(c, "chunk", c)
            text_content = getattr(
                chunk_data, "text", getattr(chunk_data, "content", "N/A")
            )
            context_payloads.append(text_content)

        raw_prompt = (
            "[System Prompt Instruction Template]\n"
            "Use the following pieces of context to answer the question at the end.\n\n"
            "[Context Payload]:\n"
            + "\n---\n".join(context_payloads)
            + f"\n\n[User Query]:\n{question}"
        )

    # 6. Prepare Top-K Accordions updates with absolute multi-stage ranking metrics
    accordion_updates = []

    for i in range(MAX_CHUNKS):
        if i < len(retrieved) and show_chunks:
            item = retrieved[i]
            chunk_node = getattr(item, "chunk", item)

            # Safely capture metric states and fallback defaults
            orig_rank = getattr(item, "retrieval_rank", "N/A")
            ret_score = getattr(item, "retrieval_score", 0.0)
            rr_score = getattr(item, "rerank_score", 0.0)
            score = getattr(item, "final_score", "N/A")

            # String format execution safeguards
            ret_score_str = (
                f"{ret_score:.4f}"
                if isinstance(ret_score, (int, float))
                else str(ret_score)
            )
            rr_score_str = (
                f"{rr_score:.4f}"
                if isinstance(rr_score, (int, float))
                else str(rr_score)
            )
            score_str = (
                f"{score:.4f}" if isinstance(score, (int, float)) else str(score)
            )

            filename = getattr(chunk_node, "filename", "Unknown File")
            page = getattr(chunk_node, "page_number", "N/A")
            chunk_idx = getattr(chunk_node, "chunk_index", str(i))
            text_content = getattr(
                chunk_node, "text", getattr(chunk_node, "content", "Empty text body")
            )

            # Informative structural accordion labels
            score_label = (
                f" [RRF: {ret_score_str} → Cross-Encoder: {rr_score_str}]"
                if show_scores
                else ""
            )
            label = f"Final Rank {i + 1} (Orig Hybrid Rank: {orig_rank}){score_label} --- {filename}"

            accordion_updates.append(
                gr.Accordion(label=label, open=i == 0, visible=True)
            )

            # Unified diagnostic matrix layout
            meta_md = (
                f"### 📊 Multi-Stage Pipeline Diagnostics\n"
                f"**Final Rank:** `{i + 1}` │ **Original Hybrid Rank:** `{orig_rank}`\n\n"
                f"**Retrieval Score (RRF Fused):** `{ret_score_str}` │ **Rerank Score (Cross-Encoder Logit):** `{rr_score_str}`\n\n"
                f"**Ultimate Final Score:** `{score_str}`\n\n"
                f"--- \n"
                f"**File Target:** {filename} (Page {page}) │ **Local Chunk Identifier:** `{chunk_idx}`"
            )
            accordion_updates.append(gr.update(value=meta_md))
            accordion_updates.append(gr.update(value=text_content))
        else:
            accordion_updates.append(gr.Accordion(visible=False))
            accordion_updates.append(gr.update(value=""))
            accordion_updates.append(gr.update(value=""))

    output_payload = [
        answer.answer if hasattr(answer, "answer") else str(answer),
        (
            citations_output
            if show_citations
            else "Citations display disabled in options."
        ),
        f"{retrieval_latency:.2f} ms",
        str(len(retrieved)),
        str(embedding_model_name),
        "Hybrid RRF + Cross-Encoder",
        (
            raw_prompt
            if show_prompt
            else "Prompt inspection hidden via Debug Option checkbox."
        ),
    ] + accordion_updates

    return output_payload


def create_app() -> gr.Blocks:
    custom_css = """
    .gradio-container { font-family: monospace !important; }
    .stat-box { background: rgba(0,0,0,0.05); padding: 10px; border-radius: 4px; border: 1px solid rgba(0,0,0,0.1); }
    .dark .stat-box { background: rgba(255,255,255,0.05); border: 1px solid rgba(255,255,255,0.1); }
    """

    with gr.Blocks(title="RAG Engine", css=custom_css, theme="default") as demo:
        gr.Markdown("# Reggie: Educational Multi-Stage RAG Dashboard")

        with gr.Tab("Index Documents Container"):
            gr.Markdown("### Ingest files directly into the active Vector Space Index")
            with gr.Row():
                with gr.Column(scale=3):
                    file_upload = gr.File(
                        file_count="multiple", label="Payload Source Upload"
                    )
                    index_button = gr.Button(
                        "Execute Vector Store Ingestion Pipeline", variant="primary"
                    )
                with gr.Column(scale=2):
                    status = gr.Textbox(
                        label="Ingestion Engine Status Log", interactive=False
                    )
                    with gr.Row():
                        stat_chunks = gr.Textbox(
                            label="Total Tracked Chunks (ntotal)",
                            value="0",
                            interactive=False,
                        )
                        stat_docs = gr.Textbox(
                            label="Total Tracked Source Files",
                            value="0",
                            interactive=False,
                        )

            index_button.click(
                fn=index_documents,
                inputs=file_upload,
                outputs=[status, stat_chunks, stat_docs],
            )

        with gr.Tab("RAG Diagnostic Engine"):
            with gr.Row():
                # SIDEBAR DEVELOPER CONTROLS PANEL
                with gr.Column(scale=1, min_width=280):
                    gr.Markdown("### Debugging Configurations")
                    with gr.Group(elem_classes="stat-box"):
                        top_k_slider = gr.Slider(
                            minimum=1,
                            maximum=20,
                            value=8,
                            step=1,
                            label="Top-K Document Extraction Limit",
                        )
                        gr.Markdown("---")
                        show_chunks_cb = gr.Checkbox(
                            label="Render Retrieved Chunks", value=True
                        )
                        show_scores_cb = gr.Checkbox(
                            label="Display Pipeline Scoring Matrix", value=True
                        )
                        show_citations_cb = gr.Checkbox(
                            label="Display Citations Engine Panel", value=True
                        )
                        show_prompt_cb = gr.Checkbox(
                            label="Extract Raw LLM Context Payload Prompt", value=True
                        )

                    gr.Markdown("### Live Pipeline Statistics")
                    with gr.Group(elem_classes="stat-box"):
                        latency_val = gr.Label(
                            value="0.00 ms", label="Retrieval + Rerank Latency"
                        )
                        chunks_val = gr.Label(value="0", label="Retrieved Chunks Count")
                        embed_val = gr.Label(
                            value="HF/SentenceTransformer",
                            label="Active Embedding Model",
                        )
                        retriever_val = gr.Label(
                            value="Hybrid RRF + Cross-Encoder",
                            label="Active Pipeline Strategy",
                        )

                # MAIN WORKSPACE DIAGNOSTICS VIEW
                with gr.Column(scale=3):
                    with gr.Row():
                        question_input = gr.Textbox(
                            label="System Evaluation Question Input",
                            lines=2,
                            placeholder="Type your validation question here...",
                            scale=4,
                        )
                        ask_button = gr.Button(
                            "Trigger RAG Process Loop", variant="primary", scale=1
                        )

                    with gr.Row():
                        with gr.Column(scale=3):
                            answer_output = gr.Textbox(
                                label="LLM Synthesis Target Answer",
                                lines=10,
                                interactive=False,
                            )
                        with gr.Column(scale=2):
                            citations_output = gr.Textbox(
                                label="Engine Sourced Citations",
                                lines=10,
                                interactive=False,
                            )

                    # PROMPT ENGINE VIEWER
                    with gr.Accordion(
                        "Prompts & Context Matrix Assembly Payload Viewer", open=False
                    ):
                        prompt_output = gr.Textbox(
                            label="Raw Fully Formed Target Prompt Sent to LLM Context Window",
                            lines=12,
                            interactive=False,
                        )

                    # CHUNKS ACCORDION STACK LAYOUT MATRIX
                    gr.Markdown("### Ordered Multi-Stage Diagnostic Node Stack")

                    chunk_containers = []
                    chunk_metadatas = []
                    chunk_texts = []

                    # Pre-render structures statically inside the dashboard block
                    for i in range(MAX_CHUNKS):
                        with gr.Accordion(
                            label=f"Rank {i + 1}", open=False, visible=False
                        ) as acc:
                            meta_text = gr.Markdown(value="")
                            txt_box = gr.Textbox(
                                label="Isolated Chunk Raw Text Character Content",
                                lines=4,
                                interactive=False,
                            )

                            chunk_containers.append(acc)
                            chunk_metadatas.append(meta_text)
                            chunk_texts.append(txt_box)

            # Flatten output matrix list mappings for complete sequential linkage block matching
            packed_ui_outputs = [
                answer_output,
                citations_output,
                latency_val,
                chunks_val,
                embed_val,
                retriever_val,
                prompt_output,
            ]

            for acc, meta, txt in zip(chunk_containers, chunk_metadatas, chunk_texts):
                packed_ui_outputs.extend([acc, meta, txt])

            ask_button.click(
                fn=ask_question,
                inputs=[
                    question_input,
                    top_k_slider,
                    show_chunks_cb,
                    show_scores_cb,
                    show_citations_cb,
                    show_prompt_cb,
                ],
                outputs=packed_ui_outputs,
            )

    return demo
