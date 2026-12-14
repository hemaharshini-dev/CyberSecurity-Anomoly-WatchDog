#!/usr/bin/env bash
# Invoked by sentinel.sh. Keep the broker and its storage on this machine.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
root="$PWD/.kafka"
dist=kafka_2.13-4.4.0
bin="$root/$dist/bin"
config="$root/server.properties"
checksum=f5ceba8a265ab6bb2d68362b1f6859a95e15d60ef92ba83b43fdf065b557dc18e98d6383c15b9977320e25b3a2c8b6f11decb17b0fa6c0f163423793a0eb95cb
export KAFKA_HEAP_OPTS="${KAFKA_HEAP_OPTS:--Xms256m -Xmx512m}"
export LOG_DIR="$root/logs"

if ! command -v java >/dev/null; then
    echo "Install OpenJDK 17 first. See README.md." >&2
    exit 1
fi

case "${1:-}" in
    setup)
        mkdir -p "$root"
        if [[ ! -x "$bin/kafka-storage.sh" ]]; then
            archive="$root/$dist.tgz"
            curl --fail --location --retry 2 "https://downloads.apache.org/kafka/4.4.0/$dist.tgz" -o "$archive" ||
                curl --fail --location --retry 2 "https://archive.apache.org/dist/kafka/4.4.0/$dist.tgz" -o "$archive"
            printf '%s  %s\n' "$checksum" "$archive" | sha512sum --check -
            tar -xzf "$archive" -C "$root"
        fi
        cat > "$config" <<EOF
process.roles=broker,controller
node.id=1
controller.quorum.bootstrap.servers=127.0.0.1:9093
listeners=PLAINTEXT://127.0.0.1:9092,CONTROLLER://127.0.0.1:9093
advertised.listeners=PLAINTEXT://127.0.0.1:9092
controller.listener.names=CONTROLLER
inter.broker.listener.name=PLAINTEXT
listener.security.protocol.map=PLAINTEXT:PLAINTEXT,CONTROLLER:PLAINTEXT
log.dirs=$root/data
num.partitions=1
offsets.topic.replication.factor=1
transaction.state.log.replication.factor=1
transaction.state.log.min.isr=1
group.initial.rebalance.delay.ms=0
auto.create.topics.enable=false
EOF
        if [[ ! -f "$root/data/meta.properties" ]]; then
            cluster=$("$bin/kafka-storage.sh" random-uuid)
            "$bin/kafka-storage.sh" format --standalone -t "$cluster" -c "$config"
        fi
        ;;
    start)
        [[ -f "$root/data/meta.properties" ]] || { echo "Run bash scripts/sentinel.sh kafka-setup first"; exit 1; }
        exec "$bin/kafka-server-start.sh" "$config"
        ;;
    *) exit 2 ;;
esac
