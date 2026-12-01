import logging
import os
import time

import requests

log = logging.getLogger(__name__)
MAX_LEN = 3900  # Telegram giới hạn 4096 ký tự/tin


def split_message(blocks: list[str]) -> list[str]:
    """Ghép các khối nội dung thành nhiều tin nhắn, không cắt ngang khối."""
    msgs, cur = [], ""
    for b in blocks:
        if len(b) > MAX_LEN:
            b = b[:MAX_LEN - 1] + "…"
        if cur and len(cur) + len(b) + 1 > MAX_LEN:
            msgs.append(cur)
            cur = ""
        cur = f"{cur}\n{b}" if cur else b
    if cur:
        msgs.append(cur)
    return msgs


def send(blocks: list[str], token: str | None = None, chat_id: str | None = None, dry_run=False):
    token = token or os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = chat_id or os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    msgs = split_message(blocks)
    if dry_run:
        for m in msgs:
            print("=" * 60)
            print(m)
        return
    if not token or not chat_id:
        raise RuntimeError("Thiếu TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID")
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for m in msgs:
        for attempt in range(3):
            r = requests.post(url, json={
                "chat_id": chat_id, "text": m, "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }, timeout=30)
            if r.ok:
                break
            if r.status_code == 429:
                time.sleep(to_wait(r))
                continue
            log.error("Telegram lỗi %s: %s", r.status_code, r.text[:300])
            if attempt == 2:
                r.raise_for_status()
            time.sleep(2)
        time.sleep(1)


def to_wait(r) -> int:
    try:
        return int(r.json().get("parameters", {}).get("retry_after", 5)) + 1
    except ValueError:
        return 5
