"""Tìm sản phẩm TikTok Shop tăng hạng mạnh trong 1 ngày + 2 video đi kèm."""
import json
import logging
import os
import time
from datetime import date as _date, timedelta

from .utils import parse_ts, to_int, video_url

log = logging.getLogger(__name__)


def _cat_fields(c: dict):
    cid = c.get("category_id") or c.get("id") or c.get("category_l1_id")
    names = [str(v) for k, v in c.items() if isinstance(v, str) and "name" in k.lower()]
    return (str(cid) if cid else None), names


def _cache_read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _cache_write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def resolve_categories(client, cfg: dict, cache_dir: str | None = None) -> list[tuple[str, str]]:
    """Có cache: chỉ tra danh mục 1 lần, các ngày sau dùng lại."""
    key = json.dumps([cfg.get("category_ids"), cfg.get("category_keywords"), cfg["region"]])
    path = os.path.join(cache_dir, "category.json") if cache_dir else None
    cached = _cache_read(path) if path else None
    if cached and cached.get("key") == key:
        return [tuple(x) for x in cached["cats"]]
    cats = _resolve_categories(client, cfg)
    if path and cats:  # lưu lại để các ngày sau không phải tra nữa
        _cache_write(path, {"key": key, "cats": cats})
    return cats


def _resolve_categories(client, cfg: dict) -> list[tuple[str, str]]:
    """Trả về [(category_id, tên)] cần lọc.
    - category_ids có giá trị -> dùng luôn.
    - Không thì tra danh mục cấp 1 của EchoTik, chọn ngành có tên chứa category_keywords
      (mặc định: Giày dép / Shoes). Không tra được thì dùng category_fallback_id."""
    if cfg.get("category_ids"):
        return [(str(c), str(c)) for c in cfg["category_ids"]]
    keywords = [k.lower() for k in cfg.get("category_keywords", [])]
    if not keywords:
        return [(None, "Tất cả ngành hàng")]
    data = None
    for params in ({"region": cfg["region"]}, {}):
        try:
            data = client.get("/category/l1", params)
            if data:
                break
        except Exception as e:  # noqa: BLE001
            log.warning("Tra danh mục ngành hàng lỗi (%s): %s", params, e)
    if isinstance(data, dict):
        data = data.get("list") or data.get("items") or []
    found = []
    for c in data or []:
        if not isinstance(c, dict):
            continue
        cid, names = _cat_fields(c)
        if cid and any(k in n.lower() for n in names for k in keywords):
            vi = [n for n in names if "giày" in n.lower()]
            found.append((cid, (vi or names or [cid])[0]))
    if found:
        log.info("Ngành hàng đã chọn: %s", found)
        return found
    fb = cfg.get("category_fallback_id")
    if fb:
        log.warning("Không tìm thấy ngành theo từ khoá %s, dùng mã dự phòng %s", keywords, fb)
        return [(str(fb), f"Giày dép (mã {fb})")]
    raise RuntimeError(f"Không tìm thấy ngành hàng khớp {keywords}. Hãy điền category_ids trong config.json")


def cached_ranklist(client, cfg, day, cat, cache_dir):
    """BXH 1 ngày, lưu cache để hôm sau dùng lại làm 'hôm trước' (tiết kiệm 1/2 số lần gọi)."""
    path = None
    if cache_dir:
        path = os.path.join(cache_dir, "ranklist",
                            f"{cfg['region']}_{cat or 'all'}_{cfg.get('rank_field', 1)}_{day}.json")
        data = _cache_read(path)
        if data:
            log.info("Dùng BXH đã lưu: %s", os.path.basename(path))
            return data[: cfg.get("top_n", 100)]
    data = client.product_ranklist(str(day), cfg["region"], cfg.get("rank_field", 1), 1,
                                   cfg.get("top_n", 100), cat)
    if path and data:
        keep = ("product_id", "product_name", "total_sale_cnt", "total_sale_gmv_amt", "min_price", "max_price")
        _cache_write(path, [{k: p.get(k) for k in keep} for p in data])
        # dọn file cũ hơn 7 ngày
        folder = os.path.dirname(path)
        cutoff = str(_date.today() - timedelta(days=7))
        for fn in os.listdir(folder):
            if fn.endswith(".json") and fn.rsplit("_", 1)[-1][:-5] < cutoff:
                os.remove(os.path.join(folder, fn))
    return data


