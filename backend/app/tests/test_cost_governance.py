"""M3.3 cost-governance tests — access codes, quota, budget breaker, IP rate, fail-closed."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.access_code import AccessCode, AccessCodeRedemption
from app.models.enums import Locale, UserRole
from app.models.usage_record import GlobalUsage, IPRateLog, UsageRecord
from app.models.user import User
from app.services.cost_governance import check_governance, GovernanceDecision
from app.services.usage_store import DBUsageStore


# ── helpers ──────────────────────────────────────────────────────────────────

def _enable_quota(monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_quota_enabled", True)
    monkeypatch.setattr(get_settings(), "ai_quota_per_user_daily", 5)
    monkeypatch.setattr(get_settings(), "ai_budget_daily_ceiling", 100)
    monkeypatch.setattr(get_settings(), "ai_ip_rate_limit", "10/minute")
    monkeypatch.setattr(get_settings(), "ai_estimated_cost_per_call", 0.0001)


def _disable_quota(monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_quota_enabled", False)


def _seed_user(db: Session) -> User:
    user = User(
        email=f"test{hashlib.md5(uuid4().bytes).hexdigest()[:8]}@example.edu",
        password_hash=hash_password("Password123!"),
        role=UserRole.USER,
        locale=Locale.VI,
    )
    db.add(user)
    db.commit()
    return user


def _seed_access_code(db: Session, plaintext: str, **overrides) -> AccessCode:
    code_hash = hashlib.sha256(plaintext.encode()).hexdigest()
    kwargs = {
        "code_hash": code_hash,
        "label": "test-code",
        "daily_call_quota": 20,
        "active": True,
        "expires_at": None,
        "max_redemptions": None,
        "times_redeemed": 0,
    }
    kwargs.update(overrides)
    ac = AccessCode(**kwargs)
    db.add(ac)
    db.commit()
    return ac


def _redeem(db: Session, user_id, plaintext: str) -> bool:
    store = DBUsageStore()
    return store.redeem_code(user_id=user_id, plaintext=plaintext, db=db)


# ── default-off ──────────────────────────────────────────────────────────────

def test_governance_bypassed_when_quota_disabled(db_session, monkeypatch):
    _disable_quota(monkeypatch)
    user = _seed_user(db_session)
    decision = check_governance(
        user_id=user.id, ip_address="10.0.0.1", db=db_session,
    )
    assert decision.allowed is True
    assert decision.reason == "ok"


# ── access-code gate ─────────────────────────────────────────────────────────

def test_access_code_required_when_no_redemption(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    user = _seed_user(db_session)
    decision = check_governance(
        user_id=user.id, ip_address="10.0.0.1", db=db_session,
    )
    assert decision.allowed is False
    assert decision.reason == "access_code_required"
    assert decision.source == "fallback"


def test_access_code_passes_after_redemption(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    user = _seed_user(db_session)
    plaintext = "CLF-A1B2C3D4E5F6"
    _seed_access_code(db_session, plaintext)
    assert _redeem(db_session, user.id, plaintext) is True

    decision = check_governance(
        user_id=user.id, ip_address="10.0.0.1", db=db_session,
    )
    assert decision.allowed is True


def test_expired_code_refused(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    user = _seed_user(db_session)
    plaintext = "CLF-EXPIRED1234"
    _seed_access_code(
        db_session, plaintext,
        expires_at=datetime.now(UTC) - timedelta(days=1),
    )
    assert _redeem(db_session, user.id, plaintext) is False


def test_inactive_code_refused(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    user = _seed_user(db_session)
    plaintext = "CLF-INACTIVE00"
    _seed_access_code(db_session, plaintext, active=False)
    assert _redeem(db_session, user.id, plaintext) is False


def test_code_over_max_redemptions_refused(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    user = _seed_user(db_session)
    plaintext = "CLF-MAX1-12345"
    _seed_access_code(db_session, plaintext, max_redemptions=1, times_redeemed=1)
    assert _redeem(db_session, user.id, plaintext) is False


def test_code_plaintext_never_persisted(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    plaintext = "CLF-NEVER-STORE"
    _seed_access_code(db_session, plaintext)
    code_hash = hashlib.sha256(plaintext.encode()).hexdigest()
    ac = db_session.query(AccessCode).filter(AccessCode.code_hash == code_hash).first()
    assert ac is not None
    assert ac.code_hash != plaintext


# ── per-user daily quota ─────────────────────────────────────────────────────

def test_quota_under_limit_passes(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_quota_per_user_daily", 5)
    user = _seed_user(db_session)
    plaintext = "CLF-QUOTA-TEST"
    _seed_access_code(db_session, plaintext)
    _redeem(db_session, user.id, plaintext)

    for i in range(4):
        decision = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
        assert decision.allowed is True, f"call {i + 1} should pass"


def test_quota_limit_plus_one_fails(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_quota_per_user_daily", 3)
    user = _seed_user(db_session)
    plaintext = "CLF-QUOTA-EXCD"
    _seed_access_code(db_session, plaintext)
    _redeem(db_session, user.id, plaintext)

    for _ in range(3):
        d = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
        assert d.allowed is True

    decision = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
    assert decision.allowed is False
    assert decision.reason == "quota_exceeded"
    assert decision.source == "fallback"


def test_quota_rolls_over_next_utc_day(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_quota_per_user_daily", 1)
    user = _seed_user(db_session)
    plaintext = "CLF-ROLLOVER01"
    _seed_access_code(db_session, plaintext)
    _redeem(db_session, user.id, plaintext)

    d = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
    assert d.reason == "ok"

    yesterday = (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%d")
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    record = db_session.query(UsageRecord).filter(UsageRecord.user_id == user.id).first()
    if record:
        record.date = yesterday
        db_session.commit()

    d = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
    assert d.allowed is True
    today_record = db_session.query(UsageRecord).filter(
        UsageRecord.user_id == user.id, UsageRecord.date == today
    ).first()
    assert today_record is not None


# ── global budget circuit-breaker ────────────────────────────────────────────

def test_budget_below_ceiling_passes(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_budget_daily_ceiling", 5)
    user = _seed_user(db_session)
    plaintext = "CLF-BUDGET-OK"
    _seed_access_code(db_session, plaintext)
    _redeem(db_session, user.id, plaintext)

    for _ in range(3):
        d = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
        assert d.allowed is True


def test_budget_at_ceiling_opens_breaker_for_all(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_budget_daily_ceiling", 2)
    user1 = _seed_user(db_session)
    user2 = _seed_user(db_session)
    plaintext = "CLF-BUDGET-BRK"
    _seed_access_code(db_session, plaintext)
    _redeem(db_session, user1.id, plaintext)
    _redeem(db_session, user2.id, plaintext)

    d = check_governance(user_id=user1.id, ip_address="10.0.0.1", db=db_session)
    assert d.allowed is True
    d = check_governance(user_id=user2.id, ip_address="10.0.0.2", db=db_session)
    assert d.allowed is True

    d = check_governance(user_id=user1.id, ip_address="10.0.0.1", db=db_session)
    assert d.allowed is False
    assert d.reason == "budget_breaker_open"
    assert d.source == "disabled"

    d = check_governance(user_id=user2.id, ip_address="10.0.0.2", db=db_session)
    assert d.allowed is False
    assert d.reason == "budget_breaker_open"


def test_budget_resets_next_utc_day(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_budget_daily_ceiling", 1)
    user = _seed_user(db_session)
    plaintext = "CLF-BUDGET-RST"
    _seed_access_code(db_session, plaintext)
    _redeem(db_session, user.id, plaintext)

    d = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
    assert d.reason == "ok"

    yesterday = (datetime.now(UTC) - timedelta(days=1)).strftime("%Y-%m-%d")
    today = datetime.now(UTC).strftime("%Y-%m-%d")
    gu = db_session.query(GlobalUsage).filter(GlobalUsage.date == today).first()
    if gu:
        gu.date = yesterday
        db_session.commit()

    d = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
    assert d.allowed is True


# ── per-IP rate limit ────────────────────────────────────────────────────────

def test_ip_rate_under_limit_passes(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_ip_rate_limit", "5/minute")
    user = _seed_user(db_session)
    plaintext = "CLF-IP-TEST01"
    _seed_access_code(db_session, plaintext)
    _redeem(db_session, user.id, plaintext)

    for _ in range(4):
        d = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
        assert d.allowed is True


def test_ip_rate_exceeded_fails_with_ip_rate_limited(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_ip_rate_limit", "3/minute")
    user = _seed_user(db_session)
    plaintext = "CLF-IP-LIMIT"
    _seed_access_code(db_session, plaintext)
    _redeem(db_session, user.id, plaintext)

    for _ in range(3):
        d = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
        assert d.allowed is True

    d = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
    assert d.allowed is False
    assert d.reason == "ip_rate_limited"
    assert d.source == "fallback"


def test_ip_rate_distinct_from_per_user_quota(db_session, monkeypatch):
    _enable_quota(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_ip_rate_limit", "2/minute")
    user = _seed_user(db_session)
    plaintext = "CLF-IP-DIST"
    _seed_access_code(db_session, plaintext)
    _redeem(db_session, user.id, plaintext)

    for _ in range(2):
        check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
    d = check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
    assert d.reason == "ip_rate_limited"

    d = check_governance(user_id=user.id, ip_address="10.0.0.2", db=db_session)
    assert d.allowed is True


# ── fail-closed shape ────────────────────────────────────────────────────────

def test_governance_stop_is_never_500():
    for reason in ("access_code_required", "quota_exceeded", "budget_breaker_open", "ip_rate_limited"):
        decision = GovernanceDecision.stop(reason)
        assert decision.allowed is False
        assert decision.reason == reason
        assert isinstance(decision.source, str)


# ── text-ai route integration ────────────────────────────────────────────────

def _text_ai_settings(*, use_local_ai: bool = True, mode: str = "local_demo") -> SimpleNamespace:
    return SimpleNamespace(
        use_local_ai=use_local_ai,
        local_ai_mode=mode,
        local_ai_model="gemma3:4b",
        local_ai_timeout_ms=12000,
        local_ai_model_path=None,
        local_ai_url="http://localhost:11434",
    )


def test_text_ai_governance_stop_returns_200_fallback(client, auth_headers, db_session, monkeypatch):
    monkeypatch.setattr("app.api.routes.text_ai.get_settings", lambda: _text_ai_settings())
    monkeypatch.setattr("app.core.config.get_settings", lambda: _text_ai_settings())
    _enable_quota(monkeypatch)

    response = client.post(
        "/api/v1/text-ai/suggest",
        headers=auth_headers,
        json={"description": "Found a wallet near the library."},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["reason"] == "access_code_required"
    assert body["source"] in ("fallback", "disabled")


def test_vision_ai_governance_stop_returns_200_fallback(client, auth_headers, db_session, monkeypatch):
    monkeypatch.setattr("app.api.routes.vision.get_settings", lambda: _text_ai_settings())
    monkeypatch.setattr("app.core.config.get_settings", lambda: _text_ai_settings())
    _enable_quota(monkeypatch)

    response = client.post(
        "/api/v1/vision/suggest",
        headers=auth_headers,
        files={"file": ("test.png", b"fake-png-data", "image/png")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["reason"] == "access_code_required"
    assert body["source"] in ("fallback", "disabled")


# ── log safety ───────────────────────────────────────────────────────────────

def test_governance_logs_contain_no_key_or_pii(db_session, monkeypatch, caplog):
    import logging

    caplog.set_level(logging.DEBUG)
    _enable_quota(monkeypatch)
    monkeypatch.setattr(get_settings(), "ai_budget_daily_ceiling", 1)
    monkeypatch.setattr(get_settings(), "deepseek_api_key", "sk-super-secret-key")
    user = _seed_user(db_session)
    plaintext = "CLF-LOG-SAFE"

    _seed_access_code(db_session, plaintext)
    _redeem(db_session, user.id, plaintext)

    check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)
    check_governance(user_id=user.id, ip_address="10.0.0.1", db=db_session)

    log_text = caplog.text
    assert "sk-super-secret-key" not in log_text
    assert plaintext not in log_text


# ── code hash integrity ─────────────────────────────────────────────────────

def test_minted_code_stored_as_hash_only(db_session):
    plaintext = "CLF-HASH-CHECK"
    code_hash = hashlib.sha256(plaintext.encode()).hexdigest()
    ac = AccessCode(
        code_hash=code_hash,
        label="hash-test",
        daily_call_quota=10,
    )
    db_session.add(ac)
    db_session.commit()

    retrieved = db_session.get(AccessCode, ac.id)
    assert retrieved.code_hash == code_hash
    assert retrieved.code_hash != plaintext
