"""Lấy video gần đây của các kênh TikTok và lọc theo ngưỡng view."""
import logging
import time

import requests

from .utils import parse_channel, parse_ts, to_int, video_url, USERNAME_RE

log = logging.getLogger(__name__)


def load_channels(path: str) -> list[str]:
    users, seen = [], set()
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            u = parse_channel(line)
            if u is None and ("vt.tiktok.com" in line or "vm.tiktok.com" in line):
                u = resolve_short_link(line)
            if not u:
                log.warning("Bỏ qua dòng không hợp lệ trong channels.txt: %s", line)
                continue
            if u.lower() not in seen:
                seen.add(u.lower())
                users.append(u)
    return users


def tiktok_proxy() -> str | None:
    """Proxy cho các yêu cầu tới TikTok (secret TIKTOK_PROXY), vd http://user:pass@1.2.3.4:8080
    hoặc socks5://user:pass@1.2.3.4:1080. Chấp nhận cả dạng ip:port:user:pass."""
    import os
    p = os.environ.get("TIKTOK_PROXY", "").strip()
    if not p:
        return None
    if "://" not in p:
        parts = p.split(":")
        if len(parts) == 4:  # ip:port:user:pass
            p = f"http://{parts[2]}:{parts[3]}@{parts[0]}:{parts[1]}"
        else:
            p = "http://" + p
    return p


def resolve_short_link(url: str) -> str | None:
    try:
        px = tiktok_proxy()
        r = requests.get(url, allow_redirects=True, timeout=20,
                         headers={"User-Agent": "Mozilla/5.0"},
                         proxies={"http": px, "https": px} if px else None)
        m = USERNAME_RE.search(r.url)
        return m.group(1) if m else None
    except requests.RequestException:
        return None


# ---------------- Nguồn 1: yt-dlp (miễn phí) ----------------
def fetch_with_ytdlp(username: str, since_ts: int, max_scan: int, use_proxy: bool = True) -> list[dict]:
    import yt_dlp
    from .tt_products import install_ytdlp_hook
    install_ytdlp_hook()

    opts = {
        "quiet": True, "no_warnings": True, "skip_download": True,
        "extract_flat": "in_playlist", "playlistend": max_scan,
        "extractor_retries": 5, "socket_timeout": 30,
    }
    # Đi qua proxy VN: danh sách video có kèm luôn sản phẩm gắn giỏ hàng
    if tiktok_proxy() and use_proxy:
        opts["proxy"] = tiktok_proxy()
    videos, old_streak = [], 0
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(f"https://www.tiktok.com/@{username}", download=False, process=False)
        for i, e in enumerate(info.get("entries") or []):
            if i >= max_scan:
                break
            ts = to_int(e.get("timestamp")) or None
            if ts and ts < since_ts:
                old_streak += 1
                if old_streak >= 4:  # video ghim có thể cũ -> cho phép vài video cũ liên tiếp
                    break
                continue
            old_streak = 0
            vid = str(e.get("id") or "")
            if not vid:
                continue
            videos.append({
                "id": vid,
                "username": username,
                "views": to_int(e.get("view_count")),
                "timestamp": ts,
                "title": e.get("title") or e.get("description") or "",
                "url": e.get("webpage_url") or e.get("url") or video_url(vid, username),
                "products": e.get("tt_products") or [],
            })
    return videos


# ---------------- Nguồn 2: EchoTik realtime (tốn credit) ----------------
def _pick(d: dict, *paths):
    for p in paths:
        cur = d
        for k in p.split("."):
            cur = cur.get(k) if isinstance(cur, dict) else None
        if cur not in (None, ""):
            return cur
    return None


