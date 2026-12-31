# InternIndia 2027

An open-source tracker for internships and fresher jobs in India. The project
is being built in phases; this first phase provides public-feed collection and
local SQLite storage. It does not submit applications or send messages.

## Phase 1: collection and database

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

Collect configured sources and store eligible jobs in the local database:

```powershell
uv run python -m internindia collect
```

The `--dry-run` option prints the collection summary without writing job
records. The environment also defaults to dry-run mode; pass `--write` to
explicitly permit SQLite writes:

```powershell
uv run python -m internindia collect --write
```

Adzuna uses its India search endpoint. Set both `ADZUNA_APP_ID` and
`ADZUNA_APP_KEY` to enable it. The API key is used only for the request and is
never written to the database or logs.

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
`INTERNINDIA_DRY_RUN=true` is the default, and this phase has no email or
application-submission capability.

## Planned phases

1. Job collection and database (current)
2. README job table, six-hour GitHub Actions refresh, and Streamlit dashboard
3. Resume matching
4. Email drafts and explicitly approved sending
5. Application form filling that stops before submission

No secrets, resumes, or contact data should be committed at any stage.
