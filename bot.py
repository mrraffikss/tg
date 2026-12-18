import asyncio
import logging
import os
import time
import zlib

from aiogram import Bot, F
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from dotenv import load_dotenv
import widgetgram as wg

load_dotenv()

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN не задан. Создайте .env и укажите токен.")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MAX_RAW_BYTES = 32768
MAX_COMPRESSED_BYTES = 4096
MIN_HTML_LENGTH = 10

bot = Bot(BOT_TOKEN)
dp = wg.Dispatcher(storage=MemoryStorage())


class Form(StatesGroup):
    waiting_html = State()


# ============================================================
# Валидация
# ============================================================

def validate_html(html: str) -> tuple[bool, str]:
    if not html or not html.strip():
        return False, "HTML пустой."

    if len(html.strip()) < MIN_HTML_LENGTH:
        return False, f"HTML слишком короткий (минимум {MIN_HTML_LENGTH} символов)."

    raw = html.encode("utf-8")
    if len(raw) > MAX_RAW_BYTES:
        return False, f"HTML слишком большой: {len(raw)} байт. Максимум — {MAX_RAW_BYTES}."

    compressed = zlib.compress(raw, 9)
    if len(compressed) > MAX_COMPRESSED_BYTES:
        return False, (
            f"После сжатия: {len(compressed)} байт. "
            f"Максимум — {MAX_COMPRESSED_BYTES}."
        )

    return True, ""


def extract_html_from_file(file_bytes: bytes, filename: str) -> tuple[str | None, str]:
    if not filename.lower().endswith((".html", ".htm")):
        return None, "Файл должен иметь расширение .html или .htm."

    try:
        text = file_bytes.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = file_bytes.decode("cp1251")
        except UnicodeDecodeError:
            return None, "Не удалось прочитать файл. Используйте UTF-8."

    return text, ""


# ============================================================
# Клавиатуры
# ============================================================

def main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📄 HTML файлом", callback_data="send_file")],
        [InlineKeyboardButton(text="✏️ HTML текстом", callback_data="send_text")],
        [InlineKeyboardButton(text="ℹ️ О виджетах", callback_data="about")],
    ])


def back_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Назад", callback_data="back_menu")],
    ])


# ============================================================
# /start
# ============================================================

@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "Привет! Пришли мне HTML — я отправлю его как Telegram-виджет.\n\n"
        "Лимиты: 32 КБ сырого HTML, 4 КБ после сжатия.\n"
        "В продакшене виджеты работают только в личных чатах.\n\n"
        "Команды: /start, /ping",
        reply_markup=main_menu_kb(),
    )


# ============================================================
# /ping
# ============================================================

@dp.message(Command("ping"))
async def cmd_ping(message: Message):
    start_ts = time.perf_counter()
    sent = await message.answer("🏓 pong...")
    latency_ms = (time.perf_counter() - start_ts) * 1000
    await sent.edit_text(f"🏓 pong! Задержка: {latency_ms:.0f} мс")


@dp.callback_query(F.data == "back_menu")
async def back_menu(cb: CallbackQuery, state: FSMContext):
    await state.clear()
    await cb.message.edit_text("Выбери действие:", reply_markup=main_menu_kb())
    await cb.answer()


@dp.callback_query(F.data == "about")
async def about_widgets(cb: CallbackQuery):
    await cb.message.answer(
        "HTML-виджеты — Bot API 10.4.\n\n"
        "Ограничения:\n"
        "• HTML: 1–32768 байт\n"
        "• После zlib: ≤ 4096 байт\n"
        "• Только личные чаты (продакшен)\n"
        "• Пересылка запрещена\n"
        "• Сетевые запросы запрещены\n\n"
        "Кнопки внутри виджета шлют запросы через TelegramWidget.request().",
        reply_markup=back_kb(),
    )
    await cb.answer()


# ============================================================
# Приём HTML
# ============================================================

@dp.callback_query(F.data == "send_file")
async def ask_file(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Form.waiting_html)
    await cb.message.edit_text(
        "Пришли файл .html или .htm.",
        reply_markup=back_kb(),
    )
    await cb.answer()


@dp.callback_query(F.data == "send_text")
async def ask_text(cb: CallbackQuery, state: FSMContext):
    await state.set_state(Form.waiting_html)
    await cb.message.edit_text(
        "Пришли HTML-код одним сообщением.",
        reply_markup=back_kb(),
    )
    await cb.answer()


# ============================================================
# Обработка документа
# ============================================================

@dp.message(Form.waiting_html, F.document)
async def handle_document(message: Message, state: FSMContext):
    doc = message.document

    if doc.file_size and doc.file_size > MAX_RAW_BYTES:
        await message.answer(
            f"❌ Файл слишком большой: {doc.file_size} байт. Максимум — {MAX_RAW_BYTES}.",
            reply_markup=back_kb(),
        )
        return

    try:
        downloaded = await bot.download(doc)
        file_bytes = downloaded.read()
    except Exception as e:
        logger.exception("Ошибка загрузки файла")
        await message.answer(f"❌ Не удалось загрузить файл: {e}", reply_markup=back_kb())
        return

    html, err = extract_html_from_file(file_bytes, doc.file_name or "")
    if err:
        await message.answer(f"❌ {err}", reply_markup=back_kb())
        return

    ok, err = validate_html(html)
    if not ok:
        await message.answer(f"❌ {err}", reply_markup=back_kb())
        return

    await send_widget_safe(message, state, html)


# ============================================================
# Обработка текста
# ============================================================

@dp.message(Form.waiting_html, F.text)
async def handle_text(message: Message, state: FSMContext):
    html = message.text
    ok, err = validate_html(html)
    if not ok:
        await message.answer(f"❌ {err}", reply_markup=back_kb())
        return
    await send_widget_safe(message, state, html)


# ============================================================
# Отправка виджета
# ============================================================

async def send_widget_safe(message: Message, state: FSMContext, html: str):
    try:
        await wg.send_widget(
            bot,
            message.chat.id,
            html,
            caption="Твой HTML-виджет.",
            allow_queries=True,
            state={"sent": True},
            storage=dp.state_storage,
        )
        await state.clear()
        await message.answer(
            "✅ Виджет отправлен.",
            reply_markup=main_menu_kb(),
        )
    except wg.HtmlTooLargeError:
        await message.answer(
            "❌ HTML не прошёл проверку размера.",
            reply_markup=back_kb(),
        )
    except wg.StateTooLargeError:
        await message.answer(
            "❌ Слишком большой объём состояния (максимум 1024 байта).",
            reply_markup=back_kb(),
        )
    except Exception as e:
        logger.exception("Ошибка отправки виджета")
        await message.answer(f"❌ Ошибка: {e}", reply_markup=back_kb())


# ============================================================
# widget_query
# ============================================================

@dp.widget_query()
async def on_widget_query(q):
    try:
        await q.answer({"ok": True})
    except Exception:
        logger.exception("Ошибка ответа на widget_query")


# ============================================================
# Запуск
# ============================================================

async def main():
    logger.info("Бот запущен.")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
