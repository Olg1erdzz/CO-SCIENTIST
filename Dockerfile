FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY co_scientist ./co_scientist

RUN pip install .

# Keep dependency installation cached when only runtime model settings change.
COPY config ./config

EXPOSE 7878

ENTRYPOINT ["python", "-m", "co_scientist.cli"]
CMD ["--config", "/app/deploy/co-scientist.toml", "serve", "--host", "0.0.0.0", "--port", "7878"]
