#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
exec "${PYTHON_BIN:-python}" -m streamlit run app.py --server.address 127.0.0.1 --server.port "${PORT:-8501}" --browser.gatherUsageStats false
