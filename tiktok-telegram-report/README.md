# Báo cáo TikTok hằng ngày về Telegram

Mỗi sáng (7:43 giờ VN) tool tự chạy trên GitHub Actions và gửi về bot Telegram **toàn bộ dữ liệu của ngày hôm qua**
(ngày lịch 00:00–23:59 giờ VN). Ví dụ sáng 02/12 sẽ nhận báo cáo ngày 01/12:

1. **Kênh TikTok bạn theo dõi** (nhập link ở `channels.txt`)
   - Video có **lượt xem TĂNG THÊM trong ngày hôm qua trên 5.000**
   - Video có **lượt xem TĂNG THÊM trong 7 ngày (tính đến hết hôm qua) trên 50.000**
   - Xét mọi video kênh đăng trong 30 ngày gần nhất (`track_days`), không chỉ video mới.
2. **TikTok Shop Việt Nam – ngành Giày dép – tất cả sản phẩm tăng từ 20 hạng trở lên** trong BXH ngày hôm qua so với hôm kia (dữ liệu EchoTik API).
   Mỗi sản phẩm kèm 2 video:
   - 🏆 **Video mạnh nhất**: video có nhiều view nhất của sản phẩm
   - 🆕 **Video mới lên xu hướng**: video đăng trong 7 ngày gần đây có view cao nhất

---

## Cài đặt (làm 1 lần, khoảng 10 phút)

### Bước 1 – Tạo bot Telegram
1. Mở Telegram, chat với **@BotFather** → gõ `/newbot` → đặt tên → nhận **token** (dạng `123456:ABC...`).
2. Nhắn 1 tin bất kỳ cho bot vừa tạo.
3. Mở trình duyệt: `https://api.telegram.org/bot<TOKEN>/getUpdates` → tìm `"chat":{"id": ...}` → đó là **chat id**.
   (Muốn gửi vào group: thêm bot vào group, nhắn 1 tin trong group, chat id sẽ có dấu `-` ở đầu.)

### Bước 2 – Lấy tài khoản EchoTik API
Vào dashboard EchoTik API → lấy **username** và **password** của API (API dùng Basic Auth).
Bạn tự điền vào GitHub ở Bước 4 — **không cần gửi tài khoản cho ai**, GitHub mã hoá và ẩn giá trị này.

### Bước 3 – Đưa code lên GitHub
1. Vào https://github.com/new → tạo repo mới, chọn **Private** → Create.
2. Bấm **uploading an existing file** → kéo thả toàn bộ thư mục đã giải nén vào → **Commit changes**.
   > Lưu ý: thư mục `.github` bị ẩn trên một số máy. Nếu sau khi upload không thấy tab Actions có workflow,
   > hãy tạo file thủ công: **Add file → Create new file** → tên `.github/workflows/daily-report.yml` → dán nội dung file đó vào.

### Bước 4 – Điền khóa bí mật
Trong repo: **Settings → Secrets and variables → Actions → New repository secret**, tạo lần lượt:

| Tên | Giá trị |
|---|---|
| `TELEGRAM_BOT_TOKEN` | token bot ở bước 1 |
| `TELEGRAM_CHAT_ID` | chat id ở bước 1 |
| `ECHOTIK_USERNAME` | username EchoTik API |
| `ECHOTIK_PASSWORD` | password EchoTik API |
| `ECHOTIK_BASE_URL` | *(không bắt buộc)* mặc định `https://open.echotik.live/api/v2` |

### Bước 5 – Chạy thử
Tab **Actions** → **Bao cao TikTok hang ngay** → **Run workflow**. Khoảng 1–5 phút sau bot sẽ gửi báo cáo.
Từ đó trở đi tool tự chạy mỗi sáng.

---

## Cách tính lượt xem tăng thêm
TikTok không cho biết lượt xem theo từng ngày, nên tool tự **chụp lại lượt xem của từng video lúc 00:05 mỗi đêm**
và lưu vào file `state/views.json` trong repo (GitHub Actions tự commit file này).
- Lượt tăng ngày hôm qua = lượt xem lúc 00:05 hôm nay − lượt xem lúc 00:05 hôm qua.
- Video đăng trong ngày thì tính từ 0.
- **Ngày đầu tiên** sau khi cài: chưa có snapshot cũ nên chỉ tính được video mới đăng. Sau 1 đêm mục "ngày" chạy đúng,
  sau 7 đêm mục "7 ngày" chạy đúng. Trong thời gian này video nào thiếu dữ liệu đầu kỳ sẽ ghi "(tính từ dd/mm)".
