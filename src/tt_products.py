"""Lấy sản phẩm TikTok Shop gắn giỏ hàng trong video (trường `anchors` của TikTok, miễn phí).

yt-dlp bỏ qua trường này, nên ta "móc" vào hàm phân tích video của yt-dlp để giữ lại
danh sách sản phẩm vào khoá `tt_products` của mỗi video.
"""
import json
import logging

log = logging.getLogger(__name__)
PRODUCT_ANCHOR_TYPES = {33, 35}  # 33 = sản phẩm TikTok Shop gắn trong video
_installed = False


def _loads(v):
    if isinstance(v, (dict, list)):
        return v
    try:
        return json.loads(v) if v else None
    except (TypeError, ValueError):
        return None


def parse_products(aweme: dict) -> list[dict]:
    """Trả về [{"id": product_id, "title": tên sản phẩm}] từ dữ liệu 1 video TikTok."""
    out, seen = [], set()
    for a in aweme.get("anchors") or []:
        if not isinstance(a, dict):
            continue
        items = _loads(a.get("extra")) or []
        if isinstance(items, dict):
            items = [items]
        for it in items:
            if not isinstance(it, dict):
                continue
            if it.get("type") not in PRODUCT_ANCHOR_TYPES and a.get("type") not in PRODUCT_ANCHOR_TYPES:
                continue
            inner = _loads(it.get("extra")) or {}
            pid = str(inner.get("product_id") or it.get("id") or "")
            if not pid or pid in seen:
                continue
            seen.add(pid)
            out.append({"id": pid, "title": (inner.get("title") or it.get("keyword") or pid)[:150]})
    return out


def install_ytdlp_hook():
    global _installed
    if _installed:
        return
    try:
        from yt_dlp.extractor.tiktok import TikTokBaseIE
    except ImportError:
        return
    original = TikTokBaseIE._parse_aweme_video_web

    def patched(self, aweme_detail, *args, **kwargs):
        info = original(self, aweme_detail, *args, **kwargs)
        try:
            prods = parse_products(aweme_detail or {})
            if prods:
                info["tt_products"] = prods
        except Exception as e:  # noqa: BLE001
            log.debug("Không đọc được sản phẩm: %s", e)
        return info

    TikTokBaseIE._parse_aweme_video_web = patched
    _installed = True


def product_url(pid: str) -> str:
    return f"https://shop.tiktok.com/view/product/{pid}?region=VN&locale=vi-VN"


def aggregate(gains: list[dict], state_videos: dict, top: int = 10) -> list[dict]:
    """gains: [{"id", "gain", "url", "username", ...}] -> xếp hạng sản phẩm theo tổng lượt xem tăng."""
    prods: dict[str, dict] = {}
    for v in gains:
        rec = state_videos.get(v["id"], {})
        for p in rec.get("products") or []:
            d = prods.setdefault(p["id"], {"id": p["id"], "title": p["title"], "gain": 0,
                                           "videos": 0, "channels": set(), "top": None})
            d["gain"] += v["gain"]
            d["videos"] += 1
            d["channels"].add(v["username"])
            if not d["top"] or v["gain"] > d["top"]["gain"]:
                d["top"] = v
    ranked = sorted((p for p in prods.values() if p["gain"] > 0), key=lambda p: p["gain"], reverse=True)
    for p in ranked:
        p["channels"] = sorted(p["channels"])
    return ranked[:top] if top else ranked
