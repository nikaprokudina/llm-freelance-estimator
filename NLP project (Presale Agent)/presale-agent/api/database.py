from dotenv import load_dotenv

load_dotenv()

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy import Column, String, Integer, DateTime, func

from api.settings import get_settings

_settings = get_settings()
DATABASE_URL = _settings.database_url

engine = create_async_engine(DATABASE_URL, echo=False)
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
Base = declarative_base()


class SessionMetadata(Base):
    __tablename__ = "session_metadata"

    session_id = Column(String, primary_key=True)
    chat_id = Column(Integer, nullable=False)
    status = Column(String, default="queued")
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    llm_calls = Column(Integer, default=0)
    feedback = Column(String, nullable=True)
    started_at = Column(DateTime, server_default=func.now())
    finished_at = Column(DateTime, nullable=True)


async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def save_session(data: dict):
    async with AsyncSessionLocal() as session:
        record = SessionMetadata(
            session_id=data["session_id"],
            chat_id=data["chat_id"],
            status=data.get("status", "done"),
            input_tokens=data.get("input_tokens"),
            output_tokens=data.get("output_tokens"),
            llm_calls=data.get("llm_calls", 0),
            feedback=data.get("feedback"),
        )
        session.add(record)
        await session.commit()


async def update_feedback(session_id: str, feedback: str):
    from sqlalchemy import update
    async with AsyncSessionLocal() as session:
        await session.execute(
            update(SessionMetadata)
            .where(SessionMetadata.session_id == session_id)
            .values(feedback=feedback)
        )
        await session.commit()
