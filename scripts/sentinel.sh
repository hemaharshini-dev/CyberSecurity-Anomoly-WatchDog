#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ $(uname -s) != Linux ]]; then
    echo "Use sentinel.ps1 from Windows to launch the Linux runtime." >&2
    exit 1
fi
py=.venv-linux/bin/python
pids=()
cleanup() {
    for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
    for pid in "${pids[@]}"; do wait "$pid" 2>/dev/null || true; done
}
start_broker() {
    "$py" - <<'PY'
import socket
for port in (9092, 9093):
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", port)) == 0:
            raise SystemExit(f"Port {port} is already in use. Stop the existing broker before launching.")
PY
    bash scripts/kafka-local.sh start &
    broker_pid=$!
    pids+=("$broker_pid")
    for _ in {1..90}; do
        kill -0 "$broker_pid" 2>/dev/null || { echo "Kafka exited during startup"; exit 1; }
        if (echo >/dev/tcp/127.0.0.1/9092) 2>/dev/null; then return; fi
        sleep 1
    done
    echo "Kafka startup timed out" >&2
    exit 1
}
trap cleanup EXIT
trap 'exit 130' INT TERM
case ${1:-start} in
    setup)
        node -e 'if (Number(process.versions.node.split(".")[0]) < 20) throw Error("Use Node 22")'
        python3 -m venv .venv-linux
        "$py" -m pip install --upgrade pip
        "$py" -m pip install -r requirements.txt
        npm --prefix frontend ci
        ;;
    check)
        "$py" -m unittest discover -s tests -t . -v
        CI=true npm --prefix frontend test -- --watchAll=false --runInBand
        npm --prefix frontend run build
        ;;
    kafka-setup)
        bash scripts/kafka-local.sh setup
        ;;
    kafka-check)
        start_broker
        SENTINELOPS_KAFKA_TEST=1 "$py" -m unittest -v tests.test_kafka
        ;;
    benchmark)
        shift
        "$py" -m benchmarks.benchmark --pathway "$@"
        ;;
    verify|live-benchmark)
        umask 077
        mkdir -p verification
        if [[ $EUID == 0 ]]; then echo "Run verification as a normal user."; exit 1; fi
        for bin in /usr/lib/postgresql/*/bin; do
            if [[ -x "$bin/initdb" ]]; then export PATH="$bin:$PATH"; break; fi
        done
        command -v initdb pg_ctl
        if [[ $1 == live-benchmark ]]; then
            "$py" -u -m benchmarks.live_benchmark
            exit 0
        fi
        results=$(mktemp -d "$PWD/verification/run-XXXXXXXX")
        echo "Verification records: $results"
        exec > >(tee "$results/checks.log") 2>&1
        "$py" --version
        node --version
        initdb --version
        "$py" -m pip list --format=freeze > "$results/packages.txt"
        start_broker
        "$py" -m scripts.check_postgres --full
        kill "$broker_pid"
        wait "$broker_pid" || true
        pids=()
        CI=true npm --prefix frontend test -- --watchAll=false --runInBand
        CI=true npm --prefix frontend run build
        "$py" -m benchmarks.benchmark --pathway --output "$results/benchmark.json"
        echo "Automated verification passed."
        ;;
    start|kafka|resume)
        "$py" -m backend.auth bootstrap
        "$py" -c 'import pathway, flask, geopy, pandas'
        test -x frontend/node_modules/.bin/rsbuild || { echo "Run bash scripts/sentinel.sh setup first"; exit 1; }
        mkdir -p simulation
        if [[ ${1:-start} == resume ]]; then
            SENTINELOPS_DATA_DIR=$(realpath -e "${2:?Supply the original simulation run directory}")
            [[ "$SENTINELOPS_DATA_DIR" == "$PWD"/simulation/live-* ]] || { echo "Expected a live simulation directory"; exit 1; }
        else
            SENTINELOPS_DATA_DIR=$(mktemp -d "$PWD/simulation/live-XXXXXXXX")
        fi
        exec 9>"$SENTINELOPS_DATA_DIR/.launcher.lock"
        flock -n 9 || { echo "This run is already active"; exit 1; }
        export SENTINELOPS_DATA_DIR
        echo "Live data: $SENTINELOPS_DATA_DIR"
        provider=(--output "$SENTINELOPS_DATA_DIR/logs.csv")
        input=()
        clock=()
        topic=csv
        if [[ ${1:-start} == resume ]]; then
            info=$("$py" -m backend.stream_state "$SENTINELOPS_DATA_DIR")
            read -r topic lateness next_time <<< "$info"
            input=(--resume --lateness "$lateness")
            clock=(--start "$next_time")
        elif [[ ${1:-start} == kafka ]]; then
            topic="sentinel-login-${SENTINELOPS_DATA_DIR##*/}"
        fi
        if [[ $topic != csv ]]; then
            start_broker
            if [[ $1 == resume ]]; then
                "$py" -m backend.kafka_feed "$topic" --existing
            else
                "$py" -m backend.kafka_feed "$topic"
            fi
            echo "Kafka topic: $topic"
            provider=(--kafka-topic "$topic")
            input+=("${provider[@]}")
        fi
        "$py" -m backend.log_generator "${provider[@]}" "${clock[@]}" &
        pids+=("$!")
        if [[ $topic == csv ]]; then
            for _ in {1..100}; do
                [[ -s "$SENTINELOPS_DATA_DIR/logs.csv" ]] && break
                sleep 0.1
            done
            test -s "$SENTINELOPS_DATA_DIR/logs.csv" || { echo "Simulator failed to start"; exit 1; }
        fi
        "$py" -m backend.pipeline --folder "$SENTINELOPS_DATA_DIR" --mode streaming "${input[@]}" &
        pids+=("$!")
        "$py" -m backend.api &
        pids+=("$!")
        (cd frontend && exec node node_modules/@rsbuild/core/bin/rsbuild.js dev) &
        pids+=("$!")
        echo "Dashboard: http://localhost:3000"
        wait -n "${pids[@]}" || exit $?
        echo "A service stopped unexpectedly." >&2
        exit 1
        ;;
    *) echo "Usage: bash scripts/sentinel.sh [setup|check|verify|benchmark|live-benchmark|start|kafka-setup|kafka-check|kafka|resume RUN_DIR]" >&2; exit 2 ;;
esac
