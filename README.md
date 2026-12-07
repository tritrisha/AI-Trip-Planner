# TripWise AI

TripWise AI helps travellers discover destinations in India and abroad and build editable itineraries with INR budgets. The local app includes 76 curated destinations across India and 12 other countries, semantic and keyword search, source-linked itinerary drafts, accounts, saved trips and travel preferences.

## Run locally

Use Python 3.13 and Node.js 22 or newer. From the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.lock
./scripts/local-backend.sh
```

The first run downloads the public MiniLM model and embeds the catalog. The script reuses a project-local PostgreSQL instance if it exists, honors an explicit `DATABASE_URL`, and otherwise uses SQLite. No API keys are needed for local search or the rule-based planner.

In a second terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open [TripWise AI](http://127.0.0.1:3000), the [API reference](http://127.0.0.1:8000/docs), or the [catalog readiness endpoint](http://127.0.0.1:8000/ready).

## Architecture

```mermaid
flowchart LR
  Browser --> Next["Next.js UI"]
  Next --> API["FastAPI"]
  API --> Auth["Accounts and preferences"]
  API --> Search["BM25 and MiniLM retrieval"]
  API --> Planner["Itinerary planner and validator"]
  Search --> DB[("PostgreSQL or SQLite")]
  Auth --> DB
  Planner --> DB
  Planner --> Agent["Gemini tools, when configured"]
  Search --> Planner
  API --> Weather["Open-Meteo and OpenRouteService"]
  Seed["Curated destination catalog"] --> DB
```

The browser uses a same-origin Next.js rewrite to reach the API. The backend calculates cost and validates schedules. Accounts use Argon2id password hashing and expiring HTTP-only session cookies. The API checks ownership on private records and uses revision checks for itinerary edits. Signed-in activity persists in the database. Guest drafts and preferences can be saved in the current browser.

The search engine supports BM25, CPU MiniLM embeddings and reciprocal rank fusion. Personalized ranking combines retrieval relevance, stated interests, budget, trip length and account history. When pgvector is installed, PostgreSQL computes cosine similarity. SQLite and PostgreSQL without pgvector use exact cosine similarity in Python. With 152 chunks the implementation uses a scan.

## Catalog and evaluation

`backend/data/destinations.tsv` is an authored seed catalog. Each destination links to a Wikivoyage guide search. The catalog offers two retrievable chunks per destination, one for the overview and one for activities. Re-run ingestion after editing the catalog. Content checksums invalidate the corresponding vectors when a chunk changes.

Budget figures are illustrative local estimates. Flights, intercity transport, actual lodging inventory, permits and opening-hour checks require separate verification. Photos link to their creators in the destination detail view.

After running migrations and ingestion:

```sh
.venv/bin/python -m pytest -q backend/tests
.venv/bin/python -m evaluation.retrieval
```

The committed `evaluation/results.json` contains a measured local run across 51 manually authored catalog queries. Most queries name landmarks from the catalog and have one labeled relevant destination. This is a smoke benchmark and favors literal overlap. User studies and independent relevance judgments are pending. Keyword and hybrid each reached Recall@5 of 0.9804 on this set. MRR@5 was 0.9804 for keyword, 0.9346 for hybrid, and 0.7948 for personalized hybrid. These results do not establish a personalization lift.

## Optional provider configuration

Copy the required settings from `.env.example` into a root `.env` for the local backend. The launcher loads it on restart, with exported variables taking precedence. For deployment, set these variables in the host environment. Gemini requires both `GEMINI_API_KEY` and a supported `GEMINI_MODEL`; the optional agent uses retrieved catalog chunks and returns a proposal that goes through backend validation. Set `BASE_URL` to override the Gemini API base, for example `https://generativelanguage.googleapis.com/v1beta`. A custom endpoint must support Gemini's `generateContent` request format and `x-goog-api-key` header. A host URL without a path gets `/v1beta` appended automatically. For AI Credit or another OpenAI-compatible gateway, set `LLM_API_FORMAT=openai`, the provider’s `BASE_URL`, `AICREDIT_API_KEY` (or `LLM_API_KEY`), and `LLM_MODEL`. This gateway must support Chat Completions tool calls. Without a key and model the planner handles a limited set of natural-language requests locally. OpenRouteService requires `OPENROUTESERVICE_API_KEY`. The weather endpoint uses Open-Meteo for destinations with coordinates. Review each provider’s usage and licensing terms for your deployment.

## Deployment

### Vercel, Render, and Supabase

Use Vercel for `frontend/`, Render for the FastAPI service, and Supabase for Auth and PostgreSQL. In Supabase, enable email/password sign-in and configure the Auth Site URL to your public Vercel URL. Local confirmation links can use an allowed redirect URL. If confirmation is enabled, users confirm their email and then sign in from the same browser to import their guest search history.

Set these on Render:

- `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` from the same Supabase project.
- `DATABASE_URL` from **Connect → Session pooler** (port 5432). Use the database password and add `sslmode=require` to the URL query.
- `SUPABASE_SECRET_KEY` if you enable in-app account deletion. Keep this key and the database URL server-side.
- `TRIPWISE_ALLOWED_ORIGINS` set to the HTTPS Vercel origin and `TRIPWISE_SECURE_COOKIES=1`.

