from datetime import UTC, datetime
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys


def _load_backup_module():
    repo_root = Path(__file__).resolve().parents[3]
    module_path = repo_root / "infra" / "scripts" / "pg_backup.py"
    spec = spec_from_file_location("pg_backup", module_path)
    assert spec is not None
    assert spec.loader is not None
    module = module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_pg_backup_command_uses_env_without_putting_password_in_argv(tmp_path) -> None:
    module = _load_backup_module()
    env = {
        "POSTGRES_HOST": "localhost",
        "POSTGRES_PORT": "5432",
        "POSTGRES_DB": "campus_lost_found",
        "POSTGRES_USER": "postgres",
        "POSTGRES_PASSWORD": "super-secret-password",
        "DB_BACKUP_DIR": str(tmp_path),
    }

    config = module.build_backup_config(env)
    output_path = module.build_backup_path(
        config,
        now=datetime(2026, 7, 6, 12, 30, 45, tzinfo=UTC),
    )
    command = module.build_pg_dump_command(config, output_path)
    command_env = module.build_pg_dump_env(config, {"PATH": "C:\\pgbin"})

    assert command[0] == "pg_dump"
    assert command[command.index("--host") + 1] == "localhost"
    assert command[command.index("--port") + 1] == "5432"
    assert command[command.index("--username") + 1] == "postgres"
    assert command[command.index("--dbname") + 1] == "campus_lost_found"
    assert command[command.index("--file") + 1] == str(output_path)
    assert "super-secret-password" not in " ".join(command)
    assert output_path.name == "campus_lost_found-20260706T123045Z.dump"
    assert command_env["PGPASSWORD"] == "super-secret-password"
