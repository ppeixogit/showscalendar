# 🎸 Showscalendar

**Every show in São Paulo, the moment it is announced — straight into your calendar.**

Showscalendar watches ticket platforms, venue agendas and promoter sites in
São Paulo, deduplicates what it finds, enriches each show with the artist's
origin country and genres, and publishes the result as **filterable ICS
calendar feeds** that you subscribe to in Google Calendar, Apple Calendar, or
any calendar app that supports URL subscriptions.

> ## 🚧 STATUS: IN PROGRESS
>
> This project is **in progress** — an early v1. It works end-to-end locally,
> but several parts are deliberately rough and being improved:
>
> | Area | Status |
> | --- | --- |
> | Pipeline (scrape → dedupe → enrich → ICS) | ✅ Working, tested |
> | Portal + calendar feeds with filters | ✅ Working |
> | Sympla (token API / listing scrape) | 🟡 Best-effort — verify coverage |
> | Eventim (internal search endpoint) | 🟡 Experimental — shape may change |
> | Venue / promoter HTML scrapers | 🟡 Heuristic — selectors may need tuning per site |
> | Google Cloud deployment | 🟡 Script provided; persistent storage (GCS FUSE / Cloud SQL) is a TODO |
> | Social-media monitoring (announcement teasers) | ⬜ Not started (planned) |
> | Google Calendar API push (instant sync) | ⬜ Not started (planned) |
>
> Expect gaps and wrong data — check the portal before trusting your calendar.

---

## How it works

```
 ┌──────────────┐   ┌───────────────┐   ┌──────────────┐   ┌───────────────┐
 │ Ticket       │   │ Venue         │   │ Promoter     │   │ Social media  │
 │ platforms    │   │ agendas       │   │ agendas      │   │ (planned)     │
 │ Sympla       │   │ Tokio Marine  │   │ 30e          │   │ Instagram, X  │
 │ Eventim      │   │ Espaço Unimed │   │              │   │               │
 │              │   │ Cine Joia     │   │              │   │               │
 └──────┬───────┘   └──────┬────────┘   └──────┬───────┘   └──────┬────────┘
        └──────────────────┴──────────────────┴──────────────────┘
                                    │ every ~10 min (Cloud Scheduler)
                                    ▼
                     ┌──────────────────────────┐
                     │  Normalize + dedupe      │  fingerprint: artist+venue+date
                     └────────────┬─────────────┘
                                  ▼
                     ┌──────────────────────────┐
                     │  Enrich (MusicBrainz)    │  artist country → origin
                     │  + manual overrides      │  tags → genre buckets
                     └────────────┬─────────────┘
                                  ▼
                     ┌──────────────────────────┐
                     │  SQLite database         │
                     └────────────┬─────────────┘
                                  ▼
            ┌─────────────────────┴──────────────────────┐
            ▼                                            ▼
   Portal (FastAPI + HTML)                    ICS feeds (filterable by URL)
   /                                            /calendar.ics
                                               /calendar.ics?origin=korea
                                               /calendar.ics?genre=metal
```

The reason this can be faster than Songkick: Songkick waits for events to
reach its own ingestion pipeline, while Showscalendar polls the *primary
sources* (the venue, the promoter, the ticket platform) directly every few
minutes — the same places that announce a show first.

## Calendar feeds

Each filter combination is its own calendar subscription. Pick the ones you
want and add **each URL** to your calendar app:

| What you get | Feed URL |
| --- | --- |
| Everything in São Paulo | `/calendar.ics` |
| International acts | `/calendar.ics?origin=international` |
| 🇰🇷 Korean acts (K-pop) | `/calendar.ics?origin=korea` |
| 🇯🇵 Japanese acts (J-pop/J-rock) | `/calendar.ics?origin=japan` |
| 🇬🇧 English-speaking acts | `/calendar.ics?origin=english` |
| 🇧🇷 Brazilian acts | `/calendar.ics?origin=brazil` |
| Genre: metal | `/calendar.ics?genre=metal` |
| K-pop *and* rock (OR) | `/calendar.ics?genre=k-pop&genre=rock` |
| Korean *and* K-pop | `/calendar.ics?origin=korea&genre=k-pop` |

Available `origin` values: `brazil`, `international`, `korea`, `japan`,
`english`, `other`, `unknown`. Available `genre` values: `k-pop`, `j-pop`,
`rock`, `metal`, `pop`, `mpb`, `samba`, `sertanejo`, `funk`, `rap`,
`eletronica`, `jazz`, `forro`, `gospel`, `classical`.

The portal's homepage lists every ready-made URL with live counts and has a
builder for custom combinations.

### Adding to your calendar

* **Google Calendar** → Settings ⚙️ → *Add calendar* → *From URL* → paste the feed URL.
* **Apple Calendar** (iPhone/Mac) → Settings → *Accounts* → *Add Account* → *Other* → *Add Subscribed Calendar* → paste the feed URL.
* The same URL works in Outlook, Thunderbird, Fantastical, etc. — add as many feeds as you like.

> ⚠️ **Refresh latency:** the portal updates within minutes, but Google
> Calendar polls URL-subscribed calendars on *its* schedule (can take up to
> 12–24h). Apple Calendar refreshes faster. A Google Calendar API push
> integration for near-instant Google sync is on the roadmap.

## Quickstart (local)