def find_rising_products(client, cfg: dict, report_date, categories=None, cache_dir=None):
    """So sánh BXH ngày report_date (D) với ngày D-1, trả về list sản phẩm tăng >= min_rank_jump hạng."""
    d = report_date
    d_prev = d - timedelta(days=1)
    jump = cfg.get("min_rank_jump", 20)
    categories = categories or [(None, "Tất cả")]

    rising: dict[str, dict] = {}
    for cat, cat_name in categories:
        cur = cached_ranklist(client, cfg, d, cat, cache_dir)
        prev = cached_ranklist(client, cfg, d_prev, cat, cache_dir)
        if not cur:
            raise RuntimeError(f"EchoTik chưa có bảng xếp hạng ngày {d:%d/%m/%Y} "
                               f"(ngành {cat_name}). Có thể dữ liệu chưa cập nhật, "
                               f"hãy chạy lại muộn hơn.")
        prev_rank = {str(p.get("product_id")): i + 1 for i, p in enumerate(prev)}
        prev_size = len(prev)

        for i, p in enumerate(cur):
            rank = i + 1
            pid = str(p.get("product_id"))
            old = prev_rank.get(pid)
            if old is not None:
                change, new_entry = old - rank, False
            else:
                # Hôm trước không có trong danh sách -> hạng cũ ít nhất là prev_size + 1
                change, new_entry = prev_size + 1 - rank, True
            if change < jump:
                continue
            key = f"{pid}"
            if key in rising and rising[key]["change"] >= change:
                continue
            rising[key] = {
                "product_id": pid,
                "name": p.get("product_name") or pid,
                "rank": rank, "old_rank": old, "new_entry": new_entry, "change": change,
                "category": cat_name, "prev_size": prev_size,
                "sales": to_int(p.get("total_sale_cnt")),
                "gmv": p.get("total_sale_gmv_amt"),
                "price_min": p.get("min_price"), "price_max": p.get("max_price"),
            }

    result = sorted(rising.values(), key=lambda x: x["change"], reverse=True)
    return result, d, d_prev


def _norm_video(v: dict) -> dict:
    vid = str(v.get("video_id") or v.get("id") or "")
    return {
        "id": vid,
        "views": to_int(v.get("total_views_cnt")),
        "timestamp": parse_ts(v.get("create_time")),
        "title": v.get("video_desc") or "",
        "sales": to_int(v.get("total_video_sale_cnt")),
        "url": video_url(vid, v.get("unique_id")),
    }


def attach_videos(client, products: list[dict], recent_days: int = 7):
    """Gắn 2 video cho mỗi sản phẩm:
    - top_video:    video nhiều view nhất của sản phẩm (xu hướng mạnh nhất)
    - recent_video: video mới đăng trong `recent_days` ngày có view cao nhất (mới lên xu hướng)
    """
    since = int(time.time()) - recent_days * 86400
    for p in products:
        try:
            top = [_norm_video(v) for v in client.product_videos(p["product_id"], sort_field=1)]
            top = [v for v in top if v["id"]]
            p["top_video"] = top[0] if top else None

            newest = [_norm_video(v) for v in client.product_videos(p["product_id"], sort_field=6)]
            top_id = p["top_video"]["id"] if p["top_video"] else None
            newest = [v for v in newest if v["id"] and v["id"] != top_id]
            recent = [v for v in newest if v["timestamp"] and v["timestamp"] >= since]
            pool = recent or newest
            p["recent_video"] = max(pool, key=lambda v: v["views"]) if pool else None
        except Exception as e:  # noqa: BLE001
            log.warning("Không lấy được video cho sản phẩm %s: %s", p["product_id"], e)
            p.setdefault("top_video", None)
            p.setdefault("recent_video", None)
    return products
