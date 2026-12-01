"""Ghi trạng thái lần chạy gần nhất để bot Telegram (/trangthai, /baocao, /dulieu) đọc lại."""
import json
import os


def _path(root, name):
    return os.path.join(root, "state", name)


def load(root) -> dict:
    try:
        with open(_path(root, "status.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(root, status: dict):
    os.makedirs(os.path.join(root, "state"), exist_ok=True)
    with open(_path(root, "status.json"), "w", encoding="utf-8") as f:
        json.dump(status, f, ensure_ascii=False, indent=1)


def update(root, key: str, value: dict, state=None, users=None):
    st = load(root)
    st[key] = value
    if state is not None and users is not None:
        st["channels"] = channel_summary(state, users)
    save(root, st)


def channel_summary(state, users) -> list[dict]:
    out = []
    for u in users:
        recs = [r for r in state.videos.values() if r.get("u", "").lower() == u.lower()]
        labels = sorted({k for r in recs for k in r.get("snaps", {})})
        out.append({"u": u, "videos": len(recs), "nights": len(labels),
                    "last_snap": labels[-1] if labels else None})
    return out


def save_report(root, at: str, report_date: str, messages: list[str]):
    os.makedirs(os.path.join(root, "state"), exist_ok=True)
    with open(_path(root, "last_report.json"), "w", encoding="utf-8") as f:
        json.dump({"at": at, "report_date": report_date, "messages": messages},
                  f, ensure_ascii=False, indent=1)
