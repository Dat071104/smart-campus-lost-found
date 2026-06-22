from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.main import app


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(autouse=True)
def clean_database() -> Generator[None, None, None]:
    with SessionLocal() as session:
        session.execute(text("TRUNCATE TABLE audit_logs, reports, posts, background_jobs, users RESTART IDENTITY CASCADE"))
        session.commit()

    yield

    with SessionLocal() as session:
        session.execute(text("TRUNCATE TABLE audit_logs, reports, posts, background_jobs, users RESTART IDENTITY CASCADE"))
        session.commit()
