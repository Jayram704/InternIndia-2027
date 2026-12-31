# InternIndia 2027

An open-source tracker for internships and fresher jobs in India. Phases 1
and 2 provide public-feed collection, a README listing, and a local dashboard.
It does not submit applications or send messages.

## Current jobs

Age is the number of days since the tracker first collected a listing, not a
claim about when the employer originally published it. The public jobs
database is retained by the scheduled workflow so this age remains stable.
Personal application statuses are stored separately and stay local.

<!-- INTERNINDIA:START -->

| Company | Role | City | Stipend | Age | Apply |
| --- | --- | --- | --- | --- | --- |

<!-- INTERNINDIA:END -->

## Setup

Python 3.11 is required. Create an environment, install the project, and run
the tests:

```powershell
uv venv --python 3.11
uv sync --dev
Copy-Item .env.example .env
```

Edit `.env` to add board IDs and, optionally, Adzuna API credentials. Do not
put secrets, resumes, or contact data in source control. Configure public
boards as comma-separated `board-id=Company Name` entries:

```dotenv
GREENHOUSE_BOARDS=example=Example Company
LEVER_SITES=example=Example Company
ASHBY_BOARDS=Example=Example Company
```

Collect configured sources and store eligible jobs in SQLite:

```powershell
uv run python -m internindia collect --write
```

The collector defaults to dry-run mode. Use `--dry-run` to fetch without
writing, or `--write` to explicitly allow database writes. Adzuna uses its
India search endpoint and is disabled unless both `ADZUNA_APP_ID` and
`ADZUNA_APP_KEY` are set.

Refresh the generated README table from the local database:

```powershell
uv run python -m internindia readme
```

Run the dashboard locally:

```powershell
uv run streamlit run streamlit_app.py
```

The dashboard supports text search, city/role/source filters, date-added
filtering, and per-job saved/applied/interview/rejected statuses. Job listings
are stored in `data/internindia.sqlite3`; personal statuses use the separate
`data/personal-status.sqlite3`, which is ignored by Git.

## Sources and safety

- Greenhouse, Lever, and Ashby: public job-posting feeds, using the company's
  board ID/site name supplied by the user.
- Adzuna: its documented India jobs search API.
- LinkedIn, Naukri, and Internshala: no scraping or automated access. A future
  manual-import workflow can accept user-provided job links or alert details.
- Generic company-career-page crawling is not enabled. Add a connector only
  where the company explicitly permits automated access.

Feed descriptions are stored and evaluated as untrusted text; they are never
executed or treated as instructions. Obvious fee-charging and expired postings
are excluded. Jobs are deduplicated by source ID and normalized apply URL.
`INTERNINDIA_DRY_RUN=true` is the default, and this project has no email or
application-submission capability.

## Scheduled refresh

The `Refresh jobs` workflow runs every six hours and can also be started
manually. Configure non-secret board IDs in repository Actions variables:
`GREENHOUSE_BOARDS`, `LEVER_SITES`, and `ASHBY_BOARDS` (comma-separated
`board-id=Company Name`). Configure Adzuna credentials as the Actions secrets
`ADZUNA_APP_ID` and `ADZUNA_APP_KEY`; both may be omitted to disable Adzuna.
The workflow writes the public listings database and README table, then
commits only when either changed. Application statuses are never part of that
database or workflow.

## Project phases

1. Job collection and database (complete)
2. README table, scheduled refresh, and local Streamlit dashboard (complete)
3. Resume matching
4. Email drafts and explicitly approved sending
5. Application form filling that stops before submission

No secrets, resumes, or contact data should be committed at any stage.
