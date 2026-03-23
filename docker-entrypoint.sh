#! /usr/bin/env sh
set -e

# Start Gunicorn
#
#poetry config virtualenvs.create false
#poetry install
#
if python3 run_migration.py 2>&1; then
    uvicorn app.main:app --host 0.0.0.0 --port $PORT
    # gunicorn --worker-class uvicorn.workers.UvicornWorker --workers 4 --bind 0.0.0.0:$PORT --log-level info app.asgi:app
else
    echo "an error occurred while starting application."
    exit 1
fi

#uvicorn app.main:app --host 0.0.0.0 --port 5001 --reload
