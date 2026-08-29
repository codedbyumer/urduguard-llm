#!/usr/bin/env bash
# One-shot local setup: build the combined dataset, train the detector,
# run tests, then start the API. Run the dashboard in a second terminal
# with: streamlit run dashboard/app.py
#
# Usage:
#   ./run_local.sh /path/to/urdu_adversarial_dataset.csv /path/to/visguard_ur_dataset.csv
set -euo pipefail

UG_CSV="${1:?Usage: ./run_local.sh <urduguard_csv> <visguard_csv>}"
VG_CSV="${2:?Usage: ./run_local.sh <urduguard_csv> <visguard_csv>}"

echo "== 1/4: building combined dataset =="
python3 train/build_dataset.py --urduguard-csv "$UG_CSV" --visguard-csv "$VG_CSV"

echo "== 2/4: training unified detector =="
python3 train/train_detector.py

echo "== 3/4: running tests =="
python3 -m pytest tests/ -q

echo "== 4/4: starting API on http://localhost:8000 (docs at /docs) =="
echo "   In another terminal run: streamlit run dashboard/app.py"
uvicorn api.main:app --reload --port 8000
