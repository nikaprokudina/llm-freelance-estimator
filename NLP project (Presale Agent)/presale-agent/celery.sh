source venv/bin/activate
export $(cat .env | grep -v '#' | grep -v '^$' | xargs)
PYTHONPATH="./presale-agent" celery -A api.celery_app worker -l info --pool=solo
