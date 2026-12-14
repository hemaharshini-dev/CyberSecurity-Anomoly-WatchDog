# SentinelOps verification record

## Windows with WSL 2 · 14 December 2026

The full verification command passed on Ubuntu 22.04 in Windows WSL 2 with
Python 3.10.12, Node 22, PostgreSQL 14, Kafka 4.4.0 and Pathway 0.34.0.
The run used two logical CPUs. The WSL results folder is
`verification/run-7wwzbRAt` in the managed Linux shell.

| Check | Result |
| --- | --- |
| Backend | All 43 passed, zero skipped, including Kafka replay, live restart and PostgreSQL |
| Frontend | All 16 passed in 10 suites, production build compiled |
| Separate live smoke test | Temporary admin signed in, all seven outputs available, Kafka rows advanced from 13 to 18 |
| Windows localhost | React returned HTTP 200 and anonymous API session lookup returned HTTP 401 |

The [WSL benchmark](../benchmarks/results/benchmark-wsl.json) compares three 2,000-event runs per
engine. Both returned 140 incidents, 126 high priority and 61 flagged accounts
in every trial. Pathway median static batch throughput was 1,066 events/s
including process startup. The median of warm Flask overview p95 values was
2.729 ms. This measures in-process requests, excluding network and rendering.

Groq responses were simulated. External mail and a visual browser walkthrough
were outside the run.

## Frontend dependency verification · 14 December 2026

The original lockfile produced 99 npm audit findings, including four critical.
The non-forced repair left 68 findings. The replacement uses Rsbuild,
React Router DOM 7.18.7 and Jest 30 with SWC. The Jest tree uses explicit
glob and minimatch overrides. See [frontend maintenance](../frontend/README.md).

Both the clean WSL install and the main WSL install returned zero findings
for the full and production-only audits. The staged full suite passed all
43 backend and 16 frontend tests, the optimized build, benchmarks and a
live Kafka login and ingestion check. The Windows frontend audit also
returned zero findings and the production build succeeded. Audit results
reflect the npm advisory data available at the time of testing.

## Earlier Windows-only baseline

Windows 11, Python 3.13.3, 16 logical CPUs. See the
[raw benchmark trials](../benchmarks/results/benchmark-windows.json). These results cover the
portable Python replay and Flask test client.

| Check | Result |
| --- | --- |
| Portable backend tests | 32 passed, 3 skipped |
| Temporary PostgreSQL cluster | 8 passed, including the generated run through analyst review |
| React component and interaction tests | 16 passed in 10 suites |
| Frontend production build | Passed with browser compatibility data age warnings |
| Live Groq, SMTP and browser walkthrough | Outside the automated run |

The 56 passing tests include simulated Groq responses and a Kafka mock.
The PostgreSQL tests used an actual local server and isolated schemas.
No third-party credentials are required for automated verification.

## WSL 2 acceptance run

Complete the [WSL setup](WSL_GUIDE.md), then stop the application. In Windows
PowerShell from the project root run

```powershell
.\sentinel.ps1 verify
```

Verification writes a new private directory under `verification/run-*`.
Use `.\sentinel.ps1 shell` to inspect results and run the Bash examples below.
Keep the whole directory locally. It contains the combined log, Python package
versions and, on successful completion, benchmark JSON. Review logs before
sharing them. The verification run uses a temporary PostgreSQL cluster
and a fresh Kafka topic on the project broker. The temporary cluster is
removed after shutdown. The broker retains the synthetic topic under
`.kafka/`. Tests use temporary accounts. Use a clean checkout with the
default rules and no personal configuration for a reproducible run.

| Stage | Acceptance condition |
| --- | --- |
| Backend | Unittest discovery reports a nonempty suite with zero failures, errors or skips. |
| Streaming | All seven static outputs match reference rows, a live CSV pipeline recovers from checkpoint, and two Kafka replays match the seeded input and reference detections. |
| Persistence | Generated evidence resolves to the dashboard version. The raw event archive, saved local report, case edits and stale revision rejection pass. |
| UI | Jest exits successfully and the optimized React bundle compiles. |
| Benchmark | Both engines produce all seven outputs and agree on incident, high-priority and account totals across trials. |
| Completion | The launcher exits with status zero and prints `Automated verification passed.` |

The shorter `bash scripts/sentinel.sh check` permits skips when integration services
are absent. `verify` is the full local acceptance command. A partial log
without the completion line is insufficient evidence of a successful run.

## Live throughput method

