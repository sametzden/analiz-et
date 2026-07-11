/* ═══════════════════════════════════════════════════════════════
   Analiz-Et | app.js — Chat, SSE, Stock Widget, Chart, Upload
   ═══════════════════════════════════════════════════════════════ */

"use strict";

// ── State ─────────────────────────────────────────────────────────────────────
const STORAGE_KEY = "analiz-et-chat-v1";

const state = {
  isLoading:     false,
  currentTicker: null,
  chartInstance: null,
  candleSeries:  null,
  volumeSeries:  null,
  currentPeriod: "1y",
  chatHistory:   [],   // { role:'user'|'ai', content, time }
};

// ── localStorage Helpers ─────────────────────────────────────────────────────
function saveChatToStorage() {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify(state.chatHistory)); }
  catch (_) {}
}

function loadChatFromStorage() {
  try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]"); }
  catch (_) { return []; }
}

function clearChatStorage() {
  state.chatHistory = [];
  try { localStorage.removeItem(STORAGE_KEY); } catch (_) {}
}

// ── DOM Refs ──────────────────────────────────────────────────────────────────
const $  = id => document.getElementById(id);
const $m = () => $("messages");

const els = {
  messages:      $("messages"),
  userInput:     $("userInput"),
  sendBtn:       $("sendBtn"),
  statusDot:     $("statusDot"),
  statusText:    $("statusText"),
  tickerInput:   $("tickerInput"),
  searchBtn:     $("searchBtn"),
  stockWidget:   $("stockWidget"),
  chartSection:  $("chartSection"),
  chartCanvas:   $("chartCanvas"),
  volumeCanvas:  $("volumeCanvas"),
  chartLoading:  $("chartLoading"),
  chartTitle:    $("chartTitle"),
  chartBtn:      $("chartBtn"),
  closeChartBtn: $("closeChartBtn"),
  uploadZone:    $("uploadZone"),
  fileInput:     $("fileInput"),
  uploadStatus:  $("uploadStatus"),
  uploadContent: $("uploadContent"),
};

// ── Marked.js config ──────────────────────────────────────────────────────────
if (typeof marked !== "undefined") {
  marked.setOptions({ breaks: true, gfm: true });
}

// ── Utilities ─────────────────────────────────────────────────────────────────
const sleep = ms => new Promise(r => setTimeout(r, ms));

function scrollToBottom(smooth = true) {
  els.messages.scrollTo({
    top:      els.messages.scrollHeight,
    behavior: smooth ? "smooth" : "instant",
  });
}

function fmtNumber(n) {
  if (!n && n !== 0) return "—";
  if (n >= 1e9)  return (n / 1e9).toFixed(2) + "B";
  if (n >= 1e6)  return (n / 1e6).toFixed(2) + "M";
  if (n >= 1e3)  return (n / 1e3).toFixed(1) + "K";
  return n.toLocaleString("tr-TR");
}

function now() {
  return new Date().toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
}

