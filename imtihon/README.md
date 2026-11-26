# IMTIHON — full-stack quiz platform

Python **Django** backend (Django REST Framework, Simple JWT, Channels, Celery) + **React / TypeScript / Tailwind** frontend.

| Layer | Technology |
|---|---|
| API | Django 6 · DRF · Simple JWT (rotation + blacklist) · django-filter |
| Database | PostgreSQL (Django ORM, migrations, constraints, indexes) |
| Real-time | Django Channels · Daphne (ASGI) · Redis channel layer |
| Background jobs | Celery (+ beat) on Redis |
| AI | Provider-independent service (Anthropic SDK / OpenAI-compatible HTTP / offline fallback) |
| Frontend | React 19 · TypeScript · Vite · Tailwind CSS v4 · React Router 7 · Axios |

---

## 1. Project structure

```
imtihon/
├─ backend/
│  ├─ config/            settings (env-driven), urls, asgi (HTTP+WS), wsgi, celery
│  ├─ apps/
│  │  ├─ core/           base model, permissions, pagination, throttles, error handler, seed command
│  │  ├─ accounts/       custom User (e-mail login, role), UserProfile, UserPreference, JWT auth, password reset
│  │  ├─ quizzes/        QuizCategory, Quiz, QuizQuestion (quiz ↔ bank question), QuizAssignment
│  │  ├─ questions/      Question, AnswerOption + the single shared validator
│  │  ├─ question_bank/  QuestionBank, QuestionCollection, CSV/TSV/JSON importers, export
│  │  ├─ rounds/         QuizRound
│  │  ├─ attempts/       QuizAttempt, AttemptQuestion, UserAnswer, solo engine (server timers)
│  │  ├─ results/        QuizResult, Achievement, UserAchievement, analytics
│  │  ├─ multiplayer/    MultiplayerRoom, MultiplayerParticipant, WS consumer, JWT WS middleware
│  │  ├─ ai_assistant/   providers + use-cases (generate / suggest / review)
│  │  ├─ notifications/  Notification
│  │  ├─ dashboard/      student / creator / admin statistics
│  │  └─ administration/ ActivityLog, PlatformSetting, admin APIs
│  ├─ tests/             92 pytest tests
│  ├─ requirements.txt  .env.example  Dockerfile  manage.py
├─ frontend/
│  └─ src/  components/ (ui, editor) · pages/ · layouts/ · dashboards/ · services/ · hooks/ · contexts/ · i18n/ · themes/ · types/
├─ docker-compose.yml
└─ README.md
```

Business logic lives in each app's `services.py`; views stay thin.

---

## 2. Local setup (Windows / PowerShell)

### Backend

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
Copy-Item .env.example .env       # then edit .env (see below)
```

Generate a secret key and put it in `DJANGO_SECRET_KEY`:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(50))"
```

**PostgreSQL** (default). Create a database and user, e.g. in `psql` as the `postgres` superuser:

```sql
CREATE USER imtihon WITH PASSWORD 'choose-a-password';
CREATE DATABASE imtihon OWNER imtihon;
```

Set `DB_ENGINE=postgresql` and the `POSTGRES_*` values in `.env`, then:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo --with-users   # categories, achievements, demo users (passwords printed once), demo quiz
.\.venv\Scripts\python.exe -m daphne -b 127.0.0.1 -p 8000 config.asgi:application
```

(`manage.py runserver` also works because `daphne` is in `INSTALLED_APPS`; it serves HTTP **and** WebSockets.)

**Redis** (needed for multiplayer across several processes, shared throttling/cache and Celery): set `REDIS_URL=redis://localhost:6379/0`, then run a worker:

```powershell
.\.venv\Scripts\celery.exe -A config worker -B -l info --pool=solo
```

Without `REDIS_URL` the app falls back to an in-memory channel layer and runs Celery tasks inline — fine for one dev process, **not** for production.

