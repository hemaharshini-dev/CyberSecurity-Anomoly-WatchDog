# SentinelOps on Ubuntu 22.04

Use this guide on the Ubuntu side of your dual-boot computer. Everything runs locally. You need internet access for the installation. The tests, dashboard, PostgreSQL, Kafka, notifications and local reports work without a paid service or AI key.

**You need only one configuration file for the full app, `.env` beside `api.py`.** The backend loads it automatically. The React frontend uses the browser hostname and port 5000. Leave `frontend/.env` absent. Never put API keys or database credentials in frontend files. The basic demo and automated verification can run without either file.

Run commands in an Ubuntu Bash terminal as your normal user. Use sudo only where shown. Stop at the first failed command. Keep the same terminal open unless a step asks for a second one.

## 1. Transfer the current project from Windows

Before rebooting, copy **SentinelOps-Ubuntu-source.tar.gz** from the project's `verification` folder to a USB drive or a partition Ubuntu can read. It includes the current source, this guide, tests and dependency manifests. It excludes your real environment files, account database, generated logs, Windows dependencies and saved runs. Keep your Groq key separately in a password manager if you intend to use it.

Boot Ubuntu and use Files to copy the archive into your **Downloads** folder. The following steps assume a fresh destination. If `~/Projects/SentinelOps` already exists, choose a different empty directory and use that path throughout.

```bash
mkdir -p "$HOME/Projects"
mkdir "$HOME/Projects/SentinelOps"
cd "$HOME/Projects/SentinelOps"
tar -xzf "$HOME/Downloads/SentinelOps-Ubuntu-source.tar.gz"
ls -l ubuntu.sh api.py benchmark.py frontend/package-lock.json
```

Alternatively, if you have already committed and pushed **all** current changes, clone the repository instead of extracting the archive. Install Git in step 2 first.

```bash
git clone https://github.com/hemaharshini-dev/CyberSecurity-Anomoly-WatchDog.git "$HOME/Projects/SentinelOps"
cd "$HOME/Projects/SentinelOps"
```

Use only one transfer method. The archive captures the current Windows work, including changes a clone may miss. It is a source snapshot without Git history. Work from the Ubuntu home directory so Linux file permissions and checkpoints work normally.

## 2. Install system prerequisites

```bash
cd "$HOME/Projects/SentinelOps"
lsb_release -ds
sudo apt update
sudo apt install -y git curl ca-certificates build-essential python3 python3-venv python3-pip python3-dev postgresql postgresql-client openjdk-17-jre-headless nano
python3 --version
java -version
psql --version
```

Expect Ubuntu 22.04, Python 3.10, OpenJDK 17 and a PostgreSQL client. For a fresh installation the Ubuntu PostgreSQL package also provides the server tools required by the tests.

## 3. Install Node.js 22 and npm

