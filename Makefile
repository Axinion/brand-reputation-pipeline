.PHONY: install demo test lint evaluate serve build benchmark
install:
	python -m pip install -r requirements-test.lock
	python -m pip install -e . -c requirements-test.lock
demo:
	brand-pipeline demo
test:
	pytest --cov=config --cov=database --cov=pipeline --cov=analytics --cov=api --cov=nlp.evaluator --cov=nlp.sentiment_engine --cov=nlp.aspects --cov=evaluation --cov=scrapers --cov=reports.report_generator --cov=reports.render_template --cov-report=term-missing --cov-report=xml
lint:
	ruff check .
	ruff format --check .
	mypy config.py pipeline/contracts.py
evaluate:
	brand-pipeline evaluate
serve:
	brand-pipeline serve
build:
	docker build -t brand-reputation:0.2.0rc1 .
benchmark:
	python -m scripts.benchmark
