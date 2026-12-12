FROM python:3.12-slim

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY evals ./evals
RUN pip install --no-cache-dir ".[mcp]"

ENV OPSPILOT_HOME=/app \
    OPSPILOT_DATA=/data \
    PYTHONUNBUFFERED=1
VOLUME /data
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s \
  CMD python -c "import os, urllib.request; urllib.request.urlopen(f\"http://localhost:{os.environ.get('PORT', '8000')}/api/health\")"
# Hosts like Render pass the port in $PORT.
CMD ["sh", "-c", "exec opspilot serve --host 0.0.0.0 --port ${PORT:-8000}"]