function extractSources(text) {
  const rx = /kayna[kl](?:lar)?[\s:·]+([^\n]+)/gi;
  const sources = [];
  let m;
  while ((m = rx.exec(text)) !== null) {
    m[1].split(/[,;|]/).forEach(s => {
      const clean = s.trim().replace(/[*_`]/g, "");
      if (clean && clean.length < 60) sources.push(clean);
    });
  }
  return [...new Set(sources)];
}

function renderSources(sources) {
  if (!sources.length) return "";
  return `<div class="sources">
    <span class="sources-label">📎 KAYNAKLAR</span>
    ${sources.map(s => `<span class="source-badge">📄 ${s}</span>`).join("")}
  </div>`;
}

// ── Health Check ──────────────────────────────────────────────────────────────
async function checkHealth() {
  els.statusDot.className = "status-dot loading";
  els.statusText.textContent = "Bağlanıyor...";
  try {
    const r = await fetch("/api/health");
    const d = await r.json();
    if (d.status === "ok") {
      if (d.ready) {
        els.statusDot.className = "status-dot ready";
        els.statusText.textContent = "Hazır";
      } else {
        els.statusDot.className = "status-dot loading";
        els.statusText.textContent = "Yükleniyor...";
        setTimeout(checkHealth, 3000);
      }
    }
  } catch {
    els.statusDot.className = "status-dot error";
    els.statusText.textContent = "Bağlantı Hatası";
    setTimeout(checkHealth, 5000);
  }
}

// ── Chat Messages ─────────────────────────────────────────────────────────────
function createUserBubble(text, ts) {
  const div = document.createElement("div");
  div.className = "message user";
  div.innerHTML = `
    <div class="message-meta">
      <div class="avatar">S</div>
      <span>${ts || now()}</span>
    </div>
    <div class="bubble">${text.replace(/</g,"&lt;").replace(/>/g,"&gt;")}</div>
  `;
  return div;
}

function createTypingIndicator() {
  const div = document.createElement("div");
  div.className = "message ai";
  div.id = "typingIndicator";
  div.innerHTML = `
    <div class="message-meta">
      <div class="avatar">AI</div>
      <span>Analiz ediliyor...</span>
    </div>
    <div class="typing-indicator">
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
      <div class="typing-dot"></div>
    </div>
  `;
  return div;
}

function createStatusStream() {
  const wrap = document.createElement("div");
  wrap.className = "message ai";
  wrap.id = "statusStream";
  wrap.innerHTML = `
    <div class="message-meta">
      <div class="avatar">AI</div>
      <span>Araçlar kullanılıyor...</span>
    </div>
    <div class="status-stream" id="statusStreamInner"></div>
  `;
  return wrap;
}

function addStatusPill(text) {
  let stream = $("statusStream");
  if (!stream) {
    const typing = $("typingIndicator");
    stream = createStatusStream();
    if (typing) {
      typing.replaceWith(stream);
    } else {
      els.messages.appendChild(stream);
    }
  }
  const inner = $("statusStreamInner");
  const pill = document.createElement("div");
  pill.className = "status-pill";
  pill.id = `pill-${Date.now()}`;
  pill.innerHTML = `<div class="pill-spinner"></div><span>${text}</span>`;
  inner.appendChild(pill);
  scrollToBottom();
  return pill;
}

function completePill(pill) {
  if (!pill) return;
  pill.classList.add("done");
  pill.querySelector("span").textContent =
    pill.querySelector("span").textContent.replace("...", " ✓");
}

function createAIBubble(markdownText, ts) {
  // ── Tip güvenliği: list-of-dicts gelirse text alanını çıkar ──
  if (Array.isArray(markdownText)) {
    markdownText = markdownText
      .map(item => (typeof item === "object" && item !== null)
        ? (item.text || item.output || item.content || "")
        : String(item))
      .filter(Boolean)
      .join("\n");
  } else if (typeof markdownText !== "string") {
    markdownText = String(markdownText ?? "");
  }

  // ── Literal \n karakterlerini gerçek satır sonuna çevir ──
  // (bazı LLM çıktılarında \n escape edilmiş olarak gelebilir)
  if (markdownText.includes("\\n")) {
    markdownText = markdownText.replace(/\\n/g, "\n");
  }

  const sources = extractSources(markdownText);
  const html = typeof marked !== "undefined"
    ? marked.parse(markdownText)
    : markdownText.replace(/\n/g, "<br>");

  const div = document.createElement("div");
  div.className = "message ai";
  div.innerHTML = `
    <div class="message-meta">
      <div class="avatar">AI</div>
      <span>${ts || now()} · Analiz tamamlandı</span>
    </div>
    <div class="bubble">
      ${html}
      ${renderSources(sources)}
    </div>
  `;
  return div;
}

function createErrorBubble(msg) {
  const div = document.createElement("div");
  div.className = "message ai";
  div.innerHTML = `
    <div class="message-meta">
      <div class="avatar">AI</div>
      <span>${now()}</span>
    </div>
    <div class="error-bubble">⚠️ ${msg.replace(/</g,"&lt;")}</div>
  `;
  return div;
}

// ── Chat — Send Message (SSE) ─────────────────────────────────────────────────
async function sendMessage(text) {
  if (!text.trim() || state.isLoading) return;

  state.isLoading = true;
  els.sendBtn.disabled = true;
  els.userInput.disabled = true;

  // Remove welcome card if present
  const welcome = els.messages.querySelector(".welcome-card");
  if (welcome) welcome.remove();

  // Add user bubble + persist
  const userTs = now();
  els.messages.appendChild(createUserBubble(text, userTs));
  state.chatHistory.push({ role: "user", content: text, time: userTs });
  saveChatToStorage();

  // Add typing indicator
  const typing = createTypingIndicator();
  els.messages.appendChild(typing);
  scrollToBottom();

  let activePill = null;

  try {
    const resp = await fetch("/api/chat", {
      method:  "POST",
      headers: { "Content-Type": "application/json" },
      body:    JSON.stringify({ message: text }),
    });

    const reader    = resp.body.getReader();
    const decoder   = new TextDecoder();
    let   buffer    = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop(); // keep incomplete line

      for (const line of lines) {
        if (!line.startsWith("data: ")) continue;
        const raw = line.slice(6).trim();
        if (!raw) continue;

        let event;
        try { event = JSON.parse(raw); } catch { continue; }

        switch (event.type) {
          case "status":
            // Complete previous pill
            completePill(activePill);
            // Remove old typing indicator
            const typing2 = $("typingIndicator");
            if (typing2) typing2.remove();
            // Add new status pill
            activePill = addStatusPill(event.text);
            break;

          case "tool_end":
            completePill(activePill);
            activePill = null;
            break;

          case "answer": {
            // Remove status stream / typing indicator
            completePill(activePill);
            const stream = $("statusStream");
            if (stream) stream.remove();
            const typing3 = $("typingIndicator");
            if (typing3) typing3.remove();

            // createAIBubble handles all type-safety + \n unescaping internally
            const aiTs = now();
            const bubble = createAIBubble(event.content, aiTs);
            bubble.style.opacity = "0";
            bubble.style.transform = "translateY(12px)";
            els.messages.appendChild(bubble);

            // Persist AI response (store raw content for accurate restore)
            const rawContent = Array.isArray(event.content)
              ? event.content.map(i => (typeof i === "object" ? (i.text || "") : String(i))).join("\n")
              : String(event.content ?? "");
            state.chatHistory.push({ role: "ai", content: rawContent, time: aiTs });
            saveChatToStorage();

            // Animate in
            requestAnimationFrame(() => {
              bubble.style.transition = "opacity 0.4s ease, transform 0.4s ease";
              bubble.style.opacity    = "1";
              bubble.style.transform  = "translateY(0)";
            });
            scrollToBottom();
            break;
          }

          case "error": {
            const stream = $("statusStream");
            if (stream) stream.remove();
            const typing4 = $("typingIndicator");
            if (typing4) typing4.remove();
            els.messages.appendChild(createErrorBubble(event.content));
            scrollToBottom();
            break;
          }

          case "done":
            break;
        }
      }
    }
  } catch (err) {
    const typing5 = $("typingIndicator");
    if (typing5) typing5.remove();
    const stream = $("statusStream");
    if (stream) stream.remove();
    els.messages.appendChild(createErrorBubble("Bağlantı hatası: " + err.message));
    scrollToBottom();
  } finally {
    state.isLoading    = false;
    els.sendBtn.disabled  = false;
    els.userInput.disabled = false;
    els.userInput.value   = "";
    els.userInput.style.height = "auto";
    els.userInput.focus();
  }
}

// ── Stock Widget ──────────────────────────────────────────────────────────────
async function loadStockInfo(ticker) {
  ticker = ticker.trim().toUpperCase();
  if (!ticker) return;

  if (!ticker.includes(".") && ticker.length <= 6) {
    ticker = ticker + ".IS"; // Default to BIST
  }

  state.currentTicker = ticker;
  els.stockWidget.style.display = "block";

  // Show skeleton
  [
    "wTicker","wCompany","wPrice","wChange",
    "wPE","wMCap","wHigh","wLow","wVolume","wSector"
  ].forEach(id => { $(id).textContent = "—"; });
  $("wTicker").textContent = ticker;

  try {
    const r = await fetch(`/api/stock/${encodeURIComponent(ticker)}`);
    const d = await r.json();

    if (d.error) {
      $("wCompany").textContent = d.error;
      return;
    }

    $("wTicker").textContent  = d.ticker;
    $("wCompany").textContent = d.company || "—";
    $("wPrice").textContent   = d.price
      ? `${d.price.toFixed(2)} ${d.currency}`
      : "—";

    const chg    = d.day_change || 0;
    const chgPct = d.day_change_pct || 0;
    const sign   = chg >= 0 ? "+" : "";
    $("wChange").textContent  = `${sign}${chg.toFixed(2)} (${sign}${chgPct.toFixed(2)}%)`;
    $("wChange").className    = `stock-change ${chg >= 0 ? "positive" : "negative"}`;

    $("wPE").textContent      = d.pe_ratio ? `${d.pe_ratio}x` : "—";
    $("wMCap").textContent    = d.market_cap || "—";
    $("wHigh").textContent    = d.week52_high ? d.week52_high.toFixed(2) : "—";
    $("wLow").textContent     = d.week52_low  ? d.week52_low.toFixed(2)  : "—";
    $("wVolume").textContent  = fmtNumber(d.volume);
    $("wSector").textContent  = d.sector || "—";

  } catch (err) {
    $("wCompany").textContent = "Veri alınamadı: " + err.message;
  }
}

// ── Candlestick Chart ─────────────────────────────────────────────────────────
async function loadChart(ticker, period) {
  period = period || state.currentPeriod;
  state.currentPeriod = period;

  if (!ticker) ticker = state.currentTicker;
  if (!ticker) return;

  // Update UI
  els.chartSection.style.display = "block";
  els.chartLoading.style.display = "flex";
  els.chartCanvas.style.display  = "none";
  els.volumeCanvas.style.display = "none";
  $("chartTitle").textContent    = `${ticker} · ${period.toUpperCase()}`;

  // Update active period button
  document.querySelectorAll(".period-btn").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.period === period);
  });

  try {
    const r = await fetch(`/api/chart/${encodeURIComponent(ticker)}?period=${period}`);
    const d = await r.json();

    if (d.error) {
      els.chartLoading.innerHTML = `<span style="color:var(--red)">⚠️ ${d.error}</span>`;
      return;
    }

    // Destroy existing chart
    if (state.chartInstance) {
      state.chartInstance.remove();
      state.chartInstance = null;
    }

    // Show canvas
    els.chartLoading.style.display = "none";
    els.chartCanvas.style.display  = "block";
    els.volumeCanvas.style.display = "block";

    const chartOpts = {
      width:  els.chartCanvas.clientWidth || 320,
      height: 220,
      layout: {
        background: { color: "transparent" },
        textColor:  "#94a3b8",
        fontSize:   11,
        fontFamily: "'JetBrains Mono', monospace",
      },
      grid: {
        vertLines: { color: "rgba(255,255,255,0.04)" },
        horzLines: { color: "rgba(255,255,255,0.04)" },
      },
      crosshair: { mode: LightweightCharts.CrosshairMode.Normal },
      rightPriceScale: {
        borderColor: "rgba(255,255,255,0.08)",
        textColor:   "#94a3b8",
      },
      timeScale: {
        borderColor: "rgba(255,255,255,0.08)",
        timeVisible: true,
        secondsVisible: false,
      },
      handleScroll: { mouseWheel: true },
      handleScale:  { mouseWheel: true },
    };

    const chart = LightweightCharts.createChart(els.chartCanvas, chartOpts);
    state.chartInstance = chart;

    // Candlestick series
    const candle = chart.addCandlestickSeries({
      upColor:          "#10b981",
      downColor:        "#ef4444",
      borderUpColor:    "#10b981",
      borderDownColor:  "#ef4444",
      wickUpColor:      "#10b981",
      wickDownColor:    "#ef4444",
    });

    // Volume chart (separate small chart)
    const volChartOpts = { ...chartOpts, height: 60 };
    const volChart = LightweightCharts.createChart(els.volumeCanvas, volChartOpts);

    const vol = volChart.addHistogramSeries({
      priceFormat: { type: "volume" },
      priceScaleId: "",
    });

    volChart.priceScale("").applyOptions({
      scaleMargins: { top: 0.2, bottom: 0 },
    });

    // Sync timescales
    chart.timeScale().subscribeVisibleLogicalRangeChange(range => {
      if (range) volChart.timeScale().setVisibleLogicalRange(range);
    });

    // Set data
    candle.setData(d.candles);
    vol.setData(d.volumes);

    chart.timeScale().fitContent();
    volChart.timeScale().fitContent();

    // Responsive resize
    const ro = new ResizeObserver(() => {
      const w = els.chartCanvas.clientWidth;
      if (w > 0) {
        chart.applyOptions({ width: w });
        volChart.applyOptions({ width: w });
      }
    });
    ro.observe(els.chartCanvas);

  } catch (err) {
    els.chartLoading.style.display = "flex";
    els.chartLoading.innerHTML     = `<span style="color:var(--red)">⚠️ Grafik yüklenemedi: ${err.message}</span>`;
  }
}

// ── PDF Upload ────────────────────────────────────────────────────────────────
async function handleFileUpload(file) {
  if (!file || !file.name.toLowerCase().endsWith(".pdf")) {
    showUploadStatus("error", "Yalnızca PDF dosyaları yüklenebilir.");
    return;
  }

  showUploadStatus("loading", `"${file.name}" yükleniyor ve analiz ediliyor...`);

  const formData = new FormData();
  formData.append("file", file);

  try {
    const r = await fetch("/api/upload", { method: "POST", body: formData });
    const d = await r.json();

    if (d.error) {
      showUploadStatus("error", d.error);
    } else {
      showUploadStatus("success", d.message);
      // Auto-dismiss after 6s
      setTimeout(() => {
        els.uploadStatus.style.display = "none";
      }, 6000);
    }
  } catch (err) {
    showUploadStatus("error", "Yükleme başarısız: " + err.message);
  }
}

function showUploadStatus(type, msg) {
  els.uploadStatus.style.display = "block";
  els.uploadStatus.className     = `upload-status ${type}`;

  if (type === "loading") {
    els.uploadStatus.innerHTML = `
      <div class="chart-spinner" style="width:16px;height:16px;flex-shrink:0;"></div>
      <span>${msg}</span>`;
  } else {
    els.uploadStatus.textContent = msg;
  }
}

// ── Auto-resize textarea ───────────────────────────────────────────────────────
function autoResize(el) {
  el.style.height = "auto";
  el.style.height = Math.min(el.scrollHeight, 140) + "px";
}

// ── Restore Chat from localStorage ──────────────────────────────────────────
function restoreChat() {
  const history = loadChatFromStorage();
  if (!history.length) return;

  state.chatHistory = history;

  // Remove welcome card
  const welcome = els.messages.querySelector(".welcome-card");
  if (welcome) welcome.remove();

  for (const msg of history) {
    if (msg.role === "user") {
      els.messages.appendChild(createUserBubble(msg.content, msg.time));
    } else if (msg.role === "ai") {
      els.messages.appendChild(createAIBubble(msg.content, msg.time));
    }
  }
  scrollToBottom(false);
}

// ── Event Listeners ───────────────────────────────────────────────────────────
document.addEventListener("DOMContentLoaded", () => {

  // Restore previous chat session
  restoreChat();

  // Health check on load
  checkHealth();

  // ── Chat send ──────────────────────────────────────────────────────────────
  els.sendBtn.addEventListener("click", () => {
    const text = els.userInput.value.trim();
    if (text) sendMessage(text);
  });

  els.userInput.addEventListener("keydown", e => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      const text = els.userInput.value.trim();
      if (text) sendMessage(text);
    }
  });

  els.userInput.addEventListener("input", () => autoResize(els.userInput));

  // ── Quick action chips ─────────────────────────────────────────────────────
  document.querySelectorAll(".qa-chip").forEach(btn => {
    btn.addEventListener("click", () => {
      const q = btn.dataset.q;
      if (q && !state.isLoading) {
        els.userInput.value = q;
        autoResize(els.userInput);
        sendMessage(q);
      }
    });
  });

  // ── Ticker search ──────────────────────────────────────────────────────────
  els.searchBtn.addEventListener("click", () => {
    const ticker = els.tickerInput.value.trim();
    if (ticker) loadStockInfo(ticker);
  });

  els.tickerInput.addEventListener("keydown", e => {
    if (e.key === "Enter") {
      const ticker = els.tickerInput.value.trim();
      if (ticker) loadStockInfo(ticker);
    }
  });

  // ── Quick ticker chips ─────────────────────────────────────────────────────
  document.querySelectorAll(".ticker-chip").forEach(btn => {
    btn.addEventListener("click", () => {
      const ticker = btn.dataset.ticker;
      els.tickerInput.value = ticker;
      loadStockInfo(ticker);
    });
  });

  // ── Chart button ───────────────────────────────────────────────────────────
  els.chartBtn.addEventListener("click", () => {
    if (state.currentTicker) loadChart(state.currentTicker, state.currentPeriod);
  });

  // ── Period selector ────────────────────────────────────────────────────────
  document.querySelectorAll(".period-btn").forEach(btn => {
    btn.addEventListener("click", () => {
      const period = btn.dataset.period;
      if (state.currentTicker) loadChart(state.currentTicker, period);
    });
  });

  // ── Close chart ────────────────────────────────────────────────────────────
  els.closeChartBtn.addEventListener("click", () => {
    els.chartSection.style.display = "none";
    if (state.chartInstance) {
      state.chartInstance.remove();
      state.chartInstance = null;
    }
    els.chartCanvas.innerHTML  = "";
    els.volumeCanvas.innerHTML = "";
  });

  // ── PDF upload click ───────────────────────────────────────────────────────
  els.uploadZone.addEventListener("click", () => els.fileInput.click());

  els.fileInput.addEventListener("change", e => {
    const file = e.target.files[0];
    if (file) handleFileUpload(file);
    e.target.value = ""; // reset input
  });

  // ── Drag & Drop ────────────────────────────────────────────────────────────
  els.uploadZone.addEventListener("dragover", e => {
    e.preventDefault();
    els.uploadZone.classList.add("drag-over");
  });

  els.uploadZone.addEventListener("dragleave", () => {
    els.uploadZone.classList.remove("drag-over");
  });

  els.uploadZone.addEventListener("drop", e => {
    e.preventDefault();
    els.uploadZone.classList.remove("drag-over");
    const file = e.dataTransfer.files[0];
    if (file) handleFileUpload(file);
  });

  // ── Clear chat button (dinamik oluştur) ───────────────────────────────────
  const clearBtn = document.createElement("button");
  clearBtn.id        = "clearChatBtn";
  clearBtn.title     = "Sohbeti temizle";
  clearBtn.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6l-1 14H6L5 6"></path><path d="M10 11v6"></path><path d="M14 11v6"></path><path d="M9 6V4h6v2"></path></svg> Sohbeti Temizle`;
  clearBtn.style.cssText = [
    "background:transparent", "border:1px solid rgba(239,68,68,0.25)",
    "color:rgba(239,68,68,0.6)", "border-radius:8px", "padding:4px 10px",
    "font-size:11px", "font-family:inherit", "cursor:pointer",
    "display:flex", "align-items:center", "gap:5px", "transition:all 0.2s"
  ].join(";");
  clearBtn.onmouseover = () => { clearBtn.style.color = "#ef4444"; clearBtn.style.borderColor = "rgba(239,68,68,0.5)"; };
  clearBtn.onmouseout  = () => { clearBtn.style.color = "rgba(239,68,68,0.6)"; clearBtn.style.borderColor = "rgba(239,68,68,0.25)"; };
  clearBtn.addEventListener("click", () => {
    if (!confirm("Sohbet geçmişi silinecek. Emin misiniz?")) return;
    clearChatStorage();
    // Mesaj alanını sıfırla, welcome card'ı geri getir
    els.messages.innerHTML = `
      <div class="welcome-card">
        <div class="welcome-icon">
          <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5">
            <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"></path>
          </svg>
        </div>
        <h2>Finansal AI Analistinize Hoş Geldiniz</h2>
        <p>Faaliyet raporlarını sorgulayın, canlı borsa verisi alın ve derinlemesine finansal analiz yapın.</p>
        <div class="welcome-features">
          <div class="feature-item"><span>📚</span> Faaliyet raporu analizi</div>
          <div class="feature-item"><span>📈</span> Canlı borsa verisi</div>
          <div class="feature-item"><span>📊</span> Interaktif grafikler</div>
          <div class="feature-item"><span>📄</span> PDF yükleme</div>
        </div>
      </div>`;
  });
  // Input footer'a ekle
  const inputFooter = document.querySelector(".input-footer");
  if (inputFooter) inputFooter.appendChild(clearBtn);

  // ── Auto-load THYAO on start ───────────────────────────────────────────────
  setTimeout(() => {
    loadStockInfo("THYAO.IS");
    els.tickerInput.value = "THYAO.IS";
  }, 1500);

});
