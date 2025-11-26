#!/usr/bin/env bash
set -euo pipefail

# Weekly retraining script.
# Intended to be run by cron on the host machine from the project root.
# Example cron (Linux/Mac):
#   0 3 * * 0 cd /path/to/cashify && ./cron/retrain_weekly.sh >> retrain.log 2>&1

echo "Starting weekly retraining at $(date)"

if [ -z "${PYTHON:-}" ]; then
  PYTHON=python
fi

$PYTHON ml/train_classifier.py

echo "Retraining finished at $(date)"


