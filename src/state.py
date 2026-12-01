"""Lưu lịch sử lượt xem của từng video (snapshot mỗi đêm) để tính lượt xem TĂNG THÊM.

Cấu trúc state/views.json:
{
  "videos": {
    "<video_id>": {
      "u": "username", "ts": <epoch đăng video>, "title": "...", "url": "...",
      "snaps": {"2026-12-01": 12345, "2026-12-02": 20000}
    }
  }
}
Snapshot nhãn "2026-12-02" = lượt xem lúc ~00:05 ngày 02/12 (≈ cuối ngày 01/12).
"""
import json
import os
from datetime import date, datetime, timedelta

KEEP_SNAP_DAYS = 12


class ViewState:
    def __init__(self, path: str):
        self.path = path
        self.data = {"videos": {}}
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    self.data = json.load(f)
            except (OSError, ValueError):
                pass
        self.data.setdefault("videos", {})

    @property
    def videos(self) -> dict:
        return self.data["videos"]

    def has_snapshot(self, label: str, username: str) -> bool:
        return any(v.get("u", "").lower() == username.lower() and label in v.get("snaps", {})
                   for v in self.videos.values())

    def record(self, videos: list[dict], label: str):
        for v in videos:
            rec = self.videos.setdefault(v["id"], {"snaps": {}})
            rec.update({"u": v["username"], "ts": v["timestamp"], "title": (v["title"] or "")[:200],
                        "url": v["url"]})
            rec["snaps"][label] = int(v["views"])
            if v.get("products"):
                rec["products"] = v["products"]
                rec["pchk"] = "v2:" + label

    def prune(self, today: date, track_days: int):
        cutoff_snap = str(today - timedelta(days=KEEP_SNAP_DAYS))
        cutoff_ts = datetime.combine(today - timedelta(days=track_days + KEEP_SNAP_DAYS),
                                     datetime.min.time()).timestamp()
        for vid in list(self.videos):
            rec = self.videos[vid]
            rec["snaps"] = {k: n for k, n in rec.get("snaps", {}).items() if k >= cutoff_snap}
            if not rec["snaps"] or (rec.get("ts") and rec["ts"] < cutoff_ts):
                del self.videos[vid]

    def save(self):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=0, sort_keys=True)

    # ------------------------------------------------------------------
    def gain(self, rec: dict, start: date, end: date, start_ts: int):
        """Lượt xem tăng từ đầu ngày `start` tới đầu ngày `end`.
        Trả về (gain, total, approx_from) hoặc None nếu chưa đủ dữ liệu.
        approx_from != None nghĩa là thiếu snapshot đầu kỳ, đang tính từ ngày đó."""
        snaps = rec.get("snaps", {})
        end_val = snaps.get(str(end))
        if end_val is None:
            return None
        if rec.get("ts") and rec["ts"] >= start_ts:  # video đăng trong kỳ -> bắt đầu từ 0
            return end_val, end_val, None
        if str(start) in snaps:
            return max(0, end_val - snaps[str(start)]), end_val, None
        later = sorted(k for k in snaps if str(start) < k < str(end))
        if later:
            return max(0, end_val - snaps[later[0]]), end_val, later[0]
        return None
