# UPE Web Source Collector

[![CI](https://github.com/ryu-daehyun82/upe-web-source-collector/actions/workflows/ci.yml/badge.svg)](https://github.com/ryu-daehyun82/upe-web-source-collector/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11+-blue.svg)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

[한국어](README.md) | **English**

> **Policy-gated web pattern governance pipeline** for Universal Pattern Extractor (UPE).
> Not a raw scraper: extracts **structural layout and chart patterns only** from allowed sources while blocking, auditing, and deleting raw expression (copyright/PII) reuse risks.

## Pipeline

```mermaid
flowchart LR
    Seed[Seed / Frontier] --> Policy["Policy Gate (robots / license / SSRF)"]
    Policy --> Queue[Crawl Job Queue]
    Queue --> Worker["Worker (HTTP / Playwright / PDF / File)"]
    Worker --> Snap[(Snapshot Store)]
    Snap --> Parser["Parser (HTML / PDF / PPT / Image / Video)"]
    Parser --> Gov["Pattern Governance (Abstraction Guard -> PII -> Vision -> Reuse Risk -> G4)"]
    Gov --> DB[(PatternDB / web_patterns)]
```

## State Machines

- **Source**: `discovered` → `policy_pending` → `allowed_crawl` → `crawled` → `parsed` → `pattern_built` → `approved_for_pattern_use` → `(blocked / delete_requested / deleted)`
- **Crawl Job**: `queued` → `policy_checking` → `ready` → `running` → `succeeded / failed_retryable / failed_terminal / cancelled`
- **Pattern**: `built` → `abstraction_checked` → `reuse_risk_scored` → `approved / blocked / deprecated`

## Implementation Status (496 tests green)

- **Pre-fetch (`crawl_planner.CrawlPlanner`)**: `frontier` (canonicalization, dedup, depth/domain, sitemap) → `robots_checker` (SSRF guard) → `redis_backend` (politeness token bucket) → `jobs` (idempotent enqueue).
- **Workers (`runner.process_crawl_job`)**: `http_worker`, `playwright_worker` (anti-bypass), `pdf_worker` / `file_parse_worker`, and modular parsers (`html`, `pdf`, `ppt`, `image`, `video` with adapters + fallbacks).
- **Governance (`pipeline.run_pattern_governance`)**: `abstraction_guard` → PII (`adapters/pii`) → vision (`adapters/vision`) → `reuse_risk` → `reconstruction_test` (G4) → `GovernanceDecision`, calibrated via `golden_set` (100% critical recall release gate) and `brand_risk_lookup`.
- **Persistence, Operations & API**: `web_patterns` (`_leak_probe` raw-text exclusion), Kafka `events`, KPI/SLO `metrics`, `delete_recheck`, RBAC-enforced `api/web_sources` and `api/operations`.

## Stack & Quick Start

Python 3.11+ / FastAPI / async SQLAlchemy / PostgreSQL+pgvector (production) or SQLite (tests), with lazy adapters and in-memory/fakeredis test fallbacks for Redis, Kafka, Playwright, and Prometheus.

```bash
pip install -r requirements.txt
psql < sql/001_init.sql        # DDL
uvicorn app.main:app --reload  # API
pytest tests/ -q               # 496 tests
python scripts/release_gates.py
```

## Pattern Datasets, Blueprints & Verification Packs

Ingests public/licensed layout datasets into structural patterns without storing raw expressions:

| `--source` | Required Args | Source Media | Dataset License |
|---|---|---|---|
| `publaynet` | `--parquet-glob`, `--limit` | Page image | CDLA-Permissive |
| `doclaynet` | `--coco`, `--png-dir`, `--limit` | Page image | CDLA-Permissive |
| `aihub_chart` | `--input`, `--per-type`, `--font` | Re-rendered chart (not original) | AIHub Non-Commercial |

Key scripts under `scripts/`:
- `ingest_patterns.py`, `ingest_publaynet_hf.py`, `export_patterns.py`
- `gen_presentation_blueprints.py`, `calibrate_blueprints.py`, `gen_chart_blueprints.py`
- `build_verification_pack.py` (renders bbox overlays / chart reconstructions alongside `_pattern.json`)

## Adapter Architecture

Optional external analyzers (PII filtering, deduplication, PDF/layout/color/vision inspection, Pillow image and `ffprobe` media helpers) connect behind fixed `adapters/` contracts with self-contained fallbacks when optional packages are absent.

## Guardrails

Never bypass `robots.txt`, terms, logins, paywalls, or CAPTCHAs. Restrict raw snapshot access, require policy-gate clearance before collection, and never forward `high` or `blocked` reuse-risk patterns to generation engines.

## Related Projects

| Repository | Role |
|---|---|
| [`slidegraph-plugin`](https://github.com/ryu-daehyun82/slidegraph-plugin) | Editable object-based slide IR (`PPTX`/`PDF`/`HTML`/`SVG`) library and MCP/Actions plugin |
| [`llm-safety-guard`](https://github.com/ryu-daehyun82/llm-safety-guard) | Multi-layer LLM safety guards, constitution policy engine, WriteGate and Context Trust Gate |
| [`aica-orchestrator`](https://github.com/ryu-daehyun82/aica-orchestrator) | AI execution governance kernel with signed permits, bounded budgets and guarded runners |

## License

[MIT](LICENSE). Copyright (c) 2026 dany. External datasets follow their respective licenses and are not redistributed in this repository.
