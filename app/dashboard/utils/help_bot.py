"""
Floating help button ("Help Bot"): a small round button you can drag anywhere. It opens a short help panel.

* Quick help: the answers written below, always there.
* AI answers (utils/help_ai.py): the owner can type a question. Claude answers from a short guide of the 4 pages,
  with the team's key (ANTHROPIC_API_KEY). If the AI is missing, slow or failing, the quick-help answer is used.
* It never calls the Main Agent, n8n, the agents or the database, and it writes nothing to disk. The chat stays
  in this browser session only; the button's position is kept in the browser's localStorage.
* Hidden in the usability test (MARKETPILOT_TEST=1, port 8503), so testers are not helped or distracted.
* Turn it off anywhere with the environment variable MARKETPILOT_HELP_BOT=0.

How it works: a Streamlit component (st.components.v2) adds the script to the page once, so the button lives on
the page itself (position: fixed) and stays put across reruns. A question goes back to Python as a "trigger";
only the small help fragment reruns (not the page), asks the AI, and sends the chat back to the panel.
"""

from __future__ import annotations

import os

import streamlit as st

import settings
from utils import help_ai, i18n


def enabled() -> bool:
    if settings.test_mode():  # never during the usability test
        return False
    return os.environ.get("MARKETPILOT_HELP_BOT", "1").strip().lower() not in ("0", "false", "off", "no")


