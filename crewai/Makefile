.PHONY: format lint test live_test clean

format:
	ruff format crewai_tinyfish tests
	ruff check --fix crewai_tinyfish tests

lint:
	ruff check crewai_tinyfish tests
	ruff format --check crewai_tinyfish tests
	mypy crewai_tinyfish

test:
	pytest tests -v -m "not live"

live_test:
	pytest tests -v -m live

clean:
	rm -rf build dist *.egg-info .pytest_cache .mypy_cache .ruff_cache
	find . -type d -name __pycache__ -exec rm -rf {} +
