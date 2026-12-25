# ---------- Stage 1: install dependencies ----------
FROM python:3.12-slim AS builder
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---------- Stage 2: small runtime image ----------
FROM python:3.12-slim
LABEL org.opencontainers.image.title="notes-service" \
      org.opencontainers.image.description="ESOF401 notes API with metrics and JSON logs"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000
WORKDIR /app

# copy only the installed packages from the builder stage
COPY --from=builder /install /usr/local
COPY app/ ./app/
COPY gunicorn.conf.py .

# run as a non-root user (security best practice)
RUN useradd --create-home appuser
USER appuser

EXPOSE 8000

# Docker marks the container "unhealthy" if /health stops answering
HEALTHCHECK --interval=15s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/health').status==200 else 1)"

# gunicorn = production WSGI server; settings + JSON logging in gunicorn.conf.py
CMD ["gunicorn", "--config", "gunicorn.conf.py", "app.main:app"]
