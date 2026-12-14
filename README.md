# 🛡️ CyberSecurity-Anomaly-WatchDog

**Real-time Cyber Security Threat Detection & Monitoring System**

CyberSecurity-Anomaly-WatchDog is a comprehensive real-time anomaly detection system designed to identify security threats from continuous log streams. Leveraging the power of **Pathway** for high-throughput data processing and a modern **React** dashboard for visualization, it provides immediate insights into potential security incidents such as failed logins, impossible travel, and blacklisted location access.

---

## Ubuntu 22.04 local setup

See the [architecture and demonstration guide](PROJECT_EXPLANATION.md)
and [verification and benchmark guide](VERIFICATION.md). For the full
local suite with Kafka and isolated PostgreSQL, use `bash ubuntu.sh verify`
after completing the verification prerequisites.

Use a Linux checkout with Python 3.10, python3-venv, Node.js 22 and npm.
Keep it separate from the Windows checkout because npm installs platform-specific
dependencies. From the repository root run

```bash
bash ubuntu.sh setup
bash ubuntu.sh check
bash ubuntu.sh start
```

Setup creates `.venv-ubuntu` and installs the locked frontend dependencies.
The check runs the backend tests including static Pathway comparison, React tests
and a frontend production build. The manual Ubuntu application check workflow
runs the same setup and checks without credentials.

