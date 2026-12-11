.PHONY: setup check format
setup:
	python3.12 -m venv .venv
	.venv/bin/python -m pip install uv==0.13.13
	cd apps/api && ../../.venv/bin/uv sync --locked
	cd apps/web && npm ci --ignore-scripts
check:
	cd apps/api && .venv/bin/ruff check . && .venv/bin/ruff format --check . && .venv/bin/mypy . && .venv/bin/python -m pytest -q
	cd apps/web && npm run check
	sh infra/scripts/test-launcher.sh
	sh infra/scripts/test-launch-runtime.sh
	python3 infra/scripts/test-openwebui-modes.py
	python3 infra/scripts/test-n8n-workflows.py

.PHONY: check-launcher
check-launcher:
	sh infra/scripts/test-launcher.sh
	sh infra/scripts/test-launch-runtime.sh
format:
	cd apps/api && .venv/bin/ruff format .
	cd apps/web && npm run format

DC = docker compose --env-file .env -f infra/docker-compose.yml
OWUI_DC = docker compose --env-file .env -f integrations/openwebui/docker-compose.yml
.PHONY: init-env up down status backup test-db
init-env:
	sh infra/scripts/init-env.sh
up:
	$(DC) --profile automation up --build -d --wait --wait-timeout 240
down:
	$(DC) down
status:
	$(DC) ps
backup:
	@sh infra/scripts/backup.sh
test-db:
	sh infra/scripts/test-db.sh

.PHONY: smoke
smoke:
	python3 infra/scripts/smoke.py

.PHONY: launcher
launcher:
	sh infra/scripts/install-launcher.sh

.PHONY: setup-code reset-password
setup-code:
	@$(DC) run --rm --no-deps -T owner-cli setup-code
reset-password:
	@$(DC) run --rm --no-deps owner-cli reset-password

.PHONY: automation n8n-import
automation:
	$(DC) --profile automation up --build -d --wait --wait-timeout 240

n8n-import:
	$(DC) --profile automation exec -T n8n sh -c 'for f in /workflows/*.json; do n8n import:workflow --input="$$f"; done'

.PHONY: openwebui openwebui-down
openwebui:
	$(OWUI_DC) up -d --wait --wait-timeout 180
openwebui-down:
	$(OWUI_DC) down

.PHONY: prune
prune:
	docker image prune -f
	docker buildx prune -f
	@docker images --filter=reference='hqtest*' -q | while read -r id; do docker rmi -f "$$id"; done
