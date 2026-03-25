import asyncio
import aiohttp
import base64
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, Document
from aiogram.filters import CommandStart, Command
from bot.keyboards import feedback_keyboard, retry_keyboard
from bot.pdf_generator import generate_pdf, generate_txt
import os
import base64
from aiogram import F
from aiogram.types import Message, BufferedInputFile
import uuid
from aiogram.fsm.context import FSMContext
from aiogram.filters import Command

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


@router.message(Command("start"))
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    new_session_id = str(uuid.uuid4())
    await state.update_data(session_id=new_session_id)

    await message.answer(
       "👋 Привет! Я помогаю оценивать проекты.\n\n"
        "Просто перешли мне диалог с заказчиком или загрузи файл с ТЗ (PDF, DOCX или TXT) — и я подготовлю:\n"
        "   • Декомпозицию задач\n"
        "   • Оценку сроков и стоимости\n"
        "   • Коммерческое предложение (PDF)\n\n"
        "Если данных не хватает — бот задаст уточняющий вопрос.\n",
    )



@router.message(F.text == "🔄 Новый анализ")
@router.message(Command("new"))
async def cmd_new(message: Message, state: FSMContext):
    await state.clear()
    await message.answer("Готов к новому анализу!\n\n"
        "Отправляй переписку с заказчиком или файл с ТЗ.")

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
async def handle_document(message: Message, state: FSMContext):
    file_name = message.document.file_name.lower()
    file_type = None
    if file_name.endswith('.pdf'):
        file_type = "pdf"
    elif file_name.endswith('.docx'):
        file_type = "docx"
    elif file_name.endswith('.txt'):
        file_type = "txt"
    else:
        await message.answer("❌ Извините, я поддерживаю только PDF, DOCX и TXT.")
        return

    status_msg = await message.answer("⏳ Получаю и анализирую файл...")

    try:
        file = await message.bot.get_file(message.document.file_id)
        file_io = await message.bot.download_file(file.file_path)
        file_b64 = base64.b64encode(file_io.read()).decode('utf-8')

        payload = {
            "chat_id": message.chat.id,
            "file_content": file_b64,
            "file_type": file_type,
            "text": f"Файл: {file_name}"
        }
        
        resp = await call_api("post", "/analyze", json=payload)
        session_id = resp.get("session_id")
        
        if not session_id:
            await status_msg.edit_text("❌ Ошибка: API не вернул ID сессии.")
            return

        data = await poll_result(session_id)
        
        status = data.get("status")
        result_data = data.get("result")
        questions = data.get("questions")

        if status == "error":
            await status_msg.edit_text(f"❌ Ошибка анализа: {data.get('error')}")

        elif status == "waiting_clarification":
            if questions:
                qs_text = "\n".join([f"{i+1}. {q}" for i, q in enumerate(questions)])
                await status_msg.edit_text(
                    f"📋 *Для точной оценки нужно уточнить детали:*\n\n{qs_text}\n\n"
                    "Пожалуйста, ответьте на вопросы одним сообщением.",
                    parse_mode="Markdown"
                )
            else:
                await status_msg.edit_text("🔄 Агент запрашивает уточнения, но список вопросов пуст.")

        elif status == "done":
            if not result_data:
                await status_msg.edit_text("❌ Ошибка: Анализ завершен, но данные не получены.")
                return

            result_text = _format_result(result_data)
            await status_msg.edit_text(result_text, parse_mode="Markdown")
            
            proposal = result_data.get("proposal_md")
            if proposal:
                try:
                    pdf_path = generate_pdf(proposal, session_id)
                    await message.answer_document(
                        document=BufferedInputFile.from_file(pdf_path, filename="proposal.pdf"),
                        caption="📄 Ваше коммерческое предложение"
                    )
                    os.remove(pdf_path)
                except Exception as e:
                    print(f"PDF Error: {e}")

            await message.answer(
                "Оцените работу агента:",
                reply_markup=feedback_keyboard(session_id)
            )
            await state.clear()

    except Exception as e:
        await status_msg.edit_text(f"❌ Произошла ошибка при обработке файла: {str(e)}")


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