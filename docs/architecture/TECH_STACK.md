# Tech Stack

## Muc tieu kien truc

Xay dung mot repo don gian, de audit, de demo, va co the phat trien tung phase ma khong phu thuoc monorepo tooling nang.

## Stack da chot

### Frontend

- React
- Vite
- TypeScript
- Tailwind CSS
- react-i18next
- React Hook Form
- Zod
- TanStack Query

### Backend

- FastAPI
- Pydantic
- SQLAlchemy 2.x
- Alembic

### Data & infra

- PostgreSQL
- pgvector
- Docker Compose
- Image storage local filesystem hoac MinIO cho MVP/demo

### Auth

- JWT/session
- Google OAuth optional

### Background work

- Simple worker dau tien
- RQ/Celery chi khi can o giai doan sau

### Matching & AI

- Regex + deterministic masking bat buoc
- MiniLM embedding dau tien
- `bge-m3` la phuong an sau neu MiniLM chua du
- Local LLM: Qwen3 8B candidate chinh, Qwen2.5 7B-Instruct fallback
- Runtime: Ollama truoc, vLLM sau neu can

## Target repo structure

```text
backend/
  app/
    api/
    core/
    db/
    models/
    schemas/
    services/
    workers/
    tests/
  alembic/
  pyproject.toml

frontend/
  src/
    app/
    routes/
    components/
    features/
    lib/
    i18n/
    styles/
  package.json

infra/
  docker/
  docker-compose.yml

docs/
  product/
  architecture/
  security/
  ai/
  demo/
```

## Implementation principles

- Uu tien straightforward structure hon abstraction som.
- Backend giu boundary ro giua models, schemas, services, va API routes.
- Frontend theo feature-oriented folders tren nen app shell don gian.
- I18n, privacy, va error contract phai co ngay tu foundation phase.

## Phase 1 scaffolding target

### Backend

- FastAPI app skeleton
- health check
- DB config
- SQLAlchemy base
- Alembic init + first migration cho base tables
- standard error shape voi `error_code` va `message_key`
- `.env.example`

### Frontend

- Vite React TS app
- mobile-first shell
- bottom navigation
- i18n VI/EN setup
- API client + TanStack Query provider
- auth placeholder routes

### Infra

- Docker Compose cho postgres, backend, frontend
- persistent storage strategy ro rang cho uploads/dev data

## Deferred decisions

- Socket hay polling cho chat sau Phase 7
- RQ/Celery chi them neu worker don gian khong du
- vLLM chi them neu Ollama khong dat nhu cau
