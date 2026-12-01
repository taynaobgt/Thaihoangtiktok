/**
 * Bot Telegram điều khiển "Báo cáo TikTok" – chạy miễn phí trên Cloudflare Workers.
 *
 * Biến môi trường (Cloudflare > Worker > Settings > Variables and Secrets):
 *   BOT_TOKEN       token bot Telegram (giống TELEGRAM_BOT_TOKEN trên GitHub)
 *   CHAT_ID         chat id được phép dùng bot (nhiều id cách nhau dấu phẩy)
 *   GH_TOKEN        GitHub fine-grained token (quyền Actions: RW, Contents: RW cho repo này)
 *   GH_REPO         dạng  ten-github/ten-repo
 *   WEBHOOK_SECRET  chuỗi bí mật tự đặt (chỉ chữ, số, _ và -)
 *   GH_BRANCH       (tuỳ chọn) mặc định main
 *
 * Sau khi Deploy, mở 1 lần:  https://<worker>.workers.dev/setup?key=<WEBHOOK_SECRET>
 */

const WORKFLOW = "daily-report.yml";
const BTN = {
  status: "📊 Trạng thái bot",
  report: "📄 Báo cáo gần nhất",
  data: "🗂 Dữ liệu kênh",
  run: "🔄 Chạy báo cáo ngay",
  snapshot: "📸 Cập nhật lượt xem",
  channels: "📺 Danh sách kênh",
  help: "❓ Hướng dẫn",
};
const KEYBOARD = {
  keyboard: [
    [{ text: BTN.status }, { text: BTN.report }],
    [{ text: BTN.data }, { text: BTN.channels }],
    [{ text: BTN.run }, { text: BTN.snapshot }],
    [{ text: BTN.help }],
  ],
  resize_keyboard: true,
  is_persistent: true,
};

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    if (url.pathname === "/setup") return setup(url, env);
    if (url.pathname === "/webhook" && req.method === "POST") {
      if (req.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.WEBHOOK_SECRET) {
        return new Response("forbidden", { status: 403 });
      }
      const update = await req.json();
      try {
        await handle(update, env);
      } catch (e) {
        const chat = update?.message?.chat?.id;
        if (chat) await send(env, chat, "⚠️ Lỗi: " + esc(String(e.message || e)));
      }
      return new Response("ok");
    }
    return new Response("Bot bao cao TikTok dang chay ✅");
  },
};

// ---------------------------------------------------------------- setup
async function setup(url, env) {
  if (url.searchParams.get("key") !== env.WEBHOOK_SECRET) return new Response("Sai key", { status: 403 });
  const hook = await tg(env, "setWebhook", {
    url: `${url.origin}/webhook`,
    secret_token: env.WEBHOOK_SECRET,
    allowed_updates: ["message"],
    drop_pending_updates: true,
  });
  const cmds = await tg(env, "setMyCommands", {
    commands: [
      { command: "menu", description: "Hiện menu nút bấm" },
      { command: "trangthai", description: "Bot có đang hoạt động không" },
      { command: "baocao", description: "Xem lại báo cáo gần nhất" },
      { command: "dulieu", description: "Dữ liệu đang theo dõi của từng kênh" },
      { command: "chay", description: "Chạy báo cáo ngay" },
      { command: "kenh", description: "Danh sách kênh" },
      { command: "them", description: "Thêm kênh: /them link" },
      { command: "xoa", description: "Xoá kênh: /xoa link" },
    ],
  });
  return new Response(JSON.stringify({ setWebhook: hook, setMyCommands: cmds }, null, 2),
    { headers: { "content-type": "application/json" } });
}

