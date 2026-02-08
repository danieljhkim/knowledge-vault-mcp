PYTHON ?= python3
PIPX ?= pipx
VENV_DIR ?= .venv
VENV_PYTHON := $(VENV_DIR)/bin/python
PIP := $(VENV_PYTHON) -m pip

.PHONY: help venv install dev-install test run serve clean

help:
	@echo "Targets:"
	@echo "  make install      Install/upgrade CLI via pipx"
	@echo "  make venv         Create local virtual environment"
	@echo "  make dev-install  Install editable package into .venv"
	@echo "  make test         Run test suite (.venv)"
	@echo "  make run          Bootstrap server and print discovered tools (.venv)"
	@echo "  make serve        Run MCP stdio server (installed note-vault-mcp command)"
	@echo "  make clean     Remove local caches and test artifacts"

install:
	$(PIPX) install --force -e .

venv:
	$(PYTHON) -m venv $(VENV_DIR)

dev-install: venv
	$(PIP) install -e . --no-build-isolation

test: dev-install
	$(VENV_PYTHON) -m pytest -q

run: dev-install
	$(VENV_PYTHON) -c "from server.main import create_server; s=create_server(); print('server=', s.name, 'version=', s.version); print('tools=', [t['name'] for t in s.list_tools()])"

serve:
	note-vault-mcp --config config/config.yaml

clean:
	rm -rf .pytest_cache .ruff_cache __pycache__ logs/audit.sqlite3
	find . -type d -name "__pycache__" -prune -exec rm -rf {} +