### Frontend

Requires Node.js 20+.

```powershell
cd frontend
npm install
npm run dev        # http://localhost:5173 (proxies /api and /ws to Django on :8000)
npm run build      # type-check + production build
npm test           # vitest
```

### Docker (everything at once)

```powershell
Copy-Item backend\.env.example backend\.env   # set DJANGO_SECRET_KEY
docker compose up --build
```

---

## 3. Key rules and how they are enforced

### The 20-question rule
The question bank is **unlimited**. Every individual attempt (solo or multiplayer) has **at most 20 questions**, enforced on the server at four levels:

1. Serializer validation (`question_count` max 20 → HTTP 400).
2. Service layer (`attempts.services._check_count`, `select_questions` caps the sample).
3. Database `CHECK` constraints: `QuizAttempt.question_count BETWEEN 1 AND 20`, `AttemptQuestion.order < 20`, `MultiplayerRoom.question_count BETWEEN 1 AND 20`, `Quiz.questions_per_attempt BETWEEN 1 AND 20`.
4. Tests: `tests/test_attempts.py` (API, service and raw DB insert).

### Answers are never leaked
Live question payloads contain only option ids and texts. Answer submissions return only "accepted" and "late". Correct answers and explanations are available only from `/attempts/{id}/review/` after completion, and only if the author allows it.

### Server-side timers
Questions are served one at a time. Each gets a server `deadline`. Answers arriving after the deadline (plus a 2-second network grace) score 0. Expired questions are closed automatically. In multiplayer the server opens and closes questions for everyone, and a deadline watcher closes them even if nobody answers.

### Permissions
Roles are read from the database row on every request (`apps/core/permissions.py`). A forged `role` claim in a JWT is ignored (tested). Users only ever see their own attempts, results, questions and private quizzes.

---

## 4. CSV / JSON import

`POST /api/question-bank/import/preview/` (multipart `file`) parses the file and returns a row-by-row preview. It saves nothing.
`POST /api/question-bank/import/commit/` saves the (optionally corrected) rows. Each row uses its own savepoint: valid rows are saved, and invalid rows are returned with their errors so they can be fixed and retried.

**Why the previous importer rejected 51 valid rows.** The original code was not available to inspect. Rejecting many valid rows at once is caused by one of these, and each is handled and covered by tests:

| Cause | Handling |
|---|---|
| Hard-coded `,` while Excel (uz/ru/tr/fr/de locales) saves `;` | delimiter auto-detection (`,` `;` TAB `\|`, `sep=` line) |
| UTF-8 **BOM** glued to the first header (`﻿question`) | BOM stripped; UTF-16 and Windows-1251/1254 also detected |
| Only exact English headers accepted | header aliases in all 7 languages (`Savol`, `Вопрос`, `Soru`, `Frage`, `سؤال`, `Variant A`, `To'g'ri javob`, …) |
| Fixed number of option columns | any 2–10 options, empty trailing cells ignored |
| Correct answer in one format only | index (0- or 1-based, detected per file), letter (`B`, `b)`, `AC`, `A, C`), answer text, `*`/`✓` markers, true/false words |
| Multi-line quoted cells broken by naive line splitting | real CSV parser |

`tests/test_import.py::test_regression_51_rows_all_accepted` builds such a file: 51 rows, BOM, `;`, Uzbek headers, letter answers, 3–5 options, quoted cells containing `;` and newlines. All 51 rows import.

Recommended CSV columns: `question,type,option_a…option_j,correct,explanation,difficulty,time_limit,points,topic,tags`. Unknown columns are ignored and reported.

**JSON** export (`/api/quizzes/{id}/export/`, `/api/question-bank/export/?type=json`) uses the `imtihon.questions` v1 format: quiz settings, rounds, and every question field. Re-importing it reproduces the quiz (round-trip test). The importer also accepts plain lists and common alternative key names.

