import re
from datetime import datetime, timezone


def to_int(v, default=0) -> int:
    try:
        if v is None or v == "":
            return default
        return int(float(v))
    except (TypeError, ValueError):
        return default


def parse_ts(v) -> int | None:
    """Chuyển nhiều định dạng thời gian (epoch s/ms, '2025-01-02 10:00:00', ISO) về epoch giây UTC."""
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)) or (isinstance(v, str) and v.strip().isdigit()):
        n = int(float(v))
        if n > 10**12:  # mili giây
            n //= 1000
        if n < 10**9 and len(str(n)) == 8:  # dạng 20250102
            return int(datetime.strptime(str(n), "%Y%m%d").replace(tzinfo=timezone.utc).timestamp())
        return n
    s = str(v).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return int(datetime.strptime(s[:19], fmt).replace(tzinfo=timezone.utc).timestamp())
        except ValueError:
            continue
    try:
        return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return None


def fmt_num(n) -> str:
    n = to_int(n)
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M".replace(".0M", "M")
    if n >= 1_000:
        return f"{n / 1_000:.1f}K".replace(".0K", "K")
    return str(n)


def html_escape(s) -> str:
    return (str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def short(s, n=70) -> str:
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def video_url(video_id, username=None) -> str:
    # TikTok tự chuyển hướng theo video_id, username chỉ để link đẹp hơn
    return f"https://www.tiktok.com/@{username or 'tiktok'}/video/{video_id}"


USERNAME_RE = re.compile(r"@([\w.\-]+)")


def parse_channel(line: str) -> str | None:
    """Nhận link kênh / @username / username, trả về username (không có @)."""
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    m = USERNAME_RE.search(line)
    if m:
        return m.group(1).rstrip(".")
    if "tiktok.com" in line:
        return None  # link không chứa @username (vd: vt.tiktok.com/...) -> không hỗ trợ
    return line.lstrip("@").split("?")[0].strip("/") or None