// ---------------------------------------------------------------- router
async function handle(update, env) {
  const msg = update.message;
  if (!msg || !msg.text) return;
  const chat = msg.chat.id;
  const allowed = String(env.CHAT_ID || "").split(",").map((s) => s.trim());
  if (!allowed.includes(String(chat))) {
    return send(env, chat, `Bạn không có quyền dùng bot này.\nChat id của bạn: <code>${chat}</code>`);
  }
  const text = msg.text.trim();
  const [cmdRaw, ...rest] = text.split(/\s+/);
  const cmd = cmdRaw.toLowerCase().replace(/@.*$/, "");
  const arg = rest.join(" ").trim();

  if (cmd === "/start" || cmd === "/menu" || text === BTN.help || cmd === "/help") return help(env, chat);
  if (cmd === "/trangthai" || text === BTN.status) return statusCmd(env, chat);
  if (cmd === "/baocao" || text === BTN.report) return reportCmd(env, chat);
  if (cmd === "/dulieu" || text === BTN.data) return dataCmd(env, chat);
  if (cmd === "/chay" || text === BTN.run) return runCmd(env, chat, "report");
  if (cmd === "/chupview" || text === BTN.snapshot) return runCmd(env, chat, "snapshot");
  if (cmd === "/kenh" || text === BTN.channels) return channelsCmd(env, chat);
  if (cmd === "/them") return editChannels(env, chat, arg, true);
  if (cmd === "/xoa") return editChannels(env, chat, arg, false);
  if (/tiktok\.com|^@[\w.\-]+$/.test(text)) return editChannels(env, chat, text, true);
  return help(env, chat);
}

async function help(env, chat) {
  return send(env, chat,
    "🤖 <b>Bot báo cáo TikTok</b>\n" +
    "Báo cáo tự gửi lúc 07:43 mỗi sáng, lượt xem được chụp lúc 00:05 mỗi đêm.\n\n" +
    `${BTN.status} – bot và các lần chạy gần nhất có ổn không\n` +
    `${BTN.report} – gửi lại toàn bộ báo cáo gần nhất\n` +
    `${BTN.data} – số video, số đêm dữ liệu của từng kênh\n` +
    `${BTN.channels} – các kênh đang theo dõi\n` +
    `${BTN.run} – chạy báo cáo ngay (2–5 phút)\n` +
    `${BTN.snapshot} – chụp lượt xem ngay\n\n` +
    "➕ Thêm kênh: gửi link kênh, hoặc <code>/them https://www.tiktok.com/@abc</code>\n" +
    "➖ Xoá kênh: <code>/xoa @abc</code>", KEYBOARD);
}

// ---------------------------------------------------------------- commands
async function statusCmd(env, chat) {
  const [st, runs] = await Promise.all([
    ghFile(env, "state/status.json").then(JSON.parse).catch(() => ({})),
    gh(env, `/actions/workflows/${WORKFLOW}/runs?per_page=6`).catch((e) => ({ error: String(e) })),
  ]);
  const now = Date.now();
  const lines = ["📊 <b>TRẠNG THÁI BOT</b>", "✅ Bot Telegram: đang hoạt động (đang trả lời bạn)"];

  const rep = st.last_report;
  if (rep) {
    const age = (now - Date.parse(rep.at)) / 3.6e6;
    lines.push(`${age < 26 && rep.telegram === "ok" && !(rep.errors || []).length ? "✅" : "⚠️"} ` +
      `Báo cáo gần nhất: ${fmtTime(rep.at)} (ngày ${fmtDate(rep.report_date)}, ${ago(age)})`);
    lines.push(`   Kênh: ${rep.channels ?? "?"} · video tăng ngày: ${rep.day_videos ?? "?"} · ` +
      `tăng 7 ngày: ${rep.week_videos ?? "?"}`);
    lines.push(`   Sản phẩm tăng hạng: ${rep.products_found ?? "?"} · ngành: ${esc(rep.category || "?")}`);
    lines.push(`   EchoTik đã gọi: ${rep.echotik_calls ?? 0} lần · gửi Telegram: ${esc(rep.telegram || "?")}`);
    for (const e of (rep.errors || []).slice(0, 8)) lines.push(`   ⚠️ ${esc(String(e).slice(0, 150))}`);
  } else lines.push("⚠️ Chưa có báo cáo nào.");

  const snap = st.last_snapshot;
  if (snap) {
    const age = (now - Date.parse(snap.at)) / 3.6e6;
    lines.push(`${age < 26 ? "✅" : "⚠️"} Chụp lượt xem gần nhất: ${fmtTime(snap.at)} (${ago(age)}) · ` +
      `${snap.videos} video / ${snap.channels} kênh` +
      ((snap.errors || []).length ? ` · ${snap.errors.length} kênh lỗi` : ""));
    const pc = snap.product_check || {};
    if (pc.checked !== undefined) {
      lines.push(`   🛍 Kiểm tra sản phẩm: ${pc.checked} video, có SP: ${pc.found}, lỗi: ${pc.errors}, còn lại: ${pc.left}` +
        (pc.region_blocked ? " · ⚠️ không thấy SP (IP ngoài VN?)" : ""));
      if (pc.first_error) lines.push(`   ⚠️ ${esc(String(pc.first_error).slice(0, 160))}`);
    }
    if (snap.proxy) lines.push(`   🌐 Proxy: ${esc(snap.proxy)}`);
  } else lines.push("⚠️ Chưa chụp lượt xem lần nào.");

  if (runs.workflow_runs) {
    lines.push("\n🛠 <b>5 lần chạy gần nhất trên GitHub</b>");
    for (const r of runs.workflow_runs.slice(0, 5)) {
      const icon = r.status !== "completed" ? "⏳" : r.conclusion === "success" ? "✅" : "❌";
      lines.push(`${icon} ${fmtTime(r.created_at)} · ${r.event === "schedule" ? "tự động" : "chạy tay"} · ` +
        `${r.status !== "completed" ? "đang chạy" : r.conclusion} · <a href="${r.html_url}">log</a>`);
    }
  } else lines.push(`⚠️ Không đọc được GitHub: ${esc(runs.error || "")}`);

  lines.push("\n⏰ Lịch: chụp lượt xem 00:05 · gửi báo cáo 07:43 (giờ VN)");
  return send(env, chat, lines.join("\n"), KEYBOARD);
}

