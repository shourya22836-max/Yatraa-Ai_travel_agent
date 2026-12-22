# RoamRare

**Discover Hidden Places. Travel Your Way.**

RoamRare pairs a Next.js/React travel interface with a **Python FastAPI backend** and PostgreSQL. Its seven-step visual planner, hidden-gem recommendations, editable timelines, interactive maps, travel chat, saved collections, and budget/premium modes remain intact.

## Architecture

Browser → same-origin `/api/*` gateway → **FastAPI / Uvicorn** → private Drizzle repository → PostgreSQL.

- **`backend/main.py`** owns all HTTP endpoints. Pydantic validates request and response contracts; FastAPI generates OpenAPI and interactive documentation.
- **`backend/planning.py`** handles destination ranking, travel distances, group budgets, and day-by-day itineraries. `backend/intelligence.py` handles optional OpenAI calls and explicit curated fallbacks. Generated writing cannot change calculated costs or coordinates.
- **`backend/security.py`** manages the existing HttpOnly browser-session cookie, same-origin JSON writes, request size limits, and per-session rate limits.
- **`backend/storage.py`** communicates over private process pipes with `backend/storage-worker.ts`. This small adapter is the only database access layer, using the project's existing Drizzle client, connection pool, and schema. It accepts named operations, not arbitrary queries; there is no additional public storage API.
- **`src/app/api/[...path]/route.ts`** is a transport-only gateway. The old TypeScript travel API handlers and planning implementation have been removed. It forwards request methods, relevant headers, the RoamRare session cookie, status codes, and responses. It does not duplicate planning or storage logic.
- **`data/destinations.json`** is the shared editorial source for both the UI and Python service. No second catalog needs synchronization.

## Run the application

Requirements: Node.js 22+, Python 3.11+ with pip, and PostgreSQL. Managed local mode uses a Unix socket (Linux/macOS).

1. Install JavaScript dependencies with `npm install`.
2. Copy `.env.example` to `.env` and configure `DATABASE_URL`. Keep the existing database and cookie domain to retain saved records.
3. Ensure the tables match `src/db/schema.ts` using `npx drizzle-kit push`. **This backend migration requires no schema changes or data conversion.** Drizzle Kit and the running service both read the same `DATABASE_URL`; no database credentials are hardcoded in the configuration.
4. Run `python3 -B backend/run.py --prepare` to prepare the pinned Python dependencies. This is automatic during `npm run build`. Packages are cached under the current user's cache directory, not installed into system Python.
5. Run `npm run dev` for development. For production, build with `npm run build` and use the platform-managed startup.

The first API request starts one Uvicorn process per Next.js server process on a private socket. Concurrent first requests share startup. Both Uvicorn and its storage worker shut down with their parent. A failed backend returns an error rather than silently reverting to the former TypeScript backend.

### Run FastAPI independently

From the project root, run `python3 -B backend/run.py --host 127.0.0.1 --port 8000`. It loads server-side settings from `.env`. Open `http://127.0.0.1:8000/api/docs` to use the standalone API.

Alternatively, install `backend/requirements.txt` into a Python virtual environment, then run `python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000`. The repository adapter also requires the project's Node dependencies and `DATABASE_URL`.

Set **`ROAMRARE_FASTAPI_URL=http://127.0.0.1:8000`** in the frontend environment to forward to that independently managed service. No browser changes or cross-origin cookies are needed. For a separate backend deployment, set `ROAMRARE_PUBLIC_ORIGIN` to the frontend's public origin, enable `ROAMRARE_COOKIE_SECURE=true`, and terminate TLS at the trusted ingress. Keep `OPENAI_API_KEY` and `DATABASE_URL` server-side. For multiple API workers, replace the bounded in-process limiter with a shared rate limiter.

## API

Interactive Swagger UI: **`/api/docs`** · ReDoc: **`/api/redoc`** · OpenAPI schema: **`/api/openapi.json`**.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/health` | Checks FastAPI plus PostgreSQL access to both application tables. Returns 503 when unavailable. |
| `GET /api/destinations` | Curated catalog with optional `q` and `tag` filters. |
| `GET /api/destinations/{id}` | Destination details, guidance, sources, and image descriptions. |
| `GET /api/recommendations` | Real AI configuration status and connected booking providers. |
| `POST /api/recommendations` | Match typed preferences with places; return server-calculated group estimates. |
| `GET /api/saved` | List this browser's saved destination IDs. |
| `POST /api/saved`, `DELETE /api/saved` | Save or remove a destination by `destinationId`. |
| `GET /api/trips` | Read this browser's saved itineraries. |
| `POST /api/trips` | Build and persist a trip (`destinationId`, `preferences`). |
| `PATCH /api/trips` | Edit a single activity or rebuild a trip's budget/balanced/premium style. |
| `DELETE /api/trips` | Delete an owned trip by `id`. |
| `POST /api/chat` | Contextual travel chat with optional recent history and current destination. |

Responses use the original camel-case JSON contract. No private session identifiers are returned in trip payloads. Mutations require `Content-Type: application/json`. Validation errors use status 422; ownership failures return 404; stale concurrent edits return 409; per-session limits return 429 with `Retry-After`. API data is never publicly cached.

## Compatibility and data honesty

The migration reuses `roamrare_session`, `roam_trips`, and `roam_saved_destinations` as-is. Existing itineraries, including older records without an explicit generation mode, remain readable and editable. There is no export/import step, destructive migration, or new login requirement.

The catalog covers selected Indian destinations, not the whole world. Unsupported destinations are clearly labeled as alternative suggestions. Crowd levels are editorial estimates, not live counts. Destination images identify illustrative photography where appropriate.

Without `OPENAI_API_KEY`, recommendations, itineraries, and chat use clearly labeled curated guidance. With a key, optional OpenAI Responses API integration supports ranking, validated itinerary writing, and conversational guidance. Missing, invalid, or unavailable provider output falls back safely. No booking providers are connected; external booking links are not confirmed availability or verified quotes.

All costs are planning estimates. Unknown departure cities exclude arrival/return costs. Road estimates use straight-line distance × 1.35, ₹105/L, car efficiency of 15 km/L, bike efficiency of 40 km/L, and a car toll allowance of ₹1.20/km. The road-trip calculator permits custom assumptions. Check actual routes, fares, permits, advisories, and provider terms before booking.

## Tests and validation

- `python3 -B backend/run.py --test`: Python tests for API contracts, validation, budgets, matching, AI fallback, session isolation, legacy-record compatibility, and real PostgreSQL create/edit/delete flows. Uses disposable private sessions. Requires the database tables to exist.
- `npx next typegen`, `npm exec tsc -- --noEmit --pretty false`, `npm run build`: type and production checks.
- `node scripts/smoke-test.mjs`: desktop and mobile browser tests against the running preview, including exact-date planning, saved places, persisted edits, premium replanning, map rendering, calculator, chat, and browser isolation. Set `TEST_BASE_URL` to test a different deployment. Browser setup: `npx playwright install --with-deps chromium`.
