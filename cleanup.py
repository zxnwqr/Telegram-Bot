"""Удаление старых шаблонных (рекламных) постов из канала по ключевым словам.

Работает от твоего аккаунта Telegram (бот не видит старые посты).
Запуск на компьютере:
  pip install telethon
  python cleanup.py                 # канал по умолчанию @materialsubt
  python cleanup.py @другойканал

Нужны API_ID и API_HASH: https://my.telegram.org → API development tools.
При первом запуске Telegram пришлёт код для входа, дальше вход запоминается
в файле cleanup.session (никому его не отправляй и не загружай на GitHub).

Сначала скрипт только показывает найденные посты, удаляет — после ответа «да».
"""
import asyncio
import re
import sys

from telethon import TelegramClient
from telethon.tl.types import MessageEntityTextUrl

# Если пост содержит хотя бы одно из этих слов/ссылок — он считается шаблонным.
# Регистр не важен. Ищется начало слова: «марафон» найдёт «марафонына»,
# а «акция» не найдёт «реакция».
KEYWORDS = [
    "марафон",
    "wa.me",
    "tilda.ws",
    "акция",
    "жазылып үлгер",
    "тіркелді",
    "орын қалды",
    "отзыв",
    "слив",
    "куизисд",
]

CHANNEL = sys.argv[1] if len(sys.argv) > 1 else "@materialsubt"


def post_text(msg):
    """Текст поста вместе со скрытыми ссылками и ссылками в кнопках."""
    parts = [msg.message or ""]
    for ent in msg.entities or []:
        if isinstance(ent, MessageEntityTextUrl):
            parts.append(ent.url)
    for row in getattr(msg.reply_markup, "rows", None) or []:
        for btn in row.buttons:
            parts.append(getattr(btn, "url", "") or "")
    return "\n".join(parts).lower()


def match(msg):
    text = post_text(msg)
    return [k for k in KEYWORDS if re.search(r"(?<!\w)" + re.escape(k.lower()), text)]


async def main():
    api_id = input("API_ID: ").strip()
    api_hash = input("API_HASH: ").strip()
    async with TelegramClient("cleanup", int(api_id), api_hash) as client:
        found = []
        print(f"Просматриваю {CHANNEL}...")
        async for msg in client.iter_messages(CHANNEL):
            hits = match(msg)
            if hits:
                found.append(msg)
                preview = (msg.message or "").replace("\n", " ")[:70]
                print(f"{msg.date:%Y-%m-%d %H:%M}  #{msg.id}  [{', '.join(hits)}]  {preview}")

        if not found:
            print("Ничего не найдено.")
            return
        answer = input(f"\nНайдено {len(found)} постов. Удалить их? (да/нет): ").strip().lower()
        if answer not in ("да", "yes", "y", "д"):
            print("Отменено, ничего не удалено.")
            return
        ids = [m.id for m in found]
        for i in range(0, len(ids), 100):
            await client.delete_messages(CHANNEL, ids[i:i + 100])
        print(f"Удалено: {len(ids)}")


if __name__ == "__main__":
    asyncio.run(main())
