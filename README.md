# 🛡️ CyberSecurity-Anomaly-WatchDog

**Real-time Cyber Security Threat Detection & Monitoring System**

CyberSecurity-Anomaly-WatchDog is a comprehensive real-time anomaly detection system designed to identify security threats from continuous log streams. Leveraging the power of **Pathway** for high-throughput data processing and a modern **React** dashboard for visualization, it provides immediate insights into potential security incidents such as failed logins, impossible travel, and blacklisted location access.

---

## Ubuntu 22.04 local setup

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
to stop all four processes. Each run keeps its CSVs under a new
`simulation/live-*` directory. The original root CSV files stay unchanged.
For AI summaries, configure the ignored backend `.env` in the Linux checkout.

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

Results are computed from CSV snapshots, including withdrawals. They have no
persistent case history. Missing rule files produce a partial view and a warning.

## Optional Groq summaries

Set `GROQ_API_KEY` in the repository root's ignored `.env` file. Keep credentials
out of the React project. Override `GROQ_MODEL` if needed and restart Flask
after changing configuration.

Run `python api.py` from the repository root and `npm start` from `frontend`.
On the dashboard at `http://localhost:3000`, choose **Explain with Groq** on
a populated card. The Flask route `POST /api/<rule>/explain` sends the rule
description and matching row count with a fixed prompt. Counts can include
multiple rows for one incident. Review suggestions against the original logs.

The API caches successful summaries by rule description, count and model
in memory. Missing credentials or provider failures yield a local summary.
Regular dashboard polling never calls Groq. Keep this development API local.
The endpoint has no user authentication or per-user spending limits.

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
2.  **Pathway Engine (pipeline.py)** reads one stream and writes seven CSV outputs. The original standalone scripts remain available for comparison.
3.  **API Layer (`api.py`)**: A Flask server exposes endpoints to retrieve anomaly data and manage configurations (Rules, Notifications).
4.  **Frontend Dashboard**: A React SPA polls the API to display live updates, charts, and management interfaces.

---

## 🛠️ Installation & Setup

### Prerequisites
*   Python 3.8+
*   Node.js & npm

### 1. Clone the Repository
```bash
git clone https://github.com/your-username/CyberSecurity-Anomaly-WatchDog.git
cd CyberSecurity-Anomaly-WatchDog
```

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
npm install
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
Temporal bounds constrain matching pairs. No state eviction policy is configured.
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

*   **Dynamic Rule Engine**: Fully integrate custom UI-defined rules into the Pathway processing stream.
*   **Notification Integration**: Connect with SendGrid (Email) and Twilio (SMS) for real-world alerting.
*   **Database Integration**: Migrate from CSV/JSON storage to PostgreSQL for enterprise-scale persistence.
*   **Machine Learning**: Implement unsupervised learning models to detect unknown anomaly patterns.
*   **User Authentication**: Secure the dashboard with role-based access control (RBAC).

---

## 📂 Project Structure

```
CyberSecurity-Anomaly-WatchDog/
├── api.py                  # Flask REST API
├── log_generator.py        # Log simulation script
├── rule*.py                # Pathway anomaly detection rules
├── requirements.txt        # Backend dependencies
├── frontend/               # React Application
│   ├── src/
│   │   ├── components/     # Reusable UI components
│   │   ├── pages/          # Application views
│   │   └── ...
│   └── package.json        # Frontend dependencies
└── ...
```
