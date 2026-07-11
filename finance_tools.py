"""
finance_tools.py
================
Analiz-et.com | Asama 4 - Agentic Tool Use

PRD Gereksinimleri:
  [P0] Model, kullanicinin talebi uzerine yfinance araciyla canli hisse fiyatini cekebilmeli.
  [P0] Model, statik PDF verisiyle canli veriyi karsilastirmali yorumlayabilmeli.
  [P1] API limit asimlarinda veya yanlis hisse kodlarinda sistem 'graceful degradation'
       ile kullaniciya bilgi vermeli.

Mimari:
  LLM (Ajan)
      |
      v  (hisse verisi gerekince)
  get_stock_info(ticker)  <-- @tool ile sarili
      |
      v
  yfinance API
      |
      v
  Anlik fiyat + F/K orani
"""

from __future__ import annotations

import logging

import yfinance as yf
from langchain_core.tools import tool

# ── Loglama ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("analiz-et.finance_tools")


# ── Ana Arac ──────────────────────────────────────────────────────────────────
@tool
def get_stock_info(ticker: str) -> str:
    """
    Fetches real-time stock data for a given ticker symbol using yfinance.

    Use this tool when the user asks about:
    - Current/live stock price of a company
    - P/E ratio (F/K orani) of a stock
    - Basic market data for a publicly traded company

    For Turkish stocks listed on BIST (Borsa Istanbul), always append '.IS'
    to the ticker symbol (e.g., 'THYAO' -> 'THYAO.IS', 'ASELS' -> 'ASELS.IS').
    For US stocks use the plain ticker (e.g., 'AAPL', 'MSFT').

    Args:
        ticker: The stock ticker symbol (e.g., 'THYAO.IS' for Turkish Airlines on BIST,
                'AAPL' for Apple on NASDAQ).

    Returns:
        A formatted string with the stock's current price and P/E ratio,
        or an error message if the data cannot be retrieved.
    """
    ticker = ticker.strip().upper()
    logger.info("Hisse verisi isteniyor: ticker='%s'", ticker)

    try:
        stock = yf.Ticker(ticker)
        info  = stock.info

        # yfinance bos bir dict veya gecersiz veri donebilir
        if not info or info.get("quoteType") is None:
            logger.warning("Ticker icin veri bulunamadi: '%s'", ticker)
            return f"Hisse verisi bulunamadi: '{ticker}' gecerli bir borsa kodu degil veya veri mevcut degil."

        # Fiyat: once regularMarketPrice, yoksa currentPrice, hic yoksa previousClose
        price = (
            info.get("regularMarketPrice")
            or info.get("currentPrice")
            or info.get("previousClose")
        )

        # F/K orani: once trailingPE, yoksa forwardPE
        pe_ratio = info.get("trailingPE") or info.get("forwardPE")

        # Para birimi
        currency = info.get("currency", "")

        # Sirket adi
        company_name = info.get("longName") or info.get("shortName") or ticker

        # Sonuc formatlama
        result_lines = [
            f"Sirket   : {company_name} ({ticker})",
        ]

        if price is not None:
            result_lines.append(f"Anlik Fiyat: {price:,.2f} {currency}")
        else:
            result_lines.append("Anlik Fiyat: Veri mevcut degil")

        if pe_ratio is not None:
            result_lines.append(f"F/K Orani  : {pe_ratio:.2f}x")
        else:
            result_lines.append("F/K Orani  : Veri mevcut degil (zarar eden veya veri yok)")

        result = "\n".join(result_lines)
        logger.info("Veri basariyla alindi: %s", ticker)
        return result

    except Exception as exc:  # noqa: BLE001 -- graceful degradation
        logger.error("yfinance hatasi [%s]: %s", ticker, exc)
        return f"Hisse verisi bulunamadi: '{ticker}' icin veri cekilirken hata olustu. ({type(exc).__name__})"


# ── Test Blogu ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    separator = "=" * 60

    # Komut satirindan farkli ticker verilebilir:
    #   python finance_tools.py GARAN.IS
    test_ticker = sys.argv[1] if len(sys.argv) > 1 else "THYAO.IS"

    print(f"\n{separator}")
    print(f"  ASAMA 4 - FINANCE TOOL TESTi")
    print(f"  Ticker: {test_ticker}")
    print(separator)

    # @tool ile sarili fonksiyonu .invoke() ile cagirabiliriz
    result = get_stock_info.invoke({"ticker": test_ticker})

    print(result)
    print(separator)
