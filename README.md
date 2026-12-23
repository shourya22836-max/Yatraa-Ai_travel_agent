# RoamRare

**Discover Hidden Places. Travel Your Way.**

RoamRare pairs a **Node.js + React (Next.js App Router)** travel interface with a **Python FastAPI backend**, **LangGraph** workflow orchestration, optional **OpenRouter** AI, and **Supabase** persistence. Its visual design, theme, seven-step planner, hidden-gem recommendations, editable timelines, interactive maps, travel chat, saved collections, and budget/balanced/premium modes remain unchanged.

## Architecture

Browser → same-origin `/api/*` gateway (Node.js/Next.js) → **FastAPI / Uvicorn** → **LangGraph** (`StateGraph` + optional **OpenRouter** `/chat/completions`) → private Supabase adapter → **Supabase**.

- **`src/components/*` & `src/app/*`** run on Node.js and React 19 with the existing theme and UI untouched.
- **`backend/main.py`** owns all HTTP endpoints. Pydantic validates request and response contracts; FastAPI generates OpenAPI and interactive documentation.
- **`backend/planning.py`** handles parameter-complete destination ranking (party, travellers, days, exact dates/month, interests, typed `startCity` or GPS coordinates, destination, transport, budget, and style), travel distances, group budgets, and day-by-day itineraries.
- **`backend/graph.py`** orchestrates recommendations, itinerary generation, and contextual travel chat as compiled **LangGraph** `StateGraph` workflows with conditional routing and deterministic fallback edges.
- **`backend/intelligence.py`** integrates with **OpenRouter** (`OPENROUTER_API_KEY` / `OPENROUTER_MODEL`) and feeds responses into the LangGraph nodes. Generated text cannot change server-calculated costs, coordinates, or activity IDs.
- **`backend/security.py`** manages the HttpOnly browser-session cookie, same-origin JSON writes, request size limits, and per-session rate limits.
- **`backend/storage.py`** communicates over private process pipes with **`backend/storage-worker.ts`**. The worker uses `@supabase/supabase-js` (configured via `src/db/index.ts`) with server-only `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`. It accepts only named allowlisted operations—never arbitrary queries or public Supabase browser access.
- **`supabase/schema.sql`** defines `roam_saved_destinations` and `roam_trips` with Row Level Security enabled. (`src/db/schema.ts` and `drizzle.config.ts` remain compatible if you also manage schema via `SUPABASE_DB_URL` or `DATABASE_URL`.)
- **`src/app/api/[...path]/route.ts`** is a transport-only gateway forwarding methods, session cookie, relevant headers, status codes, and responses to FastAPI.
- **`data/destinations.json`** is the shared editorial source for both the UI and Python service.

## Run the application

Requirements: Node.js 22+, Python 3.11+ with pip, and a Supabase project.

1. Install JavaScript dependencies with `npm install`.
2. Copy `.env.example` to `.env` and configure `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` (and optionally `OPENROUTER_API_KEY` and `OPENROUTER_MODEL`).
3. Create the tables in your Supabase project by running [`supabase/schema.sql`](supabase/schema.sql) in the **Supabase SQL Editor** (or use `npx drizzle-kit push` with `SUPABASE_DB_URL` / `DATABASE_URL`).
4. Run `python3 -B backend/run.py --prepare` to prepare the pinned Python dependencies (including `langgraph`). This runs automatically during `npm run build`.
5. Run `npm run dev` for development. For production, build with `npm run build` and start with `npm run start`.

The first API request starts one Uvicorn process per Next.js server process on a private Unix socket. Both Uvicorn and its Supabase storage worker shut down with their parent.

### Run FastAPI independently

From the project root, run `python3 -B backend/run.py --host 127.0.0.1 --port 8000`. Open `http://127.0.0.1:8000/api/docs` for Swagger UI. Set **`ROAMRARE_FASTAPI_URL=http://127.0.0.1:8000`** in the frontend environment to forward requests to that standalone server.

Keep `SUPABASE_SERVICE_ROLE_KEY` and `OPENROUTER_API_KEY` strictly server-side (never `NEXT_PUBLIC_`). For multiple API workers, replace the bounded in-process limiter with a shared rate limiter.

## API

Interactive Swagger UI: **`/api/docs`** · ReDoc: **`/api/redoc`** · OpenAPI schema: **`/api/openapi.json`**.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Checks FastAPI plus Supabase access to both application tables. Returns 503 when unavailable. |
| `GET /api/destinations` | Curated catalog with optional `q` and `tag` filters. |
| `GET /api/destinations/{id}` | Destination details, guidance, sources, and image descriptions. |
| `GET /api/recommendations` | AI configuration status (`aiAvailable`, `provider: "openrouter"`, `orchestrator: "langgraph"`). |
| `POST /api/recommendations` | LangGraph recommendation flow tailored to all user preferences; server-calculated estimates. |
| `GET /api/saved`, `POST /api/saved`, `DELETE /api/saved` | List, save, or remove a destination for this browser session. |
| `GET /api/trips`, `POST /api/trips`, `PATCH /api/trips`, `DELETE /api/trips` | Full CRUD for this browser's saved itineraries (optimistic locking returns `409` on concurrent edit). |
| `POST /api/chat` | LangGraph contextual travel chat with optional recent history and current destination. |

## OpenRouter & LangGraph fallback behavior

- Without `OPENROUTER_API_KEY`, all three LangGraph workflows route directly to deterministic curated nodes and label responses clearly as curated.
- With `OPENROUTER_API_KEY`, OpenRouter (`https://openrouter.ai/api/v1/chat/completions`, default model `openai/gpt-4.1-mini`) receives all trip parameters (`party`, `travellers`, `days`, `dateMode`/`startDate`/`endDate`/`month`, `interests`, `startCity`/`coordinates`, `destination`/`recommend`, `transport`, `budget`, `style`).
- Any timeout, HTTP error, or invalid JSON output automatically routes back to the deterministic curated result without breaking the app or altering calculated costs/coordinates.

## Tests and validation

- `python3 -B backend/run.py --test`: Python unit and integration tests for planning, all-parameter personalization, OpenRouter/LangGraph workflows, fallback handling, and Supabase CRUD (requires Supabase env vars & tables for `test_api.py`).
- `npx next typegen`, `npm exec tsc -- --noEmit --pretty false`, `npm run lint`, `npm run build`: type, lint, and production checks.
- `node scripts/smoke-test.mjs`: desktop and mobile Playwright smoke tests against the running preview.