Start launches the simulator, Pathway, Flask and React. Open
[the dashboard](http://localhost:3000) and use Ctrl+C in the launcher terminal
to stop all four processes. Each run keeps its data under a new
`simulation/live-*` directory. The original root CSV files stay unchanged.
For AI summaries, configure the ignored backend `.env` in the Linux checkout.

## Live state and restart on Ubuntu

Fresh runs use `bash ubuntu.sh start` for CSV or `bash ubuntu.sh kafka` for
Kafka. Keep the run directory printed at startup. After stopping all processes,
reuse the same directory to continue a run. For example, replace the sample
directory below with the one from your terminal.

```bash
bash ubuntu.sh resume simulation/live-XXXXXXXX
```

The launcher reads the saved input type, reuses the Kafka topic if applicable,
and starts the simulator one second after the last recorded event. The random
sequence starts afresh. For Kafka, unconsumed backlog may contain later events.
The launcher locks the directory against overlapping starts. A new run uses a
different directory and starts with empty state.

* Pathway requests [filesystem checkpoints](https://pathway.com/developers/user-guide/deployment/persistence/)
  every five seconds under `checkpoints/`. Keep this directory with its input
  and `stream.sqlite3`. Do not move a run, replace its CSV or change the graph
  during recovery. Missing state or incompatible source settings require a
  fresh run. Recovery depends on Kafka retaining the necessary offsets.
* Live temporal joins use [Pathway event-time cutoffs](https://pathway.com/developers/api-docs/temporal)
  with the maximum matching interval, 120 seconds of extra tolerance and one
  second for the inclusive boundary. Configure the extra tolerance on a fresh
  run with `pipeline.py --lateness SECONDS` (0–86400). Very late inputs may
  miss temporal matches. Static replay has no cutoff.
* SQLite holds current results by rule and Pathway row ID. Each rule commits
  its own batches. Repeated identical updates leave its revision unchanged.
  Rule 3 stores one count per qualifying user and reconstructs the individual
  rows from Rule 1. Readers can briefly observe different batches across rules.
* Checkpoints and SQLite writes are separate. Recovery can replay batches and
  does not guarantee exactly-once delivery. Join cleanup does not cap all
  memory or disk use. Input logs, retained results, per-user aggregates,
  checkpoints and archived incidents still need space.

Run `bash ubuntu.sh check` for the Linux CSV stop/restart comparison. The
test waits for the live graph to process seeded data, stops it, adds events
and compares the resumed outputs to independent replay. The Kafka check below
tests static topic replay separately.

## Apache Kafka on Ubuntu 22.04

Kafka mode runs locally with OpenJDK, a single Apache Kafka KRaft broker and
the open-source Python Kafka client. No container, hosted broker, vendor account
or API key is required for ingestion. Groq is independent and optional.
Use a Linux checkout with the prerequisites above. From the project root run

```bash
sudo apt update
sudo apt install openjdk-17-jre-headless curl ca-certificates
bash ubuntu.sh setup
bash ubuntu.sh kafka-setup
bash ubuntu.sh kafka-check
bash ubuntu.sh kafka
```

Run the launcher as your regular user. Setup downloads the
[Apache Kafka distribution](https://kafka.apache.org/quickstart/) and checks
the pinned [Apache SHA-512 digest](https://downloads.apache.org/kafka/4.4.0/kafka_2.13-4.4.0.tgz.sha512)
before extraction. The scripts create a private project-local `.kafka/`
directory, format storage once and reuse it on later launches. The broker
and controller listen only on 127.0.0.1 ports 9092 and 9093. This local
plaintext broker is intended for synthetic data on a trusted computer.

The check starts its own broker and creates an isolated topic. It sends 500
seeded events and performs two static [Pathway Kafka reads](https://pathway.com/developers/api-docs/pathway-io/kafka/),
checking every event ID and all seven detection outputs against Python replay.
The check stops its broker on exit. Run it while the application is stopped.

The **kafka** command starts the broker, creates a fresh one-partition
`sentinel-login-live-*` topic and starts the simulator, Pathway, Flask and React.
The console prints the topic name and data directory. Open
[the dashboard](http://localhost:3000). Ctrl+C stops the launcher's processes.
For future runs use `bash ubuntu.sh kafka` directly. The original
`bash ubuntu.sh start` remains available for CSV-only ingestion.

The simulator publishes JSON keyed by event ID with delivery acknowledgments
and producer idempotence. Pathway consumes Kafka directly for the seven
built-in rules. The log viewer and custom policies read consumed events from
SQLite during live operation. Static Kafka replays produce logs.csv and seven
CSV outputs. A fresh run reads from the earliest retained offset.

### Replay a retained run

After stopping the application, start the broker alone in one terminal with
`bash kafka-local.sh start`. In a second terminal, choose a topic listed by
the following commands. Supply a fresh output directory for each replay.

```bash
.kafka/kafka_2.13-4.4.0/bin/kafka-topics.sh --bootstrap-server 127.0.0.1:9092 --list
read -rp 'Topic from the list: ' topic
folder=$(mktemp -d "$PWD/simulation/replay-XXXXXXXX")
.venv-ubuntu/bin/python pipeline.py --kafka-topic "$topic" --mode static --folder "$folder"
SENTINELOPS_DATA_DIR="$folder" .venv-ubuntu/bin/python api.py
```

Run React separately for this replay. Kafka topics use a one-day retention
target for log segments. Expired events may be unavailable. Topic metadata,
local simulation files and database history persist separately. This is
a single-node development setup without replication across machines.

## Sign-in and permissions

On first launch, `bash ubuntu.sh start` prompts in the terminal for an admin
username and password. Use a unique password of 15–256 characters. Sign in
at http://localhost:3000. There is no default password or public registration.
For manual startup run `python auth.py bootstrap` before starting the API.

| Capability | Viewer | Analyst | Admin |
| --- | --- | --- | --- |
| Dashboard, charts, incident evidence and audit history | Yes | Yes | Yes |
| Raw log viewer and Groq requests | No | Yes | Yes |
| Assign cases, change status and add notes | No | Yes | Yes |
| Propose remediation and cancel own pending requests | No | Yes | Yes |
| Approve or reject another account's proposal | No | No | Yes |
| Read or change rule and notification configurations | No | No | Yes |

Account administration is restricted to the trusted Ubuntu shell. Run from
the project root as the same OS user that launches the application.

~~~bash
source .venv-ubuntu/bin/activate
python auth.py list
python auth.py set priya analyst
python auth.py set robin viewer
python auth.py disable robin
~~~

The set command creates an account or replaces its role and password after
an interactive prompt. Disabling removes the local login. Both invalidate
existing sessions. Avoid reusing usernames because historical records keep
the original name. Keep the ignored `instance/` directory private and backed
up. It contains the local SQLite account and session database for both CSV
and PostgreSQL modes. The launcher does not require PostgreSQL for sign-in.

Flask checks permissions on each request. Sessions expire after eight hours.
Login attempts are throttled per client address. API clients must retain the
session cookie and send `X-Sentinel: 1` on writes, including JSON
`POST /api/login` with `username` and `password` and `POST /api/logout`.
Use `GET /api/session` to inspect the current account. This setup is for
localhost HTTP only. Do not expose it to a network without a deployment
review, HTTPS and secure cookie settings.

## Local notifications

Start either Ubuntu mode and sign in. The bell in the top bar opens the
incident inbox. All roles can read alerts and mark one or all as read.
The inbox and individual read receipts persist in the ignored local SQLite
database. PostgreSQL and a mail provider are optional.

The API checks for changed detection snapshots every two seconds. New
correlated incidents and medium-to-high escalations produce one notice per
source, incident and priority. A withdrawal or repeat observation does not
delete past notices or create a second alert at the same priority. The
inbox is a record of detections, so check Incidents for current status.
The first scan populates the inbox without sending email for old detections.

An authenticated server-sent event stream triggers inbox refreshes. A
15-second polling fallback covers reconnects. Choose **Enable high priority
desktop alerts** in the bell drawer to request browser permission for this
tab. Keep the tab open. System notifications show a generic message without
account or location details. If permission is denied, the inbox still works.

### Optional SMTP delivery

Email is disabled by default. To test locally without an email account,
run a local SMTP test receiver on 127.0.0.1 port 1025. On Ubuntu 22.04 with
Python 3.10 the following command prints captured messages in a terminal.

```bash
python3.10 -m smtpd -n -c DebuggingServer 127.0.0.1:1025
```

Copy the SMTP host, port and sender settings from `.env.example` into the
backend `.env`, uncomment them and restart the application. In **Notification
Management** an admin can add a test address such as `analyst@example.test`,
choose High only or both priorities, and explicitly enable the recipient.
Generate new incidents to see delivery activity. Test messages stay local.
Existing templates from notification_configs.json start disabled. Edits go
to the ignored instance/notification_configs.json file.

For an existing SMTP relay, configure the host, port, sender and any required
user and password privately. Non-loopback delivery requires STARTTLS. The
template substitutes only `{priority}`, `{timestamp}` and `{incident_id}`.
Review the recipients and template before enabling outbound email. Relay
quotas depend on the selected service. No external service is needed.

The local queue retries failed sends after 30 and 60 seconds, up to three
attempts. Disabling a recipient cancels pending delivery when the worker
next checks it. The admin page shows the last 50 queue entries. Sent means
the SMTP server accepted the message. A crash during handoff can cause a
retry even if the server already accepted the message.

## Dynamic login rules

Sign in as an admin and open **Rule Management**. For example, choose
**Repeated login failures**, enter 5 attempts in 2 minutes, select High and
save. **Dashboard → Custom alerts** refreshes every 10 seconds. Edit the rule
and switch off **Enabled** to pause it. Rule names must be unique.

| Detection | When an alert appears |
| --- | --- |
| Repeated failures | The number of failures reaches the threshold in a rolling window |
| Success after failures | The first success after at least the configured failures in the window, with the count reset at each success |
| Multiple locations | Successful logins reach the configured number of distinct locations in a window |
| Restricted location | Any attempt matches the location, ignoring letter case |
| Restricted hours | A successful login falls inside the local hour range, including the start and excluding the end. Overnight ranges are supported |

Rules group by account and use login event time. Windows include both
endpoints and range from 1 to 1,440 minutes. Thresholds range from 2 to 1,000.
For failure and location counts, a new alert requires another crossing from
below the threshold. Tied timestamps follow CSV order.

The Python evaluator reads logs.csv or the live Kafka event copy in SQLite.
It caches unchanged results and recomputes the current dataset on changes.
This supports late events and rule edits without restarting Pathway.
It is a snapshot evaluator and can slow down on large feeds. The PostgreSQL
archive checks snapshots every five seconds. The notification worker also
evaluates changed inputs independently of dashboard requests.

Custom matches appear independently as alerts. Correlation still requires
different signal types. A custom failure rule and a built-in failure rule
count as one type. High severity raises the priority of a qualifying incident.
Changing or deleting a policy can change evidence, invalidate approvals and
withdraw incidents from the current source. Earlier archived runs are preserved.

In PostgreSQL mode policies are stored in sentinel_rules. CSV-only mode uses
custom_rules.json. The stores are separate. Legacy free-text rules remain
inactive until converted using Edit. The engine accepts up to 50 structured
rules and never evaluates user-supplied code. The admin API uses GET and POST
on /api/rules and PUT and DELETE on /api/rules/<id>. Signed-in users can read
matches at /api/custom-alerts.

## Security dashboard

After sign-in, **Overview** refreshes every ten seconds. The cards and
priority chart cover the current run. Accounts flagged counts distinct
accounts in correlated incidents. High priority indicates review urgency.
**Rule outputs** measures availability of the seven built-in outputs.
CSV or Kafka identifies the input, and Archive shows incident sync status.
These indicators cannot establish that a producer is still running.

Choose **24h** or **7d** for hourly or daily incident counts. Each incident
is counted once at its latest match, using the dataset clock. The last
bucket includes the most recent match, so replays work with historical data.
Hover or focus a bar for exact counts. The time range applies to this chart
only. If a refresh fails, the dashboard keeps the last successful snapshot.

Select one of the six recent incidents to inspect the latest match and row
count for each contributing rule. **Open investigation report** requests
that exact evidence version after PostgreSQL sync. Opening the report
does not contact Groq. **View all** opens the paginated incident queue.
**Rule details** loads the individual detection tables and summary actions.
Use the toolbar to switch themes. On narrow screens, use the menu to
access navigation and sign out.

## Incident review

Open **Incidents** to review the current rule outputs. The page refreshes every
10 seconds. Expand a result to inspect the latest matching row and total row
count per rule. The API accepts `GET /api/incidents?page=1&priority=all`
with 20 results per page and optional `high` or `medium` filtering.

Correlation assumes one organization per dataset. It groups detections by user
and fixed local quarter-hour, using the later timestamp for pairs. Events across
a quarter-hour boundary are separate. Rules 1, 3 and 5 count as one failure
signal. At least two signal types are required. A failure followed by success
alone is suppressed unless a failure burst or another signal is present.
Rapid travel or a burst plus subsequent-success detection in the same group
raises priority to high. Other groups receive medium priority. This heuristic
does not establish that the same attempt caused both alerts.

Live results are computed from SQLite or CSV snapshots, including withdrawals.
Missing rule files produce a partial view and a warning.

## Persistent incidents on Ubuntu 22.04

For a fresh local PostgreSQL installation, run these commands as your normal
Ubuntu login. Skip role or database creation if already provisioned.

```bash
sudo apt update
sudo apt install postgresql
sudo systemctl enable --now postgresql
sudo -u postgres createuser --no-superuser --no-createdb --no-createrole "$USER"
sudo -u postgres createdb --owner="$USER" sentinelops
psql -d sentinelops -c 'SELECT current_user, current_database();'
```

Add the following line to the backend `.env` alongside any existing settings.
This uses local Unix socket peer authentication with the matching Ubuntu user.

```dotenv
SENTINELOPS_DATABASE_URL=postgresql:///sentinelops
```

Run `bash ubuntu.sh setup` to install the Python driver, then `bash ubuntu.sh start`.
The backend applies `incidents.sql` automatically at startup. When configured,
the database must be reachable at startup. Leave the variable unset for CSV-only
operation. Keep this development API on localhost.

Open **Incidents → View history** or request `/api/incidents?view=history`.
The archive includes previous runs and supports the same priority and page
parameters as live results. Each row retains its latest evidence, first save,
last change and withdrawal time. It does not store every intermediate revision.
Event timestamps use the simulator's local clock. Save timestamps include an offset.

The worker in `python api.py` checks for changes every five seconds even with
the dashboard closed. It checks committed live revisions or waits for all seven
CSV files and skips incomplete writes.
Each complete snapshot updates a single source in one transaction. Missing
incidents in that snapshot are marked withdrawn. A stopped run retains its
last known state. Changes between polls can be missed. Temporary database
failures after startup trigger retries. Each launcher run uses its unique
directory name as the source. For manually managed datasets, set a distinct
`SENTINELOPS_SOURCE` per dataset if directory names repeat.

For isolated tests, run `python check_postgres.py` as a non-root user with
`initdb` and `pg_ctl` on PATH. On Ubuntu you can prepend the directory from
`pg_config --bindir` to PATH. The temporary cluster uses a random local port
and is removed after testing. The Ubuntu workflow uses a PostgreSQL 14 service
and a separate test schema. Never point `SENTINELOPS_TEST_DATABASE_URL` at
an operational database.

## Optional raw login archive

With PostgreSQL configured, add `SENTINELOPS_ARCHIVE_LOGS=1` to the backend
`.env` and restart the API. This is off by default. The worker imports existing
events and checks for new ones every five seconds in batches of up to 1,000.
It reads the active run's append-only `logs.csv` or committed Kafka login
rows in `stream.sqlite3`. It runs independently of incident detection.

Analysts and admins can open the log viewer and choose **Archive**. Search
by exact source or account, or leave both blank to browse across runs.
`GET /api/logs/history?source=demo&account=alex` returns up to 100 rows
in descending archive ID order. Use the returned `next` as `before` for
the next page with the same filters. Search again for the newest rows.

Use a distinct source per run and keep its input append-only. The worker
rescans on restart. Identical simulated events with an event ID are stored
once per source. Four-column logs use the row's byte position and content
to distinguish repeated attempts. Use one record per line with a final
newline. Incomplete trailing lines wait for completion. Malformed records
block their batch until corrected. Check the API log for retry errors.

The database retains account names, locations, outcomes, timestamps and
available event, IP and device identifiers indefinitely. Limit database
and backup access accordingly. Turning the flag off and restarting stops
collection and disables the history endpoint. Existing records remain.

## Analyst workflow

With PostgreSQL enabled, open **Incidents → View history**, expand an incident
and select **Manage case**. Each case starts open and unassigned. Optionally assign a reviewer or clear the assignment, and save a status
change or note. Assignment names are free text. Notes can contain up to 4,000
characters and remain in the case history. Keep credentials out of notes.

The normal progression is **Open → Investigating → Resolved → Closed**.
Resolved and closed cases can return to Investigating. Resolution, closure and
reopening each require a note. A detection withdrawal leaves analyst decisions
intact, even when the same incident becomes active again.

The audit view shows the newest analyst action first, including the previous
and new assignment or status, timestamp, author and note. The application
appends a revision for every save. It has no edit or delete endpoint for
prior entries. New saves use the authenticated username. Older self-reported
entries are unchanged. Database administrators can still modify the records.

The case API uses `GET /api/incidents/<id>/case?source=<run>` for details.
POST to the same URL with JSON containing the current integer `revision`
and any changes to `assignee`, `status` or `note`. A stale revision
returns HTTP 409. Reload to review the latest changes before saving again.
Reload keeps your unsaved note and refreshes the assignment and status.

## Human review of remediation

Approval records a decision only. It never changes an account, calls an
external service, closes a case or executes a command. Groq cannot submit
or decide requests. Use separate accounts for the requester and reviewer.
For example, an analyst can request and an admin can review. A proposal
from an admin requires a second admin account.

1. In **Incidents → View history**, expand a stored incident and choose
   **Manage case**. Set its status to **Investigating** and save.
2. In **Remediation review**, choose a proposed action, enter a reason and
   select **Submit for approval**. Only one request can be pending per case.
3. A different admin opens **View history → Pending approvals**, inspects
   the evidence and request, then enters a reason and approves or rejects.
   The requester can cancel a pending request with a reason.
4. Check **Audit history** for the request number, action, actor, time and
   rationale. Resolution is blocked while a request is pending.

Each decision applies only to the reviewed evidence version. Evidence changes
and withdrawals clear the current review and preserve earlier entries marked
as previous evidence. A stale save returns HTTP 409. Reload and review before
submitting a new request. Approval and rejection are final for that request.

The queue uses `GET /api/incidents?view=history&pending=1`. Use the case POST
endpoint with the current `revision`, a nonempty `note`, and a `review` object
containing the case's `evidence` token and an `operation`. For `propose` include
an `action` from the returned `actions` list. For `approve`, `reject` or
`cancel` include the pending `request_id`. Save status and assignment changes
separately. The authenticated session supplies the actor.

## Investigation reports

Open **Incidents → View history**, expand an incident and select
**Investigation report**. All signed-in roles can inspect versions and download
plain text. Downloads contain the account name and incident identifiers, so
handle them as sensitive data.

PostgreSQL stores a local report for each distinct incident snapshot, including
priority, rule descriptions, counts, latest match times and verification checks.
For rapid travel it also records the latest pair's distance and elapsed time.
Reports for incidents archived before this upgrade are created when first
opened or next synchronized. Repeated snapshots reuse the stored report.

Analysts and admins can select **Analyze with Groq** for the current evidence
of an incident that has not been withdrawn. The investigator uses at most two
Groq requests per attempt, with SDK retries disabled. First the model sees rule
IDs and descriptions and selects read-only checks. The API runs each selected
check at most once on that evidence version. Available checks cover matching
row counts and numeric custom observations, travel distance and duration for
rule6, and relative timing across multiple rules. Timing uses the earliest
of the latest matches as zero. It cannot reconstruct a full event sequence.
Account names, locations, timestamps, raw rows and case notes stay local.
The second request summarizes the selected measurements. The report and
text download include the actual local checks alongside the model's findings.
Older saved analyses remain readable without rerunning them.
The API accepts a risk hypothesis, a possible benign explanation and a
verification step citing only rules returned by those checks. Reference validation
cannot verify the model's reasoning. Check the evidence before acting.
Reports never change case status or perform remediation.

Automatic local reports require no AI key. To opt into external analysis,
set `GROQ_API_KEY` and a positive `SENTINELOPS_AUTO_REPORT_LIMIT` in the
backend `.env` and restart the API. The default is zero. For example, 3
permits up to three automatic attempts per API process launch, one per
high-priority incident in the current source. This includes previously
archived eligible incidents. Failed attempts count. The limit resets on
restart and excludes manual requests. The worker checks every 15 seconds.
Select **Refresh latest** to see a completed background analysis.

Use `GET /api/incidents/<id>/report?source=<run>` for the current report.
Append `&version=<fingerprint>` to read a saved version. POST to the versioned
URL to request analysis. A change during generation returns HTTP 409. Provider
or validation failures leave the local report available. Successful analysis
is reused and records its model, time and requesting account or `system:auto`.

## Optional Groq summaries

Set `GROQ_API_KEY` in the repository root's ignored `.env` file. Keep credentials
out of the React project. Both summaries and investigations use
`openai/gpt-oss-120b` when `GROQ_MODEL` is empty or set to the old
`llama-3.3-70b-versatile` value. The other supported setting is
`openai/gpt-oss-20b`. Other values disable external analysis. Restart Flask
after changing configuration. Use a [Groq Free Plan](https://console.groq.com/docs/rate-limits)
key to stay within free quotas. The app cannot verify the account's billing
plan. Leave the key blank to keep analysis entirely local.

Run `python api.py` from the repository root and `npm start` from `frontend`.
On the dashboard at `http://localhost:3000`, open **Rule details** and choose **Explain with Groq** on
a populated card. The Flask route `POST /api/<rule>/explain` sends the rule
description and matching row count with a fixed prompt. Counts can include
multiple rows for one incident. Review suggestions against the original logs.

The API caches successful summaries by rule description, count and model
in memory. Missing credentials or provider failures yield a local summary.
Regular dashboard polling never calls Groq. Keep this development API local.
Only analysts and admins can request summaries. There is no per-user spending limit.

## 🚀 Tech Stack

### Backend
*   **Python**: Core programming language.
*   **Pathway**: High-performance real-time data processing framework for anomaly detection.
*   **Flask**: Lightweight RESTful API server.
*   **Pandas**: Data manipulation and analysis.
*   **Geopy**: Geolocation processing for impossible travel detection.

### Frontend
*   **React.js**: Modern component-based UI library.
*   **Material-UI (MUI)**: Enterprise-grade component library for a polished look and feel.
*   **Recharts**: Composable charting library for data visualization.
*   **React Router**: declarative routing for the single-page application.

---

## ✨ Key Features

*   **Real-time Anomaly Detection**: continuous monitoring of log streams using Pathway to detect threats instantly.
*   **Comprehensive Rule Set**:
    *   **Failed Logins**: specific patterns of authentication failure.
    *   **Blacklisted Locations**: Logins from restricted geographical regions.
    *   **Brute Force Detection**: High frequency of failed attempts.
    *   **Impossible Travel**: Geographically impossible logins (e.g., USA to Japan in 5 minutes).
    *   **After-Hours Access**: Successful logins outside business hours.
*   **Interactive Dashboard**:
    *   **Live Metrics**: Real-time charts and graphs summarizing threat levels.
    *   **Log Viewer**: Live scrolling view of raw incoming logs.
    *   **Rule Management**: Interface to define and manage custom detection rules.
    *   **Notification Config**: Manage alert preferences and channels.

---

## 🏗️ Architecture

The system operates on a modular architecture designed for scalability and real-time performance:

1.  **Log Generator (`log_generator.py`)**: Simulates a continuous stream of user login activity (success/fail, location, timestamp) and writes to `logs.csv`.
2.  **Pathway Engine (pipeline.py)** reads one stream and writes live results to SQLite or static outputs to CSV. The original standalone scripts remain available for comparison.
3.  **API Layer (`api.py`)**: A Flask server exposes endpoints to retrieve anomaly data and manage configurations (Rules, Notifications).
4.  **Frontend Dashboard**: A React SPA polls the API to display live updates, charts, and management interfaces.

---

## 🛠️ Installation & Setup

### Prerequisites
*   Ubuntu 22.04 with Python 3.10 and python3-venv for the complete system
*   Node.js 22 and npm

### 1. Open the repository root

Use the folder containing `api.py` and `ubuntu.sh`. For the Ubuntu launcher,
follow the setup at the top of this page. The remaining manual steps support
the standalone demo.

### 2. Backend Setup
Create a virtual environment and install dependencies:
```bash
python3 -m venv venv
# On Windows:
venv\Scripts\activate
# On macOS/Linux:
source venv/bin/activate

pip install -r requirements.txt
```

### 3. Frontend Setup
Install Node.js dependencies:
```bash
cd frontend
npm ci
cd ..
```

---

## 🚦 Usage

### Windows or Linux finite demo

From the project root with the Python environment active, use a fresh folder for
each run. If the demo already exists, skip the first two commands.

~~~powershell
python log_generator.py --output simulation/logs.csv --seed 42 --start 2026-12-01T09:00 --count 500 --interval 0
python replay.py --folder simulation
$env:SENTINELOPS_DATA_DIR = "simulation"
python api.py
~~~

On Linux, use `export SENTINELOPS_DATA_DIR=simulation` in place of the PowerShell
assignment. Replay computes a finite snapshot in Python. It does not exercise
Pathway. Unset the variable to use the original root CSVs again.

### Linux streaming demo

Install requirements in Linux. Start the generator and wait for the first row,
then run each remaining command in a separate terminal from the project root.

~~~bash
python log_generator.py --output simulation/live/logs.csv --scenario mixed --interval 2
python pipeline.py --folder simulation/live --mode streaming
SENTINELOPS_DATA_DIR=simulation/live python api.py
~~~

Use Ctrl+C to stop. Choose a fresh subdirectory for each run. The pipeline
refuses to overwrite existing outputs. For a finite Pathway run, generate a
fixed count in a fresh folder and select `--mode static` instead of replay.

The generator uses synthetic local event time. The interval controls playback
speed. Scenarios include normal, burst, recovery, travel, after-hours and mixed.
The original root logs.csv retains four columns. New demo files add event ID,
documentation IP address and device ID. These extra fields stay out of AI prompts.

Rule 3 counts all failures per user. Rule 5 counts failures within 300 seconds
of each failure, including both endpoints. Failure-to-success pairs require
1–300 seconds. Travel compares all attempts 1–3599 seconds apart over 3000 km.
Temporal bounds constrain matching pairs. Live joins also expire old inputs.
The existing country labels use representative coordinates, so travel is illustrative.

Run `python -m unittest test_api test_summaries test_simulation`. On Linux the
suite also compares all seven static Pathway outputs with the reference replay.

### React dashboard

**Step B: Start the React Frontend**
(Open a new terminal tab/window)
```bash
cd frontend
npm start
```
The dashboard will launch automatically at [http://localhost:3000](http://localhost:3000).

---

## 🔮 Future Roadmap

*   **Dynamic Rule Engine**: Move snapshot evaluation into incremental Pathway operators for larger feeds.
*   **Database Integration**: Add configurable retention for archived login events.
*   **Machine Learning**: Implement unsupervised learning models to detect unknown anomaly patterns.
*   **Identity**: Integrate organization-managed sign-in.

---

## 📂 Project Structure

```
CyberSecurity-Anomaly-WatchDog/
├── api.py                  # Flask REST API
├── log_generator.py        # Log simulation script
├── pipeline.py             # Unified Pathway graph
├── stream_state.py         # Live materialization and restart checks
├── incident_store.py       # PostgreSQL incidents and analyst workflow
├── reports.py              # Versioned evidence and optional AI findings
├── benchmark.py            # Synthetic benchmark runner
├── requirements.txt        # Backend dependencies
├── frontend/               # React Application
│   ├── src/
│   │   ├── components/     # Reusable UI components
│   │   ├── pages/          # Application views
│   │   └── ...
│   └── package.json        # Frontend dependencies
└── ...
```