# page = which item of the side menu "Open this page" clicks (0 = Project setup ... 3 = Content approval)
TEXTS = {
    "ar": {
        "title": "مساعد MarketPilot",
        "hello": "أهلاً! اختار سؤال وبجاوبك فوراً.",
        "open_label": "افتح المساعدة",
        "close": "إغلاق",
        "back": "رجوع",
        "go": "افتح الصفحة",
        "drag": "اسحب الزر لأي مكان على الشاشة",
        "hello_ai": "أهلاً! اسألني أي سؤال عن استخدام الموقع، أو اختار سؤال جاهز.",
        "ask_ph": "اكتب سؤالك عن الموقع…",
        "send": "إرسال",
        "thinking": "لحظة، عم بجهّز الجواب…",
        "new_chat": "محادثة جديدة",
        "quick": "الأسئلة الجاهزة",
        "to_chat": "رجوع للمحادثة",
        "fallback_note": "المساعد الذكي مش متاح هلّأ، هذا جواب من الدليل السريع.",
        "error": "ما وصل جواب. جرّب كمان مرة بعد شوي.",
        "topics": [
            {"q": "إعداد المشروع", "page": 0, "a": [
                "اكتب اسم المحل ونوعه ومدينته وقنواته، واضغط «إنشاء مشروع».",
                "تحت «الاستراتيجية التسويقية» اختار هدفك وميزانيتك. الوكلاء بيستخدموها بالخطة الأسبوعية والمنشورات.",
                "بتقدر تبدّل المشروع من «المشروع الحالي» بالقائمة الجانبية، أو تعمل «مشروع جديد».",
            ]},
            {"q": "إدخال البيانات", "page": 1, "a": [
                "أضف منتجاتك مع السعر والتوفّر، وأرقامك اليومية وملاحظاتك.",
                "كل إشي بينحفظ تلقائياً.",
                "لتعديل خلية بالجدول: اضغط عليها، غيّرها، وبعدين اضغط «حفظ».",
            ]},
            {"q": "لوحة التحكم", "page": 2, "a": [
                "بتشوف المشاهدات والتفاعل ونسبة التفاعل والمتابعين للفترة اللي بتختارها.",
                "غيّر «الفترة» أو «القنوات» من فوق عشان تقارن.",
                "تحت بتلاقي حالة الوكلاء (شغّال، جاهز، غير متصل) وآخر رسائلهم.",
            ]},
            {"q": "اطلب من وكيل", "page": 3, "a": [
                "بصفحة «موافقة المحتوى» افتح «اطلب من وكيل».",
                "اختار المهمة (مثلاً الخطة الأسبوعية أو الكلمات المفتاحية) واضغط الزر.",
                "الجواب ممكن ياخذ لحد 30 ثانية. المنشورات بتنزل كبطاقات بانتظار موافقتك.",
            ]},
            {"q": "موافقة المحتوى", "page": 3, "a": [
                "كل بطاقة إلها 3 أزرار: «موافقة» أو «تعديل» أو «رفض».",
                "الرقم جنب اسم الصفحة بالقائمة هو عدد المحتوى اللي لسا بانتظارك.",
                "استخدم «البحث والفلاتر» عشان تلاقي بطاقة بسرعة.",
            ]},
            {"q": "الموقع بطيء أول مرة", "page": None, "a": [
                "أول فتح للموقع أو أول تسجيل دخول ممكن ياخذ كم ثانية. هذا طبيعي.",
                "استنى شوي، وما تعمل تحديث للصفحة أكثر من مرة.",
                "إذا ضل بطيء، سكّر الموقع وافتحه من جديد. وإذا ما تحسّن، تواصل مع الدعم.",
            ]},
            {"q": "الوكلاء «غير متصل»", "page": 3, "a": [
                "يعني الردود التلقائية واقفة مؤقتاً.",
                "بياناتك والمحتوى المحفوظ بخير، وكله ظاهر زي ما هو.",
                "بتقدر تكمّل تتصفح وتوافق على المحتوى، أو تجرّب «اطلب من وكيل» مرة ثانية بعد شوي.",
                "إذا ضلت المشكلة، تواصل مع الدعم عشان يرجّعوا الوكلاء يشتغلوا.",
            ]},
        ],
    },
    "en": {
        "title": "MarketPilot help",
        "hello": "Hi! Pick a question for a quick answer.",
        "open_label": "Open help",
        "close": "Close",
        "back": "Back",
        "go": "Open this page",
        "drag": "Drag the button anywhere on the screen",
        "hello_ai": "Hi! Ask me anything about using the website, or pick a quick question.",
        "ask_ph": "Type your question about the website…",
        "send": "Send",
        "thinking": "One moment, getting your answer…",
        "new_chat": "New chat",
        "quick": "Quick questions",
        "to_chat": "Back to the chat",
        "fallback_note": "The AI helper is not available right now. This answer is from the quick guide.",
        "error": "No answer arrived. Please try again in a moment.",
        "topics": [
            {"q": "Project setup", "page": 0, "a": [
                "Enter the shop's name, type, city and channels, then press “Create project”.",
                "Under “Marketing strategy” pick a goal and budget. The agents use it for the weekly plan and captions.",
                "Switch projects from “Active project” in the side menu, or make a “New project”.",
            ]},
            {"q": "Data input", "page": 1, "a": [
                "Add your products with price and availability, plus daily numbers and notes.",
                "Everything is saved automatically.",
                "To change a table cell: click it, change it, then press “Save”.",
            ]},
            {"q": "Dashboard", "page": 2, "a": [
                "See views, interactions, engagement rate and followers for the period you choose.",
                "Change “Period” or “Channels” at the top to compare.",
                "Further down is each agent's status (Running, Idle, Offline) and their latest messages.",
            ]},
            {"q": "Ask an agent", "page": 3, "a": [
                "On the Content approval page, open “Ask an agent”.",
                "Pick a task (for example the weekly plan or keywords) and press the button.",
                "The answer can take up to 30 seconds. Posts arrive as cards waiting for your approval.",
            ]},
            {"q": "Content approval", "page": 3, "a": [
                "Each card has 3 buttons: “Approve”, “Edit” or “Reject”.",
                "The number next to the page name in the menu is how many items still wait for you.",
                "Use “Search & filters” to find a card quickly.",
            ]},
            {"q": "Slow first load", "page": None, "a": [
                "The first visit or log-in can take a few seconds. This is normal.",
                "Wait a moment, and don't refresh the page again and again.",
                "If it stays slow, close the website and open it again. If that doesn't help, contact support.",
            ]},
            {"q": "Agents show “Offline”", "page": 3, "a": [
                "Automatic replies are paused for now.",
                "Your data and saved content are safe, and everything still shows.",
                "You can keep browsing and approving content, or try “Ask an agent” again in a little while.",
                "If it keeps happening, contact support so they can turn the agents back on.",
            ]},
        ],
    },
}

