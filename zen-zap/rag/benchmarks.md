# Benchmark Results

All benchmarks were run on a set of questions prepared in `evaluations/questions.json`. The context files are in `evaluations/corpus/` : `RFC 768.pdf`, `rfc793.txt`, `rfc9000.txt`.

The tests are conducted on a tiny corpus of RFCs, so don't take them for face value.

**Review of metrics before we start:**
- Recall@K: The percentage of questions where the exact expected ground-truth document was successfully caught within the top K retrieved chunks.
- Mean Reciprocal Rank (MRR): How close to the absolute top spot is the correct document?
- Average Latency: The average execution time taken in milliseconds (ms) to run the full retrieval algorithm per question.

## FAISS Retrieval Benchmarks:

```text
╭─────────────────────────────────────────────────────────╮
│                                                         │
│               BENCHMARK METRICS SUMMARY                 │
│     Metric Description                        Value     │
│     Total Evaluated Questions                    30     │
│     ---                                         ---     │
│     Recall @ 1                                0.900     │
│     Recall @ 3                                0.933     │
│     Recall @ 5                                0.933     │
│     Mean Reciprocal Rank (MRR)                0.917     │
│     ---                                         ---     │
│     Average Latency                        34. 84 ms    │
│                                                         │
╰─────────────────────────────────────────────────────────╯
```

This was with embedding cache enabled with a BAAI/bge-small-en-v1.5 embedding model and FAISS retriever.

## BM25 Retrieval Benchmarks:

```text
╭─────────────────────────────────────────────────────────╮
│                                                         │
│        ======= BENCHMARK METRICS SUMMARY =======        │
│     Metric Description                        Value     │
│     Total Evaluated Questions                    30     │
│     ---                                         ---     │
│     Recall @ 1                                0.900     │
│     Recall @ 3                                1.000     │
│     Recall @ 5                                1.000     │
│     Mean Reciprocal Rank (MRR)                0.950     │
│     ---                                         ---     │
│     Average Latency                        37.82 ms     │
│                                                         │
╰─────────────────────────────────────────────────────────╯
```

The issue with this one is: 

`001  │ What transport protocol does RFC 768 specify?... │ RFC 768.pdf          │ Rank 2         │   63.7 ms`

Let's try hybrid and see if we can get the rank of this one to 1.

## Hybrid Retrieval Benchmarks:

```text
╭─────────────────────────────────────────────────────────╮
│                                                         │
│        ======= BENCHMARK METRICS SUMMARY =======        │
│     Metric Description                        Value     │
│     Total Evaluated Questions                    30     │
│     ---                                         ---     │
│     Recall @ 1                                0.867     │
│     Recall @ 3                                1.000     │
│     Recall @ 5                                1.000     │
│     Mean Reciprocal Rank (MRR)                0.933     │
│     ---                                         ---     │
│     Average Latency                        45.45 ms     │
│                                                         │
╰─────────────────────────────────────────────────────────╯
```

> Well, BM25 is the current winner. This maybe because the current corpus is too small.

Run the benchmarks at commit 201d607 to get the full results at this stage.

---

Trying with **Recursive Character Chunker** from here on. Till now it was a character-level chunker.

---

### FAISS Retriever

```text
╭─────────────────────────────────────────────────────────╮
│                                                         │
│        ======= BENCHMARK METRICS SUMMARY =======        │
│     Metric Description                        Value     │
│     Total Evaluated Questions                    30     │
│     ---                                         ---     │
│     Recall @ 1                                0.867     │
│     Recall @ 3                                0.967     │
│     Recall @ 5                                0.967     │
│     Mean Reciprocal Rank (MRR)                0.911     │
│     ---                                         ---     │
│     Average Latency                        34.57 ms     │
│                                                         │
╰─────────────────────────────────────────────────────────╯
```

### BM25 Retriever

```text
╭─────────────────────────────────────────────────────────╮
│                                                         │
│        ======= BENCHMARK METRICS SUMMARY =======        │
│     Metric Description                        Value     │
│     Total Evaluated Questions                    30     │
│     ---                                         ---     │
│     Recall @ 1                                0.900     │
│     Recall @ 3                                1.000     │
│     Recall @ 5                                1.000     │
│     Mean Reciprocal Rank (MRR)                0.950     │
│     ---                                         ---     │
│     Average Latency                        36.41 ms     │
│                                                         │
╰─────────────────────────────────────────────────────────╯
```

### Hybrid Retriever

```text
╭─────────────────────────────────────────────────────────╮
│                                                         │
│        ======= BENCHMARK METRICS SUMMARY =======        │
│     Metric Description                        Value     │
│     Total Evaluated Questions                    30     │
│     ---                                         ---     │
│     Recall @ 1                                0.933     │
│     Recall @ 3                                1.000     │
│     Recall @ 5                                1.000     │
│     Mean Reciprocal Rank (MRR)                0.961     │
│     ---                                         ---     │
│     Average Latency                        37.11 ms     │
│                                                         │
╰─────────────────────────────────────────────────────────╯
```

Recursive chunking significantly improved Hybrid RRF, left BM25 effectively unchanged, and slightly degraded FAISS.

Hybrid is finally the best retriever. (now)

BM25 retrieval was relatively insensitive to the chunking strategy on the current benchmark, 
whereas dense and hybrid retrieval were more sensitive to boundary changes.

### Benchmark Metrics Comparison Summary

*Total Evaluated Questions: 30*

| Chunking Strategy | Retriever Configuration | Recall @ 1 | Recall @ 3 | Recall @ 5 | MRR | Avg Latency |
| --- | --- | --- | --- | --- | --- | --- |
| **Character-level** | FAISS | 0.900 | 0.933 | 0.933 | 0.917 | 34.84 ms |
| *(Standard Chunker)* | BM25 | 0.900 | 1.000 | 1.000 | 0.950 | 37.82 ms |
|  | Hybrid | 0.867 | 1.000 | 1.000 | 0.933 | 45.45 ms |
| --- | --- | --- | --- | --- | --- | --- |
| **Recursive Character** | FAISS | 0.867 | 0.967 | 0.967 | 0.911 | 34.57 ms |
| *(Structural Chunker)* | BM25 | 0.900 | 1.000 | 1.000 | 0.950 | 36.41 ms |
|  | **Hybrid** | **0.933** | **1.000** | **1.000** | **0.961** | **37.11 ms** |
