from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def feedback_keyboard(session_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="👍 Полезно", callback_data=f"like:{session_id}"),
        InlineKeyboardButton(text="👎 Не то", callback_data=f"dislike:{session_id}"),
    ]])


def retry_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🔄 Попробовать снова", callback_data="retry"),
    ]])