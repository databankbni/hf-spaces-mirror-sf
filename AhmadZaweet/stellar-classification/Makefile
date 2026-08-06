.PHONY: install install-dev test lint types demo docker docker-cli clean run export-onnx

install:
	mamba env create -f environment.yml && mamba env update -f environment.yml

install-dev: install
	mamba run -n stellar-env pre-commit install

test:
	mamba run -n stellar-env pytest --cov=src --cov-report=term tests/

lint:
	mamba run -n stellar-env ruff check .
	mamba run -n stellar-env ruff format --check .

lint-fix:
	mamba run -n stellar-env ruff check . --fix
	mamba run -n stellar-env ruff format .

types:
	mamba run -n stellar-env mypy src/

demo:
	mamba run -n stellar-env python app.py

run:
	mamba run -n stellar-env python main.py

docker:
	docker compose up

docker-cli:
	docker compose run cli-test

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	rm -rf .pytest_cache .ruff_cache .mypy_cache coverage.xml htmlcov/

export-onnx:
	mamba run -n stellar-env env PYTHONPATH=. python scripts/export_onnx.py