async function reportCmd(env, chat) {
  let rep;
  try { rep = JSON.parse(await ghFile(env, "state/last_report.json")); } catch { rep = null; }
  if (!rep || !rep.messages?.length) return send(env, chat, "Chưa có báo cáo nào. Bấm " + BTN.run);
  await send(env, chat, `📄 Báo cáo gần nhất (tạo lúc ${fmtTime(rep.at)}):`);
  for (const m of rep.messages) await send(env, chat, m);
}

async function dataCmd(env, chat) {
  let st = {};
  try { st = JSON.parse(await ghFile(env, "state/status.json")); } catch { /* empty */ }
  const list = st.channels || [];
  if (!list.length) return send(env, chat, "Chưa có dữ liệu kênh. Bấm " + BTN.snapshot + " để chụp lượt xem.");
  const lines = ["🗂 <b>DỮ LIỆU ĐANG THEO DÕI</b>", "(video = số video 30 ngày gần nhất · đêm = số lần đã chụp lượt xem)"];
  list.forEach((c, i) => {
    const ok = c.videos > 0 && c.last_snap;
    lines.push(`${i + 1}. ${ok ? "✅" : "⚠️"} <a href="https://www.tiktok.com/@${c.u}">@${esc(c.u)}</a> · ` +
      `${c.videos} video · ${c.nights} đêm · mới nhất ${c.last_snap ? fmtDate(c.last_snap) : "chưa có"}`);
  });
  lines.push("\nMục \"ngày\" chính xác khi có ≥2 đêm, mục \"7 ngày\" khi có ≥8 đêm.");
  return send(env, chat, lines.join("\n"));
}

async function runCmd(env, chat, mode) {
  await gh(env, `/actions/workflows/${WORKFLOW}/dispatches`, "POST",
    { ref: env.GH_BRANCH || "main", inputs: { mode } });
  return send(env, chat, mode === "report"
    ? "🔄 Đã bắt đầu chạy báo cáo. Khoảng 2–5 phút nữa báo cáo sẽ được gửi tới đây."
    : "📸 Đã bắt đầu chụp lượt xem. Xong sau khoảng 1–3 phút, bấm " + BTN.data + " để kiểm tra.");
}

async function channelsCmd(env, chat) {
  const users = parseChannels(await ghFile(env, "channels.txt"));
  if (!users.length) return send(env, chat, "Chưa có kênh nào. Gửi link kênh để thêm.");
  return send(env, chat, `📺 <b>${users.length} kênh đang theo dõi</b>\n` +
    users.map((u, i) => `${i + 1}. <a href="https://www.tiktok.com/@${u}">@${esc(u)}</a>`).join("\n"));
}

