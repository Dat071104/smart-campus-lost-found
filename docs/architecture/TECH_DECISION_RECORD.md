# Tech Decision Record

## TDR-001 - Repo shape

- Decision: Dung repo structure don gian voi `backend/`, `frontend/`, `infra/`, `docs/`
- Reason: De audit, de onboarding, va phu hop Phase 1 scaffolding

## TDR-002 - Privacy boundary

- Decision: Tách `title_public` / `description_public` khoi `description_private` / `raw_form_json_private`
- Reason: Dat privacy boundary o data model thay vi chi o UI

## TDR-003 - Sanitizer source of truth

- Decision: Regex + deterministic masking bat buoc; AI chi la optional post-processor co post-check
- Reason: De benchmark, de audit, fallback ro rang, va dung scope MVP

## TDR-004 - Database

- Decision: PostgreSQL la DB chinh; pgvector dung noi bo trong Postgres khi can semantic matching
- Reason: Giu stack MVP gon, tranh tach them vector DB

## TDR-005 - Frontend foundation

- Decision: React + Vite + TypeScript + Tailwind CSS + react-i18next
- Reason: Setup nhe, nhanh, phu hop mobile-first shell va i18n som

## TDR-006 - Backend foundation

- Decision: FastAPI + Pydantic + SQLAlchemy 2.x + Alembic
- Reason: Typing ro, ecosystem manh cho API + validation + migration

## TDR-007 - Chat and jobs rollout

- Decision: Polling truoc, WebSocket sau; simple worker truoc, RQ/Celery sau
- Reason: Giam complexity som, de demo va de trace loi

## TDR-008 - AI roadmap

- Decision: Local LLM chi duoc xem xet sau khi core MVP on dinh; fine-tuning chi sau benchmark
- Reason: Tranh khoa tien do vao ML research truoc khi luong core da dung
