source venv/bin/activate
export $(cat .env | grep -v '#' | grep -v '^$' | xargs)
PYTHONPATH="/Users/nika/Documents/GitHub/llm-freelance-estimator/NLP project (Presale Agent)/presale-agent" celery -A api.celery_app worker -l info --pool=solo
