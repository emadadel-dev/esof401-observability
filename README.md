# ESOF401 – From Code to Production: Notes Service

[![CI/CD](https://github.com/USERNAME/esof401-observability/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/USERNAME/esof401-observability/actions)

A small REST API (Python / Flask) that is **packaged** with Docker, **deployed** with a
GitHub Actions pipeline and **observed** with Prometheus + Grafana (metrics) and
Grafana Loki (logs, bonus tool).

| Phase | Tool | Config file |
|---|---|---|
| Packaging | Docker Engine + Compose | `Dockerfile`, `docker-compose.yml`, `gunicorn.conf.py` |
| Deployment (CI/CD) | GitHub Actions → GHCR | `.github/workflows/ci-cd.yml` |
| Monitoring | Prometheus + Grafana | `monitoring/prometheus/*.yml`, `monitoring/grafana/**` |
| Logging (bonus) | Grafana Loki + Grafana Alloy | `logging/loki/loki-config.yml`, `logging/alloy/config.alloy` |

![Architecture](docs/architecture.png)

## API

| Method | Path | Description |
|---|---|---|
| GET | `/health` | Status, version, uptime, owner |
| GET | `/notes` | List notes |
| POST | `/notes` | Create note – body `{"title": "...", "body": "..."}` |
| GET | `/notes/<id>` | Get one note (404 if missing) |
| DELETE | `/notes/<id>` | Delete a note |
| GET | `/slow` | Slow endpoint (0.5–2 s, ~20 % return 503) for latency/error demo |
| GET | `/metrics` | Prometheus metrics |

All logs are written to stdout as one JSON object per line with `level`, `message`,
`request_id`, `path`, `status`, `duration_ms` and `student_id`.

## Run it

Requirements: Docker Desktop (or Docker Engine + Compose v2), 8 GB RAM. Works in GitHub Codespaces too.

```bash
git clone https://github.com/USERNAME/esof401-observability.git
cd esof401-observability
cp .env.example .env          # put your name, student ID and a Grafana password
docker compose up -d --build
docker compose ps             # all containers should be "running", app "healthy"
```

| Service | URL |
|---|---|
| Application | http://localhost:8000/health |
| Prometheus (targets / alerts) | http://localhost:9090/targets, http://localhost:9090/alerts |
| Grafana (login from `.env`) | http://localhost:3000 → Dashboards → ESOF401 |

Generate traffic (normal requests, 4xx, slow requests and 5xx):

```bash
python3 scripts/generate_traffic.py --rounds 200                  # normal mixed traffic
python3 scripts/generate_traffic.py --mode errors --seconds 150   # burst on /slow -> alerts fire
```

During the errors burst, open http://localhost:9090/alerts: `HighErrorRate` and `SlowResponses`
go from *pending* to *firing* for the `/slow` endpoint (rules are evaluated per endpoint).

### Searching logs in Grafana (Explore → Loki)

```logql
{service="app"}                                   # all application logs
{service="app", level="error"}                    # filter by log level
{service="app"} | json | duration_ms > 1000       # slow requests
{service="app"} |= "does-not-exist"               # text search
```

## Run tests locally

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -v
```

## CI/CD pipeline

Every push to `main` runs three jobs:

1. **Build & Test** - install, flake8 lint, 8 pytest tests.
2. **Validate observability config** - `promtool check rules`, `promtool test rules`
   (unit tests for the alerts in `alert.rules.test.yml`) and `docker compose config`.
3. **Package** - only if 1 and 2 passed: build the image, start it and wait until Docker reports
   it *healthy* (smoke test), then push to `ghcr.io/<user>/<repo>` tagged `sha-xxxx` and `latest`.

Pull requests run everything but do not push. Registry login uses the automatic `GITHUB_TOKEN`
(no secrets in the repository), the workflow is read-only by default, and Dependabot
(`.github/dependabot.yml`) proposes updates for pip packages, actions and the base image.

Test the alert rules locally (if Prometheus is installed):

```bash
cd monitoring/prometheus && promtool test rules alert.rules.test.yml
```

## Stop

```bash
docker compose down        # add -v to also delete stored metrics, logs and Grafana data
```

## Repository layout

```
app/main.py                       Flask application and metrics
app/json_logging.py               JSON log formatter (app + gunicorn)
gunicorn.conf.py                  production server settings
tests/test_app.py                 pytest tests
Dockerfile, docker-compose.yml    packaging
.github/workflows/ci-cd.yml       pipeline
monitoring/prometheus/            scrape config, alert rules + their unit tests
monitoring/grafana/               provisioned data sources + dashboard
logging/loki, logging/alloy       log storage + log collector
scripts/generate_traffic.py       traffic generator
docs/architecture.png             architecture diagram
```

_AI assistance: Claude (Anthropic) was used to help draft code and configuration; every file was reviewed, run and explained by the author._