def fetch_with_echotik(client, username: str, since_ts: int) -> list[dict]:
    out = []
    for v in client.realtime_user_videos(username):
        vid = _pick(v, "video_id", "aweme_id", "id")
        if not vid:
            continue
        ts = parse_ts(_pick(v, "create_time", "createTime", "create_time_ts"))
        if ts and ts < since_ts:
            continue
        out.append({
            "id": str(vid),
            "username": username,
            "views": to_int(_pick(v, "total_views_cnt", "play_count", "playCount",
                                  "statistics.play_count", "stats.playCount")),
            "timestamp": ts,
            "title": _pick(v, "video_desc", "desc", "title") or "",
            "url": video_url(vid, username),
            "products": [{"id": str(p.get("product_id")), "title": p.get("product_name") or ""}
                         for p in (v.get("video_products") or []) if isinstance(p, dict) and p.get("product_id")]
            if isinstance(v.get("video_products"), list) else [],
        })
    return out


def collect_channel_videos(usernames: list[str], cfg: dict, echotik_client=None,
                           since: int | None = None):
    """Trả về (videos, errors). Lấy các video đăng từ thời điểm `since` (epoch) trở đi."""
    if since is None:
        since = int(time.time()) - cfg["week_window_days"] * 86400
    source = cfg.get("source", "auto")
    all_videos, errors = [], []

    for u in usernames:
        vids, err = None, None
        if source in ("auto", "ytdlp"):
            try:
                try:
                    vids = fetch_with_ytdlp(u, since, cfg.get("max_videos_scan_per_channel", 60))
                except Exception as e:  # noqa: BLE001
                    if not tiktok_proxy():
                        raise
                    # proxy lỗi -> thử lại không dùng proxy (vẫn có lượt xem, chỉ thiếu sản phẩm)
                    log.warning("@%s lỗi qua proxy (%s), thử lại không proxy", u, str(e).splitlines()[0][:100])
                    vids = fetch_with_ytdlp(u, since, cfg.get("max_videos_scan_per_channel", 60), use_proxy=False)
                # yt-dlp thành công nhưng không có view -> coi như lỗi để dùng nguồn dự phòng
                if vids and not any(v["views"] for v in vids):
                    raise RuntimeError("không lấy được lượt xem")
            except Exception as e:  # noqa: BLE001
                err = f"yt-dlp: {str(e).splitlines()[0][:150]}"
                vids = None
                log.warning("@%s %s", u, err)
        if vids is None and source in ("auto", "echotik") and echotik_client is not None:
            try:
                vids = fetch_with_echotik(echotik_client, u, since)
                err = None
            except Exception as e:  # noqa: BLE001
                err = (err + " | " if err else "") + f"EchoTik: {str(e)[:150]}"
                log.warning("@%s %s", u, err)
        if vids is None:
            errors.append((u, err or "không lấy được dữ liệu"))
            continue
        log.info("@%s: %d video trong %d ngày", u, len(vids), cfg["week_window_days"])
        all_videos.extend(vids)
        time.sleep(1.5)
    return all_videos, errors


def compute_gains(state, usernames: list[str], cfg: dict, win: dict):
    """Tính lượt xem TĂNG THÊM trong ngày báo cáo và trong 7 ngày, lọc theo ngưỡng."""
    users = {u.lower() for u in usernames}
    day, week = [], []
    all_day, all_week = [], []  # mọi video (không lọc ngưỡng) để gom theo sản phẩm
    for vid, rec in state.videos.items():
        if rec.get("u", "").lower() not in users:
            continue
        if rec.get("ts") and rec["ts"] >= win["day_end"]:  # đăng sau ngày báo cáo
            continue
        base = {"id": vid, "username": rec.get("u"), "timestamp": rec.get("ts"),
                "title": rec.get("title", ""), "url": rec.get("url") or ""}
        g = state.gain(rec, win["d_start"], win["d_end"], win["day_start"])
        if g:
            item = {**base, "gain": g[0], "views": g[1], "approx_from": g[2]}
            all_day.append(item)
            if g[0] >= cfg["day_min_views"]:
                day.append(item)
        g = state.gain(rec, win["w_start"], win["d_end"], win["week_start"])
        if g:
            item = {**base, "gain": g[0], "views": g[1], "approx_from": g[2]}
            all_week.append(item)
            if g[0] >= cfg["week_min_views"]:
                week.append(item)
    day.sort(key=lambda v: v["gain"], reverse=True)
    week.sort(key=lambda v: v["gain"], reverse=True)
    return day, week, all_day, all_week
