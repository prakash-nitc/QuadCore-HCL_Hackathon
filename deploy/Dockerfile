# ResolveIQ backend (FastAPI). Build from the repo root:
#   docker build -f deploy/Dockerfile -t resolveiq-api .
#   docker run -p 8000:8000 -e GROQ_API_KEY=... -e RESOLVEIQ_SECURITY_ANALYST_KEY=... resolveiq-api
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
COPY . .
ENV PORT=8000
# bootstrap seeds SQLite and builds the Chroma index on first start (idempotent), then serves the API
CMD python -m resolveiq.bootstrap && uvicorn resolveiq.api.main:app --host 0.0.0.0 --port ${PORT}
