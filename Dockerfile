FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY co_scientist ./co_scientist
COPY config ./config

RUN pip install .

RUN mkdir -p /app/data

EXPOSE 7878

ENTRYPOINT ["python", "-m", "co_scientist.cli"]
CMD ["serve", "--host", "0.0.0.0", "--port", "7878"]
