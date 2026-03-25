import json
import redis as sync_redis
from api.celery_app import celery_app
from dotenv import load_dotenv
from api.settings import get_settings
from preprocessing import preprocess_payload, PreprocessingError

load_dotenv()
_settings = get_settings()
REDIS_URL = _settings.redis_url

r = sync_redis.Redis.from_url(REDIS_URL, decode_responses=True)
SESSION_TTL = 3600


@celery_app.task(bind=True, max_retries=2)
def run_analysis(self, session_id: str, payload: dict):
    try:
        _update_status(session_id, "processing")

        import os
        from dotenv import load_dotenv
        load_dotenv()

        from agent.graph import run_agent

        agent_payload = _prepare_agent_payload(session_id, payload)
        result = run_agent(session_id, agent_payload)

        if result.get("state") == "questions":
            _update_status(
                session_id, 
                "waiting_clarification", 
                questions=result.get("questions"),
                result=result
            )
        else:
            _update_status(session_id, "done", result=result)

        # if result.get("state") == "questions":
        #     _update_status(session_id, "waiting_clarification", result=result)
        # else:
        #     _update_status(session_id, "done", result=result)

    except PreprocessingError as exc:
        _update_status(session_id, "error", error=str(exc))
    except Exception as exc:
        _update_status(session_id, "error", error=str(exc))
        raise self.retry(exc=exc, countdown=10)


def _prepare_agent_payload(session_id: str, payload: dict) -> dict:
    raw = r.get(f"session:{session_id}")
    session_data = json.loads(raw) if raw else {}

    if "clarification" in payload:
        original_text = session_data.get("agent_input_text") or session_data.get("original_text", "")
        clarification = str(payload.get("clarification") or "").strip()
        if not original_text:
            raise PreprocessingError("Не найден исходный контекст сессии для повторного анализа")
        return {
            "text": original_text,
            "clarification": clarification,
        }

    result = preprocess_payload(session_id=session_id, payload=payload)
    print(f"--- DEBUG PREPROCESSING ---\nТекст для агента: {result.agent_text[:500]}...")

    session_data.update(
        {
            "original_text": result.agent_text,
            "agent_input_text": result.agent_text,
            "preprocessing": result.to_session_payload(),
            "input_tokens": result.input_tokens,
        }
    )
    r.setex(f"session:{session_id}", SESSION_TTL, json.dumps(session_data, ensure_ascii=False))

    return {
        "text": result.agent_text,
        "clarification": "",
    }


def _update_status(session_id: str, status: str, result=None, error=None, questions=None):
    raw = r.get(f"session:{session_id}")
    if not raw:
        return
    data = json.loads(raw)
    
    data["status"] = status
    
    if questions is not None:
        data["questions"] = questions
    
    if result is not None:
        data["result"] = result
        
    if error:
        data["error"] = error
        
    r.setex(f"session:{session_id}", SESSION_TTL, json.dumps(data, ensure_ascii=False))