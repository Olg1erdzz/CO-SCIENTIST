# Co-Scientist

AI Co-Scientist is a research platform for turning a natural-language goal into literature-grounded hypotheses, reviews, rankings, and a final synthesis.

## What you can do

- Enter a research goal and start a run
- Watch progress through planning, literature, hypotheses, review, ranking, and report
- Read ranked hypotheses and the final report
- Browse every retrieved paper, open the source, and search the corpus
- Add your own API key and choose a provider and model in Settings
- Revisit past runs and export Markdown or JSON

Supported providers: OpenRouter, OpenAI, Anthropic, Google Gemini, DeepSeek, and any OpenAI-compatible endpoint.

## Quick start

Python 3.11–3.13:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
co-scientist init
co-scientist serve --host 127.0.0.1 --port 7878
```

Open `http://127.0.0.1:7878/`.

You can paste a key in **Settings**, or set a server key in `.env`. The app starts without a key; launching a run asks you to add one.

Keys entered in the browser stay in that browser and are sent per request. They are not written to the research database, logs, or API responses.

## Production deploy

```bash
cp .env.example .env
# optional: set a server-side provider key
mkdir -p data
docker compose up -d --build
```

The container serves the UI and API on `127.0.0.1:7878` and stores SQLite plus artifacts in `./data`. Put the service behind HTTPS if it is reachable beyond the host.

Do not run multiple writers against the same SQLite file.

Caddy overlay:

```bash
docker network create co-scientist-web
docker compose -f compose.yaml -f compose.caddy.yaml up -d --build
```

## CLI

```bash
co-scientist run "your research question" --n 2 --wall-clock 3600 --budget-usd 10
co-scientist list
co-scientist status <session_id>
co-scientist report <session_id>
```

## Tests

```bash
pytest co_scientist/tests/unit -q
ruff check co_scientist
```

## License

Apache-2.0. Font licenses live in `co_scientist/web/static/fonts/`.