# Runs in the main page (not in the iframe), added once. window.mpHelpBot.update(cfg) redraws the texts.
_JS = r"""
(function () {
  if (window.mpHelpBot) return;
  const KEY = "mp_helpbot_pos", SIZE = 52, GAP = 16;
  const css = `
  #mp-helpbot-btn{position:fixed;z-index:999990;width:${SIZE}px;height:${SIZE}px;border-radius:50%;border:2px solid #C6F36B;
    background:#0F5C52;color:#fff;cursor:grab;touch-action:none;user-select:none;display:flex;align-items:center;
    justify-content:center;box-shadow:0 6px 18px -6px rgba(15,42,39,.45);transition:box-shadow .15s,transform .15s;padding:0}
  #mp-helpbot-btn:hover{transform:scale(1.06);box-shadow:0 8px 22px -6px rgba(15,42,39,.55)}
  #mp-helpbot-btn:focus-visible{outline:3px solid #0369A1;outline-offset:3px}
  #mp-helpbot-btn.dragging{cursor:grabbing;transform:scale(1.1);transition:none}
  #mp-helpbot-btn svg{width:26px;height:26px;pointer-events:none}
  #mp-helpbot-panel{position:fixed;z-index:999991;width:340px;max-width:calc(100vw - 24px);max-height:min(540px,calc(100vh - 24px));
    display:none;flex-direction:column;background:#fff;color:#0F2A27;border:1px solid #DCE5E1;border-radius:16px;
    box-shadow:0 18px 40px -16px rgba(15,42,39,.35);font-family:Cairo,"Source Sans Pro",sans-serif;font-size:14px;overflow:hidden}
  #mp-helpbot-panel.open{display:flex}
  #mp-helpbot-panel .hb-head{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:10px 14px;
    background:#0B3B36;color:#fff;font-weight:700}
  #mp-helpbot-panel .hb-x{background:none;border:0;color:#fff;font-size:20px;line-height:1;cursor:pointer;padding:4px 6px;border-radius:8px}
  #mp-helpbot-panel .hb-x:hover,#mp-helpbot-panel .hb-x:focus-visible{background:rgba(255,255,255,.15);outline:none}
  #mp-helpbot-panel .hb-body{padding:12px 14px;overflow-y:auto}
  #mp-helpbot-panel .hb-hello{margin:0 0 10px;color:#3F5450}
  #mp-helpbot-panel .hb-q{display:block;width:100%;text-align:start;margin:0 0 6px;padding:9px 12px;border:1px solid #DCE5E1;
    border-radius:12px;background:#F7FAF8;color:#0F2A27;font:inherit;font-weight:600;cursor:pointer}
  #mp-helpbot-panel .hb-q:hover,#mp-helpbot-panel .hb-q:focus-visible{border-color:#0F5C52;background:#E2F0EB;outline:none}
  #mp-helpbot-panel h4{margin:0 0 8px;font-size:15px;color:#0F5C52}
  #mp-helpbot-panel ol{margin:0 0 12px;padding-inline-start:20px;line-height:1.7}
  #mp-helpbot-panel .hb-row{display:flex;gap:8px;flex-wrap:wrap}
  #mp-helpbot-panel .hb-btn{padding:7px 14px;border-radius:999px;border:1px solid #0F5C52;background:#fff;color:#0F5C52;
    font:inherit;font-weight:600;cursor:pointer}
  #mp-helpbot-panel .hb-btn.main{background:#0F5C52;color:#fff}
  #mp-helpbot-panel .hb-btn:focus-visible{outline:3px solid #0369A1;outline-offset:2px}
  #mp-helpbot-panel .hb-hint{margin:10px 0 0;font-size:12px;color:#5E716D}
  #mp-helpbot-panel .hb-msgs{display:flex;flex-direction:column;gap:8px;margin:0 0 10px}
  #mp-helpbot-panel .hb-m{max-width:88%;padding:8px 11px;border-radius:14px;line-height:1.65;white-space:pre-wrap;overflow-wrap:anywhere}
  #mp-helpbot-panel .hb-m.user{align-self:flex-end;background:#0F5C52;color:#fff;border-end-end-radius:4px}
  #mp-helpbot-panel .hb-m.bot{align-self:flex-start;background:#F1F6F3;color:#0F2A27;border:1px solid #DCE5E1;border-end-start-radius:4px}
  #mp-helpbot-panel .hb-m .hb-btn{margin-top:8px;padding:4px 12px;font-size:13px;white-space:normal}
  #mp-helpbot-panel .hb-typing{color:#5E716D;font-style:italic}
  #mp-helpbot-panel .hb-note{margin-top:6px;font-size:12px;color:#5E716D;white-space:normal}
  #mp-helpbot-panel .hb-link{background:none;border:0;padding:4px 2px;color:#0F5C52;font:inherit;font-size:13px;font-weight:600;
    text-decoration:underline;cursor:pointer}
  #mp-helpbot-panel .hb-link:focus-visible{outline:3px solid #0369A1;outline-offset:2px;border-radius:4px}
  #mp-helpbot-panel .hb-foot{display:flex;gap:6px;padding:10px 12px;border-top:1px solid #DCE5E1;background:#fff;margin:0}
  #mp-helpbot-panel .hb-in{flex:1;min-width:0;padding:9px 12px;border:1px solid #C9D6D1;border-radius:999px;font:inherit;
    color:#0F2A27;background:#fff}
  #mp-helpbot-panel .hb-in:focus{outline:none;border-color:#0F5C52;box-shadow:0 0 0 3px rgba(15,92,82,.18)}
  #mp-helpbot-panel .hb-in:disabled,#mp-helpbot-panel .hb-btn:disabled{opacity:.55;cursor:default}`;
  const style = document.createElement("style"); style.id = "mp-helpbot-css"; style.textContent = css;
  document.head.appendChild(style);

  const btn = document.createElement("button");
  btn.id = "mp-helpbot-btn"; btn.type = "button";
  btn.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9.5"/><path d="M9.3 9.2a2.8 2.8 0 0 1 5.4 1c0 1.9-2.7 2.5-2.7 4"/><circle cx="12" cy="17.3" r=".6" fill="currentColor"/></svg>';
  const panel = document.createElement("div");
  panel.id = "mp-helpbot-panel"; panel.setAttribute("role", "dialog");
  document.body.append(btn, panel);

  let cfg = null, topic = null, pos = null, moved_by_user = false;
  let askFn = null, pending = null, showTopics = false, failed = false, guard = 0;  // pending = {id, q} while waiting

  const bounds = () => ({ maxX: window.innerWidth - SIZE - GAP, maxY: window.innerHeight - SIZE - GAP });
  const corner = () => { const b = bounds(); return { x: Math.max(GAP, b.maxX), y: Math.max(GAP, b.maxY) }; };
  const inside = (p) => { const b = bounds(); return p && p.x >= GAP && p.y >= GAP && p.x <= b.maxX && p.y <= b.maxY; };
  const clamp = (p) => { const b = bounds(); return { x: Math.min(Math.max(p.x, GAP), Math.max(GAP, b.maxX)),
                                                    y: Math.min(Math.max(p.y, GAP), Math.max(GAP, b.maxY)) }; };
  function place(p) { pos = p; btn.style.left = p.x + "px"; btn.style.top = p.y + "px"; if (panel.classList.contains("open")) placePanel(); }
  function save() { moved_by_user = true; try { localStorage.setItem(KEY, JSON.stringify(pos)); } catch (e) {} }
  function load() {
    let p = null;
    try { p = JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) {}
    // a saved spot that does not fit this (smaller) window -> back to the safe corner
    if (!inside(p)) { p = corner(); try { localStorage.removeItem(KEY); } catch (e) {} } else moved_by_user = true;
    place(p);
  }

  function placePanel() {  // next to the button, always fully on screen
    const w = panel.offsetWidth, h = panel.offsetHeight, vw = window.innerWidth, vh = window.innerHeight;
    const above = pos.y - h - 10 >= 12, below = pos.y + SIZE + 10 + h <= vh - 12;
    let x, y;
    if (above || below) {  // above or below the button
      y = above ? pos.y - h - 10 : pos.y + SIZE + 10;
      x = pos.x + SIZE - w; if (x < 12) x = pos.x;
    } else {               // no room: beside it
      y = pos.y + SIZE - h;
      x = pos.x - w - 10 >= 12 ? pos.x - w - 10 : pos.x + SIZE + 10;
    }
    x = Math.min(Math.max(x, 12), vw - w - 12); y = Math.min(Math.max(y, 12), vh - h - 12);
    panel.style.left = Math.max(12, x) + "px"; panel.style.top = Math.max(12, y) + "px";
  }

  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const canGo = (p) => Number.isInteger(p) && !!navLinks()[p];
  const goBtn = (p, cls) => canGo(p) ? `<button type="button" class="${cls}" data-go="${p}">${esc(cfg.go)}</button>` : "";
  function msgHtml(m) {
    if (m.role === "user") return `<div class="hb-m user">${esc(m.text)}</div>`;
    return `<div class="hb-m bot">${esc(m.text)}${canGo(m.page) ? `<div>${goBtn(m.page, "hb-btn")}</div>` : ""}` +
      (m.fallback ? `<div class="hb-note">${esc(cfg.fallback_note)}</div>` : "") + `</div>`;
  }
  function draw() {
    if (!cfg) return;
    const oldIn = panel.querySelector(".hb-in"), typed = oldIn ? oldIn.value : "", focused = oldIn && document.activeElement === oldIn;
    panel.dir = cfg.rtl ? "rtl" : "ltr"; panel.lang = cfg.lang;
    btn.title = cfg.open_label + " · " + cfg.drag; btn.setAttribute("aria-label", cfg.open_label);
    panel.setAttribute("aria-label", cfg.title);
    const chat = cfg.ai ? (cfg.chat || []) : [];
    const chatView = topic === null && cfg.ai && (pending || failed || (chat.length && !showTopics));
    let body;
    if (topic !== null) {
      const t = cfg.topics[topic];
      body = `<h4>${esc(t.q)}</h4><ol>${t.a.map((x) => `<li>${esc(x)}</li>`).join("")}</ol><div class="hb-row">` +
        goBtn(t.page, "hb-btn main") + `<button type="button" class="hb-btn" data-back="1">${esc(cfg.back)}</button></div>`;
    } else if (chatView) {
      body = `<div class="hb-msgs" aria-live="polite">${chat.map(msgHtml).join("")}` +
        (pending ? `<div class="hb-m user">${esc(pending.q)}</div><div class="hb-m bot hb-typing">${esc(cfg.thinking)}</div>` : "") +
        (failed ? `<div class="hb-m bot">${esc(cfg.error)}</div>` : "") + `</div>` +
        `<div class="hb-row"><button type="button" class="hb-link" data-quick="1">${esc(cfg.quick)}</button>` +
        (chat.length && !pending ? `<button type="button" class="hb-link" data-new="1">${esc(cfg.new_chat)}</button>` : "") + `</div>`;
    } else {
      body = `<p class="hb-hello">${esc(cfg.ai ? cfg.hello_ai : cfg.hello)}</p>` +
        cfg.topics.map((t, i) => `<button type="button" class="hb-q" data-i="${i}">${esc(t.q)}</button>`).join("") +
        (cfg.ai && chat.length ? `<button type="button" class="hb-link" data-chat="1">${esc(cfg.to_chat)}</button>` : "") +
        `<p class="hb-hint">${esc(cfg.drag)}</p>`;
    }
    const foot = cfg.ai ? `<form class="hb-foot" autocomplete="off"><input class="hb-in" type="text" maxlength="400" ` +
      `placeholder="${esc(cfg.ask_ph)}" aria-label="${esc(cfg.ask_ph)}"${pending ? " disabled" : ""}>` +
      `<button type="submit" class="hb-btn main"${pending ? " disabled" : ""}>${esc(cfg.send)}</button></form>` : "";
    panel.innerHTML = `<div class="hb-head"><span>${esc(cfg.title)}</span>` +
      `<button type="button" class="hb-x" data-close="1" aria-label="${esc(cfg.close)}">×</button></div>` +
      `<div class="hb-body">${body}</div>${foot}`;
    const inp = panel.querySelector(".hb-in");
    if (inp) { inp.value = typed; if (focused) inp.focus(); }
    if (chatView) { const b = panel.querySelector(".hb-body"); b.scrollTop = b.scrollHeight; }
    if (panel.classList.contains("open")) placePanel();
  }
  function ask(q) {
    q = q.trim().slice(0, 400);
    if (!q || pending || !askFn) return;
    pending = { id: Date.now().toString(36) + Math.random().toString(36).slice(2, 7), q };
    failed = false; showTopics = false; topic = null;
    askFn({ id: pending.id, q });
    const inp = panel.querySelector(".hb-in"); if (inp) inp.value = "";
    draw();
    clearTimeout(guard);
    guard = setTimeout(() => { if (pending) { pending = null; failed = true; draw(); } }, 40000);  // never stuck
  }
  // the 4 pages of the side menu, in order (clicking one changes page without reloading or logging out)
  const navLinks = () => Array.from(document.querySelectorAll('[data-testid="stSidebarNav"] a, [data-testid="stSidebarNavLink"]'))
    .filter((a, i, all) => all.indexOf(a) === i && a.tagName === "A");

  function openPanel(open) {
    panel.classList.toggle("open", open); btn.setAttribute("aria-expanded", String(open));
    if (open) { draw(); placePanel(); const f = panel.querySelector(".hb-in:not(:disabled)") || panel.querySelector(".hb-q, .hb-btn"); if (f) f.focus(); }
  }
  panel.addEventListener("click", (e) => {
    const el = e.target.closest("button"); if (!el) return;
    if (el.dataset.close) { openPanel(false); btn.focus(); }
    else if (el.dataset.back) { topic = null; draw(); }
    else if (el.dataset.i !== undefined) { topic = +el.dataset.i; draw(); }
    else if (el.dataset.go !== undefined) { const a = navLinks()[+el.dataset.go]; if (a) { a.click(); openPanel(false); } }
    else if (el.dataset.quick) { showTopics = true; failed = false; draw(); }
    else if (el.dataset.chat) { showTopics = false; draw(); }
    else if (el.dataset.new && askFn && !pending) { askFn({ id: Date.now().toString(36), clear: true }); showTopics = false; failed = false; }
  });
  panel.addEventListener("submit", (e) => { e.preventDefault(); const inp = panel.querySelector(".hb-in"); if (inp) ask(inp.value); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && panel.classList.contains("open")) { openPanel(false); btn.focus(); } });

  // drag (mouse, pen and touch). A short press without moving = open / close.
  let start = null, moved = false;
  btn.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    start = { px: e.clientX, py: e.clientY, x: pos.x, y: pos.y }; moved = false;
    btn.setPointerCapture(e.pointerId);
  });
  btn.addEventListener("pointermove", (e) => {
    if (!start) return;
    const dx = e.clientX - start.px, dy = e.clientY - start.py;
    if (!moved && Math.hypot(dx, dy) < 5) return;
    moved = true; btn.classList.add("dragging");
    place(clamp({ x: start.x + dx, y: start.y + dy }));
  });
  const end = (e) => {
    if (!start) return;
    btn.classList.remove("dragging");
    if (moved) save(); else openPanel(!panel.classList.contains("open"));
    start = null;
  };
  btn.addEventListener("pointerup", end);
  btn.addEventListener("pointercancel", () => { start = null; btn.classList.remove("dragging"); });
  btn.addEventListener("keydown", (e) => {  // keyboard: Enter/Space open; arrows move it
    const step = e.shiftKey ? 40 : 10, d = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] }[e.key];
    if (d) { e.preventDefault(); place(clamp({ x: pos.x + d[0], y: pos.y + d[1] })); save(); }
  });
  btn.addEventListener("click", (e) => { if (e.detail === 0) openPanel(!panel.classList.contains("open")); }); // keyboard click only
  // never moved: stay in the corner. Moved: stay where it was, pulled back inside if the window got smaller
  window.addEventListener("resize", () => place(moved_by_user ? clamp(pos) : corner()));

  load();
  window.mpHelpBot = {
    update(c) {
      let answered = false;
      if (pending && (c.chat || []).some((m) => m.id === pending.id)) { pending = null; clearTimeout(guard); answered = true; }
      cfg = c; draw();
      if (answered && panel.classList.contains("open")) { const i = panel.querySelector(".hb-in"); if (i) i.focus(); }  // ready for the next question
    },
    setAsk(fn) { askFn = fn; },
    remove() { btn.remove(); panel.remove(); style.remove(); delete window.mpHelpBot; },
  };
})();
"""

