# Live demo image (Render). The demo serves the precomputed showcase and makes NO model calls,
# so the runtime needs only FastAPI + uvicorn — not docintel or any LLM SDK. Small and fast.
FROM python:3.12-slim

WORKDIR /app

RUN pip install --no-cache-dir "fastapi>=0.115" "uvicorn[standard]>=0.32"

# Only the demo package is needed at runtime (app code + precomputed data + static assets).
COPY demo/ ./demo/

EXPOSE 8000
# Render provides $PORT; default to 8000 for local `docker run`.
CMD ["sh", "-c", "uvicorn demo.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
