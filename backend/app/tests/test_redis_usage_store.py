"""M3.5C Redis-backed usage store tests.

These tests verify:
1. Store-backend selection wiring (_resolve_store)
2. RedisUsageStore fail-closed when Redis is unreachable
3. Access-code delegation still works through RedisUsageStore
4. DBUsageStore remains the default and works unchanged

No real Redis instance is required — fail-closed paths are verified by
exercising the store when no Redis is available (which is the normal
CI/test environment).
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from app.core.config import get_settings, SUPPORTED_STORE_BACKENDS
from app.models.access_code import AccessCode
from app.services.cost_governance import _resolve_store, check_governance, GovernanceDecision
from app.services.usage_store import DBUsageStore


# ── config validation ──────────────────────────────────────────────────────────

class TestStoreBackendConfig:
    def test_default_store_backend_is_db(self):
        """The default AI_STORE_BACKEND must be 'db' to preserve existing behaviour."""
        settings = get_settings()
        assert settings.ai_store_backend == "db"

    def test_supported_backends_validated(self):
        """Only 'db' and 'redis' are valid store backends."""
        assert SUPPORTED_STORE_BACKENDS == {"db", "redis"}


# ── _resolve_store wiring ──────────────────────────────────────────────────────

class TestResolveStore:
    def test_default_returns_db_usage_store(self):
        """When no store is injected and ai_store_backend is 'db', return DBUsageStore."""
        store = _resolve_store(None)
        assert isinstance(store, DBUsageStore)

    def test_injected_store_is_returned_as_is(self):
        """When a store is explicitly injected, _resolve_store returns it unchanged."""
        store = _resolve_store(DBUsageStore())
        assert isinstance(store, DBUsageStore)

    def test_redis_backend_returns_redis_store_when_available(self, monkeypatch):
        """When ai_store_backend is 'redis', _resolve_store returns RedisUsageStore."""
        monkeypatch.setattr(get_settings(), "ai_store_backend", "redis")
        store = _resolve_store(None)
        from app.services.redis_usage_store import RedisUsageStore
        assert isinstance(store, RedisUsageStore)


# ── RedisUsageStore fail-closed (no Redis available) ───────────────────────────

class TestRedisStoreFailClosed:
    """Verify that RedisUsageStore fails closed when Redis is unreachable.

    These tests use the real default behavior: _get_redis_client() will try to
    connect to redis://redis:6379/0 with a 3-second timeout and likely fail in
    CI/test because no Redis is running. This validates the fail-closed path.
    """

    def test_user_quota_returns_overflow_when_redis_down(self, monkeypatch):
        """check_and_increment_user_quota returns a very high number when Redis is down."""
        monkeypatch.setattr(get_settings(), "ai_store_backend", "redis")
        store = _resolve_store(None)
        # No Redis running in test → should return 999_999_999
        count = store.check_and_increment_user_quota(user_id="00000000-0000-0000-0000-000000000001", db=None)
        assert count == 999_999_999

    def test_global_budget_returns_overflow_when_redis_down(self, monkeypatch):
        """check_and_increment_global_budget returns a very high number when Redis is down."""
        monkeypatch.setattr(get_settings(), "ai_store_backend", "redis")
        store = _resolve_store(None)
        count = store.check_and_increment_global_budget(db=None)
        assert count == 999_999_999

    def test_ip_rate_returns_false_when_redis_down(self, monkeypatch):
        """check_and_increment_ip_rate returns False when Redis is down."""
        monkeypatch.setattr(get_settings(), "ai_store_backend", "redis")
        store = _resolve_store(None)
        result = store.check_and_increment_ip_rate(ip_address="10.0.0.1", db=None)
        assert result is False

    def test_governance_fails_closed_with_redis_backend_when_redis_down(
        self, db_session, monkeypatch
    ):
        """check_governance with Redis backend and no Redis must return a stop decision."""
        monkeypatch.setattr(get_settings(), "ai_quota_enabled", True)
        monkeypatch.setattr(get_settings(), "ai_store_backend", "redis")

        # Use a dummy user_id — governance will reach the store calls which fail
        decision = check_governance(
            user_id="00000000-0000-0000-0000-000000000001",
            ip_address="10.0.0.1",
            db=db_session,
        )
        assert isinstance(decision, GovernanceDecision)
        assert decision.allowed is False
        # With redis backend down, IP rate returns False → ip_rate_limited
        assert decision.reason == "ip_rate_limited"


# ── Access-code delegation ────────────────────────────────────────────────────

class TestRedisStoreAccessCodeDelegation:
    """Access-code logic in RedisUsageStore delegates to DBUsageStore."""

    def test_user_has_active_redemption_delegates(self, db_session, monkeypatch):
        """user_has_active_redemption through RedisUsageStore works via DB delegate."""
        monkeypatch.setattr(get_settings(), "ai_store_backend", "redis")
        store = _resolve_store(None)

        # No active redemption for a random user
        result = store.user_has_active_redemption(
            user_id="00000000-0000-0000-0000-000000000001",
            db=db_session,
        )
        assert result is False

    def test_redeem_code_delegates(self, db_session, monkeypatch):
        """redeem_code through RedisUsageStore works via DB delegate."""
        monkeypatch.setattr(get_settings(), "ai_store_backend", "redis")
        store = _resolve_store(None)

        # Unknown code → False
        result = store.redeem_code(
            user_id="00000000-0000-0000-0000-000000000001",
            plaintext="CLF-NONEXISTENT",
            db=db_session,
        )
        assert result is False

    def test_get_user_quota_limit_delegates(self, db_session, monkeypatch):
        """get_user_quota_limit through RedisUsageStore returns None for unknown user."""
        monkeypatch.setattr(get_settings(), "ai_store_backend", "redis")
        store = _resolve_store(None)

        limit = store.get_user_quota_limit(
            user_id="00000000-0000-0000-0000-000000000001",
            db=db_session,
        )
        assert limit is None


class TestRedisObservability:
    def test_global_budget_snapshot_reads_count_from_redis(self, monkeypatch):
        from app.services import redis_usage_store

        class FakeClient:
            def get(self, key):
                return "3"

            def close(self):
                return None

        monkeypatch.setattr(redis_usage_store, "_get_redis_client", lambda: FakeClient())
        snapshot = redis_usage_store.get_global_budget_snapshot()
        assert snapshot == (3, 0.0003)

    def test_global_budget_snapshot_returns_none_on_read_error(self, monkeypatch):
        from app.services import redis_usage_store

        class FakeClient:
            def get(self, key):
                raise RuntimeError("redis down")

            def close(self):
                return None

        monkeypatch.setattr(redis_usage_store, "_get_redis_client", lambda: FakeClient())
        snapshot = redis_usage_store.get_global_budget_snapshot()
        assert snapshot is None
