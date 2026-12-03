"""Quality baseline: 4-bit TurboVec vs float32 exact reference.

Measures (no invented targets; document measured results):
  recall@3, top-3 overlap, ranking consistency (top-1 match rate),
  query latency, index build time, peak memory (tracemalloc).

Run:  .venv/bin/python scripts/benchmark_recall.py
"""

from __future__ import annotations

import statistics
import time
import tracemalloc

import numpy as np
from turbovec import IdMapIndex

DIM = 384
N_DOCS = 1000
N_QUERIES = 200
K = 3
SEED = 42


def normalized(rng: np.random.Generator, n: int, dim: int) -> np.ndarray:
    v = rng.normal(size=(n, dim)).astype(np.float32)
    v /= np.linalg.norm(v, axis=1, keepdims=True)
    return v


def reference_topk(docs: np.ndarray, queries: np.ndarray, k: int) -> list[list[int]]:
    """Exact float32 inner-product ranking (docs are unit-normalized)."""
    sims = queries @ docs.T  # (n_queries, n_docs) exact float32
    order = np.argsort(-sims, axis=1, kind="stable")
    return [row[:k].tolist() for row in order]


def main() -> None:
    rng = np.random.default_rng(SEED)
    docs = normalized(rng, N_DOCS, DIM)
    queries = normalized(rng, N_QUERIES, DIM)

    ref = reference_topk(docs, queries, K)

    # float32 exact reference baseline timing
    t0 = time.perf_counter()
    _ = reference_topk(docs, queries, K)
    ref_time = time.perf_counter() - t0

    # TurboVec 4-bit
    tracemalloc.start()
    t0 = time.perf_counter()
    index = IdMapIndex(dim=DIM, bit_width=4)
    index.add_with_ids(docs, np.arange(N_DOCS, dtype=np.uint64))
    build_time = time.perf_counter() - t0

    latencies: list[float] = []
    got: list[list[int]] = []
    for q in queries:
        tq = time.perf_counter()
        _scores, ids = index.search(q.reshape(1, -1), K)
        latencies.append(time.perf_counter() - tq)
        got.append([int(i) for i in ids[0].tolist()])
    _, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    # recall@3: fraction of reference top-3 retrieved in TurboVec top-3
    recalls = []
    overlaps = []
    top1 = 0
    rank_match = 0
    for r, g in zip(ref, got):
        rset, gset = set(r), set(g)
        recalls.append(len(rset & gset) / min(K, len(rset)))
        overlaps.append(len(rset & gset) / max(1, len(rset | gset)))  # Jaccard
        if r and g and r[0] == g[0]:
            top1 += 1
        if r == g:
            rank_match += 1

    print(f"config: dim={DIM} bit_width=4 N={N_DOCS} Q={N_QUERIES} k={K} seed={SEED}")
    print(f"index build time:        {build_time*1000:.2f} ms")
    print(f"reference top-3 time:    {ref_time*1000:.2f} ms (all queries, float32 exact)")
    print(f"turbovec query latency:  mean={statistics.mean(latencies)*1e6:.1f} us  "
          f"p50={statistics.median(latencies)*1e6:.1f} us  "
          f"p95={sorted(latencies)[int(0.95*len(latencies))]*1e6:.1f} us")
    print(f"recall@3:                {statistics.mean(recalls):.4f}")
    print(f"top-3 overlap (Jaccard): {statistics.mean(overlaps):.4f}")
    print(f"top-1 match rate:        {top1/len(ref):.4f}")
    print(f"exact ranking match:     {rank_match/len(ref):.4f}")
    print(f"peak memory (build):     {peak_mem/1024:.1f} KiB")


if __name__ == "__main__":
    main()
