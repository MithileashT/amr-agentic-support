#!/usr/bin/env bash
# Create a new investigation folder structure for a given ADO ticket ID.
# Usage: ./new_investigation.sh <ticket_id>

set -euo pipefail

TICKET_ID="${1:?Usage: $0 <ticket_id>}"
BASE_DIR="$(cd "$(dirname "$0")" && pwd)"
INV_DIR="${BASE_DIR}/${TICKET_ID}"

if [[ -d "$INV_DIR" ]]; then
    echo "Investigation folder already exists: ${INV_DIR}"
    exit 1
fi

mkdir -p "${INV_DIR}"/{01_ticket,01_artifacts,02_similar_tickets,03_timeline}
mkdir -p "${INV_DIR}"/04_logs/{loki,tempo,rosbag,db}
mkdir -p "${INV_DIR}"/{05_locked_findings,06_slack/threads,07_code_trace,08_hypothesis,09_impact,10_rca_report}

echo "Created investigation: ${INV_DIR}"
echo "Subdirectories:"
find "${INV_DIR}" -type d | sort | sed "s|${BASE_DIR}/||"
