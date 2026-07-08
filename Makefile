# Campus Lost & Found — CI/audit commands
# Usage: make <target>  (run from repo root)
# Python: expects backend/.venv/Scripts/python.exe (Windows Git Bash)

.PHONY: help backend-test backend-test-targeted frontend-build migrate-check secret-scan e2e-audit docker-config

help:
	@echo "Targets:"
	@echo "  backend-test          Run full backend test suite"
	@echo "  backend-test-targeted Run targeted M3.x tests"
	@echo "  frontend-build        Build production frontend"
	@echo "  migrate-check         Check Alembic migration state and test upgrade/downgrade"
	@echo "  secret-scan           Search for secrets and keys in source files"
	@echo "  e2e-audit             Count and list Playwright e2e specs"
	@echo "  docker-config         Validate docker-compose config"
	@echo ""

BACKEND_PY = backend/.venv/Scripts/python.exe
BACKEND_DIR = backend
FRONTEND_DIR = frontend

backend-test:
	@echo "=== Full backend suite ==="
	cd $(BACKEND_DIR) && "$(BACKEND_PY)" -m pytest app/tests -q

backend-test-targeted:
	@echo "=== Targeted M3.x tests ==="
	cd $(BACKEND_DIR) && "$(BACKEND_PY)" -m pytest \
		app/tests/test_cost_governance.py \
		app/tests/test_ai_provider.py \
		app/tests/test_capabilities_route.py \
		app/tests/test_vision_gateway.py \
		app/tests/test_vision_route.py \
		-q

frontend-build:
	@echo "=== Frontend production build ==="
	cd $(FRONTEND_DIR) && npm run build

migrate-check:
	@echo "=== Alembic current ==="
	cd $(BACKEND_DIR) && "$(BACKEND_PY)" -m alembic current
	@echo "=== Alembic downgrade/upgrade cycle ==="
	cd $(BACKEND_DIR) && "$(BACKEND_PY)" -m alembic downgrade -1 && "$(BACKEND_PY)" -m alembic upgrade head
	@echo "=== Alembic current after cycle ==="
	cd $(BACKEND_DIR) && "$(BACKEND_PY)" -m alembic current

secret-scan:
	@echo "=== Secret scan (API keys, tokens, plaintext secrets) ==="
	@echo "--- Searching for sk- patterns (API keys) ---"
	cd $(BACKEND_DIR) && "$(BACKEND_PY)" -c "
import sys, re, os, glob
from pathlib import Path

src_dirs = ['app']
patterns = [
    (r'sk-[A-Za-z0-9_-]{20,}', 'API key (sk-...)'),
    (r'ghp_[A-Za-z0-9_-]{30,}', 'GitHub token'),
    (r'access_code=[A-Za-z0-9]{8,}', 'plaintext access code'),
    (r'Bearer [A-Za-z0-9._-]{20,}', 'Bearer token'),
    (r'password\s*=\s*['\''\"]?[A-Za-z0-9!@#$%^&*()_+-=]{10,}', 'hardcoded password'),
]
found = False
for d in src_dirs:
    for f in Path(d).rglob('*.py'):
        text = f.read_text(encoding='utf-8', errors='ignore')
        for pat, label in patterns:
            matches = re.findall(pat, text)
            for m in matches:
                print(f'  [{label}] {f}: {m[:40]}...')
                found = True
if not found:
    print('  No secret patterns found.')
"
	@echo "--- Frontend: checking for provider/model leaks ---"
	cd $(FRONTEND_DIR) && node -e "
const fs = require('fs');
const path = require('path');
const searchDirs = ['src'];
const forbidden = ['deepseek', 'ollama', 'gemma', 'api.deepseek.com', 'v4-flash'];
let found = false;
for (const dir of searchDirs) {
    function walk(p) {
        for (const entry of fs.readdirSync(p, {withFileTypes: true})) {
            const fp = path.join(p, entry.name);
            if (entry.isDirectory()) { walk(fp); continue; }
            if (!fp.endsWith('.ts') && !fp.endsWith('.tsx') && !fp.endsWith('.json')) continue;
            const content = fs.readFileSync(fp, 'utf-8');
            for (const term of forbidden) {
                const re = new RegExp(term, 'gi');
                if (re.test(content)) {
                    console.log('  [provider-leak] ' + term + ' in ' + fp);
                    found = true;
                }
            }
        }
    }
    walk(dir);
}
if (!found) console.log('  No provider/model leaks found in frontend source.');
"

e2e-audit:
	@echo "=== Playwright e2e specs ==="
	@ls -1 $(FRONTEND_DIR)/e2e/*.spec.ts | wc -l
	@echo "spec files:"
	@ls -1 $(FRONTEND_DIR)/e2e/*.spec.ts

docker-config:
	@echo "=== Docker Compose config validation ==="
	docker compose -f infra/docker-compose.yml config
