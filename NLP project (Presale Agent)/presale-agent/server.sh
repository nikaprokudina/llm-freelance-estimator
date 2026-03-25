source venv/bin/activate
export $(cat .env | grep -v '#' | grep -v '^$' | xargs)
uvicorn api.main:app --reload --port 8000
