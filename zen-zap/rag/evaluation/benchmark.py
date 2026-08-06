from __future__ import annotations

import json
import time
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.progress import (
    BarColumn,
    Progress,
    SpinnerColumn,
    TaskProgressColumn,
    TextColumn,
)
from rich.table import Table

from evaluation.metrics import (
    average_latency,
    mean_reciprocal_rank,
    recall_at_k,
)
from evaluation.models import (
    EvaluationQuestion,
    EvaluationResult,
)
from rag.factory import create_pipeline

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CORPUS_DIR = PROJECT_ROOT / "evaluation" / "corpus"
QUESTIONS_FILE = PROJECT_ROOT / "evaluation" / "questions.json"

console = Console()


def load_questions() -> list[EvaluationQuestion]:
    with open(QUESTIONS_FILE, "r") as f:
        data = json.load(f)
    return [EvaluationQuestion(**item) for item in data]


def main():
    console.print(
        Panel.fit(
            "[bold cyan]RAG Multi-Stage Retrieval Benchmark Suite[/bold cyan]",
            border_style="cyan",
        )
    )

    pipeline = create_pipeline()
    documents = sorted(CORPUS_DIR.iterdir())

    console.print("[bold yellow]Indexing documents into vector store...[/bold yellow]")
    pipeline.index_documents(documents)
    console.print(
        f"[bold green]✓[/bold green] Successfully indexed [bold white]{len(documents)}[/bold white] documents.\n"
    )

    questions = load_questions()
    results = []

    # Reranking analysis counters
    top1_overrides = 0
    total_valid_questions = 0

    # Clean text-based structural layout with dedicated multi-stage rank tracking
    console.print("[bold magenta]Live Multi-Stage Retrieval Feed[/bold magenta]")
    console.print("═" * 120)
    console.print(
        f"{'ID':<5}│ {'Question Summary':<40} │ {'Expected Document':<18} │ {'Hybrid Rank':<13} │ {'Final Rank':<12} │ {'Latency':<10}"
    )
    console.print("─" * 120)

    # Tracking evaluation progress smoothly
    with Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(bar_width=40, finished_style="green"),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("[cyan]Evaluating questions...", total=len(questions))

        for question in questions:
            start = time.perf_counter()

            # Retrieve top chunks (Reranker will have sorted these based on final_score)
            retrieved_chunks = pipeline.retrieve(
                question.question,
                top_k=8,
            )

            latency_ms = (time.perf_counter() - start) * 1000

            # 1. Reconstruct what Hybrid originally thought was the absolute #1 Document
            # We look for the chunk with retrieval_rank == 1 in the pool if visible
            hybrid_top_doc = None
            for chunk in retrieved_chunks:
                if getattr(chunk, "retrieval_rank", None) == 1:
                    hybrid_top_doc = chunk.chunk.filename
                    break

            # 2. Map final unique documents in post-reranked order
            retrieved_documents = []
            seen = set()

            for chunk in retrieved_chunks:
                filename = chunk.chunk.filename
                if filename not in seen:
                    seen.add(filename)
                    retrieved_documents.append(filename)

            results.append(
                EvaluationResult(
                    question_id=question.id,
                    expected_document=question.document,
                    retrieved_documents=retrieved_documents,
                    latency_ms=latency_ms,
                )
            )

            # 3. Trace exactly where the target document sat before vs after Reranking
            # Find the best original rank assigned to any chunk belonging to the expected doc
            orig_ranks: list[int] = []
            for chunk in retrieved_chunks:
                if chunk.chunk.filename == question.document:
                    r = chunk.retrieval_rank
                    if r is not None:
                        orig_ranks.append(r)

            best_orig_rank = min(orig_ranks) if orig_ranks else None

            # Track final doc placement feedback
            if question.document in retrieved_documents:
                final_rank = retrieved_documents.index(question.document) + 1
                rank_feedback = f"[bold green]Rank {final_rank:<7}[/bold green]"
                orig_feedback = (
                    f"[yellow]Rank {best_orig_rank:<7}[/yellow]"
                    if best_orig_rank
                    else "[dim]Pool High[/dim]"
                )
            else:
                rank_feedback = "[bold red]Missed (404)[/bold red]"
                orig_feedback = "[bold red]Missed     [/bold red]"

            # 4. Check for Top-1 Overrides (Did CE fix/change the #1 prediction?)
            if retrieved_documents and hybrid_top_doc:
                total_valid_questions += 1
                if retrieved_documents[0] != hybrid_top_doc:
                    top1_overrides += 1

            # Clean visually aligned logs printed safely above the live progress bar
            progress.console.print(
                f"[dim]{question.id:03d}[/dim]  │ "
                f"[white]{question.question[:40]:<40}...[/white] │ "
                f"[blue]{question.document[:18]:<18}[/blue] │ "
                f"{orig_feedback} │ "
                f"{rank_feedback} │ "
                f"[yellow]{latency_ms:>6.1f} ms[/yellow]"
            )

            progress.advance(task)

    console.print("═" * 120 + "\n")

    # Compute override metrics safely
    override_rate = (
        (top1_overrides / total_valid_questions) if total_valid_questions > 0 else 0.0
    )

    # Final Dashboard Summary Card
    summary_table = Table(
        title="======= BENCHMARK METRICS SUMMARY =======",
        title_style="bold underline reverse green",
        title_justify="center",
        show_header=True,
        header_style="bold white on blue",
        box=None,
    )

    summary_table.add_column("Metric Description", style="cyan", width=35)
    summary_table.add_column("Value", justify="right", style="bold green", width=15)

    summary_table.add_row("Total Evaluated Questions", f"{len(results)}")
    summary_table.add_row("---", "---")
    summary_table.add_row("Recall @ 1", f"{recall_at_k(results, 1):.3f}")
    summary_table.add_row("Recall @ 3", f"{recall_at_k(results, 3):.3f}")
    summary_table.add_row("Recall @ 5", f"{recall_at_k(results, 5):.3f}")
    summary_table.add_row(
        "Mean Reciprocal Rank (MRR)", f"{mean_reciprocal_rank(results):.3f}"
    )
    summary_table.add_row("---", "---")
    summary_table.add_row(
        "Cross-Encoder Top-1 Override Rate", f"{override_rate * 100:.1f}%"
    )
    summary_table.add_row(
        "Average Latency (Rerank Inc.)", f"{average_latency(results):.2f} ms"
    )

    console.print(
        Panel(summary_table, expand=False, border_style="green", padding=(1, 4))
    )


if __name__ == "__main__":
    main()
