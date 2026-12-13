#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ $(uname -s) != Linux ]]; then
    echo "Run this launcher on Ubuntu 22.04." >&2
    exit 1
fi
py=.venv-ubuntu/bin/python
case ${1:-start} in
    setup)
        node -e 'if (Number(process.versions.node.split(".")[0]) < 20) throw Error("Use Node 22")'
        python3 -m venv .venv-ubuntu
        "$py" -m pip install --upgrade pip
        "$py" -m pip install -r requirements.txt
        npm --prefix frontend ci
        ;;
    check)
        "$py" -m unittest -v test_api test_summaries test_simulation test_incidents
        CI=true npm --prefix frontend test -- --watchAll=false --runInBand
        npm --prefix frontend run build
        ;;
    start)
        "$py" -c 'import pathway, flask, geopy, pandas'
        test -x frontend/node_modules/.bin/react-scripts || { echo "Run bash ubuntu.sh setup first"; exit 1; }
        mkdir -p simulation
        SENTINELOPS_DATA_DIR=$(mktemp -d "$PWD/simulation/live-XXXXXXXX")
        export SENTINELOPS_DATA_DIR
        echo "Live data: $SENTINELOPS_DATA_DIR"
        pids=()
        cleanup() {
            for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
            wait || true
        }
        trap cleanup EXIT
        trap 'exit 130' INT TERM
        "$py" log_generator.py --output "$SENTINELOPS_DATA_DIR/logs.csv" &
        pids+=("$!")
        for _ in {1..100}; do
            [[ -s "$SENTINELOPS_DATA_DIR/logs.csv" ]] && break
            sleep 0.1
        done
        test -s "$SENTINELOPS_DATA_DIR/logs.csv" || { echo "Simulator failed to start"; exit 1; }
        "$py" pipeline.py --folder "$SENTINELOPS_DATA_DIR" --mode streaming &
        pids+=("$!")
        "$py" api.py &
        pids+=("$!")
        (cd frontend && CI=true HOST=localhost PORT=3000 BROWSER=none exec node node_modules/react-scripts/scripts/start.js) &
        pids+=("$!")
        echo "Dashboard: http://localhost:3000"
        wait -n "${pids[@]}" || exit $?
        echo "A service stopped unexpectedly." >&2
        exit 1
        ;;
    *) echo "Usage: bash ubuntu.sh [setup|check|start]" >&2; exit 2 ;;
esac
