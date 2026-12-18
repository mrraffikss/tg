# Telegram HTML Widget Bot

Бот принимает HTML-код сообщением или файлом `.html` / `.htm` и отправляет его как Telegram-виджет с помощью `widgetgram`.

## Возможности

- `/start` — открыть меню бота
- `/ping` — проверить отклик бота
- Отправка HTML текстом или файлом
- Проверка размера HTML до отправки
- Чтение файлов в UTF-8 и CP1251

## Требования

- Python 3.10+
- Токен Telegram-бота от [@BotFather](https://t.me/BotFather)

## Установка

```bash
python -m venv .venv
```

Активируйте окружение:

**Linux / macOS**
```bash
source .venv/bin/activate
```

**Windows**
```powershell
.venv\\Scripts\\activate
```

Установите зависимости:

```bash
pip install -r requirements.txt
```

Создайте файл `.env` на основе `.env.example` и укажите токен:

```env
BOT_TOKEN=ваш_токен
```

Запустите бота:

```bash
python bot.py
```

## Лимиты, заданные в коде

- Максимальный исходный HTML: 32 768 байт
- Максимальный размер после zlib-сжатия: 4 096 байт
- Минимальная длина HTML: 10 символов

Не публикуйте `.env` и не загружайте токен бота в GitHub.