```bash
git clone <this repo>
cd showscalendar

python -m venv .venv
.venv\Scripts\activate          # Windows   |  source .venv/bin/activate  (macOS/Linux)
pip install -r requirements.txt

copy .env.example .env          # Windows   |  cp .env.example .env       (macOS/Linux)
# edit .env: set ADMIN_TOKEN (and SYMPLA_TOKEN if you have one)

python run.py                   # serves on PORT from .env (default 8080)
```

Then open <http://localhost:8080> and trigger a first refresh:

```bash
curl -X POST -H "X-Admin-Token: change-me" http://localhost:8080/admin/refresh
```

Run the tests with `python -m pytest -q`.

### Docker

```bash
docker compose up --build
```

## Deploying to Google Cloud

See [`deploy/gcloud.sh`](deploy/gcloud.sh):

```bash
gcloud auth login
gcloud config set project YOUR_PROJECT_ID
PROJECT_ID=YOUR_PROJECT_ID ADMIN_TOKEN=some-secret ./deploy/gcloud.sh
```

This builds the Docker image, deploys the app to **Cloud Run** (São Paulo
region), and creates a **Cloud Scheduler** job that calls `/admin/refresh`
every 10 minutes — so announcements are caught around the clock.

> 🟡 TODO (in progress): Cloud Run's filesystem is ephemeral, so the SQLite
> database currently resets when the instance is recreated. The script has
> the GCS-FUSE volume steps commented out — create the bucket and uncomment
> them (or switch to Cloud SQL/Firestore) before relying on the deployed
> instance for real use.

## Configuration

All settings come from environment variables — see [`.env.example`](.env.example):

| Variable | Default | Purpose |
| --- | --- | --- |
| `DB_PATH` | `data/shows.db` | SQLite database location |
| `ADMIN_TOKEN` | `change-me` | Protects `POST /admin/refresh` and override endpoints |
| `PORT` | `8080` | Web server port |
| `SYMPLA_TOKEN` | *(empty)* | Sympla public API token (producer-scoped; falls back to HTML scrape) |
| `ENABLED_PROVIDERS` | `sympla,eventim,tokio-marine,espaco-unimed,cine-joia,trinta-e` | Which sources run on refresh |
| `LOOKAHEAD_DAYS` | `545` | How far ahead scrapers collect |
| `MUSICBRAINZ_USER_AGENT` | `showscalendar/0.1 …` | Required by the MusicBrainz API |

## Sources

| Source | Type | Status |
| --- | --- | --- |
| [Sympla](https://www.sympla.com.br/eventos/sao-paulo-sp) | ticket platform | 🟡 producer API only for now — the public listing is JS-rendered (headless browser planned) |
| [Eventim Brasil](https://www.eventim.com.br) | ticket platform | 🟡 experimental — talks to the website's internal JSON endpoint |
| [Tokio Marine Hall](https://www.tokiomarinehall.com.br) | venue | ✅ agenda on the homepage |
| [Espaço Unimed](https://www.espacounimed.com.br/agenda-de-shows/) | venue | ✅ server-rendered agenda |
| [Cine Joia](https://cinejoia.com.br) | venue | 🟡 anti-bot check blocks plain scraping |
| [30e](https://30e.com.br) | promoter | 🟡 experimental |
| Instagram / X announcements | social | ⬜ planned |

> T4F's website is currently a "coming soon" placeholder and its tickets moved
> to Tickets For Fun, which is JS-rendered — both need a headless-browser
> provider (roadmap). The parser understands the date formats those venues use
> (`13 dez`, `20 de dezembro, às 17h`) and infers the year.

**Adding a source** is usually a one-dict change in
[`app/scrapers/venues.py`](app/scrapers/venues.py) /
[`app/scrapers/promoters.py`](app/scrapers/promoters.py) — the generic
extractor finds any block on the agenda page that contains a Brazilian date.

## API

| Endpoint | Description |
| --- | --- |
| `GET /` | Portal (event list, feed URLs, custom feed builder) |
| `GET /calendar.ics?origin=&genre=` | Calendar feed (repeatable params) |
| `GET /api/events` | Upcoming shows as JSON |
| `GET /api/overrides` | Manual classification overrides |
| `GET /healthz` | Health check |
| `POST /admin/refresh` | Run all scrapers (requires `X-Admin-Token`) |
| `POST /admin/override` | Fix an artist's country/genres (`{"artist","country","genres"}`) |
| `DELETE /admin/override/{artist}` | Remove an override |

## Roadmap (in progress)

- [ ] Persistent database on Cloud Run (GCS FUSE volume or Cloud SQL)
- [ ] Social-media monitoring for true "announcement day" coverage
- [ ] Google Calendar API push sync for instant updates on Google
- [ ] Ticket sale dates / price monitoring with change alerts
- [ ] More venues and promoters (Allianz Parque, Audio, Move Concerts, Powerline…)
- [ ] Per-venue ICS feeds and calendar categories
- [ ] A proper frontend build instead of the single template

## Known limitations

* Venue/promoter extraction is **heuristic** — websites redesign, and when
  they do, a source silently yields fewer shows. Check source counts on the
  portal after refreshes.
* Eventim's endpoint is not public API; it can break without notice
  ([pyventim](https://codeberg.org/openevent/pyventim) is a maintained
  alternative worth adopting).
* Origin/genre classification comes from MusicBrainz and is only as good as
  its data; ambiguous artists may be wrong until someone adds an override.
* Sympla's official API is producer-scoped; there is no free "all events in
  São Paulo" API, hence the scrape fallback.
* Google Calendar's refresh cadence for URL feeds is outside our control.

## License

[MIT](LICENSE)
