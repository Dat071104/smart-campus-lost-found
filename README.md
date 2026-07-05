# Campus Lost & Found

Privacy-first campus lost-and-found web app with deterministic PII masking, explainable matching, bilingual UI, internal chat, and admin moderation.

## Current Status

Final submission — Phases 1–13 complete and verified, including the 13V (vision
lite), 13S (scale / match-SLA / chat-realtime), 13T (text-AI no-photo fill), and
13W (webcam capture) streams. A full-submission audit (2026-07-05) reconciled the
governance docs and fixed a public-feed location-search PII leak; see
`docs/reports/phase13/FULL_SUBMISSION_AUDIT_phase1-13.md`.

The application runs locally via Docker Compose (PostgreSQL/pgvector, FastAPI backend, Vite frontend). Playwright E2E (12 spec files), deterministic demo seed, and production-like smoke verification are documented.

**Core principle**: The app runs safely without AI. Rule-based masking is the authoritative source of truth for public-safe content. Local AI (Mode 1) provides optional category suggestion only, behind deterministic fallback.

## Quick Start

See [Final Demo Script](docs/final/FINAL_DEMO_SCRIPT.md) for a complete repeatable walkthrough.

Minimal:
```bash
cp .env.example .env
docker compose -f infra/docker-compose.yml up -d --build
docker compose -f infra/docker-compose.yml exec backend python -m alembic upgrade head
docker compose -f infra/docker-compose.yml exec backend python scripts/demo_seed.py --reset
```

## Final Documentation

| Document | Description |
|----------|-------------|
| [Final Report](docs/final/FINAL_REPORT.md) | Executive summary, evidence map, included/excluded/future |
| [Demo Script](docs/final/FINAL_DEMO_SCRIPT.md) | Repeatable walkthrough from clone to browser demo |
| [AI Evidence Appendix](docs/final/AI_EVIDENCE_APPENDIX.md) | AI claims, modes, safety boundaries, evaluation limits |
| [Security & Privacy Appendix](docs/final/SECURITY_PRIVACY_APPENDIX.md) | 10 verified privacy boundaries, sanitizer, auth |
| [Deployment Appendix](docs/final/DEPLOYMENT_APPENDIX.md) | Docker Compose architecture, quick-start, verification |
| [Known Limitations](docs/final/KNOWN_LIMITATIONS.md) | Residual risks by area |
| [Submission Checklist](docs/final/SUBMISSION_CHECKLIST.md) | Pre-submission audit checklist |
| [Docker Readiness](docs/deploy/DOCKER_READINESS.md) | Docker Compose details and commands |
| [Production-Like Smoke](docs/deploy/PRODUCTION_LIKE_SMOKE.md) | Fresh compose smoke procedure |
| [Demo Playbook](docs/demo/DEMO_PLAYBOOK.md) | Phase 12D seeded demo walkthrough |

## Tech Stack

- Frontend: React + Vite + TypeScript + Tailwind CSS
- Backend: FastAPI + Pydantic + SQLAlchemy 2.x + Alembic
- Data: PostgreSQL + pgvector
- Auth: JWT/session
- AI: Local optional path (Gemma 3 4B via Ollama + Tesseract OCR; optional image/text auto-fill and category suggestion, always behind the deterministic sanitizer)
- Infrastructure: Docker Compose

## Phase Principle

The MVP must run without OCR, fine-tuning, push notifications, native mobile apps, or local AI as a dependency. Rule-based masking is the mandatory source of truth for public-safe content.
