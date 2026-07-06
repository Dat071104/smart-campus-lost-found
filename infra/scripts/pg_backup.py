from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Mapping, MutableMapping
from urllib.parse import unquote, urlparse

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ENV_FILE = REPO_ROOT / ".env"


@dataclass(frozen=True)
class BackupConfig:
    host: str
    port: int
    database: str
    user: str
    password: str
    output_dir: Path


def load_env_file(path: Path, env: MutableMapping[str, str]) -> None:
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        if not key or key in env:
            continue

        env[key] = value.strip().strip('"').strip("'")


def _database_parts_from_url(database_url: str) -> dict[str, str]:
    if not database_url:
        return {}

    parsed = urlparse(database_url)
    return {
        "host": parsed.hostname or "",
        "port": str(parsed.port or ""),
        "database": parsed.path.lstrip("/"),
        "user": unquote(parsed.username or ""),
        "password": unquote(parsed.password or ""),
    }


def _require_setting(env: Mapping[str, str], key: str, fallback: str | None = None) -> str:
    value = env.get(key, fallback or "")
    if value is None or not str(value).strip():
        raise ValueError(f"Missing required environment variable: {key}")
    return str(value).strip()


def build_backup_config(env: Mapping[str, str]) -> BackupConfig:
    url_parts = _database_parts_from_url(env.get("DATABASE_URL", ""))

    host = _require_setting(env, "POSTGRES_HOST", fallback=url_parts.get("host"))
    port = int(_require_setting(env, "POSTGRES_PORT", fallback=url_parts.get("port")))
    database = _require_setting(env, "POSTGRES_DB", fallback=url_parts.get("database"))
    user = _require_setting(env, "POSTGRES_USER", fallback=url_parts.get("user"))
    password = _require_setting(env, "POSTGRES_PASSWORD", fallback=url_parts.get("password"))
    output_dir = Path(_require_setting(env, "DB_BACKUP_DIR"))

    return BackupConfig(
        host=host,
        port=port,
        database=database,
        user=user,
        password=password,
        output_dir=output_dir,
    )


def build_backup_path(config: BackupConfig, *, now: datetime | None = None) -> Path:
    timestamp = (now or datetime.now(tz=UTC)).strftime("%Y%m%dT%H%M%SZ")
    filename = f"{config.database}-{timestamp}.dump"
    return config.output_dir / filename


def build_pg_dump_command(config: BackupConfig, output_path: Path) -> list[str]:
    return [
        "pg_dump",
        "--format=custom",
        "--no-owner",
        "--no-privileges",
        "--host",
        config.host,
        "--port",
        str(config.port),
        "--username",
        config.user,
        "--dbname",
        config.database,
        "--file",
        str(output_path),
    ]


def build_pg_dump_env(config: BackupConfig, base_env: Mapping[str, str] | None = None) -> dict[str, str]:
    command_env = dict(os.environ if base_env is None else base_env)
    command_env["PGPASSWORD"] = config.password
    return command_env


def run_backup(env: Mapping[str, str] | None = None) -> Path:
    resolved_env = dict(os.environ if env is None else env)
    if env is None:
        load_env_file(DEFAULT_ENV_FILE, resolved_env)

    config = build_backup_config(resolved_env)
    output_path = build_backup_path(config)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        build_pg_dump_command(config, output_path),
        check=True,
        env=build_pg_dump_env(config, resolved_env),
    )

    return output_path


def main() -> int:
    try:
        output_path = run_backup()
    except Exception as exc:
        print(f"Backup failed: {exc}", file=sys.stderr)
        return 1

    print(f"Backup written to {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
