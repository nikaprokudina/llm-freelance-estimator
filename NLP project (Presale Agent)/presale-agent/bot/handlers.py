import asyncio
import aiohttp
import base64
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, Document
from aiogram.filters import CommandStart, Command
from bot.keyboards import feedback_keyboard, retry_keyboard
from bot.pdf_generator import generate_pdf, generate_txt
import os

router = Router()


def _api_base() -> str:
    base = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
    return f"{base}/api/v1"


POLL_INTERVAL = 3
POLL_TIMEOUT = 180


async def call_api(method: str, path: str, **kwargs) -> dict:
    async with aiohttp.ClientSession() as session:
        fn = getattr(session, method)
        async with fn(f"{_api_base()}{path}", **kwargs) as resp:
            return await resp.json()


async def poll_result(session_id: str) -> dict:
    for _ in range(POLL_TIMEOUT // POLL_INTERVAL):
        data = await call_api("get", f"/status/{session_id}")
        if data["status"] in ("done", "error", "waiting_clarification"):
            return data
        await asyncio.sleep(POLL_INTERVAL)
    return {"status": "error", "error": "Timeout"}


@router.message(CommandStart())
async def cmd_start(message: Message):
    await message.answer(
        "👋 Привет! Я помогаю фрилансерам оценивать проекты по переписке.\n\n"
        "Просто перешли мне диалог с заказчиком или загрузи файл с ТЗ "
        "(PDF, DOCX или TXT) — и я подготовлю:\n"
        "• Декомпозицию задач\n"
        "• Оценку сроков и стоимости\n"
        "• Черновик коммерческого предложения\n"
        "• Список уточняющих вопросов\n\n"
        "Отправляй материалы — начнём!"
    )

@router.message(Command("help"))
async def cmd_help(message: Message):
    await message.answer(
        "📖 *Как пользоваться ботом:*\n\n"
        "1. Отправь переписку с заказчиком текстом\n"
        "2. Или загрузи файл с ТЗ (PDF, DOCX, TXT)\n"
        "3. Бот проанализирует и выдаст:\n"
        "   • Декомпозицию задач\n"
        "   • Оценку сроков и стоимости\n"
        "   • Коммерческое предложение (PDF)\n\n"
        "Если данных не хватает — бот задаст уточняющий вопрос.\n"
        "После получения ответа от заказчика — перешли его боту."
    )


@router.message(Command("new"))
async def cmd_new(message: Message):
    await message.answer(
        "🔄 Готов к новому анализу!\n\n"
        "Отправляй переписку с заказчиком или файл с ТЗ."
    )

@router.message(F.text & ~F.text.startswith("/"))
async def handle_text(message: Message):
    status_msg = await message.answer("📥 Получил. Анализирую...")

    data = await call_api("post", "/analyze", json={
        "chat_id": message.chat.id,
        "text": message.text,
    })
    session_id = data["session_id"]

    await status_msg.edit_text("⏳ Обрабатываю материалы...")
    result = await poll_result(session_id)
    await _send_result(message, status_msg, session_id, result)


@router.message(F.document)
async def handle_document(message: Message):
    doc: Document = message.document
    mime = doc.mime_type or ""

    if "pdf" in mime:
        file_type = "pdf"
    elif "word" in mime or "docx" in mime:
        file_type = "docx"
    elif "text" in mime:
        file_type = "txt"
    else:
        await message.answer(
            "⚠️ Неподдерживаемый формат. Отправь PDF, DOCX или TXT."
        )
        return

    status_msg = await message.answer("📥 Получил файл. Читаю...")

    file = await message.bot.get_file(doc.file_id)
    file_bytes = await message.bot.download_file(file.file_path)
    file_b64 = base64.b64encode(file_bytes.read()).decode()

    data = await call_api("post", "/analyze", json={
        "chat_id": message.chat.id,
        "file_content": file_b64,
        "file_type": file_type,
    })
    session_id = data["session_id"]

    await status_msg.edit_text("⏳ Анализирую содержимое...")
    result = await poll_result(session_id)
    await _send_result(message, status_msg, session_id, result)


@router.callback_query(F.data.startswith("like:") | F.data.startswith("dislike:"))
async def handle_feedback(callback: CallbackQuery):
    value, session_id = callback.data.split(":", 1)
    await call_api("post", f"/feedback/{session_id}", params={"value": value})
    emoji = "👍" if value == "like" else "👎"
    await callback.message.edit_text(f"Оцени результат: {emoji}")
    await callback.answer()


async def _send_result(message: Message, status_msg, session_id: str, data: dict):
    if data["status"] == "error":
        await status_msg.edit_text(
            "❌ Что-то пошло не так при обработке. "
            "Попробуй ещё раз через несколько минут.",
            reply_markup=retry_keyboard(),
        )
        return

    raw = data.get("result") or {}
    state = raw.get("state", "result")
    questions = raw.get("questions") or []
    result = raw.get("result") or {}

    if state == "questions" and questions:
        q_text = "\n".join(f"{i+1}. {q}" for i, q in enumerate(questions))
        await status_msg.edit_text(
            f"🔍 Нашёл пробелы в ТЗ. Уточни у заказчика:\n\n{q_text}\n\n"
            "После получения ответов — перешли их мне."
        )
        return

    if not result:
        await status_msg.edit_text(
            "⚠️ Не удалось получить результат. Попробуй снова."
        )
        return

    text = _format_result(result)
    await status_msg.edit_text(text, parse_mode="Markdown")

    proposal = result.get("proposal_md", "")
    if proposal:
        try:
            pdf_path = generate_pdf(proposal, session_id)
            from aiogram.types import BufferedInputFile
            with open(pdf_path, "rb") as f:
                file_data = f.read()
            await message.answer_document(
                document=BufferedInputFile(file_data, filename="commercial_proposal.pdf"),
                caption="*📄 Коммерческое предложение*"
            )
            os.remove(pdf_path)
        except Exception:
            try:
                txt_path = generate_txt(proposal, session_id)
                with open(txt_path, "rb") as f:
                    file_data = f.read()
                await message.answer_document(
                    document=BufferedInputFile(file_data, filename="commercial_proposal.txt"),
                    caption="📄 Коммерческое предложение"
                )
                os.remove(txt_path)
            except Exception:
                pass

    await message.answer(
        "Оцени результат:",
        reply_markup=feedback_keyboard(session_id)
    )


def _format_result(result: dict) -> str:
    lines = ["*📋 Результат анализа*\n"]

    if result.get("requirements"):
        lines.append("*Требования:*")
        for r in result["requirements"]:
            lines.append(f"• {r}")

    if result.get("grey_zones"):
        lines.append("\n*⚠️ Серые зоны:*")
        for g in result["grey_zones"]:
            lines.append(f"• {g}")

    if result.get("wbs"):
        lines.append("\n*📌 Декомпозиция задач:*")
        for task in result["wbs"]:
            lines.append(f"• {task['name']} — {task['days']} дн., {task['cost_rub']:,} ₽")

    if result.get("total_days"):
        lines.append(f"\n*Итого:* {result['total_days']} дней, {result['total_cost_rub']:,} ₽")

    if result.get("risks"):
        lines.append("\n*⚠️ Риски:*")
        for risk in result["risks"]:
            lines.append(f"• {risk}")

    return "\n".join(lines)