# SentinelOps verification record

## Measured locally on 14 December 2026

Windows 11, Python 3.13.3, 16 logical CPUs. See the
[raw benchmark trials](benchmark-windows.json). These results cover the
portable Python replay and Flask test client. Ubuntu measurements are pending.

| Check | Result |
| --- | --- |
| Portable backend tests | 32 passed, 3 skipped |
| Temporary PostgreSQL cluster | 8 passed, including the generated run through analyst review |
| React component and interaction tests | 16 passed in 10 suites |
| Frontend production build | Passed with browser compatibility data age warnings |
| Ubuntu launcher | Bash syntax checked |
| Linux static Pathway comparison, live restart and Kafka broker replay | Pending Ubuntu execution |
| Live Groq, SMTP and browser walkthrough | Outside the automated run |

The 56 passing tests include simulated Groq responses and a Kafka mock.
The PostgreSQL tests used an actual local server and isolated schemas.
No third-party credentials are required for automated verification.

## Ubuntu 22.04 acceptance run

Use a local Linux checkout with Python 3.10, Node.js 22 and npm. Stop live
launchers first. Reserve loopback ports 9092 and 9093 for the test broker.
Run the commands below from the repository root. Only the package installation
uses sudo. Setup requires network access for free dependencies.

```bash
sudo apt update
sudo apt install python3-venv postgresql openjdk-17-jre-headless curl ca-certificates
node --version
bash ubuntu.sh setup
bash ubuntu.sh kafka-setup
bash ubuntu.sh verify
```

The last command writes a new private directory under `verification/run-*`.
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

The shorter `bash ubuntu.sh check` permits skips when integration services
are absent. `verify` is the full local acceptance command. A partial log
without the completion line is insufficient evidence of a successful run.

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
bash ubuntu.sh benchmark --events 2000 --trials 3 --requests 50 --output comparison.json
```

For a portable baseline run `python benchmark.py` in the project environment.
The output option refuses to overwrite existing records.

## Manual acceptance and troubleshooting

- Follow the [demonstration guide](PROJECT_EXPLANATION.md). Confirm the
  desktop and narrow-screen layouts, role restrictions, theme switch,
  report download, inbox and human approval history.
- To check live Kafka on Ubuntu, run `bash ubuntu.sh kafka` after verification.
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
