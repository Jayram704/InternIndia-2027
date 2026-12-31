# InternIndia 2027

An open-source tracker for internships and fresher jobs in India. Phases 1
through 3 provide public-feed collection, a README listing, a local dashboard,
and private resume matching. It does not submit applications or send messages.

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

Resume matching supports local PDF and DOCX text extraction. To enable the
optional CrewAI integration, install its dependencies with
`uv sync --extra agents --dev`. Put a PDF or DOCX resume in the ignored
`resumes/` folder, then review and save the extracted profile in the dashboard.
Scanned PDFs need OCR, which is not enabled.

Edit `.env` to add board IDs and, optionally, Adzuna API credentials. The
default public feeds are Greenhouse `enterpret` and `instawork`, Lever
`Wayground`, and Ashby `sarvam` and `span`. These exact boards were checked
against their public endpoints on 2026-12-31 and returned India-located jobs;
openings can change. Set a feed variable to an empty value to disable that
provider or replace it with your own comma-separated `board-id=Company Name`
entries. Do not put secrets, resumes, or contact data in source control:

```dotenv
GREENHOUSE_BOARDS=enterpret=Enterpret,instawork=Instawork
LEVER_SITES=Wayground=Wayground
ASHBY_BOARDS=sarvam=Sarvam,span=SPAN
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

The dashboard defaults to internship/fresher roles with no more than one year
of required experience. Senior, lead, manager, and level 2/3 titles are
excluded. Unclear listings are available under **Needs review**. Search checks
title, company, and extracted skills only; city, role, source, and date remain
separate filters. The dashboard reports the remaining job and company counts.
Cards show the match score, the source's posted date (or “Not disclosed”), an
Apply link, and a local status defaulting to `not saved`. Job listings are
stored in `data/internindia.sqlite3`; personal statuses use the separate
`data/personal-status.sqlite3`, which is ignored by Git. The reviewed resume
profile and cached match insights use the separate, ignored
`data/personal-profile.sqlite3`; match scores are calculated in the dashboard
and are not written to the public jobs database.

Resume matching compares skills listed in the reviewed profile with recognized
skills in each job, reports missing skills and explicit batch-year concerns,
and never infers experience. Jobs without recognized skill requirements score
0. An explicit batch-year mismatch also sets the score to 0. For optional
CrewAI insights, set `INTERNINDIA_MATCH_MODEL` and the provider key in `.env`.
The dashboard's top-match limit is configurable from 0 to 50. Only the top
positive rule-based matches are sent, and only sanitized profile fields and
structured job facts are included; raw job descriptions are not sent. Insights
are cached in the ignored personal database. Without a configured model, the
dashboard uses rule-based scores only.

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
`board-id=Company Name`). If unset, the workflow uses the verified public
default boards above. Configure Adzuna credentials as the Actions secrets
`ADZUNA_APP_ID` and `ADZUNA_APP_KEY`; both may be omitted to disable Adzuna.
The workflow writes the public listings database and README table, then
commits only when either changed. Application statuses are never part of that
database or workflow.

## Project phases

1. Job collection and database (complete)
2. README table, scheduled refresh, and local Streamlit dashboard (complete)
3. Resume matching (complete)
4. Email drafts and explicitly approved sending
5. Application form filling that stops before submission

No secrets, resumes, or contact data should be committed at any stage.
