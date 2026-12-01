"""Báo cáo TikTok hằng ngày về Telegram.

Chạy:  python main.py            (gửi Telegram)
       python main.py --dry-run  (chỉ in ra màn hình, không gửi)
       python main.py --only channels | products
       python main.py --snapshot (chỉ lưu lượt xem hiện tại, chạy lúc ~00:05 mỗi đêm)
"""
import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from src import status, telegram
from src.channels import collect_channel_videos, compute_gains, load_channels
from src.tt_products import aggregate as aggregate_products, enrich_products
from src.echotik import EchoTikClient
from src.products import attach_videos, find_rising_products, resolve_categories
from src.report import channel_blocks, header, product_blocks, video_products_blocks
from src.state import ViewState
from src.utils import html_escape

ROOT = os.path.dirname(os.path.abspath(__file__))


def load_dotenv(path):
    """Đọc file .env (khi chạy trên máy cá nhân)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--only", choices=["channels", "products"])
    ap.add_argument("--snapshot", action="store_true", help="chỉ chụp lượt xem, không gửi báo cáo")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv(os.path.join(ROOT, ".env"))
    with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)

    now = datetime.now(ZoneInfo(cfg.get("timezone", "Asia/Ho_Chi_Minh")))
    now_ts = int(time.time())

    # Ngày cần báo cáo = hôm nay - report_day_offset (mặc định 1 = hôm qua), tính theo ngày lịch
    offset = int(cfg.get("report_day_offset", 1))
    report_date = (now - timedelta(days=offset)).date()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=offset)
    day_end = day_start + timedelta(days=1)
    week_days = cfg["channels"]["week_window_days"]
    week_start = day_end - timedelta(days=week_days)
    win = {
        "day_start": int(day_start.timestamp()), "day_end": int(day_end.timestamp()),
        "week_start": int(week_start.timestamp()), "week_end": int(day_end.timestamp()),
        "day_label": f"{day_start:%d/%m}",
        "week_label": f"{week_start:%d/%m}–{(day_end - timedelta(days=1)):%d/%m}",
        "d_start": day_start.date(), "d_end": day_end.date(), "w_start": week_start.date(),
    }
    blocks = [header(report_date, now)]

    client = None
    if os.environ.get("ECHOTIK_USERNAME"):
        client = EchoTikClient.from_env()

    ccfg = cfg["channels"]
    from src.channels import tiktok_proxy
    proxy_info = None
    if tiktok_proxy():
        try:
            import requests
            px = tiktok_proxy()
            c = requests.get("https://ipinfo.io/json", proxies={"http": px, "https": px}, timeout=15).json()
            proxy_info = f"{c.get('country')} / {c.get('city')} / {c.get('org')}"
            r = requests.get("https://www.tiktok.com/@tiktok", proxies={"http": px, "https": px}, timeout=20,
                             headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"})
            proxy_info += f" · TikTok HTTP {r.status_code}" + (
                " (trang xác minh/captcha)" if "captcha" in r.text.lower() or "verify" in r.text[:3000].lower()
                else "")
        except Exception as e:  # noqa: BLE001
            proxy_info = f"LỖI kết nối proxy: {str(e)[:150]}"
        logging.info("Proxy TikTok: %s", proxy_info)
    state = ViewState(os.path.join(ROOT, "state", "views.json"))
    track_since = now_ts - int(ccfg.get("track_days", 30)) * 86400

    # ----- Chế độ snapshot: lưu lượt xem lúc nửa đêm rồi thoát -----
    if args.snapshot:
        users = load_channels(os.path.join(ROOT, "channels.txt"))
        vids, errors = collect_channel_videos(users, ccfg, client, since=track_since)
        state.record(vids, str(now.date()))
        state.prune(now.date(), int(ccfg.get("track_days", 30)))
        state.save()
        vpcfg = cfg.get("video_products", {})
        pstats = {}
        if vpcfg.get("enabled", True):
            pstats = enrich_products(state, users, int(vpcfg.get("check_per_run", 150)), str(now.date()))
            state.save()
        logging.info("Snapshot %s: %d video, %d kênh lỗi", now.date(), len(vids), len(errors))
        if not args.dry_run:
            status.update(ROOT, "last_snapshot", {
                "at": now.isoformat(timespec="minutes"), "label": str(now.date()),
                "channels": len(users), "videos": len(vids), "errors": errors,
                "product_check": pstats, "proxy": proxy_info,
            }, state, users)
        return 0

    info = {"at": now.isoformat(timespec="minutes"), "report_date": str(report_date), "errors": []}
    users = []

    # ----- Phần 1: kênh TikTok -----
    if args.only in (None, "channels"):
        try:
            users = load_channels(os.path.join(ROOT, "channels.txt"))
            if not users:
                blocks.append("📺 Chưa có kênh nào trong channels.txt")
            else:
                end_label = str(win["d_end"])
                notes, errors = [], []
                # Kênh nào thiếu snapshot cuối kỳ (job nửa đêm lỗi / kênh mới thêm) -> lấy ngay bây giờ
                missing = [u for u in users if not state.has_snapshot(end_label, u)]
                if missing:
                    vids, errors = collect_channel_videos(missing, ccfg, client, since=track_since)
                    state.record(vids, end_label)
                    state.prune(now.date(), int(ccfg.get("track_days", 30)))
                    state.save()
                    notes.append(f"{len(missing)} kênh chưa có snapshot lúc nửa đêm nên lấy số liệu "
                                 f"lúc {now:%H:%M} (lượt tăng có thể cao hơn thực tế một chút).")
                day, week, all_day, all_week = compute_gains(state, users, ccfg, win)
                have_start = any(str(win["d_start"]) in r.get("snaps", {}) for r in state.videos.values())
                if not have_start:
                    notes.append("Đang thu thập dữ liệu: cần ít nhất 1 đêm lưu lượt xem để tính lượt tăng "
                                 "chính xác (hiện chỉ tính được video mới đăng). Mục 7 ngày cần đủ 7 đêm.")
                blocks += channel_blocks(day, week, ccfg, len(users), errors, now_ts, win, notes)
                vp_top = int(cfg.get("video_products", {}).get("top", 10))
                if cfg.get("video_products", {}).get("enabled", True):
                    pst = enrich_products(state, users, int(cfg["video_products"].get("check_per_run", 150)),
                                          str(now.date()))
                    if pst.get("checked"):
                        state.save()
                    tracked = {k: r for k, r in state.videos.items()
                               if r.get("u", "").lower() in {u.lower() for u in users}}
                    n_with = sum(1 for r in tracked.values() if r.get("products"))
                    day_rank = aggregate_products(all_day, state.videos, vp_top)
                    week_rank = aggregate_products(all_week, state.videos, vp_top)
                    blocks.append("")
                    blocks += video_products_blocks(day_rank, week_rank, win, n_with)
                    if pst.get("errors") and not pst.get("checked"):
                        blocks.append(f"⚠️ Không mở được video để lấy sản phẩm: {html_escape(pst.get('first_error'))}"
                                      + (f" · Proxy: {html_escape(proxy_info)}" if proxy_info else ""))
                    elif pst.get("region_blocked"):
                        blocks.append("⚠️ Không thấy sản phẩm nào trong video: TikTok chỉ hiện giỏ hàng Shop VN "
                                      "cho người xem ở Việt Nam. Hãy thêm proxy Việt Nam (secret TIKTOK_PROXY) "
                                      "hoặc VPN Việt Nam (secret WG_CONFIG) theo hướng dẫn trong README.")
                    elif pst.get("left"):
                        blocks.append(f"ℹ️ Còn {pst['left']} video chưa kiểm tra sản phẩm, sẽ kiểm tra dần ở các lần chạy sau.")
                    info.update(video_products_day=len(day_rank), videos_with_products=n_with,
                                proxy=proxy_info, product_check=pst)
                info.update(channels=len(users), day_videos=len(day), week_videos=len(week))
                info["errors"] += [f"@{u}: {e}" for u, e in errors]
        except Exception as e:  # noqa: BLE001
            logging.exception("Lỗi phần kênh")
            blocks.append(f"⚠️ Lỗi phần kênh TikTok: {html_escape(e)}")
            info["errors"].append(f"Kênh: {e}")

    # ----- Phần 2: sản phẩm TikTok Shop -----
    pcfg = cfg["products"]
    if args.only in (None, "products") and pcfg.get("enabled", True):
        blocks.append("")
        if client is None:
            blocks.append("⚠️ Chưa cấu hình ECHOTIK_USERNAME / ECHOTIK_PASSWORD nên bỏ qua phần sản phẩm.")
        else:
            try:
                cache_dir = os.path.join(ROOT, "state")
                cats = resolve_categories(client, pcfg, cache_dir)
                cat_label = ", ".join(n for _, n in cats if n) if cats[0][0] else ""
                rising, d, d_prev = find_rising_products(client, pcfg, report_date, cats, cache_dir)
                limit = int(pcfg.get("max_products_in_report", 0) or 0)
                shown = rising[:limit] if limit > 0 else rising
                attach_videos(client, shown, pcfg.get("recent_video_days", 7))
                blocks += product_blocks(shown, len(rising), pcfg, d, d_prev, now_ts, cat_label)
                info.update(products_found=len(rising),
                            category=", ".join(f"{n} ({c})" for c, n in cats))
            except Exception as e:  # noqa: BLE001
                logging.exception("Lỗi phần sản phẩm")
                blocks.append(f"⚠️ Lỗi phần sản phẩm TikTok Shop: {html_escape(e)}")
                info["errors"].append(f"Sản phẩm: {e}")
            logging.info("Đã gọi EchoTik %d lần", client.calls)
            info["echotik_calls"] = client.calls
            credit = client.credit_balance()
            if credit is not None:
                info["echotik_credit"] = credit
                blocks.append(f"💳 EchoTik: lần này gọi {client.calls} lần · còn lại: {html_escape(credit)}")

    messages = telegram.split_message(blocks)
    try:
        telegram.send(blocks, dry_run=args.dry_run)
        info["telegram"] = "ok"
    except Exception as e:  # noqa: BLE001
        info["telegram"] = f"lỗi: {e}"
        raise
    finally:
        if not args.dry_run:
            status.save_report(ROOT, info["at"], info["report_date"], messages)
            status.update(ROOT, "last_report", info, state, users or None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