Skip installation if `node --version` already shows v22 and `npm --version` works. These commands use the [official nvm installation method](https://github.com/nvm-sh/nvm#git-install). If nvm is already installed, load it and use the last four commands.

```bash
export NVM_DIR="$HOME/.nvm"
git clone --branch v0.42.0 --depth 1 https://github.com/nvm-sh/nvm.git "$NVM_DIR"
printf '\nexport NVM_DIR="$HOME/.nvm"\n[ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh"\n' >> "$HOME/.bashrc"
. "$NVM_DIR/nvm.sh"
nvm install 22
nvm alias default 22
node --version
npm --version
```

Expect v22.x and an npm version number. Run npm as your normal Linux user.

## 4. Install the project and Kafka

```bash
cd "$HOME/Projects/SentinelOps"
bash ubuntu.sh setup
.venv-ubuntu/bin/python -m pip check
.venv-ubuntu/bin/python -c "import pathway, flask, psycopg, confluent_kafka, groq; print('Backend imports OK')"
bash ubuntu.sh kafka-setup
```

Setup creates the Linux environment `.venv-ubuntu` and installs the frontend from its lockfile. Kafka setup downloads and verifies the [Apache Kafka distribution](https://downloads.apache.org/kafka/4.4.0/) and prepares local storage. No Docker, cloud broker, ZooKeeper or separate npm installation inside the frontend is needed. The launcher selects the Python environment automatically.

## 5. Run the complete automated verification before starting the app

Keep ports 9092 and 9093 free. Run this **before** creating your normal database or entering any secrets.

```bash
bash ubuntu.sh verify
```

Wait for **Automated verification passed.** The command starts a local Kafka broker, creates a temporary PostgreSQL cluster, runs the backend tests including Linux Pathway, checks Kafka replay and stream restart, runs React tests, builds the frontend and benchmarks both detection engines. A skipped backend test fails this full run. AI calls use simulated responses. Your regular database is separate.

Inspect the newest run after the command finishes.

```bash
latest=$(ls -td verification/run-*/ | head -n 1)
tail -n 25 "${latest}checks.log"
cat "${latest}benchmark.json"
```

Keep `checks.log`, `packages.txt` and `benchmark.json`. A log without the success line is incomplete. If verification fails, see step 12. The [verification record](VERIFICATION.md) explains benchmark units, scope and the earlier Windows measurements.

## 6. Create the persistent application database

These creation commands are for a fresh local installation. Skip each creation command if that role or database already exists. Do not delete an existing database to repeat setup.

```bash
sudo systemctl enable --now postgresql
systemctl is-active postgresql
sudo -u postgres createuser --no-superuser --no-createdb --no-createrole "$(id -un)"
sudo -u postgres createdb --owner="$(id -un)" sentinelops
psql -d sentinelops -c 'SELECT current_user, current_database();'
```

Expect `active`, your Ubuntu login name and `sentinelops`. The local connection uses the matching Linux and PostgreSQL usernames through a Unix socket. No PostgreSQL password is required with the default Ubuntu peer authentication. Flask creates the application tables on startup.

## 7. Configure the single root .env

```bash
cd "$HOME/Projects/SentinelOps"
cp -n .env.example .env
chmod 600 .env
nano .env
```

Edit the existing lines so the following settings each appear once. Remove the leading `#` from the database line. Leave the SMTP settings commented for local inbox notifications.

```dotenv
SENTINELOPS_DATABASE_URL=postgresql:///sentinelops
SENTINELOPS_ARCHIVE_LOGS=1
GROQ_API_KEY=
GROQ_MODEL=openai/gpt-oss-120b
SENTINELOPS_AUTO_REPORT_LIMIT=0
```

Save with **Ctrl+O**, press **Enter**, then exit with **Ctrl+X**. Do not run `source .env`. Do not add `export` to these lines. Never commit the real file.

- The three slashes in the PostgreSQL URL are intentional.
- Raw login archiving is enabled here to exercise the complete application. It retains synthetic account, location, IP and device data indefinitely. Set it to 0 if you want incident history only.
- Keep the Groq key blank for the first run. Gemini is unnecessary. A login to SentinelOps uses local accounts, independent of Groq and PostgreSQL.
- Confirm settings without printing secrets.

```bash
.venv-ubuntu/bin/python - <<'PY'
from dotenv import dotenv_values
config = dotenv_values(".env")
print("Local database configured:", config.get("SENTINELOPS_DATABASE_URL") == "postgresql:///sentinelops")
print("Raw archive enabled:", config.get("SENTINELOPS_ARCHIVE_LOGS") == "1")
print("Groq key present:", bool(config.get("GROQ_API_KEY")))
PY
```

For this first run expect True, True and False.

## 8. Create the local user accounts

```bash
.venv-ubuntu/bin/python auth.py bootstrap
.venv-ubuntu/bin/python auth.py set demoanalyst analyst
.venv-ubuntu/bin/python auth.py set demoviewer viewer
.venv-ubuntu/bin/python auth.py list
```

Choose a distinct admin username at the first prompt. Use unique passwords of at least 15 characters. The terminal hides password input. There is no default password. The `set` command replaces credentials if the name exists, so do this once for new accounts. These accounts live in the private `instance/` folder.

## 9. Start the full application

```bash
cd "$HOME/Projects/SentinelOps"
bash ubuntu.sh kafka
```

Keep this terminal open. It starts the broker, simulator, Pathway, Flask and React. Record the printed **Live data** path and **Kafka topic**. Once compilation finishes, open [http://localhost:3000](http://localhost:3000) manually on Ubuntu and sign in as the admin. Use localhost consistently. Do not start another Flask, React or Kafka process in parallel.

For a simpler live run with CSV input, stop the Kafka run with Ctrl+C and use `bash ubuntu.sh start`. Both modes use Pathway. The simulator normally emits one event every two seconds. Allow time for correlated incidents to appear.

## 10. Test the application in the browser

Keep the launcher running. Use separate browser profiles or a private window for different roles.

| Test | Action and expected result |
| --- | --- |
| Overview | Confirm the Kafka source, updating timestamp, rule outputs and archive status. Try 24h and 7d. The latest match anchors the chart. Seven available outputs alone cannot prove events are arriving. |
| Live ingestion | As an analyst, open Log viewer. Confirm new rows appear. Open Archive and search an exact account copied from a row. Allow a few seconds for synchronization. |
| Detection | Open Dashboard → Rule details. Inspect individual matches, then compare them with the correlated incident count. Several rows can contribute to one incident. |
| Configuration | As admin, open Rule management and review the available rule types. Check notification settings. Leave external delivery disabled for a local test. |
| Notifications | Open the bell after new incidents appear. Mark one read and refresh. Check the unread count. |
| Investigation | Select a recent incident after archive sync. Open its report and download the text. Local facts and checks should work with a blank Groq key. |
| Case workflow | As the analyst, open Incidents → View history → Manage case. Assign it, set Investigating, save and add a note. Refresh and inspect audit history. |
| Approval | Propose a remediation with a reason. In a separate admin session review Pending approvals and approve or reject it. Verify the audit entry. Approval records a decision only. |
| Viewer | Sign in as demoviewer. Confirm raw logs, AI requests and rule administration are unavailable. |
| Layout | Try the theme switch, shrink the browser window, open the navigation menu and sign out. |

For a stable 500-event case demonstration, stop the launcher and follow the [seeded presentation steps](PROJECT_EXPLANATION.md#reproducible-presentation-dataset). This helps if the live stream has too few incidents or keeps changing a case during review.

In a second Ubuntu terminal you can check service responses and saved data without printing raw logs.

```bash
curl -s -o /dev/null -w 'Dashboard HTTP %{http_code}\n' http://localhost:3000/
curl -s -o /dev/null -w 'Anonymous API HTTP %{http_code}\n' http://localhost:5000/api/session
psql -d sentinelops -c 'SELECT count(*) AS incidents FROM sentinel_incidents;'
psql -d sentinelops -c 'SELECT count(*) AS archived_logins FROM sentinel_login_events;'
```

Expect HTTP 200 for React and HTTP 401 for the anonymous API request. The counts cover all stored runs. Raw rows should increase while the simulator and archive worker are active.

## 11. Optional live AI check and restart

Only use a Groq account whose free plan you have confirmed. The application cannot check billing. Keep the key blank to avoid external calls entirely.

1. Stop the launcher with Ctrl+C. Edit the root file with `nano .env` and paste your existing Groq key after `GROQ_API_KEY=`. Keep automatic reports at 0. Do not paste a key into terminal commands, the frontend or the browser console.
2. Restart with `bash ubuntu.sh kafka`. As an analyst or admin select a current synchronized incident, open the investigation report and choose **Analyze with Groq**. This sends selected rule information and measurements to Groq. Use synthetic data only.
3. Review the evidence checks, citations, possible risk and alternative explanation. Reopen the same version to confirm reuse. A failed provider request leaves the local report available.

For routine shutdown use Ctrl+C in the launcher terminal. A new `kafka` or `start` command creates a fresh run. To test recovery, let the original run process events and create checkpoints first. Stop it, then replace the example path below with the **actual live directory printed earlier**.

```bash
cd "$HOME/Projects/SentinelOps"
bash ubuntu.sh resume simulation/live-XXXXXXXX
```

Keep the input, checkpoints, SQLite state and Kafka storage together in their original locations. Confirm new events arrive and previous case history is still available. Run `bash ubuntu.sh verify` only when the live launcher is stopped.

## 12. Troubleshooting and repeat runs

| Symptom | Check |
| --- | --- |
| Missing files or unknown verify command | Confirm you are in the current project root. An older clone may lack the latest local changes. |
| Node or npm missing in a new terminal | Run `source "$HOME/.nvm/nvm.sh"` then `nvm use 22`. |
| Shell error containing a carriage return | Run `sed -i 's/\r$//' ubuntu.sh kafka-local.sh` if the scripts were copied with Windows line endings. |
| Missing Python module | Run `bash ubuntu.sh setup` from the Ubuntu checkout. Use `.venv-ubuntu/bin/python` for manual commands. |
| PostgreSQL role or database error | Check `systemctl is-active postgresql`, `id -un` and the step 6 psql query. Use your normal OS account for the launcher. |
| Port occupied | Inspect `ss -ltnp` for ports 3000, 5000, 9092 and 9093. Stop the previous launcher before starting another. |
| Kafka startup fails | Check `java -version`, run `bash ubuntu.sh kafka-setup` and review the broker log under `.kafka/logs/`. |
| Dashboard cannot reach API | Use http://localhost:3000 on the same machine. Check the launcher terminal for the first error and run the anonymous API check in step 10. |
| Archive disabled | Check that the database setting is uncommented and raw archiving is 1 in the root file. Restart the launcher after edits. |
| Groq unavailable | Check the account quota, model and key privately. Restart after changes. Continue using local evidence if unavailable. |

After the first setup, a normal session takes two commands.

```bash
cd "$HOME/Projects/SentinelOps"
bash ubuntu.sh kafka
```

For targeted diagnostics with the launcher stopped, use `bash ubuntu.sh check` for standard tests, `bash ubuntu.sh kafka-check` for broker replay or `bash ubuntu.sh benchmark` for performance. The standard check can skip integration tests. Use `bash ubuntu.sh verify` for full acceptance.
