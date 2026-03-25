source venv/bin/activate
export $(cat .env | grep -v '#' | grep -v '^$' | xargs)
python3 -m bot.main