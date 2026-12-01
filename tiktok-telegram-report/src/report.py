"""Dựng nội dung báo cáo (HTML của Telegram)."""
from datetime import datetime

from .utils import fmt_num, html_escape as esc, short


def _ago(ts, now_ts) -> str:
    if not ts:
        return "?"
    h = max(0, (now_ts - ts) // 3600)
    return f"{h} giờ trước" if h < 48 else f"{h // 24} ngày trước"


def video_line(i, v, now_ts) -> str:
    approx = f" <i>(tính từ {v['approx_from'][8:10]}/{v['approx_from'][5:7]})</i>" if v.get("approx_from") else ""
    return (f"{i}. <a href=\"{esc(v['url'])}\">@{esc(v['username'])}</a> · "
            f"📈 <b>+{fmt_num(v['gain'])}</b> view{approx} · tổng {fmt_num(v['views'])} · "
            f"đăng {_ago(v['timestamp'], now_ts)}\n"
            f"   <i>{esc(short(v['title'], 80)) or '(không có mô tả)'}</i>")


def channel_blocks(day, week, cfg, n_channels, errors, now_ts, win, notes=()) -> list[str]:
    blocks = [f"📺 <b>KÊNH TIKTOK</b> ({n_channels} kênh theo dõi)"]

    head = (f"🔥 <b>Ngày {win['day_label']} – video tăng trên {fmt_num(cfg['day_min_views'])} view</b>"
            f" ({len(day)})")
    blocks.append(head if day else head + "\n   Không có video nào.")
    blocks += [video_line(i, v, now_ts) for i, v in enumerate(day, 1)]

    head = (f"🚀 <b>{cfg['week_window_days']} ngày {win['week_label']} – video tăng trên "
            f"{fmt_num(cfg['week_min_views'])} view</b> ({len(week)})")
    blocks.append(head if week else head + "\n   Không có video nào.")
    blocks += [video_line(i, v, now_ts) for i, v in enumerate(week, 1)]

    for n in notes:
        blocks.append(f"ℹ️ {esc(n)}")
    if errors:
        blocks.append("⚠️ <b>Không lấy được dữ liệu:</b>\n" + "\n".join(
            f"• @{esc(u)}: {esc(short(e, 120))}" for u, e in errors))
    return blocks


def _money(v) -> str:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return str(v)
    return f"{x:,.0f}".replace(",", ".") if x >= 1000 else f"{x:g}"


def _vid(label, v, now_ts) -> str:
    if not v:
        return f"   {label}: (chưa có video)"
    return (f"   {label}: <a href=\"{esc(v['url'])}\">xem video</a> · 👁 {fmt_num(v['views'])}"
            f" · {_ago(v['timestamp'], now_ts)}")


def product_blocks(products, total_found, cfg, d, d_prev, now_ts, cat_label="") -> list[str]:
    blocks = [f"🛒 <b>TIKTOK SHOP {esc(cfg['region'])}{' – ' + esc(cat_label) if cat_label else ''}"
              f" – SẢN PHẨM TĂNG ≥{cfg['min_rank_jump']} HẠNG</b>\n"
              f"   BXH ngày {d:%d/%m} so với {d_prev:%d/%m} (top {cfg['top_n']}) · "
              f"{total_found} sản phẩm"
              + (f", hiển thị {len(products)}" if total_found > len(products) else "")]
    if not products:
        blocks.append("   Không có sản phẩm nào tăng đủ hạng.")
    for i, p in enumerate(products, 1):
        if p["new_entry"]:
            old = f"ngoài top {cfg['top_n']}" if p.get("prev_size", 0) >= cfg["top_n"] else "chưa có hạng"
        else:
            old = f"#{p['old_rank']}"
        price = ""
        if p.get("price_min"):
            price = f" · Giá {_money(p['price_min'])}" + (
                f"–{_money(p['price_max'])}" if p.get("price_max") and p["price_max"] != p["price_min"] else "")
        blocks.append(
            f"{i}. <b>{esc(short(p['name'], 90))}</b>\n"
            f"   📈 {old} → <b>#{p['rank']}</b> ({'+≥' if p['new_entry'] else '+'}{p['change']} hạng)"
            f" · Bán {fmt_num(p['sales'])}/ngày{price}\n"
            + _vid("🏆 Video mạnh nhất", p.get("top_video"), now_ts) + "\n"
            + _vid("🆕 Video mới lên xu hướng", p.get("recent_video"), now_ts))
    return blocks


def header(report_date, now: datetime) -> str:
    return (f"📊 <b>BÁO CÁO TIKTOK NGÀY {report_date:%d/%m/%Y}</b>\n"
            f"   (lượt xem = lượt TĂNG THÊM trong kỳ, gửi lúc {now:%H:%M %d/%m})")
