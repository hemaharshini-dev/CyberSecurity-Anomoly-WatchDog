#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
src="$PWD"
action=${1:-start}
if [[ $EUID == 0 ]]; then
    echo "Launch Ubuntu-22.04 from Windows and finish creating a normal Linux user first." >&2
    exit 1
fi
# Keep Linux executables, dependencies and database files off the Windows mount.
export PATH=/usr/local/bin:/usr/bin:/bin:/usr/local/sbin:/usr/sbin:/sbin
key=$(printf '%s' "$src" | sha256sum | cut -c1-16)
work="$HOME/.local/share/sentinelops/$key"
mkdir -p "$work"
echo "WSL workspace: $work"
export NVM_DIR="$work/.nvm"
if [[ $action == setup ]]; then
    packages=(python3-venv python3-dev build-essential postgresql openjdk-17-jre-headless curl ca-certificates git rsync)
    if ! dpkg-query -W -f='${db:Status-Abbrev}\n' "${packages[@]}" 2>/dev/null | awk '$1!="ii"{bad=1} END{exit bad}'; then
        sudo apt-get update
        sudo apt-get install -y --no-install-recommends "${packages[@]}"
    fi
    if [[ ! -s "$NVM_DIR/nvm.sh" ]]; then
        git clone --depth 1 --branch v0.42.0 https://github.com/nvm-sh/nvm.git "$NVM_DIR"
    fi
fi
if [[ ! -s "$NVM_DIR/nvm.sh" ]]; then
    echo "Run .\sentinel.ps1 setup first." >&2
    exit 1
fi
set +u
source "$NVM_DIR/nvm.sh" --no-use
if [[ $action == setup ]]; then nvm install 22; fi
nvm use --silent 22
set -u
cd "$work"
if [[ $action == shell && -f backend/api.py ]]; then exec /bin/bash --norc -i; fi
exec 8>"$work/.sync.lock"
flock -n 8 || { echo "Stop the other SentinelOps launcher first."; exit 1; }
mkdir -p frontend
# Only generated copies of application files are refreshed. Never mirror runtime data.
rsync -rt --checksum --exclude=__pycache__ --exclude=results/ \
    "$src/backend" "$src/tests" "$src/benchmarks" "$src/scripts" "$src/requirements.txt" ./
rsync -rt --checksum "$src/frontend/src" "$src/frontend/public" "$src/frontend/package.json" "$src/frontend/package-lock.json" frontend/
rsync -rt --checksum "$src/frontend/rsbuild.config.mjs" "$src/frontend/jest.config.cjs" frontend/
if [[ ! -e custom_rules.json ]]; then cp -n "$src/config/custom_rules.json" .; fi
if [[ ! -L .env && ! -e .env ]]; then ln -s "$src/.env" .env; fi
if [[ $action == shell ]]; then exec 8>&-; exec /bin/bash --norc -i; fi
if [[ $action == account ]]; then exec .venv-linux/bin/python -m backend.auth bootstrap; fi
if [[ $action == smoke ]]; then exec .venv-linux/bin/python -m scripts.smoke; fi
if [[ $action == start || $action == kafka || $action == resume ]]; then
    # Only opt in to the WSL-local database for this workspace.
    if [[ -f .local-postgres && -z ${SENTINELOPS_DATABASE_URL+x} ]] &&
        ! grep -Eq '^[[:space:]]*(export[[:space:]]+)?SENTINELOPS_DATABASE_URL[[:space:]]*=' .env 2>/dev/null; then
        export SENTINELOPS_DATABASE_URL=postgresql:///sentinelops
        if ! psql -X -w -d sentinelops -Atqc 'SELECT 1' >/dev/null; then
            echo 'Check WSL PostgreSQL with sudo service postgresql start in the Linux shell.' >&2
            exit 1
        fi
    fi
fi
if [[ $action == setup ]]; then
    export PIP_NO_CACHE_DIR=1
    bash scripts/sentinel.sh setup
    bash scripts/sentinel.sh kafka-setup
    echo "Setup complete. Run .\sentinel.ps1 start or .\sentinel.ps1 kafka."
    exit 0
fi
exec bash scripts/sentinel.sh "$@"
