"""
app.py
======
Analiz-Et Web API — Aşama 6: Web UI Backend

Endpoints:
  GET  /                     → index.html (SPA)
  POST /api/chat             → SSE stream (agentic orchestrator)
  GET  /api/stock/<ticker>   → anlık hisse verisi (JSON)
  GET  /api/chart/<ticker>   → historik OHLCV candlestick verisi (JSON)
  POST /api/upload           → PDF yükle + ChromaDB'ye vektörize et
  GET  /api/health           → sunucu durumu
"""

from __future__ import annotations

import json
import logging
import os
import queue
import sys
import threading
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context
from flask_cors import CORS

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("analiz-et.web")

# ── Paths ─────────────────────────────────────────────────────────────────────
BASE_DIR    = Path(__file__).parent
STATIC_DIR  = BASE_DIR / "static"
UPLOADS_DIR = BASE_DIR / "uploads"
STATIC_DIR.mkdir(exist_ok=True)
UPLOADS_DIR.mkdir(exist_ok=True)

app = Flask(__name__, static_folder=str(STATIC_DIR))
CORS(app)


# ── LLM Output Normalizer ─────────────────────────────────────────────────────
def _clean_llm_output(raw) -> str:
    """
    LangChain / Claude API'sinin her türlü output formatını temiz markdown
    string'ine dönüştürür.

    Desteklenen durumlar:
      1. str                → direkt döndürür
      2. str (dict/list)    → ast.literal_eval ile parse edip tekrar çağırır
      3. dict               → 'text'/'output'/'content' alanını döndürür
      4. list of dicts      → her item'den 'text' alanını birleştirir
    """
    import ast

    if isinstance(raw, list):
        parts = []
        for item in raw:
            if isinstance(item, dict):
                text = item.get("text") or item.get("output") or item.get("content") or ""
                if text:
                    parts.append(str(text))
            elif isinstance(item, str):
                parts.append(item)
        return "\n".join(parts)

    if isinstance(raw, dict):
        return str(raw.get("text") or raw.get("output") or raw.get("content") or "")

    if not isinstance(raw, str):
        return str(raw)

    # String ama Python dict/list literal olabilir (str() ile basılmış)
    stripped = raw.strip()
    if stripped and stripped[0] in ("{", "[", "'"):
        try:
            parsed = ast.literal_eval(stripped)
            if isinstance(parsed, (dict, list)):
                return _clean_llm_output(parsed)  # recursive
        except (ValueError, SyntaxError):
            pass

    return raw


# ── SSE Callback Handler ──────────────────────────────────────────────────────
try:
    from langchain_core.callbacks import BaseCallbackHandler

    class AgentSSECallback(BaseCallbackHandler):
        """Langchain agent olaylarını JSON-encoded SSE mesajlarına dönüştürür."""

        TOOL_LABELS: dict[str, str] = {
            "faaliyet_raporu_ara": "📚 Faaliyet raporu taranıyor...",
            "get_stock_info":      "📈 Canlı borsa verisi çekiliyor...",
        }

        def __init__(self, q: queue.Queue) -> None:
            super().__init__()
            self.q = q

        def _emit(self, data: dict) -> None:
            self.q.put("data: " + json.dumps(data, ensure_ascii=False) + "\n\n")

        def on_tool_start(self, serialized: dict, input_str: str, **kwargs) -> None:
            name  = serialized.get("name", "araç")
            label = self.TOOL_LABELS.get(name, f"🔧 {name} çalışıyor...")
            self._emit({"type": "status", "text": label, "tool": name})

        def on_tool_end(self, output: str, **kwargs) -> None:
            self._emit({"type": "tool_end"})

        def on_agent_finish(self, finish, **kwargs) -> None:
            # Cevap agent_thread içinde invoke() sonucundan doğru parse ediliyor.
            # Burada ek bir emit yapılmaz — çift gönderim olmasın.
            pass

        def on_chain_error(self, error: Exception, **kwargs) -> None:
            self._emit({"type": "error", "content": str(error)})

        def on_llm_error(self, error: Exception, **kwargs) -> None:
            self._emit({"type": "error", "content": str(error)})

except ImportError:
    AgentSSECallback = None  # type: ignore
    logger.warning("langchain_core bulunamadı, streaming devre dışı.")


# ── Startup Warm-up (embedding model ön yükleme) ──────────────────────────────
_warmup_done = threading.Event()

