from dotenv import load_dotenv

load_dotenv()

import json
import uuid
from datetime import datetime
from redis.asyncio import Redis
from typing import Optional

from api.settings import get_settings

SESSION_TTL = 3600  # 1 час


async def get_redis() -> Redis:
    return Redis.from_url(get_settings().redis_url, decode_responses=True)


async def create_session(redis: Redis, chat_id: int) -> str:
    session_id = str(uuid.uuid4())
    data = {
        "session_id": session_id,
        "chat_id": chat_id,
        "status": "queued",
        "created_at": datetime.utcnow().isoformat(),
        "history": [],
        "questions": [],
        "result": None,
    }
    await redis.setex(f"session:{session_id}", SESSION_TTL, json.dumps(data))
    return session_id


async def get_session(redis: Redis, session_id: str) -> Optional[dict]:
    raw = await redis.get(f"session:{session_id}")
    if not raw:
        return None
    return json.loads(raw)


async def update_session(redis: Redis, session_id: str, updates: dict) -> None:
    session = await get_session(redis, session_id)
    if not session:
        return
    session.update(updates)
    await redis.setex(f"session:{session_id}", SESSION_TTL, json.dumps(session))


async def delete_session(redis: Redis, session_id: str) -> None:
    await redis.delete(f"session:{session_id}")


async def get_session_by_chat(redis: Redis, chat_id: int) -> Optional[dict]:
    """Найти активную сессию пользователя по chat_id."""
    key = f"chat_session:{chat_id}"
    session_id = await redis.get(key)
    if not session_id:
        return None
    return await get_session(redis, session_id)


async def bind_chat_to_session(redis: Redis, chat_id: int, session_id: str) -> None:
    """Привязать chat_id → session_id для быстрого поиска."""
    await redis.setex(f"chat_session:{chat_id}", SESSION_TTL, session_id)