# Runs every time Python sends new data: adds the script once, then passes the texts and the chat.
_MOUNT = r"""
const boot = () => { %s };
export default function (component) {
  const cfg = component.data || {};
  if (window.mpHelpBot && !window.mpHelpBot.setAsk) window.mpHelpBot.remove();  // an older copy of the button
  if (cfg.remove) { if (window.mpHelpBot) window.mpHelpBot.remove(); return; }
  try {
    boot();
    window.mpHelpBot.setAsk((value) => component.setTriggerValue("ask", value));
    window.mpHelpBot.update(cfg);
  } catch (e) { console.warn("Help bot not shown:", e); }
}
""" % _JS

_COMPONENT = st.components.v2.component("mp_helpbot", js=_MOUNT)
_HIDE_HOST = "<style>.st-key-mp_helpbot_host{position:absolute;width:0;height:0;overflow:hidden;margin:0;padding:0}</style>"
CHAT, LAST_ASK, ASKS = "_mp_help_chat", "_mp_help_last_ask", "_mp_help_asks"  # session only, never saved
_PAGE_NAMES = {"store_setup": "Project setup", "data_input": "Data input", "dashboard": "Dashboard",
               "content_approval": "Content approval"}


def _handle(ask, lang: str, current: str) -> bool:
    """A question (or "new chat") from the panel. Returns True when the chat changed."""
    if not isinstance(ask, dict) or not ask.get("id") or ask.get("id") == st.session_state.get(LAST_ASK):
        return False
    st.session_state[LAST_ASK] = ask["id"]
    chat = st.session_state.setdefault(CHAT, [])
    if ask.get("clear"):
        chat.clear()
        return True
    question = str(ask.get("q", "")).strip()[:help_ai.MAX_QUESTION]
    if not question:
        return False
    asks = st.session_state.get(ASKS, 0)
    reply = help_ai.answer(question, chat, TEXTS[lang]["topics"], lang, _PAGE_NAMES.get(current, ""), asks)
    st.session_state[ASKS] = asks + (reply["source"] == "ai")
    chat.append({"role": "user", "text": question, "id": ask["id"]})
    chat.append({"role": "bot", "text": reply["text"], "page": reply["page"], "fallback": reply["fallback"],
                 "id": ask["id"]})
    del chat[:-20]  # keep it light: the last 10 questions
    return True


@st.fragment
def _panel(lang: str, current: str) -> None:
    st.markdown(_HIDE_HOST, unsafe_allow_html=True)
    cfg = {"lang": lang, "rtl": lang == "ar", **TEXTS[lang], "ai": help_ai.available(),
           "chat": st.session_state.get(CHAT, [])}
    result = _COMPONENT(key="mp_helpbot", data=cfg, on_ask_change=lambda: None, height=0)
    if _handle(getattr(result, "ask", None), lang, current):
        st.rerun(scope="fragment")  # only the help panel redraws, with the answer


def render(current: str = "") -> None:
    """Show the floating help button (call once per run, after login). current = the page's url path, so the AI
    knows where the owner is. Does nothing when it is turned off."""
    if not enabled():
        return
    lang = i18n.lang() if i18n.lang() in TEXTS else "en"
    with st.container(key="mp_helpbot_host"):
        _panel(lang, current)


def remove() -> None:
    """Take the button off the page (the login screen), since it stays on the page between reruns."""
    if enabled():
        with st.container(key="mp_helpbot_host"):
            st.markdown(_HIDE_HOST, unsafe_allow_html=True)
            _COMPONENT(key="mp_helpbot", data={"remove": True}, height=0)
