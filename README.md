# Campus Lost & Found

Privacy-first campus lost-and-found web app with deterministic PII masking, explainable matching, bilingual UI, internal chat, and admin moderation.

## Current Status

This repository is currently in Phase 00: scope lock and architecture setup.

Committed work in this phase is documentation-first:

- product scope and MVP boundaries
- privacy and masking policy
- match control policy
- bilingual and i18n policy
- draft architecture and ERD
- AI model selection and evaluation policy
- demo and audit preparation

Application code is intentionally deferred to later phases.

## Planned Stack

- Frontend: React + Vite + TypeScript + Tailwind CSS
- Frontend support: react-i18next, React Hook Form, Zod, TanStack Query
- Backend: FastAPI + Pydantic + SQLAlchemy 2.x + Alembic
- Data: PostgreSQL + pgvector
- Auth: JWT/session with optional Google OAuth
- AI optional path: Ollama-hosted local models after core MVP

## Documentation Map

- [Product Scope](docs/product/PRODUCT_SCOPE.md)
- [MVP Scope](docs/product/MVP_SCOPE.md)
- [Privacy Masking Policy](docs/security/PRIVACY_MASKING_POLICY.md)
- [Match Control Policy](docs/product/MATCH_CONTROL_POLICY.md)
- [Tech Stack](docs/architecture/TECH_STACK.md)
- [ERD Draft](docs/architecture/ERD_DRAFT.md)
- [Model Selection Policy](docs/ai/MODEL_SELECTION_POLICY.md)
- [AI Evaluation Plan](docs/ai/AI_EVALUATION_PLAN.md)

## Phase Principle

The MVP must run without OCR, fine-tuning, push notifications, native mobile apps, or local AI. Rule-based masking is the mandatory source of truth for public-safe content.
