#!/bin/bash
cd "$(dirname "$0")"
export PYTHONPATH="$(dirname "$0")/..:$PYTHONPATH"
python -m uvicorn app.main:app --host localhost --port 8000 --reload
