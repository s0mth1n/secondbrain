# Secondbrain memory comparison

Reviewed 2026-11-11. This compares the uploaded project with public projects, not the private implementation of any assistant. "graphity" remains unresolved: Graphiti is a candidate, not a confirmed identification. The unnamed Tencent project also remains unresolved.

## Primary sources

| Project | Findings relevant to this vault | Source |
|---|---|---|
| Mem0 | Extracts durable facts; explicit scoping and retrieval before generation. Its current documentation distinguishes Platform hybrid semantic/keyword/entity/temporal retrieval from configurable OSS retrieval. Do not assume feature parity. | https://github.com/mem0ai/mem0/blob/main/docs/core-concepts/how-it-works.mdx |
| Graphiti, candidate for "graphity" | Temporal fact validity, episode provenance and semantic/keyword/graph retrieval. Requires a surrounding service and graph backend. | https://github.com/getzep/graphiti |
| MemoryOS | Hierarchical short/mid/long-term memory and heat-based updates. The paper reports LoCoMo improvements over its tested baselines, not this vault. | https://github.com/BAI-LAB/MemoryOS and https://arxiv.org/abs/2506.06326 |
| Hy-Memory | Tencent Hunyuan's repository describes Chat/Working/Coding scenes, conflict reconciliation and coding revision histories. These are upstream descriptions, not independently benchmarked here. | https://github.com/Tencent-Hunyuan/Hy-Memory |
| TencentDB-Agent-Memory | Tencent Cloud repository describes a shared memory server and proxy. The uploaded search code cites its graph-search as inspiration. | https://github.com/TencentCloud/TencentDB-Agent-Memory |

MemoryOS attribution was checked on page 1 of the original paper: Jiazheng Kang and Ting Bai list Beijing University of Posts and Telecommunications; Mingming Ji and Zhe Zhao list Tencent AI Lab. This supports describing a research collaboration, not calling it solely a Tencent-developed product. Paper: https://arxiv.org/pdf/2506.06326

## What to retain

The uploaded vault already has a useful local-first foundation: Markdown and Git, SQLite FTS5, curated notes separate from raw intake, typed edges, staleness metadata and bounded context packs. These are observations about the uploaded code. They are not claims about how this assistant stores or retrieves memory.

Keep that foundation rather than importing an LLM service or graph database merely to match a feature checklist. No external memory service was installed, connected or benchmarked in this work.

## Changes made

- `sb conflicts`: a read-only structural audit of explicit supersession/contradiction metadata and duplicate active titles. Supersession cycles fail CI; warnings prompt review. This does not determine which claim is true, extract contradictions from prose or change notes automatically. Two scoped claims may both be valid.
- `sb search --temporal`: an experimental, explicit opt-in heuristic. It adds a 25% maximum file-mtime boost with a 180-day half-life and halves scores after `stale_after`. Defaults preserve prior BM25 ordering. Recently edited does not mean recently verified or true. These constants are starting assumptions, not quality-validated settings, and this is not Graphiti's bi-temporal model.
- `sb search --log-access`: explicit opt-in logging of directly returned paths and timestamps to the local SQLite index. Query text is not retained. Default search does not log. `sb heat` reads the log without writing, reporting returned-hit frequency rather than actual reading, use or usefulness. Zero returns can mean logging was disabled; it does not justify deletion or automatic expiry. Rebuilding the index preserves an existing access log, but removing the database removes it.

Search against a missing index already built an index before these changes; that existing behavior remains. Logging adds a local write only when requested. No automatic promotion, deletion, truth-state mutation or network telemetry was added.

## Verification and limits

Regression tests check code behavior, not retrieval quality or superiority over other systems. Experimental scoring needs a representative query set, relevance labels and comparisons with default BM25 before being considered a recommended ranking policy. Mtime can change during copying or checkout, which makes it a weak signal.

The delivered project preserves the user's original Git index/staging, original SQLite databases and every original archive member. A manifest and checksums accompany this revision. Tests and CLI checks were run in disposable copies so they do not rewrite the preserved project data.
