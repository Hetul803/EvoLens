PYTHON ?= python3
NPM ?= npm
API_HOST ?= 127.0.0.1
API_PORT ?= 8000
WEB_PORT ?= 3000
VENV ?= .venv
VENV_PYTHON := $(VENV)/bin/python
ENGINE_PATH := packages/evolens_engine/src

.DEFAULT_GOAL := help

.PHONY: help install install-python install-web test test-backend check check-python check-web \
	dataset-list dataset-fetch dataset-prepare reference-build showcase-build dev dev-api dev-web \
	start stop status docker-up docker-down env-check release-check release-package security-check \
	clean

help: ## Show available development commands
	@awk 'BEGIN {FS = ":.*## "; printf "EvoLens commands:\n"} /^[a-zA-Z_-]+:.*## / {printf "  %-16s %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: install-python install-web ## Install Python and frontend dependencies

install-python: ## Install EvoLens and Python development dependencies
	$(PYTHON) -m venv $(VENV)
	$(VENV_PYTHON) -m pip install --upgrade pip
	@if [ "$$(uname -s)" = "Linux" ]; then \
		$(VENV_PYTHON) -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.13.0; \
	fi
	$(VENV_PYTHON) -m pip install -r requirements-dev.lock
	$(VENV_PYTHON) -m pip install --no-deps --no-build-isolation -e .

install-web: ## Install locked frontend dependencies
	$(NPM) --prefix apps/web ci

test: test-backend ## Run the backend and scientific-engine tests

test-backend: ## Run pytest
	$(VENV_PYTHON) -m pytest

check: check-python check-web ## Run all Python and frontend quality gates

check-python: ## Run Ruff, formatting, and mypy checks
	$(VENV_PYTHON) -m ruff check .
	$(VENV_PYTHON) -m ruff format --check .
	$(VENV_PYTHON) -m mypy packages/evolens_engine/src apps/api

check-web: ## Run frontend lint, type checking, and production build
	$(NPM) --prefix apps/web run lint
	$(NPM) --prefix apps/web run typecheck
	$(NPM) --prefix apps/web run build

security-check: ## Audit locked dependencies and tracked source for common secret patterns
	$(VENV_PYTHON) -m pip_audit -r requirements.lock
	$(NPM) --prefix apps/web audit --audit-level=high
	$(VENV_PYTHON) scripts/release_check.py --privacy-only

env-check: ## Validate current or template environment safety
	PYTHONPATH=.:$(ENGINE_PATH):$${PYTHONPATH:-} $(VENV_PYTHON) scripts/env_check.py

release-check: ## Run the complete public-release validation gate
	PYTHONPATH=.:$(ENGINE_PATH):$${PYTHONPATH:-} $(VENV_PYTHON) scripts/release_check.py

release-package: ## Write an ignored release report under .evolens/release
	PYTHONPATH=.:$(ENGINE_PATH):$${PYTHONPATH:-} $(VENV_PYTHON) scripts/release_package.py

dataset-list: ## List registered real public datasets and local readiness
	PYTHONPATH=$(ENGINE_PATH):$${PYTHONPATH:-} $(VENV_PYTHON) scripts/datasets.py list

dataset-fetch: ## Fetch and verify a public dataset (requires DATASET=<id>)
	@test -n "$(DATASET)" || (echo "DATASET is required; run 'make dataset-list'" >&2; exit 2)
	PYTHONPATH=$(ENGINE_PATH):$${PYTHONPATH:-} $(VENV_PYTHON) scripts/datasets.py fetch --dataset "$(DATASET)"

dataset-prepare: ## Prepare a deterministic real-data derivative (requires DATASET=<id>)
	@test -n "$(DATASET)" || (echo "DATASET is required; run 'make dataset-list'" >&2; exit 2)
	PYTHONPATH=$(ENGINE_PATH):$${PYTHONPATH:-} $(VENV_PYTHON) scripts/datasets.py prepare --dataset "$(DATASET)"

reference-build: ## Build a traceable public reference result (requires DATASET=<id>)
	@test -n "$(DATASET)" || (echo "DATASET is required; run 'make dataset-list'" >&2; exit 2)
	PYTHONPATH=$(ENGINE_PATH):$${PYTHONPATH:-} $(VENV_PYTHON) scripts/datasets.py reference --dataset "$(DATASET)"

showcase-build: reference-build

dev: ## Start the API and web development servers together
	API_HOST=$(API_HOST) API_PORT=$(API_PORT) WEB_PORT=$(WEB_PORT) ./scripts/dev.sh

start: ## Build and start persistent local API and web services
	API_HOST=$(API_HOST) API_PORT=$(API_PORT) WEB_PORT=$(WEB_PORT) ./scripts/start-local.sh

stop: ## Stop persistent local API and web services
	./scripts/stop-local.sh

status: ## Report local service process and health status
	./scripts/status-local.sh

dev-api: ## Start only the FastAPI development server
	PYTHONPATH=$(ENGINE_PATH):$${PYTHONPATH:-} $(VENV_PYTHON) -m uvicorn apps.api.main:app --reload --host $(API_HOST) --port $(API_PORT)

dev-web: ## Start only the Next.js development server
	NEXT_PUBLIC_API_BASE_URL=$${NEXT_PUBLIC_API_BASE_URL:-http://$(API_HOST):$(API_PORT)} \
		$(NPM) --prefix apps/web run dev -- --port $(WEB_PORT)

docker-up: ## Build and start the local container stack
	docker compose up --build

docker-down: ## Stop the local container stack
	docker compose down

clean: ## Remove reproducible build and test caches (not data or run state)
	$(VENV_PYTHON) -m pytest --cache-clear >/dev/null 2>&1 || true
	find . -type d -name __pycache__ -prune -exec rm -r {} +
	rm -rf .mypy_cache .pytest_cache .ruff_cache apps/web/.next
