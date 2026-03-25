from fastapi import APIRouter, HTTPException, Depends, Query
import psycopg2
from redis.asyncio import Redis
from api.schemas import AnalyzeRequest, AnalyzeResponse, ClarifyRequest, StatusResponse
from api.session import create_session, get_session, update_session, bind_chat_to_session, get_redis
from api.tasks import run_analysis
from api.settings import get_sync_database_url
from api.metrics import SESSION_ANALYZE_TOTAL

router = APIRouter()


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze(req: AnalyzeRequest, redis: Redis = Depends(get_redis)):
    session_id = await create_session(redis, req.chat_id)
    await bind_chat_to_session(redis, req.chat_id, session_id)

    payload = {
        "chat_id": req.chat_id,
        "text": req.text,
        "file_content": req.file_content,
        "file_type": req.file_type,
    }

    run_analysis.delay(session_id, payload)
    SESSION_ANALYZE_TOTAL.labels(outcome="queued").inc()

    return AnalyzeResponse(session_id=session_id, status="queued")


@router.get("/status/{session_id}", response_model=StatusResponse)
async def get_status(session_id: str, redis: Redis = Depends(get_redis)):
    session = await get_session(redis, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Сессия не найдена")

    return StatusResponse(
        session_id=session_id,
        status=session["status"],
        questions=session.get("questions"), 
        result=session.get("result"),
        error=session.get("error"),
    )


@router.post("/clarify/{session_id}", response_model=AnalyzeResponse)
async def clarify(session_id: str, req: ClarifyRequest, redis: Redis = Depends(get_redis)):
    session = await get_session(redis, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    if session["status"] != "waiting_clarification":
        raise HTTPException(status_code=400, detail="Сессия не ожидает уточнения")

    history = session.get("history", [])
    history.append({"role": "user_clarification", "text": req.answer})
    await update_session(redis, session_id, {"history": history, "status": "queued"})

    run_analysis.delay(session_id, {"clarification": req.answer})
    SESSION_ANALYZE_TOTAL.labels(outcome="clarify_queued").inc()

    return AnalyzeResponse(session_id=session_id, status="queued")


@router.post("/feedback/{session_id}")
async def feedback(
    session_id: str,
    value: str = Query(..., description="like или dislike"),
    redis: Redis = Depends(get_redis),
):
    if value not in ("like", "dislike"):
        raise HTTPException(status_code=400, detail="value должен быть like или dislike")
    session = await get_session(redis, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Сессия не найдена")
    await update_session(redis, session_id, {"feedback": value})
    try:
        db_url = get_sync_database_url()
        conn = psycopg2.connect(db_url)
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO session_metadata (session_id, chat_id, status, feedback, started_at)
            VALUES (%s, %s, %s, %s, NOW())
            ON CONFLICT (session_id) DO UPDATE SET feedback = EXCLUDED.feedback
            """,
            (session_id, session.get("chat_id", 0), session.get("status", "done"), value),
        )
        conn.commit()
        cur.close()
        conn.close()
        print("Feedback saved to DB")
    except Exception as e:
        print(f"DB feedback error: {e}")

    return {"ok": True}
