FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY evals ./evals
RUN pip install --no-cache-dir ".[mcp]"

ENV OPSPILOT_HOME=/app \
    OPSPILOT_DB=/data/opspilot.db \
    OPSPILOT_MAILBOX=/data/mailbox \
    PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')"
CMD ["opspilot", "serve", "--host", "0.0.0.0", "--port", "8000"]
