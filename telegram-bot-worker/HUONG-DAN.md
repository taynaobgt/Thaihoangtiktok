# Menu Telegram: kiểm tra bot & dữ liệu (miễn phí, khoảng 10 phút)

GitHub Actions chỉ chạy theo lịch nên không thể trả lời tin nhắn ngay. Phần này dùng **Cloudflare Workers**
(miễn phí 100.000 lượt/ngày) làm "người trực" cho bot: bấm nút là trả lời ngay.

## Menu sau khi cài
| Nút / lệnh | Tác dụng |
|---|---|
| 📊 Trạng thái bot – `/trangthai` | Bot có hoạt động không, giờ gửi báo cáo/chụp lượt xem gần nhất, lỗi nếu có, 5 lần chạy gần nhất trên GitHub (kèm link log) |
| 📄 Báo cáo gần nhất – `/baocao` | Gửi lại **toàn bộ** báo cáo gần nhất |
| 🗂 Dữ liệu kênh – `/dulieu` | Mỗi kênh: số video đang theo dõi, số đêm đã chụp lượt xem, kênh nào lỗi |
| 📺 Danh sách kênh – `/kenh` | Các kênh đang theo dõi |
| 🔄 Chạy báo cáo ngay – `/chay` | Chạy báo cáo ngay, 2–5 phút sau có kết quả |
| 📸 Cập nhật lượt xem – `/chupview` | Chụp lượt xem ngay (dùng sau khi thêm kênh mới) |
| `/them <link>` hoặc gửi thẳng link kênh | Thêm kênh vào `channels.txt` |
| `/xoa @ten_kenh` | Xoá kênh |

Chỉ chat id của bạn (`CHAT_ID`) dùng được bot. Người khác nhắn vào sẽ bị từ chối.

## Bước 1 – Tạo GitHub token
1. GitHub → ảnh đại diện → **Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. **Repository access**: *Only select repositories* → chọn repo báo cáo.
3. **Permissions → Repository permissions**:
   - **Actions**: Read and write
   - **Contents**: Read and write
4. Đặt **Expiration** dài nhất có thể (hết hạn thì tạo lại). Bấm **Generate** rồi copy token (`github_pat_...`).

## Bước 2 – Tạo Worker trên Cloudflare
1. Đăng ký miễn phí tại https://dash.cloudflare.com → **Workers & Pages → Create → Create Worker** → đặt tên (vd `tiktok-bot`) → **Deploy**.
2. Bấm **Edit code** → xoá hết code mẫu → dán toàn bộ nội dung file `worker.js` → **Deploy**.
3. Vào **Settings → Variables and Secrets → Add**, thêm (chọn loại **Secret**):

| Tên | Giá trị |
|---|---|
| `BOT_TOKEN` | token bot Telegram (giống `TELEGRAM_BOT_TOKEN` trên GitHub) |
| `CHAT_ID` | chat id của bạn (giống `TELEGRAM_CHAT_ID`) |
| `GH_TOKEN` | token ở Bước 1 |
| `GH_REPO` | `ten-github/ten-repo`, vd `nguyenvana/tiktok-report` |
| `WEBHOOK_SECRET` | tự đặt 1 chuỗi bất kỳ, chỉ chữ/số/`_`/`-`, vd `abc123_bimat` |

   Nếu nhánh chính của repo không tên `main`, thêm `GH_BRANCH`.
4. Bấm **Deploy** lại để lưu biến.

## Bước 3 – Kết nối với Telegram (làm 1 lần)
Mở trình duyệt vào:
```
https://<ten-worker>.<ten-tai-khoan>.workers.dev/setup?key=<WEBHOOK_SECRET>
```
Thấy `"ok": true` ở cả 2 dòng là xong. Vào Telegram gõ `/menu` để hiện nút bấm.

## Lỗi thường gặp
- **Bấm nút không thấy trả lời** → mở lại link `/setup` ở Bước 3, kiểm tra `BOT_TOKEN`, `WEBHOOK_SECRET`.
- **"Bạn không có quyền"** → `CHAT_ID` sai; bot sẽ gửi kèm chat id đúng của bạn.
- **"GitHub 401/403/404"** → token sai, hết hạn, chưa cấp quyền repo, hoặc `GH_REPO` gõ sai.
- **Trạng thái báo ⚠️ quá 26 giờ** → lần chạy tự động bị lỗi, bấm link `log` để xem, hoặc bấm 🔄 để chạy lại.
