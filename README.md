# SentinelOps

SentinelOps is a local security operations dashboard for investigating synthetic login activity. It streams events through Apache Kafka or CSV, runs seven Pathway detections and groups related signals into incidents. Analysts can review evidence, record decisions and request a second person's approval.

**[Live benchmark results](#live-benchmark-results) · [Windows setup](docs/WSL_GUIDE.md) · [Operating reference](docs/OPERATIONS.md) · [Architecture and demo](docs/PROJECT_EXPLANATION.md) · [Test results](docs/VERIFICATION.md)**

## Run from Windows

Open PowerShell in the folder containing `sentinel.ps1`. The browser runs on Windows. Python, Node.js, Kafka and PostgreSQL run inside WSL 2.

**First use on a new machine** — Follow the [WSL guide](docs/WSL_GUIDE.md) to initialize the `Ubuntu-22.04` distribution and create a regular Linux user. Then run the following commands once.

```powershell
.\sentinel.ps1 status
.\sentinel.ps1 setup
.\sentinel.ps1 account
```

Choose a SentinelOps admin password of at least 15 characters. The application account is separate from the Linux account. To enable persistent cases and investigation reports, complete [PostgreSQL setup](docs/WSL_GUIDE.md#3-configuration-and-data).

**Already set up?** Start the full application with one command.

```powershell
.\sentinel.ps1 kafka
```

Wait for the frontend to compile, then open **[localhost:3000](http://localhost:3000)**. Keep the terminal open. Press Ctrl+C to stop before switching modes or running tests.

| PowerShell command | Purpose |
| --- | --- |
| `.\sentinel.ps1 kafka` | Start a fresh Kafka run with the simulator, Pathway, Flask and React |
| `.\sentinel.ps1 start` | Run the same application with live CSV input |
| `.\sentinel.ps1 resume live-XXXXXXXX` | Resume a stopped run using its actual folder name printed at startup |
| `.\sentinel.ps1 shell` | Open the managed Linux workspace for account management and diagnostics |

Keep the Windows checkout in the same location and edit source files there. The launcher refreshes a private Linux copy before starting. Accounts, dependencies, runs and checkpoints stay in that workspace. [Recovery and replay instructions](docs/OPERATIONS.md#live-state-and-restart-on-wsl) explain which files to preserve.

## Inspect the input and follow an incident

1. **[Log viewer](http://localhost:3000/logs)** — Sign in as an analyst or admin and select **Live logs**. The viewer refreshes every two seconds. The simulator generates a new event every two seconds by default.
2. **Dashboard → Rule details** — Compare the raw rows with matches from each rule. One login can contribute to several detections.
3. **Dashboard → Overview** — Review the incident totals, priority distribution and hourly or daily activity. The charts use the dataset clock so historical replays remain visible.
4. **[Incidents](http://localhost:3000/incidents)** — Expand a result to inspect evidence. With PostgreSQL enabled, open **View history** to assign a case, add notes, download a report or propose remediation.
5. **Approval** — A different admin reviews the request. Approval records the decision in the audit history. It never changes a real account or executes an external action.

### Input fields

The [simulator](backend/log_generator.py) produces these fields. Each live run generates its own input. To create a repeatable dataset, follow the [seeded demo](docs/PROJECT_EXPLANATION.md#reproducible-presentation-dataset).

| Field | Meaning |
| --- | --- |
| `user_id` | Synthetic account identifier |
| `location` | Simulated login location |
| `timestamp` | Local event time in YYYY-MM-DD HH:MM:SS format |
| `login_success` | 1 for success, 0 for failure |
| `event_id` | Identifier for the simulated event |
| `ip_address` | Simulated source IP address |
| `device_id` | Simulated device identifier |

## How detection works

```mermaid
flowchart LR
    S[Login simulator] --> K[Kafka or CSV]
    K --> P[Pathway]
    P --> L[Live SQLite state]
    L --> C[Incident correlation]
    C --> A[Flask API]
    A --> D[React dashboard]
    A <--> H[Optional PostgreSQL history]
    A -. Optional analysis .-> G[Groq]
```

The [unified pipeline](backend/pipeline.py) handles all seven built-in detections. The [reference replay](backend/replay.py) independently calculates expected results for testing.

| Signal | Trigger |
| --- | --- |
| Failed login | An unsuccessful attempt |
| Blocklisted location | An attempt from Russia or USA in the example policy |
| Repeated failures | At least three failures for the account across the run |
| After-hours login | Success before 09:00 or at or after 18:00 |
| Failure burst | At least three failures in a five-minute window |
| Success after failure | Success 1–300 seconds after a failure for the same account |
| Rapid travel | Two attempts more than 3,000 km apart and 1–3,599 seconds apart |

[Correlation](backend/correlation.py) groups distinct signals by account and fixed 15-minute window. Failure rules count as one signal type. A single failure followed by a success is insufficient on its own. Priority guides review and cannot establish compromise. Admins can also configure [custom rules](docs/OPERATIONS.md#dynamic-login-rules).

## Configuration and access

Use one optional backend [`.env` template](.env.example) in the repository root. Keep secrets out of the frontend and Git. Restart the launcher after editing settings.

| Setting | Effect |
| --- | --- |
| `SENTINELOPS_DATABASE_URL` | Selects PostgreSQL explicitly. The managed WSL workspace can use its own local database marker instead. |
| `SENTINELOPS_ARCHIVE_LOGS=1` | Enables searchable raw login history with PostgreSQL. Off by default. Archived identifiers remain until separately removed. |
| `GROQ_API_KEY` | Enables optional external analysis. Leave blank for local-only investigations. |
| `GROQ_MODEL` | Defaults to `openai/gpt-oss-120b`. Also supports `openai/gpt-oss-20b`. |
| `SENTINELOPS_AUTO_REPORT_LIMIT=0` | Disables automatic external investigations. Manual requests remain available with a key. |

**Viewers** can inspect incidents and saved reports. **Analysts** can also access raw logs, investigate cases and propose remediation. **Admins** manage rules and notification settings and review other users' proposals. See [account administration](docs/OPERATIONS.md#sign-in-and-permissions).

The [investigation workflow](docs/OPERATIONS.md#investigation-reports) sends selected rule information and measurements to Groq when enabled. Account names, case notes, exact locations and absolute timestamps stay local. Review generated findings against the evidence. Use synthetic data and keep this development application on localhost.

## Test and benchmark

Stop the live launcher first. The automated suite uses synthetic data and simulated AI responses.

| PowerShell command | Scope |
| --- | --- |
| `.\sentinel.ps1 smoke` | Temporary sign-in, frontend availability, Kafka ingestion and seven rule outputs |
| `.\sentinel.ps1 check` | Standard tests and frontend build. Some integrations may skip. |
| `.\sentinel.ps1 verify` | Full backend suite, temporary PostgreSQL, Kafka replay, Pathway recovery, React tests, build and benchmarks |
| `.\sentinel.ps1 benchmark` | Three seeded trials per engine with 2,000 events each by default |
| `.\sentinel.ps1 live-benchmark` | One-minute Kafka and Pathway trials with dashboard API polling and temporary PostgreSQL storage |

A successful full run ends with **Automated verification passed.** Open the managed shell and inspect `verification/run-*` for logs and measurements. See [benchmark methodology](docs/VERIFICATION.md#benchmark-method) and [frontend maintenance](frontend/README.md).

## Live benchmark results

**14 December 2026 · Windows with WSL 2 · Six one-minute trials**

SentinelOps accepted **100,000 events in one minute** at the highest rate tested. At the 60-second sample, 97,608 events were visible in SQLite. All 100,000 events and the seven detection counts were verified by **61.424 seconds**. PostgreSQL matched the dashboard's 7,314 active incidents by **75.677 seconds**.

Across the six trials, the runner verified **191,000 input events** and recorded **14,044 incidents across runs**. Every trial matched the expected event IDs and all seven reference rule counts. Each trial reused seed 42 and started with fresh streaming state, so totals include repeated scenarios across runs.

### Delivery, detection and storage

All times start when publishing begins. Kafka time includes sending the full batch and waiting for acknowledgements. The 60-second column counts raw events committed to live SQLite. Archive confirmation requires a synced status and matching active incident totals in PostgreSQL and the authenticated overview. Times include polling and validation overhead.

| Events sent in 1 min | Kafka acknowledged (s) | Visible at 60 s | All counts verified (s) | Archive confirmed (s) | Incidents |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 59.945 | 978 | 60.535 | 65.834 | 75 |
| 5,000 | 59.958 | 4,888 | 60.566 | 61.811 | 384 |
| 10,000 | 59.956 | 9,776 | 60.600 | 63.473 | 761 |
| 25,000 | 59.962 | 24,400 | 60.699 | 66.328 | 1,870 |
| 50,000 | 59.981 | 48,708 | 62.020 | 68.798 | 3,640 |
| 100,000 | 59.965 | 97,608 | 61.424 | 75.677 | 7,314 |

### Dashboard responsiveness

The runner requested the overview API at 10, 20, 30, 40 and 50 seconds. Each row summarizes those five requests. Memory is the lowest sampled **available** memory in WSL, measured across the system.

| Events/min | Median API (ms) | Slowest API (ms) | Lowest available WSL memory (MiB) |
| ---: | ---: | ---: | ---: |
| 1,000 | 54.3 | 65.0 | 2,852 |
| 5,000 | 55.0 | 187.5 | 2,824 |
| 10,000 | 120.7 | 430.4 | 2,787 |
| 25,000 | 410.1 | 1,086.1 | 2,673 |
| 50,000 | 1,324.6 | 1,844.4 | 2,545 |
| 100,000 | 2,691.4 | 7,078.7 | 2,252 |

**What the results mean**

- **Up to 10,000 events/min**, all sampled overview requests finished in under half a second. At 25,000 events/min, the slowest took 1.09 seconds.
- **At 50,000 events/min**, the median overview request took 1.32 seconds. All rule counts matched 2.02 seconds after the input minute ended. Archive confirmation took 8.80 additional seconds beyond the minute.
- **At 100,000 events/min**, the median overview request took 2.69 seconds and the slowest took 7.08 seconds. The archive needed 15.68 seconds beyond the minute. Faster ingestion did not guarantee a responsive dashboard.
- **Capacity remains open.** Each rate ran once with fresh state. A longer test with continuous input, accumulated history and concurrent analysts is needed to establish a sustainable maximum. The usual simulator generates about 30 events/min.

<details>
<summary>Event progress and detection counts for all six trials</summary>

Cumulative raw events visible in SQLite at approximately ten-second intervals

| Events/min | 10 s | 20 s | 30 s | 40 s | 50 s | 60 s |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 153 | 328 | 478 | 653 | 828 | 978 |
| 5,000 | 764 | 1,640 | 2,388 | 3,264 | 4,140 | 4,888 |
| 10,000 | 1,528 | 3,280 | 4,776 | 6,528 | 8,280 | 9,776 |
| 25,000 | 3,760 | 8,140 | 11,900 | 16,260 | 20,640 | 24,400 |
| 50,000 | 7,462 | 16,236 | 23,739 | 32,472 | 41,205 | 48,708 |
| 100,000 | 15,106 | 32,619 | 47,559 | 65,072 | 82,585 | 97,608 |

Matching output rows per rule after processing caught up

| Events/min | Failed | Blocklisted | Repeated failures | After hours | Bursts | Failure then success | Rapid travel |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 330 | 21 | 322 | 615 | 155 | 172 | 51 |
| 5,000 | 1,603 | 119 | 1,603 | 3,181 | 742 | 755 | 293 |
| 10,000 | 3,172 | 233 | 3,172 | 6,334 | 1,468 | 1,540 | 603 |
| 25,000 | 7,773 | 557 | 7,773 | 16,101 | 3,575 | 3,928 | 1,394 |
| 50,000 | 15,537 | 1,088 | 15,537 | 32,200 | 7,157 | 7,703 | 2,657 |
| 100,000 | 31,047 | 2,240 | 31,047 | 63,532 | 14,318 | 15,415 | 5,598 |

A single login can contribute to several rule outputs or pairs. These columns overlap and should not be added to estimate the number of incidents.

</details>

### Scope and reproducibility

The test used synthetic mixed logins, a local Kafka broker, live Pathway processing, SQLite, Flask and temporary PostgreSQL incident storage. It excluded optional raw PostgreSQL archiving, browser rendering, remote AI and email delivery. The [static batch benchmark](docs/VERIFICATION.md#benchmark-method) measures a different workload.

See the [raw live results](benchmarks/results/benchmark-live-wsl.json) for exact sample times and all 30 API measurements, the [live benchmark method](docs/VERIFICATION.md#live-throughput-method) for resource limits, and the [runner](benchmarks/live_benchmark.py) for the checks.

## Troubleshooting

- **No live rows** — Confirm the launcher is still running and the dashboard shows the expected CSV or Kafka source. Check ports 3000, 5000, 9092 and 9093 for competing processes.
- **History unavailable** — Check PostgreSQL in the managed shell and review [persistent storage](docs/OPERATIONS.md#persistent-incidents-on-wsl-2).
- **Need a predictable demonstration** — Use the [seeded dataset walkthrough](docs/PROJECT_EXPLANATION.md#reproducible-presentation-dataset).
