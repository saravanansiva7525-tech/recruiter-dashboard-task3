# Recruiter Dashboard and Application API

Simulated recruitment portal (Swynex Full Stack Internship, Task 03). All data is synthetic.

## Run
Needs Python 3.10+. No packages to install.

    python app.py            # then open http://127.0.0.1:8000
    python tests/test_api.py # 8 automated tests

On some systems use `python3`. To reset the data, stop the server and delete the `output/` folder.

## Features
- Status cards with counts (All, Pending, Open, Closed) that filter the table
- Filters by role and reviewer role, and search by application ID
- Recruiter review screen with allowed status actions
- Read-only viewer mode, enforced by the API as well as the screen
- Changes saved to a working copy with an audit log; mobile-friendly layout

## API
| Method | Path | Purpose | Errors |
|---|---|---|---|
| GET | /api/applications?status=&role=&reviewer_role=&q= | List and filter | 400, 422 |
| GET | /api/applications/{id} | One application | 404 |
| POST | /api/applications | Create (status must be pending) | 400, 409, 422 |
| PATCH | /api/applications/{id}/status | Change status; header `X-Reviewer-Role: recruiter` | 400, 403, 404, 409, 422 |
| GET | /api/stats | Counts by status | |

Example (macOS/Linux):

    curl -X PATCH http://127.0.0.1:8000/api/applications/APPLICATION-0001/status \
      -H "X-Reviewer-Role: recruiter" -d '{"status":"open"}'

## Workflow: original to output
1. `data/practice-data.csv` (24 records, 5 fields) is the original and is never modified.
2. `app.py` loads and validates it.
3. Filters and review actions run through the API.
4. Changes go to `output/working-data.csv` and `output/audit-log.jsonl`.
5. Samples of both are in `evidence/`.

`data/mock-input.json` holds the same 24 records as the CSV.

## Baseline from the earlier task
The earlier API code was not used; a baseline API was rebuilt from the supplied input, as the learning guide allows.

## Assumptions (my decisions, not given in the brief)
- Status flow: pending -> open or closed; open -> closed; closed is final.
- Only a recruiter may change status.
- "Acting as" is the current user. The `reviewer_role` column is record data and does not grant permission.
- `submitted_date` is described as ISO date/time, but the supplied values are placeholders ("Submitted Date 1").
  They are kept unchanged, so there is no date sorting or date filtering.

## Validation
See `evidence/validation-results.csv` (T01 normal, T02 missing/empty, T03 constraint violation),
the screenshots beside it, and `evidence/unit-test-log.txt`.

## Limitations
- The role header is a simulation, not authentication. Do not deploy this publicly.
- CSV storage suits a single local server, not multiple instances.
- No pagination, editing of other fields, or deletion.
- The create endpoint has no form on the dashboard.

## Tools
Python standard library, HTML/CSS/JavaScript, Playwright (screenshots only). Built with AI assistance (Claude).