- Lịch chạy GitHub có thể trễ 5–30 phút, nên mốc "nửa đêm" chỉ gần đúng.

## Menu nút bấm trên Telegram (kiểm tra bot, xem dữ liệu, thêm kênh)
Làm theo `telegram-bot-worker/HUONG-DAN.md` (miễn phí, ~10 phút). Sau khi cài sẽ có các nút:
📊 Trạng thái bot · 📄 Báo cáo gần nhất · 🗂 Dữ liệu kênh · 📺 Danh sách kênh · 🔄 Chạy báo cáo ngay · 📸 Cập nhật lượt xem,
và thêm/xoá kênh bằng cách gửi link cho bot.

## Thêm / bớt kênh theo dõi
Mở file `channels.txt` trên GitHub → bấm ✏️ (Edit) → mỗi dòng 1 link kênh → **Commit changes**.
Chấp nhận các dạng: `https://www.tiktok.com/@ten_kenh`, `@ten_kenh`, `ten_kenh`, link rút gọn `vt.tiktok.com/...`.

## Đổi ngưỡng / cài đặt (`config.json`)

| Mục | Ý nghĩa | Mặc định |
|---|---|---|
| `report_day_offset` | Báo cáo ngày nào: 1 = hôm qua, 2 = hôm kia | 1 |
| `channels.day_min_views` | Ngưỡng lượt xem tăng trong ngày | 5000 |
| `channels.track_days` | Theo dõi video đăng trong bao nhiêu ngày gần nhất | 30 |
| `channels.week_min_views` | Ngưỡng lượt xem tăng trong 7 ngày | 50000 |
| `channels.source` | `auto` (yt-dlp miễn phí, lỗi thì dùng EchoTik), `ytdlp`, `echotik` | auto |
| `products.region` | Thị trường TikTok Shop | VN |
| `products.min_rank_jump` | Số hạng tăng tối thiểu | 20 |
| `products.top_n` | Xét top bao nhiêu sản phẩm của BXH | 200 |
| `products.rank_field` | 1 = xếp theo lượng bán, 2 = theo số creator bán | 1 |
| `products.max_products_in_report` | Tối đa bao nhiêu sản phẩm (0 = tất cả) | 0 |
| `products.category_keywords` | Tự tìm ngành hàng cấp 1 theo tên (để `[]` = tất cả ngành) | giày, shoes, footwear |
| `products.category_ids` | Điền thẳng mã ngành cấp 1 (ưu tiên hơn từ khoá) | [] |
| `products.category_fallback_id` | Mã dùng khi không tra được danh mục | 601352 |

Đổi giờ chạy: sửa dòng `cron` trong `.github/workflows/daily-report.yml` (giờ UTC = giờ VN − 7).
Có 2 lịch: `5 17 * * *` (00:05 VN, lưu lượt xem) và `43 0 * * *` (07:43 VN, gửi báo cáo). Đừng xoá lịch 00:05.

## Chi phí EchoTik mỗi ngày (ước tính)
- Bảng xếp hạng: `top_n / 10 × 2` lần gọi (top 200 → 40 lần)
- Video sản phẩm: `2 × số sản phẩm tăng hạng` (vd 50 sản phẩm → 100 lần). Muốn giới hạn, đặt `max_products_in_report` (vd 30).
- Kênh TikTok: 0 lần nếu yt-dlp chạy được; nếu không, 1 lần/kênh mỗi lần chụp lượt xem.

## Chạy trên máy Windows (tuỳ chọn)
```
pip install -r requirements.txt
copy .env.example .env      (rồi điền token)
python main.py --dry-run    (in ra màn hình, không gửi)
python main.py              (gửi Telegram)
```

## Cách tính "tăng hạng"
Tool lấy BXH sản phẩm theo ngày của EchoTik cho ngày D (= hôm qua) và ngày D‑1 (= hôm kia) (top `top_n`), rồi so vị trí.
Sản phẩm hôm trước nằm ngoài top được tính hạng cũ là `top_n + 1` (nên số hạng tăng thực tế còn cao hơn, hiển thị dấu `+`).

Nếu lúc chạy EchoTik chưa có BXH của hôm qua, bot sẽ báo lỗi phần sản phẩm. Khi đó bấm **Run workflow** để chạy lại muộn hơn,
hoặc đổi giờ chạy trong file workflow sang muộn hơn.
