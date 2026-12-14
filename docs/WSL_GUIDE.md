# SentinelOps on Windows with WSL 2

Keep the project on Windows. Open PowerShell in the folder containing
`sentinel.ps1`. The browser runs on Windows. Linux services run in the separate
Windows-managed Ubuntu-22.04 distribution. No dual-boot changes are needed.

## 1. First launch

Check `wsl.exe --list --verbose` for Ubuntu-22.04 and version 2. Only on a
machine missing this distribution, use `wsl.exe --install -d Ubuntu-22.04`.

Open `wsl.exe -d Ubuntu-22.04` once. Create your Linux username and password
if prompted. Password input is invisible. Check `whoami` for a normal user,
then type `exit` to return to PowerShell.

```powershell
.\sentinel.ps1 status
.\sentinel.ps1 setup
```

Setup may ask for your Linux password to install missing system packages.
It prepares Node 22, Python, npm dependencies and Kafka in WSL. Allow space
on the Windows drive hosting WSL. Keep the launcher open until setup completes.

## 2. Start and stop

The initial WSL setup is complete on this computer. From PowerShell in the
project folder, create the private app login once with `.\sentinel.ps1 account`
or use the first-launch prompt. Start with CSV using the command below.

```powershell
.\sentinel.ps1 start
```

Choose a local app admin name and a password of at least 15 characters on
first launch. These are separate from Linux credentials. Wait for React to
compile, then open [localhost:3000](http://localhost:3000) in Windows.
Check the dashboard, Log viewer and Rule details. Stop with Ctrl+C.

For Kafka, run `.\sentinel.ps1 kafka` instead. Record the live directory.
After events and checkpoints are saved, stop the launcher and resume using
the actual name, for example `.\sentinel.ps1 resume live-12345678`.
Run one launcher at a time.

## 3. Configuration and data

- Edit the Windows source. Launching refreshes a managed Linux copy in
  `~/.local/share/sentinelops/<project-id>`. The path is printed at startup.
  Restart after edits. Sync never deletes files, so check for stale copies
  after renaming or removing code. Moving the checkout changes the project ID.
- Use `.\sentinel.ps1 shell` for manual Bash commands in the managed folder.
  Type `exit` to return to Windows. Keep Linux dependencies, accounts, Kafka
  storage and checkpoints there. Windows and dual-boot accounts, saved runs
  and database history are separate and are not automatically imported.
- Only the Windows project root `.env` is used through a Linux link. No
  frontend key is needed. Keep `SENTINELOPS_AUTO_REPORT_LIMIT=0` to avoid
  automatic Groq calls. Local detection works with no API key.
- For persistent cases, reports and approvals, enter `.\sentinel.ps1 shell`.
  On a fresh WSL installation use the following commands. Skip creation
  for an existing role or database.

```bash
sudo service postgresql start
sudo -u postgres createuser --no-superuser --no-createdb --no-createrole "$(id -un)"
sudo -u postgres createdb --owner="$(id -un)" sentinelops
psql -d sentinelops -c 'SELECT current_user, current_database();'
exit
```

To select this database for WSL alone, run `touch .local-postgres` from
the managed shell. The marker is already set in the initial WSL workspace.
An explicit `SENTINELOPS_DATABASE_URL` in the Windows root `.env` takes
precedence. Set `SENTINELOPS_ARCHIVE_LOGS=1` only for indefinite
raw login retention. Restart the app. If PostgreSQL is stopped after a
WSL restart, use `sudo service postgresql start` in the managed shell.

## 4. Verify with the live launcher stopped

| PowerShell command | Scope |
| --- | --- |
| `.\sentinel.ps1 smoke` | Starts the live Kafka stack with a temporary account, checks login and rising event counts, then stops the services. Synthetic Kafka and simulation data remain locally. |
| `.\sentinel.ps1 check` | Backend, React tests and build. Some integrations may skip. |
| `.\sentinel.ps1 kafka-check` | Local Kafka topic and two Pathway replays. |
| `.\sentinel.ps1 verify` | Full suite with isolated PostgreSQL, Kafka, Pathway, UI build and benchmark. |
| `.\sentinel.ps1 benchmark` | Synthetic replay and Pathway comparison. |
| `.\sentinel.ps1 live-benchmark` | Paced Kafka ingestion from 1,000 up to 100,000 events/minute in disposable services. Allow about eight minutes. |

Look for **Automated verification passed.** Inspect `verification/run-*`
from the managed shell. See [verification](VERIFICATION.md) and
[demonstration steps](PROJECT_EXPLANATION.md).

If the browser cannot connect, check the first launcher error and ports
3000 and 5000. Kafka requires ports 9092 and 9093. Do not unregister WSL
or format drives to fix a project issue.
