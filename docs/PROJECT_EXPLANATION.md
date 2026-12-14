# SentinelOps | Architecture and demonstration guide

SentinelOps groups synthetic login anomalies into incidents that an analyst
can review. A login can match several rules. The dashboard counts correlated
incidents separately from the matching rows shown in **Rule details**.

## Data flow

```mermaid
flowchart LR
    G[Seeded login simulator] --> C[CSV]
    G --> K[Local Kafka]
    C --> P[Pathway graph]
    K --> P
    P --> L[Live SQLite outputs]
    P --> F[Static CSV outputs]
    P --> H[Pathway checkpoints]
    C --> R[Python reference replay]
    R --> F
    C --> U[Custom rules]
    L --> U
    L --> I[Incident correlation]
    F --> I
    U --> I
    I --> A[Flask API]
    A <--> S[SQLite accounts and inbox]
    A <--> D[Optional PostgreSQL history]
    A <--> W[React dashboard]
    A -. selected measurements .-> M[Optional Groq]
    M -. findings for review .-> A
```

The Linux launcher starts a simulator, one Pathway graph, Flask and React.
Kafka mode adds a local broker. The same seven built-in outputs support
live monitoring and static tests. The Python reference replay provides
an independent comparison. Start the unified graph through
`scripts/sentinel.sh` for the demonstration.

| Stage | Implementation | What to verify |
| --- | --- | --- |
| Input | `backend/log_generator.py`, `backend/kafka_feed.py` | Each simulated row has an event ID, account, location, timestamp, outcome, device and IP. |
| Detection | `backend/pipeline.py`, `backend/detections.py` | Failed logins, restricted locations, repeated failures, after-hours success, failure bursts, failure followed by success and rapid travel produce separate outputs. |
| Live storage | `backend/stream_state.py` | SQLite applies changes at completed processing times. The run directory holds checkpoints for restart. |
| Custom checks | `backend/custom_engine.py` | Enabled policies evaluate an input snapshot. The engine validates configuration before use. |
| Correlation | `backend/correlation.py` | Signals group by account and fixed 15-minute window. Multiple distinct signals are required and weak combinations are excluded. |
| History | `backend/incident_store.py`, `backend/incidents.sql`, `backend/event_archive.py` | Source and incident ID identify a case. An evidence change creates a new report version. Raw login retention is opt-in. |
| Access | `backend/auth.py`, `backend/notifications.py` | Local sessions enforce viewer, analyst and admin permissions. The inbox tracks read state per account. |
| Investigation | `backend/reports.py`, `backend/investigator.py` | Local evidence remains available without AI. Optional findings cite rule IDs returned by read-only checks. |

## From detection to decision

```mermaid
sequenceDiagram
    participant D as Dashboard
    participant A as Flask
    participant P as PostgreSQL
    participant G as Optional Groq
    D->>A: Select incident and evidence version
    A->>P: Fetch saved facts
    P-->>A: Saved evidence
    A-->>D: Local report
    opt Analyst requests AI review
        D->>A: Request analysis for current version
        A->>G: Provide available checks and rule catalog
        G-->>A: Select checks
        A->>A: Validate selection and compute local results
        A->>G: Send selected measurements
        G-->>A: Return hypotheses and citations
        A->>P: Save only if evidence is still current
        A-->>D: Display findings or report a conflict
    end
    D->>A: Submit analyst note and case revision
    A->>P: Record change and audit entry
```

A rule match indicates a reason to investigate. It cannot establish
compromise. Travel may reflect VPN use, and several matching rules can
describe the same sign-in. Check original events before resolving a case.
An approved remediation records a human decision. SentinelOps performs
no external enforcement.

## Demonstration on WSL 2

Complete the [setup and PostgreSQL configuration](../README.md) first.
Use synthetic data and a dedicated local demonstration database. Leave
the Groq key blank and automatic reports disabled for an offline review.
For the optional log archive, set `SENTINELOPS_ARCHIVE_LOGS=1` before launch.

1. **Prepare roles.** Run the following commands from the checkout. Enter
   passwords at the prompts. Choose fresh names for the two demonstration
   accounts because `set` also updates existing users.

   ```bash
   .venv-linux/bin/python -m backend.auth bootstrap
   .venv-linux/bin/python -m backend.auth set demoanalyst analyst
   .venv-linux/bin/python -m backend.auth set demoviewer viewer
   bash scripts/sentinel.sh start
   ```

2. **Show the overview.** Sign in as the analyst at
   [localhost:3000](http://localhost:3000). Wait for rule outputs and
   archive synchronization. Use the time selector, inspect a bar, and
   compare the run total to **Incidents**. The chart follows the latest
   incident in the data. The rule-output count measures availability.
3. **Explain a detection.** Select a recent incident. Compare its timeline
   with **Rule details**. The timeline shows the latest match per rule.
   If live activity is sparse, use the seeded demo below.
4. **Review evidence.** Open the saved report, compare its version with
   the selected incident and download the text report. Show the local
   checks. A live Groq request is optional and outside automated testing.
5. **Record a decision.** In incident history, open a current case, assign
   it, change its status to Investigating and add an evidence-based note.
   Propose a remediation. In a separate browser profile, use the admin
   account to review pending approvals. Show the audit entry.
6. **Check permissions.** Sign in as the viewer. Verify that raw logs,
   rule administration and AI requests are unavailable. Check the inbox.
7. **Finish.** Stop the launcher with Ctrl+C. For a restart demonstration,
   follow the [resume instructions](OPERATIONS.md#live-state-and-restart-on-wsl)
   with the exact live directory printed by the launcher.

## Reproducible presentation dataset

Stop the live launcher first to free ports 3000 and 5000. With the accounts
already created, run these commands in the repository root. Keep this API
terminal open.

```bash
mkdir -p simulation
demo=$(mktemp -d "$PWD/simulation/demo-XXXXXXXX")
py=.venv-linux/bin/python
"$py" -m backend.log_generator --output "$demo/logs.csv" --seed 42 --start 2026-12-01T09:00 --count 500 --interval 0
"$py" -m backend.pipeline --folder "$demo" --mode static
SENTINELOPS_DATA_DIR="$demo" SENTINELOPS_SOURCE="$(basename "$demo")" GROQ_API_KEY='' SENTINELOPS_AUTO_REPORT_LIMIT=0 "$py" -m backend.api
```

In a second terminal run `npm --prefix frontend start`. This finite example
keeps evidence stable while demonstrating approvals. Existing custom
rules may affect totals. Stop both terminals with Ctrl+C.

For measured results, test boundaries and the WSL acceptance checklist,
see [Verification](VERIFICATION.md).