Stop the app and run `.\sentinel.ps1 live-benchmark` from the Windows
checkout. The runner creates a disposable loopback Kafka broker, PostgreSQL
cluster and local analyst login. It uses the installed WSL binaries and a
fresh copy of the Python source without the checkout's credentials. It
keeps aggregate results in `verification/live-*/results.json` inside WSL.

Each rate uses a new topic, Pathway process, SQLite state and Flask process.
The producer paces mixed seed-42 events over 60 seconds. The simulator's
event clock advances faster than the wall clock. The runner polls the
authenticated overview five times per stage at ten-second intervals and
samples committed raw event counts through the end of the minute.

After sending, the runner compares event IDs and all seven detection counts
with the seeded input and Python replay. It waits for the archive worker to
report a sync and checks the active incident total in PostgreSQL against
the overview. The recorded times include polling and verification overhead.
They are measured from the start of publishing. Optional raw PostgreSQL
archiving, external AI, mail, browser rendering and concurrent analysts are
outside this workload. Each trial starts fresh, so extended operation with
growing state requires a separate endurance test.

The runner checks available memory and disk space, reserves 550 MiB of RAM
and 4 GiB of disk, and stops escalation if detection verification takes over
70 seconds or archive confirmation takes over 90 seconds. These are sampled
stop conditions, not hard resource limits.

## Benchmark method

The default workload uses three separate input directories per engine.
Each contains 2,000 deterministic mixed login events, seed 42, starting
at 09:00 on 1 December 2026. It uses the seven built-in rules with no
custom policies, PostgreSQL persistence or external analysis.

| Windows replay metric | Median across three trials |
| --- | ---: |
| Batch wall time | 168.55 ms |
| Batch throughput | 11,865.9 events/s |
| First overview request after clearing the incident cache | 195.566 ms |
| Warm overview median | 10.710 ms |
| Warm overview p95 | 13.146 ms |
| Incidents / high priority / distinct accounts | 140 / 126 / 61 |

Batch timing starts after the CSV has been written and ends after detection
outputs have been written. Python replay runs in the benchmark process.
Pathway launches a fresh static process per trial, including startup time.
Throughput divides the input count by elapsed wall time. The three Windows
rates ranged from 6,624.1 to 14,411.4 events/s. Repeat under similar host
load before drawing conclusions.

Each trial signs requests with an authenticated viewer session and issues
one cold and 50 warm requests to the seven-day overview through Flask's
in-process test client. The warm p95 uses nearest rank within each trial.
The table reports the median of the three p95 values. Network transfer,
browser rendering, Kafka delivery, concurrent clients, database writes and
live stream lag are outside this measurement. The numbers do not establish
sustained streaming capacity.

The parent used 6.859 CPU seconds across the Windows benchmark, including
imports, account setup, data generation and request handling. Linux also
reports the parent peak resident set in KiB, cumulative child CPU time
and largest child peak resident set. Parent and child peaks may occur at
different times. Do not add them to estimate a simultaneous memory peak.

Run an independent comparison after setup with a new output filename.

```bash
bash scripts/sentinel.sh benchmark --events 2000 --trials 3 --requests 50 --output comparison.json
```

For a portable baseline run `python -m benchmarks.benchmark` in the project environment.
The output option refuses to overwrite existing records.

## Manual acceptance and troubleshooting

- Follow the [demonstration guide](PROJECT_EXPLANATION.md). Confirm the
  desktop and narrow-screen layouts, role restrictions, theme switch,
  report download, inbox and human approval history.
- To check live Kafka on WSL, run `bash scripts/sentinel.sh kafka` after verification.
  Confirm the source badge says Kafka, log records arrive, and the dashboard
  updates. Stop with Ctrl+C. Preserve the printed run path for a resume test.
- A live AI check is optional. Only use synthetic data and a confirmed free
  account. Open a current saved report as an analyst and select **Analyze
  with Groq** once. Verify citations, checked measurements and reuse on
  refresh. Leave the key blank for a completely local demonstration.
- For missing PostgreSQL tools, check that the server package installed
  `initdb` and `pg_ctl` under `/usr/lib/postgresql/`. Run as a normal user.
- For a broker startup conflict, stop the existing local launcher or broker
  before retrying. Check Java and the Kafka setup output. Keep existing
  run directories and checkpoints intact.
- If the overview and history diverge, compare the source, archive sync
  state and evidence version. History includes withdrawn and older sources.
  A new database or a fresh source makes a repeatable demonstration easier.
- For a failed check, preserve the first failing test and its traceback,
  correct the cause and rerun verification. Capture a new results directory
  for each attempt.
