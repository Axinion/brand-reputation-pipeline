FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.lock ./
RUN python -m pip install -r requirements.lock && useradd --create-home --uid 10001 appuser
COPY pyproject.toml config.py database.py ./
COPY analytics ./analytics
COPY api ./api
COPY evaluation ./evaluation
COPY nlp/__init__.py nlp/sentiment_engine.py nlp/taxonomy.py ./nlp/
COPY pipeline ./pipeline
COPY reports ./reports
COPY scrapers ./scrapers
RUN python -m pip install . && mkdir -p /app/runtime && chown -R appuser:appuser /app/runtime
USER 10001:10001
# Synthetic snapshot is built locally from authored fixtures; no live data or model download.
RUN python -m pipeline.cli demo
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/live',timeout=3)"
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