Disable the Supabase Data API for this project if you do not use it elsewhere. TripWise accesses tables through the FastAPI service and a direct SQL connection, with access scoped by its authenticated session. If you keep the Data API enabled, remove public API access to the TripWise tables before deploying.

Enable pgvector in Supabase with `CREATE EXTENSION IF NOT EXISTS vector;`. Then run `python -m alembic upgrade head` and `python -m backend.app.ingest --embed` with Render's environment. Set `TRIPWISE_BACKEND_URL` to the public Render URL on Vercel before building.

Guest searches are stored in the current browser and uploaded after a successful sign-in. An interrupted import can be retried by opening Trip search history. The server treats repeated imports of the same guest search for an account as one record. Bookmarked itineraries saved separately by guests are outside this import. Existing TripWise password accounts require a separate identity and data migration. Starting with a fresh Supabase database leaves the existing local database available.

### General hosting configuration

The app is currently local. A hosting setup can use a Node host for `frontend/`, a Python host for FastAPI, and a managed PostgreSQL database with pgvector. Provision the database and run `CREATE EXTENSION IF NOT EXISTS vector`, then run Alembic and catalog ingestion as a release step. Run the API with the host-provided port, for example:

```sh
.venv/bin/python -m uvicorn backend.app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
```

Build the frontend with `TRIPWISE_BACKEND_URL` configured. Set `TRIPWISE_SECURE_COOKIES=1` and supply the public HTTPS frontend address in `TRIPWISE_ALLOWED_ORIGINS`. Configure managed database backups and inspect `/ready` before routing public traffic. A local PostgreSQL dump and restore recovered all 60 destinations and 120 embeddings. CI runs the API tests and the production frontend build.

Open work before public launch includes email verification and account recovery or managed auth, shared rate limiting across backend workers, hosted monitoring and a managed-database restore exercise, verified transport and opening-hour data, key-backed tests for Gemini and routing, and real-user feedback collection. No public deployment or user metrics are available yet.

## Group trips

Sign in and open **Groups** to create a trip or join with an invite. Only members can see a group's links and notes. The group owner can add or update a shared Google Photos album and an expense project URL, or generate a replacement invite. Members can record places they visited and add shared notes.

Open the album from TripWise and contribute in Google Photos. Enable **Collaborate** in the album settings if group members should be able to add pictures. TripWise stores the album URL. Google Photos manages access and uploads. The **Splitwise** section opens the separate expense project URL supplied by the group owner.

Invites use the origin where TripWise runs. A localhost invite works on the machine running the app. For people on other devices, use the app's hosted URL.

International itineraries still show local-cost estimates in INR. They exclude airfare, intercity travel, visa fees, and live currency conversion.

## City search and transport

The planner searches cities with a fuzzy local catalog and Open-Meteo's GeoNames geocoding endpoint. Choose **Anywhere** to leave a city unspecified. The itinerary planner can suggest a catalog destination or create an editable draft for a city outside the catalog. The date range determines itinerary duration up to 14 days.

Choose specific cities and a start date to compare flights and trains. Add an end date for round-trip flight search and a separate return rail estimate. Prices are per adult in INR and appear separately from the itinerary's local budget.

Set `SERPAPI_API_KEY` in the root `.env` to enable live flight offers via the Google Flights API on SerpApi. Nearby airports are selected using scheduled passenger airport data from [OurAirports](https://ourairports.com/data/) (public domain). When live offers are unavailable, the app can show a distance-based budgeting range and a Google Flights link.

Train price ranges are illustrative for supported corridors. Use the linked rail operator to check actual fares and seat availability for the chosen dates. GeoNames lookup through [Open-Meteo Geocoding](https://open-meteo.com/en/docs/geocoding-api) requires no key for local non-commercial use.


## Trip search history

TripWise saves submitted itinerary, description, and transport searches. Open **Trip search history** from the planner or **Saved** to edit a search, run it again, or remove it. Signed-in searches are private to the account. Guest searches stay in the current browser. Add an optional description under the city fields. The configured AI provider writes the morning, afternoon, and evening schedule using the description and TripWise's destination and trek evidence. TripWise validates the schedule length and keeps cost calculations and source links separate. If AI output is unavailable or invalid, the app labels the local draft. Supported trek routes include trailhead access, hiking and return logistics, and source links. Other areas display a route-verification checklist. Trek fees and transfers need separate quotes.

## World map

Click the world map to discover a nearby GeoNames city, or choose **Surprise me** for a random catalog destination. **Plan a trip** below the map carries the selected city into the planner. The distance shown is a straight-line distance from the selected point. Supported catalog destinations include things to do and an illustrative local budget.

Leaflet displays [OpenStreetMap tiles](https://operations.osmfoundation.org/policies/tiles/). The local city index is a derived subset of [GeoNames cities15000 and countryInfo](https://download.geonames.org/export/dump/) (CC BY 4.0). It contains names, coordinates, country names and directory population figures.

## Split bills

Open **Split bills** to add people and track expenses locally in your browser. Choose who paid and who shares each bill. Amounts use integer paise, with any leftover paise assigned in participant order so the shares add up exactly.

Open **Expenses** inside a TripWise group to add bills and see the shared ledger. Members can refresh the ledger to see each other's changes. The person who entered an expense or the group owner can remove it. The external Splitwise link is available in the group overview.
