.PHONY: install test lint demo verify-local

install:
	python -m pip install -e ".[dev]"

test:
	python -m pytest -q

lint:
	python -m ruff check src tests scripts

demo:
	python -m taxi_pipeline.cli demo

verify-local: test
	python scripts/build_portfolio_preview.py --verify
	python -m compileall -q src tests scripts
