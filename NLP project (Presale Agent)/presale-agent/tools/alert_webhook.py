"""Принимает вебхук Alertmanager и шлёт текст в Telegram (чат команды)."""
import os

import httpx
from fastapi import FastAPI, Request

app = FastAPI(title="Alertmanager → Telegram", version="1.0.0")


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/webhook")
async def alertmanager_webhook(request: Request):
    data = await request.json()
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_ALERT_CHAT_ID")
    if not token or not chat_id:
        return {"ok": True, "skipped": "TELEGRAM_BOT_TOKEN или TELEGRAM_ALERT_CHAT_ID не заданы"}

    lines = []
    for alert in data.get("alerts", []):
        status = alert.get("status", "")
        labels = alert.get("labels", {})
        name = labels.get("alertname", "alert")
        annotations = alert.get("annotations", {})
        summary = annotations.get("summary", "")
        desc = annotations.get("description", "")
        lines.append(f"[{status}] {name}\n{summary}\n{desc}".strip())

    text = "\n\n".join(lines) if lines else "Alertmanager: пустой список алертов"
    if len(text) > 4000:
        text = text[:3990] + "\n…"

    async with httpx.AsyncClient(timeout=30.0) as client:
        resp = await client.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": text},
        )
    return {"ok": True, "telegram_status": resp.status_code}