async function editChannels(env, chat, arg, add) {
  const names = [...arg.matchAll(/@([\w.\-]+)/g)].map((m) => m[1].replace(/\.$/, ""));
  if (!names.length && arg && !/\s/.test(arg) && !arg.includes("/")) names.push(arg.replace(/^@/, ""));
  if (!names.length) return send(env, chat, `Cú pháp: <code>/${add ? "them" : "xoa"} https://www.tiktok.com/@ten_kenh</code>`);

  const meta = await gh(env, `/contents/channels.txt?ref=${env.GH_BRANCH || "main"}`);
  let text = b64decode(meta.content);
  const current = parseChannels(text).map((u) => u.toLowerCase());
  const done = [];
  for (const n of names) {
    if (add && !current.includes(n.toLowerCase())) {
      text = text.replace(/\n*$/, "\n") + `https://www.tiktok.com/@${n}\n`;
      done.push(n);
    }
    if (!add && current.includes(n.toLowerCase())) {
      const re = new RegExp(`^.*@${n.replace(/[.\-]/g, "\\$&")}(?![\\w.\\-]).*$\\n?`, "gim");
      text = text.replace(re, "");
      done.push(n);
    }
  }
  if (!done.length) return send(env, chat, add ? "Kênh đã có trong danh sách rồi." : "Không thấy kênh này trong danh sách.");
  await gh(env, "/contents/channels.txt", "PUT", {
    message: `${add ? "Them" : "Xoa"} kenh ${done.join(", ")} (tu Telegram)`,
    content: b64encode(text), sha: meta.sha, branch: env.GH_BRANCH || "main",
  });
  return send(env, chat, `${add ? "➕ Đã thêm" : "➖ Đã xoá"}: ${done.map((n) => "@" + esc(n)).join(", ")}\n` +
    (add ? "Kênh mới sẽ có lượt xem từ lần chụp tới (hoặc bấm " + BTN.snapshot + ")." : ""));
}

// ---------------------------------------------------------------- helpers
function parseChannels(text) {
  const out = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line || line.startsWith("#")) continue;
    const m = line.match(/@([\w.\-]+)/);
    const u = m ? m[1].replace(/\.$/, "") : (line.includes("/") ? null : line.replace(/^@/, ""));
    if (u && !out.some((x) => x.toLowerCase() === u.toLowerCase())) out.push(u);
  }
  return out;
}

// Chấp nhận cả "user/repo", "https://github.com/user/repo", có dấu cách hoặc .git ở cuối
function repoOf(env) {
  return String(env.GH_REPO || "").trim()
    .replace(/^https?:\/\/(www\.)?github\.com\//i, "")
    .replace(/\.git$/i, "").replace(/\/+$/, "");
}

async function gh(env, path, method = "GET", body) {
  const r = await fetch(`https://api.github.com/repos/${repoOf(env)}${path}`, {
    method,
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "tiktok-report-bot",
      ...(body ? { "Content-Type": "application/json" } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!r.ok) throw new Error(`GitHub ${r.status} (repo "${repoOf(env)}"): ${(await r.text()).slice(0, 150)}`);
  return r.status === 204 ? {} : r.json();
}

async function ghFile(env, path) {
  const r = await fetch(`https://api.github.com/repos/${repoOf(env)}/contents/${path}?ref=${env.GH_BRANCH || "main"}`, {
    headers: {
      Authorization: `Bearer ${env.GH_TOKEN}`,
      Accept: "application/vnd.github.raw+json",
      "X-GitHub-Api-Version": "2022-11-28",
      "User-Agent": "tiktok-report-bot",
    },
  });
  if (!r.ok) throw new Error(`Không đọc được ${path} (GitHub ${r.status}, repo "${repoOf(env)}")`);
  return r.text();
}

async function tg(env, method, body) {
  const r = await fetch(`https://api.telegram.org/bot${env.BOT_TOKEN}/${method}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  return r.json();
}

async function send(env, chat, text, keyboard) {
  for (let i = 0; i < text.length || i === 0; i += 4000) {
    await tg(env, "sendMessage", {
      chat_id: chat, text: text.slice(i, i + 4000), parse_mode: "HTML",
      disable_web_page_preview: true, ...(keyboard ? { reply_markup: keyboard } : {}),
    });
  }
}

const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const b64decode = (s) => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/\n/g, "")), (c) => c.charCodeAt(0)));
const b64encode = (s) => btoa(String.fromCharCode(...new TextEncoder().encode(s)));
const ago = (h) => (h < 1 ? `${Math.round(h * 60)} phút trước` : h < 48 ? `${Math.round(h)} giờ trước` : `${Math.round(h / 24)} ngày trước`);
const fmtTime = (iso) => new Date(iso).toLocaleString("vi-VN", { timeZone: "Asia/Ho_Chi_Minh", hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" });
const fmtDate = (d) => (d ? `${d.slice(8, 10)}/${d.slice(5, 7)}` : "?");
