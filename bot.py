"""Ежедневная викторина в Telegram-канал.

Запуск: python bot.py
Переменные окружения:
  BOT_TOKEN  — токен от @BotFather (обязательно)
  CHANNEL    — канал, по умолчанию @materialsubt
  NO_WAIT=1  — не ждать 5 минут после приветствия (для теста)
  DRY_RUN=1  — ничего не отправлять, только показать в консоли
"""
import hashlib
import json
import os
import random
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests
from openpyxl import load_workbook

from texts import INTROS, OUTRO_HEADERS, outro

BASE = Path(__file__).parent
QUESTIONS_FILE = BASE / "questions.xlsx"
STATE_FILE = BASE / "state.json"

MIN_Q, MAX_Q = 5, 8          # сколько квизов в день
WAIT_SECONDS = 5 * 60        # пауза после приветствия
NO_REPEAT_INTRO = 10         # не повторять последние N приветствий
NO_REPEAT_HEADER = 4         # и последние N заголовков концовки

TOKEN = os.environ.get("BOT_TOKEN", "")
CHANNEL = os.environ.get("CHANNEL", "@materialsubt")
DRY = os.environ.get("DRY_RUN") == "1"
NO_WAIT = os.environ.get("NO_WAIT") == "1" or DRY
POST_AT = os.environ.get("POST_AT", "")   # "10:00" — ждать до этого времени (Алматы, UTC+5)
ALMATY = timezone(timedelta(hours=5))


def wait_until_post_time():
    if not POST_AT or NO_WAIT:
        return
    h, m = map(int, POST_AT.split(":"))
    now = datetime.now(ALMATY)
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    delta = (target - now).total_seconds()
    if 0 < delta < 3 * 3600:
        print(f"Жду до {POST_AT} ({int(delta)} сек)")
        time.sleep(delta)


def load_questions():
    wb = load_workbook(QUESTIONS_FILE, read_only=True)
    ws = wb.active
    out = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        cells = [str(c).strip() if c is not None else "" for c in row[:5]]
        if len(cells) < 5 or not all(cells):
            continue
        q, right, *wrong = cells
        if len(q) > 300 or any(len(x) > 100 for x in [right, *wrong]):
            print("Пропуск (лимит Telegram):", q[:60])
            continue
        if len({x.lower() for x in [right, *wrong]}) < 4:
            print("Пропуск (одинаковые варианты):", q[:60])
            continue
        qid = hashlib.md5(f"{q}|{right}".encode()).hexdigest()[:12]
        out.append({"id": qid, "q": q, "right": right, "wrong": wrong})
    return out


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"used": [], "intros": [], "headers": [], "cycle": 1}


def save_state(st):
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")


def pick_text(pool, recent, keep):
    free = [i for i in range(len(pool)) if i not in recent[-keep:]] or list(range(len(pool)))
    i = random.choice(free)
    recent.append(i)
    del recent[:-50]
    return pool[i]


def tg(method, **params):
    if DRY:
        print(f"\n--- {method} ---")
        print(json.dumps(params, ensure_ascii=False, indent=1))
        return {}
    for attempt in range(5):
        r = requests.post(f"https://api.telegram.org/bot{TOKEN}/{method}", json=params, timeout=30)
        data = r.json()
        if data.get("ok"):
            return data["result"]
        retry = data.get("parameters", {}).get("retry_after")
        if retry:
            time.sleep(retry + 1)
            continue
        raise RuntimeError(f"{method}: {data}")
    raise RuntimeError(f"{method}: слишком много попыток")


def main():
    if not TOKEN and not DRY:
        sys.exit("Нет BOT_TOKEN")
    questions = load_questions()
    if len(questions) < MIN_Q:
        sys.exit("Слишком мало вопросов в questions.xlsx")
    st = load_state()

    n = random.randint(MIN_Q, MAX_Q)
    used = set(st["used"])
    free = [q for q in questions if q["id"] not in used]
    if len(free) < n:                     # круг закончился — начинаем заново
        st["used"], used = [], set()
        st["cycle"] = st.get("cycle", 1) + 1
        rest = free
        free = [q for q in questions if q["id"] not in {x["id"] for x in rest}]
        today = rest + random.sample(free, n - len(rest))
    else:
        today = random.sample(free, n)

    wait_until_post_time()

    # 1. приветствие
    tg("sendMessage", chat_id=CHANNEL, text=pick_text(INTROS, st["intros"], NO_REPEAT_INTRO))

    # 2. пауза
    if not NO_WAIT:
        time.sleep(WAIT_SECONDS)

    # 3. квизы
    for q in today:
        options = [q["right"], *q["wrong"]]
        random.shuffle(options)
        tg("sendPoll", chat_id=CHANNEL, question=q["q"],
           options=[{"text": o} for o in options],
           type="quiz", correct_option_id=options.index(q["right"]),
           is_anonymous=True)
        st["used"].append(q["id"])
        time.sleep(60)

    # 4. концовка
    header = pick_text(OUTRO_HEADERS, st["headers"], NO_REPEAT_HEADER)
    tg("sendMessage", chat_id=CHANNEL, text=outro(n, header))

    if not DRY:
        save_state(st)
    print(f"Готово: {n} вопросов, использовано {len(st['used'])}/{len(questions)}, круг {st['cycle']}")


if __name__ == "__main__":
    main()
