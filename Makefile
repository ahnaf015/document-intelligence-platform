.DEFAULT_GOAL := help
.PHONY: help setup lint format type test check hooks clean

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

setup:  ## Create the virtualenv and install dev dependencies
	uv sync --extra dev
	uv run pre-commit install

lint:  ## Lint with ruff
	uv run ruff check .

format:  ## Auto-format with ruff
	uv run ruff format .
	uv run ruff check --fix .

type:  ## Type-check with mypy
	uv run mypy

test:  ## Run tests with coverage
	uv run pytest

check: lint type test  ## Run the full gate: lint + types + tests (what CI runs)

hooks:  ## Run all pre-commit hooks against all files
	uv run pre-commit run --all-files

clean:  ## Remove caches and build artifacts
	rm -rf .ruff_cache .mypy_cache .pytest_cache htmlcov .coverage coverage.xml build dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
