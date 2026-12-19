# LifeOS developer commands. Run `make help`.
.DEFAULT_GOAL := help
BACKEND := backend
FRONTEND := frontend
PY := $(BACKEND)/.venv/bin

help: ## Show commands
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

setup: ## Install backend and frontend dependencies, create .env
	@test -f .env || cp .env.example .env
	python3 -m venv $(BACKEND)/.venv
	$(PY)/pip install -e "$(BACKEND)[dev]"
	cd $(FRONTEND) && npm ci

db: ## Start only PostgreSQL in Docker
	docker compose up -d db

migrate: ## Apply database migrations
	cd $(BACKEND) && .venv/bin/alembic upgrade head

migration: ## Create a migration: make migration m="add projects"
	cd $(BACKEND) && .venv/bin/alembic revision --autogenerate -m "$(m)"

api: ## Run the API with reload on :8000
	cd $(BACKEND) && .venv/bin/uvicorn app.main:app --reload --port 8000

web: ## Run the web app with hot reload on :5173
	cd $(FRONTEND) && npm run dev

test: ## Run backend and frontend tests
	cd $(BACKEND) && .venv/bin/pytest -q
	cd $(FRONTEND) && npm test

lint: ## Lint and type-check everything
	cd $(BACKEND) && .venv/bin/ruff check app tests migrations && .venv/bin/ruff format --check app tests migrations && .venv/bin/mypy app
	cd $(FRONTEND) && npm run lint && npm run typecheck

e2e: ## Browser end-to-end tests (needs `make api` and `make web` running)
	cd $(FRONTEND) && npm run test:e2e

backup-db: ## Dump the database to backups/ (Docker Compose stack)
	mkdir -p backups && docker compose exec -T db pg_dump -U $${POSTGRES_USER:-lifeos} -Fc $${POSTGRES_DB:-lifeos} > backups/lifeos-$$(date +%Y%m%d-%H%M).dump

build: ## Production frontend build
	cd $(FRONTEND) && npm run build

up: ## Run the full stack in Docker (http://localhost:8080)
	docker compose up --build -d

up-prod: ## Run with production overrides (put HTTPS in front)
	docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d

down: ## Stop the Docker stack
	docker compose down