def _warmup() -> None:
    try:
        logger.info("Embedding modeli ön yükleniyor (ilk sorgu için)...")
        from agentic_orchestrator import _build_retriever_tool
        _build_retriever_tool()
        logger.info("✅ Embedding modeli hazır.")
    except Exception as exc:
        logger.warning("Ön yükleme başarısız (ilk sorgu yavaş olabilir): %s", exc)
    finally:
        _warmup_done.set()

threading.Thread(target=_warmup, daemon=True).start()


# ── API: Health ───────────────────────────────────────────────────────────────
@app.route("/api/health")
def health():
    return jsonify({
        "status":  "ok",
        "ready":   _warmup_done.is_set(),
        "message": "Hazır" if _warmup_done.is_set() else "Ön yükleme yapılıyor...",
    })


# ── API: Chat (SSE Streaming) ─────────────────────────────────────────────────
@app.route("/api/chat", methods=["POST"])
def chat():
    data    = request.get_json(force=True)
    message = (data.get("message") or "").strip()

    if not message:
        return jsonify({"error": "Mesaj boş olamaz."}), 400

    event_queue: queue.Queue = queue.Queue()

    def agent_thread() -> None:
        try:
            from agentic_orchestrator import build_agent
            cb     = AgentSSECallback(event_queue) if AgentSSECallback else None
            agent  = build_agent(callbacks=[cb] if cb else [])
            result = agent.invoke({"input": message})

            # invoke() sonucundan temiz metni çıkar (her format desteklenir)
            raw_output   = result.get("output", "") if isinstance(result, dict) else str(result)
            clean_output = _clean_llm_output(raw_output)

            event_queue.put(
                "data: " + json.dumps({"type": "answer", "content": clean_output}, ensure_ascii=False) + "\n\n"
            )
        except Exception as exc:
            logger.error("Chat agent hatası: %s", exc, exc_info=True)
            err_msg = str(exc)
            if "overloaded" in err_msg.lower():
                err_msg = "API şu an yoğun, lütfen birkaç saniye sonra tekrar deneyin."
            event_queue.put(
                "data: " + json.dumps({"type": "error", "content": err_msg}, ensure_ascii=False) + "\n\n"
            )
        finally:
            event_queue.put('data: {"type":"done"}\n\n')

    threading.Thread(target=agent_thread, daemon=True).start()

    def generate():
        while True:
            try:
                chunk = event_queue.get(timeout=180)
            except queue.Empty:
                yield 'data: {"type":"error","content":"Zaman aşımı. Lütfen tekrar deneyin."}\n\n'
                yield 'data: {"type":"done"}\n\n'
                break
            yield chunk
            if '"type":"done"' in chunk or '"type": "done"' in chunk:
                break

    return Response(
        stream_with_context(generate()),
        content_type="text/event-stream",
        headers={
            "Cache-Control":    "no-cache",
            "X-Accel-Buffering": "no",
            "Connection":       "keep-alive",
        },
    )


# ── API: Stock Info ───────────────────────────────────────────────────────────
@app.route("/api/stock/<path:ticker>")
def stock_info(ticker: str):
    ticker = ticker.upper().strip()
    try:
        import yfinance as yf

        t    = yf.Ticker(ticker)
        info = t.info

        if not info or not info.get("quoteType"):
            return jsonify({"error": f"'{ticker}' için veri bulunamadı."}), 404

        price      = info.get("regularMarketPrice") or info.get("currentPrice") or info.get("previousClose")
        prev_close = info.get("previousClose") or info.get("regularMarketPreviousClose")
        change     = round((price - prev_close), 2) if price and prev_close else 0
        change_pct = round(change / prev_close * 100, 2) if prev_close else 0

        def fmt_cap(val):
            if not val: return None
            if val >= 1e12: return f"{val/1e12:.2f}T"
            if val >= 1e9:  return f"{val/1e9:.2f}B"
            if val >= 1e6:  return f"{val/1e6:.2f}M"
            return str(int(val))

        def safe_round(v, n=2):
            try: return round(float(v), n) if v else None
            except: return None

        return jsonify({
            "ticker":         ticker,
            "company":        info.get("longName") or info.get("shortName") or ticker,
            "price":          safe_round(price),
            "currency":       info.get("currency", ""),
            "pe_ratio":       safe_round(info.get("trailingPE") or info.get("forwardPE")),
            "market_cap":     fmt_cap(info.get("marketCap")),
            "volume":         info.get("regularMarketVolume"),
            "day_change":     change,
            "day_change_pct": change_pct,
            "week52_high":    safe_round(info.get("fiftyTwoWeekHigh")),
            "week52_low":     safe_round(info.get("fiftyTwoWeekLow")),
            "sector":         info.get("sector"),
            "country":        info.get("country"),
        })

    except Exception as exc:
        logger.error("stock_info hatası [%s]: %s", ticker, exc)
        return jsonify({"error": str(exc)}), 500