Limits: 5 MB and 10,000 rows per file (configurable). File type is checked by extension, binary content (for example `.xlsx`) is rejected, and imports are rate-limited.

---

## 5. Multiplayer protocol

1. REST: `POST /api/multiplayer/rooms/` (host), `POST /api/multiplayer/rooms/join/ {code, nickname}`.
2. WebSocket: `ws://<host>/ws/multiplayer/<CODE>/?token=<JWT access>`. Anonymous users and non-members are rejected (4401/4403). Membership is re-checked on every message.
3. Client → server: `start`, `next`, `end_question`, `finish`, `kick` (host only), `answer {option_ids}`, `sync`, `ping`.
4. Server → client: `state`, `question` (with `deadline` and `server_time` for clock-skew correction), `answer_ack`, `answer_progress`, `question_result` (correct ids + leaderboard), `finished`, `error`.

Every participant gets a real `QuizAttempt`, so multiplayer results land in the same results and analytics tables.

---

## 6. AI assistant

Set `AI_PROVIDER=anthropic` with `AI_API_KEY` (Claude via the official `anthropic` SDK, default model `claude-opus-5-5`, structured JSON output, server-side refusal fallback enabled), or `AI_PROVIDER=openai` with `AI_MODEL` (and optionally `AI_BASE_URL`) for any OpenAI-compatible endpoint. Keys never reach the browser.
With no provider, `/api/ai/status/` explains what is missing. The offline generator still builds fill-in-the-blank and true/false questions from pasted text, estimates difficulty and timers, and runs ambiguity heuristics. Generated questions are always returned for editing and saved only when the user chooses.

---

## 7. API overview (all under `/api/`)

`auth/` register · login · refresh · logout · me · me/preferences · me/password · me/avatar · password-reset(+confirm)
`quizzes/` CRUD · publish · unpublish · archive · duplicate · questions · add-questions · reorder · move-question · export · import-json · assignments
`rounds/` CRUD · reorder — `categories/` — `questions/` CRUD · duplicate · bulk-delete · topics · preview · image
`question-bank/` banks · collections · import/preview · import/commit · export
`attempts/` start · current · answer · finish · review — `results/` list · summary · progress · achievements · quiz/{id}/stats · quiz/{id}/leaderboard
`multiplayer/rooms/` — `ai/` status · generate · suggest · review — `notifications/` — `dashboard/` student · creator · admin
`admin/` users · quizzes (moderate) · activity-logs · settings · reports — `health/`

---

## 8. Verification status

| Item | Status |
|---|---|
| Backend test suite (92 tests: auth, permissions, quizzes, questions, bank, CSV/JSON import, 20-question limit, answers, scoring, unauthorized access, multiplayer over WebSockets, AI fallback) | **passing** — run on **SQLite** |
| `manage.py check`, migrations, Daphne server smoke test (HTTP + WS rejection) | passing |
| PostgreSQL | **not verified in this environment**: PostgreSQL 18 is installed and running here, but no credentials were available. Configure `.env` and run `pytest` again. |
| Redis / Celery worker | **not verified**: Redis is not installed here. Tests used the in-memory channel layer. |
| Live AI provider | **not verified**: no API key configured. The `anthropic` package could not be imported on this machine because Windows Application Control blocks the `pydantic_core` DLL. The OpenAI-compatible path and the offline fallback are tested. |
| Frontend (`npm run build`, `npm test`) | **not run**: Node.js is not installed on this machine. |

---

## 9. Production deploy

See **[DEPLOY.md](DEPLOY.md)** (Uzbek): `docker-compose.prod.yml`, host Nginx + certbot, `deploy/deploy.sh`, backups, systemd alternative.
`python manage.py check --deploy` includes IMTIHON-specific checks (SQLite, missing Redis, console e-mail, non-HTTPS origins, default admin URL, NUM_PROXIES).
Install dev/test tools with `pip install -r requirements-dev.txt`.
