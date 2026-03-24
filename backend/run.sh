#!/bin/bash
# Start Redis container
docker run -d --name redis-server -p 6379:6379 redis:latest

# Start FastAPI server
source venv/Scripts/activate || source venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload &
API_PID=$!

# Start Celery worker
celery -A app.core.celery_app worker --loglevel=info --pool=solo &
CELERY_PID=$!

echo "Backend services started."
echo "API running at http://localhost:8000"
echo "Press Ctrl+C to stop all services."

# Trap Ctrl+C to clean up background processes
trap "kill $API_PID $CELERY_PID; docker stop redis-server; docker rm redis-server; exit" SIGINT SIGTERM

# Keep script running
wait
