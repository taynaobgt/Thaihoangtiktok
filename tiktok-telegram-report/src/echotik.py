"""Client gọi EchoTik Open API (Basic Auth).

Tài liệu: https://opendoc.echotik.live
Base URL mặc định: https://open.echotik.live/api/v2
"""
import logging
import os
import time

import requests

log = logging.getLogger(__name__)

DEFAULT_BASE_URL = "https://open.echotik.live/api/v2"
PAGE_SIZE_MAX = 10  # EchoTik giới hạn page_size <= 10


class EchoTikError(RuntimeError):
    pass


class EchoTikClient:
    def __init__(self, username: str, password: str, base_url: str | None = None,
                 min_interval: float = 0.35, retries: int = 3):
        if not username or not password:
            raise EchoTikError("Thiếu ECHOTIK_USERNAME / ECHOTIK_PASSWORD")
        self.base_url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        self.session = requests.Session()
        self.session.auth = (username, password)
        self.session.headers["User-Agent"] = "tiktok-telegram-report/1.0"
        self.min_interval = min_interval
        self.retries = retries
        self._last_call = 0.0
        self.calls = 0

    @classmethod
    def from_env(cls):
        return cls(
            os.environ.get("ECHOTIK_USERNAME", "").strip(),
            os.environ.get("ECHOTIK_PASSWORD", "").strip(),
            os.environ.get("ECHOTIK_BASE_URL", "").strip() or None,
        )

    def get(self, path: str, params: dict):
        url = f"{self.base_url}/{path.lstrip('/')}"
        last_err = None
        for attempt in range(1, self.retries + 1):
            wait = self.min_interval - (time.time() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.time()
            try:
                r = self.session.get(url, params=params, timeout=30)
                self.calls += 1
                if r.status_code in (429, 500, 502, 503, 504):
                    raise EchoTikError(f"HTTP {r.status_code}")
                if r.status_code == 401:
                    raise EchoTikError("Sai tài khoản/mật khẩu EchoTik API (HTTP 401)")
                r.raise_for_status()
                body = r.json()
                if body.get("code") not in (0, "0", 200, None):
                    raise EchoTikError(f"EchoTik lỗi code={body.get('code')}: {body.get('message')}")
                return body.get("data")
            except EchoTikError as e:
                last_err = e
                if "401" in str(e):
                    raise
            except (requests.RequestException, ValueError) as e:
                last_err = e
            log.warning("EchoTik %s lỗi (lần %d/%d): %s", path, attempt, self.retries, last_err)
            time.sleep(2 * attempt)
        raise EchoTikError(f"Gọi {path} thất bại: {last_err}")

    # ---------- Product ----------
    def product_ranklist(self, date: str, region: str, rank_field: int = 1, rank_type: int = 1,
                         top_n: int = 100, category_id: str | None = None) -> list[dict]:
        """Lấy top_n sản phẩm bảng xếp hạng ngày `date` (yyyy-MM-dd). Trả về list theo thứ tự hạng."""
        items: list[dict] = []
        pages = (top_n + PAGE_SIZE_MAX - 1) // PAGE_SIZE_MAX
        for page in range(1, pages + 1):
            params = {
                "date": date, "region": region, "rank_type": rank_type,
                "product_rank_field": rank_field,
                "page_num": page, "page_size": PAGE_SIZE_MAX,
            }
            if category_id:
                params["category_id"] = category_id
            data = self.get("/product/ranklist", params) or []
            if isinstance(data, dict):  # phòng khi API bọc trong {"list": [...]}
                data = data.get("list") or data.get("items") or []
            items.extend(data)
            if len(data) < PAGE_SIZE_MAX:
                break
        return items[:top_n]

    def product_videos(self, product_id: str, sort_field: int, page_size: int = 10) -> list[dict]:
        """sort_field: 1=views, 2=likes, 3=shares, 4=sales, 5=GMV, 6=create_time. Luôn giảm dần."""
        data = self.get("/product/video/list", {
            "product_id": product_id, "product_video_sort_field": sort_field,
            "sort_type": 1, "page_num": 1, "page_size": min(page_size, PAGE_SIZE_MAX),
        }) or []
        if isinstance(data, dict):
            data = data.get("list") or data.get("items") or []
        return data

    # ---------- Realtime: video của 1 kênh (dự phòng khi yt-dlp bị chặn) ----------
    def realtime_user_videos(self, unique_id: str) -> list[dict]:
        data = self.get("/rt/video/list", {"unique_id": unique_id}) or []
        if isinstance(data, dict):
            for key in ("list", "items", "itemList", "aweme_list", "videos"):
                if isinstance(data.get(key), list):
                    return data[key]
            return []
        return data