# ── API: Chart Data (Candlestick) ─────────────────────────────────────────────
@app.route("/api/chart/<path:ticker>")
def chart_data(ticker: str):
    ticker = ticker.upper().strip()
    period = request.args.get("period", "1y")

    PERIOD_MAP: dict[str, tuple[str, str]] = {
        "1mo": ("1mo", "1h"),
        "3mo": ("3mo", "1d"),
        "6mo": ("6mo", "1d"),
        "1y":  ("1y",  "1d"),
        "3y":  ("3y",  "1wk"),
        "5y":  ("5y",  "1wk"),
    }
    yf_period, interval = PERIOD_MAP.get(period, ("1y", "1d"))

    try:
        import yfinance as yf
        import pandas as pd

        df = yf.download(
            ticker, period=yf_period, interval=interval,
            auto_adjust=True, progress=False,
        )

        if df.empty:
            return jsonify({"error": f"'{ticker}' için grafik verisi bulunamadı."}), 404

        # MultiIndex flatten (yfinance 0.2.x compatibility)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)

        candles: list[dict] = []
        volumes: list[dict] = []
        prev_c = None

        for idx, row in df.iterrows():
            try:
                ts = int(pd.Timestamp(idx).timestamp())
                o  = float(row["Open"])
                h  = float(row["High"])
                l  = float(row["Low"])
                c  = float(row["Close"])
                v_raw = row.get("Volume", 0)
                v  = int(v_raw) if not pd.isna(v_raw) else 0

                if any(pd.isna(x) for x in [o, h, l, c]):
                    continue

                candles.append({"time": ts, "open": o, "high": h, "low": l, "close": c})
                volumes.append({
                    "time":  ts,
                    "value": v,
                    "color": "#10b981" if (prev_c is None or c >= prev_c) else "#ef4444",
                })
                prev_c = c
            except Exception:
                continue

        return jsonify({
            "ticker":  ticker,
            "period":  period,
            "candles": candles,
            "volumes": volumes,
        })

    except Exception as exc:
        logger.error("chart_data hatası [%s]: %s", ticker, exc)
        return jsonify({"error": str(exc)}), 500


# ── API: PDF Upload ───────────────────────────────────────────────────────────
@app.route("/api/upload", methods=["POST"])
def upload_pdf():
    if "file" not in request.files:
        return jsonify({"error": "Dosya alanı eksik. 'file' key ile gönderin."}), 400

    file = request.files["file"]
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        return jsonify({"error": "Yalnızca .pdf uzantılı dosyalar kabul edilir."}), 400

    save_path = UPLOADS_DIR / file.filename
    file.save(str(save_path))
    logger.info("PDF kaydedildi: %s", save_path)

    try:
        from document_processor import DocumentProcessor
        from vector_store import create_or_update_vector_store

        processor = DocumentProcessor()
        result    = processor.process(str(save_path))

        if not result.success:
            return jsonify({"error": result.error_message}), 422

        create_or_update_vector_store(result.chunks)
        logger.info("Vektörleştirme OK: %s → %d chunk", file.filename, result.total_chunks)

        return jsonify({
            "success":      True,
            "filename":     file.filename,
            "total_pages":  result.total_pages,
            "total_chunks": result.total_chunks,
            "message": (
                f"✅ '{file.filename}' başarıyla işlendi! "
                f"{result.total_pages} sayfa → {result.total_chunks} parça veritabanına eklendi."
            ),
        })

    except Exception as exc:
        logger.error("PDF yükleme hatası: %s", exc, exc_info=True)
        return jsonify({"error": str(exc)}), 500


# ── Static Files ──────────────────────────────────────────────────────────────
@app.route("/")
def index():
    return send_from_directory(STATIC_DIR, "index.html")

@app.route("/favicon.ico")
def favicon():
    return "", 204


# ── Main ──────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    logger.info("=" * 58)
    logger.info("  🔷 Analiz-Et Web UI → http://localhost:5000")
    logger.info("=" * 58)
    app.run(debug=False, host="0.0.0.0", port=5000, threaded=True)
