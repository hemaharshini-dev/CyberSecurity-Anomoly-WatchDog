# 🛡️ CyberSecurity-Anomaly-WatchDog

**Real-time Cyber Security Threat Detection & Monitoring System**

CyberSecurity-Anomaly-WatchDog is a comprehensive real-time anomaly detection system designed to identify security threats from continuous log streams. Leveraging the power of **Pathway** for high-throughput data processing and a modern **React** dashboard for visualization, it provides immediate insights into potential security incidents such as failed logins, impossible travel, and blacklisted location access.

---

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
2.  **Pathway Engine (`rule*.py`)**: Multiple independent Python scripts continuously ingest the log stream, apply detection logic, and output anomalies to dedicated CSV files in real-time.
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

To run the full system, you will need **three separate terminal instances**.

### Terminal 1: Log Generator
Start the simulation of incoming log data:
```bash
python log_generator.py
```

### Terminal 2: Anomaly Detection Engine
Run the detection rules. You can run one or multiple specific rules, or a script that runs them all (if available).
```bash
# Ensure venv is active
python rule1.py
# (Optional) Open additional terminals to run rule2.py, rule3.py, etc. concurrently
```

### Terminal 3: Web Dashboard (API + Frontend)
**Step A: Start the API Server**
```bash
# Ensure venv is active
python api.py
```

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
