# Dockerfile - recipe for the foxdash backend container.
# Small official Python image; no compilers needed for our packages.
FROM python:3.12-slim

# Don't write .pyc files; print logs immediately instead of buffering.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /app

# Install dependencies first: Docker caches this layer, so rebuilding after
# a code change is fast.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the app and the default config.
COPY app ./app
COPY config ./config

# Run as an unprivileged user, not root (container hardening).
# /data is the one folder the app may write to (remembered address lookups).
# Docker's named volume copies this folder's owner the first time it is made.
RUN useradd --system --no-create-home foxdash \
    && mkdir /data && chown foxdash /data
ENV FOXDASH_DATA=/data
USER foxdash

EXPOSE 8080

# Docker marks the container "unhealthy" if this check fails.
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8080/api/health',timeout=3)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
