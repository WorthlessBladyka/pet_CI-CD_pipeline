#!/bin/bash
set -e

if [ "${ENV^^}" = "DEV" ]; then
    echo "Running Flask Server (DEV mode)..."
else
    echo "Running Flask Server (PROD mode)..."
fi

exec python app/app.py