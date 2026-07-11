# Analiz-Et — AI Finansal Analist

Türk hisse senetlerinin faaliyet raporlarını yükleyip yapay zeka ile sorgulayabileceğiniz, aynı anda canlı borsa verisi ve interaktif grafik alabileceğiniz bir finansal analiz terminali.

Faaliyet raporlarını tek tek okumak yerine sorularınızı yazın — sistem hem PDF'teki verileri hem de güncel piyasa verisini birleştirip yanıtlasın diye yaptık.

![Analiz-Et UI](screenshot.png)

---

## Özellikler

- 💬 **Chatbot Arayüzü** — Faaliyet raporuna soru sor, markdown formatında kaynaklı cevap al
- 📄 **PDF Yükleme** — İstediğin raporu yükle, ChromaDB'ye otomatik vektörize edilir
- 📈 **Canlı Borsa Verisi** — Yahoo Finance üzerinden anlık fiyat ve F/K oranı
- 📊 **Candlestick Grafik** — TradingView tarzı interaktif grafik (1A / 3A / 1Y / 3Y)
- 🧠 **Agentic AI** — Claude, hangi aracı ne zaman kullanacağına kendi karar verir

---

## Kurulum

```bash
# 1. Sanal ortam oluştur
python -m venv .venv
.venv\Scripts\activate

# 2. Bağımlılıkları kur
pip install -r requirements.txt

# 3. API anahtarını ayarla (.env)
ANTHROPIC_API_KEY=sk-ant-...

# 4. PDF'i işle ve vektör veritabanını oluştur
python document_processor.py
python vector_store.py

# 5. Web arayüzünü başlat
python -X utf8 app.py
# → http://localhost:5000
```

---

## Mimari

```
Kullanıcı Sorusu
     │
     ▼
AgentExecutor (LangChain + Claude)
     │
     ├──► faaliyet_raporu_ara  ──► ChromaDB (PDF vektörleri)
     └──► get_stock_info       ──► yfinance (canlı borsa)
     │
     ▼
Flask SSE  ──►  Web UI (HTML/CSS/JS)
```

## Teknolojiler

`Python` · `LangChain` · `Claude (Anthropic)` · `ChromaDB` · `yfinance` · `Flask` · `LightweightCharts`
