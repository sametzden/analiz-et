"""
agentic_orchestrator.py
=======================
Analiz-et.com | Asama 5 - Orkestrasyon (Agentic Tool Use)

PRD Gereksinimleri:
  [P0] Model, kullanicinin talebi uzerine yfinance araciyla canli hisse fiyatini cekebilmeli.
  [P0] Model, statik PDF verisiyle canli veriyi karsilastirmali yorumlayabilmeli.
  [P0] Ajanin hangi araclari ne zaman kullanacagina karar vermesi (reasoning).

Mimari:
  Kullanici Sorusu
       |
       v
  AgentExecutor (create_tool_calling_agent)
       |
       +--[RAG gerekirse]--> faaliyet_raporu_ara (ChromaDB Retriever Tool)
       |                         |-> PDF chunklari
       |
       +--[Canli veri gerekirse]--> get_stock_info (yfinance Tool)
                                     |-> Anlik fiyat, F/K
       |
       v
  LLM (Claude) sentezi + kaynak gosterimi
       |
       v
  Yatirimci perspektifli, kaynakli yanit
"""

from __future__ import annotations

import logging
import os
import sys

# ── .env dosyasindan API anahtarlarini yukle ──────────────────────────────────
from dotenv import load_dotenv

load_dotenv()

# Windows terminali UTF-8'e zorla (emoji ve Turkce karakter sorunu icin)
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# ── LangChain Ajan yapisi (langchain_classic >= 1.0, LangChain 1.3.x+) ─────────
from langchain_classic.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

# ── Retriever Tool ────────────────────────────────────────────────────────────
from langchain_core.tools.retriever import create_retriever_tool

# ── Embedding & Vector Store (rag_agent.py ile ayni ayarlar) ──────────────────
try:
    from langchain_huggingface import HuggingFaceEmbeddings
except ImportError:
    from langchain_community.embeddings import HuggingFaceEmbeddings  # type: ignore

try:
    from langchain_chroma import Chroma
except ImportError:
    from langchain_community.vectorstores import Chroma  # type: ignore

# ── Kendi Finance Tool'umuzu iceri aktar ──────────────────────────────────────
from finance_tools import get_stock_info

# ── Loglama ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("analiz-et.orchestrator")

# ── Konfigurasyon ─────────────────────────────────────────────────────────────
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
PERSIST_DIRECTORY    = "./chroma_db"
COLLECTION_NAME      = "analiz_et_reports"
RETRIEVER_K          = 5

# ── SYSTEM PROMPT ─────────────────────────────────────────────────────────────
SYSTEM_PROMPT = (
    "Sen uzman bir finansal analistsin. "
    "Sana verilen araclari kullanarak yatirimcilara veri odakli, net ve kaynak gosteren "
    "(hangi sayfadan veya hangi API'den aldigini belirten) cevaplar uret.\n\n"
    "Kurallar:\n"
    "  - Faaliyet raporu verileri icin 'faaliyet_raporu_ara' aracini kullan; "
    "    cevabinin sonuna 'Kaynak: Sayfa X' ekle.\n"
    "  - Canli borsa verisi icin 'get_stock_info' aracini kullan; "
    "    cevabinde 'Kaynak: yfinance API (gercek zamanli)' ibaresini ekle.\n"
    "  - Baglamda olmayan hicbir bilgiyi KESINLIKLE uydurma.\n"
    "  - Eger araclarin hicbiri soruyu yanitlayamazsa, durumu duerustce belirt.\n"
    "  - Yatirim tavsiyesi VERME; yalnizca veriye dayali analiz sun.\n"
    "  - Yasal uyari: Bu analiz bilgi amaclidir, yatirim danismanligi degildir."
)


# ── LLM Fabrikasi ─────────────────────────────────────────────────────────────
def _get_llm(provider: str = "auto"):
    """Ortam degiskenlerine gore uygun LLM'i dondurur."""
    if provider in ("anthropic", "auto") and os.getenv("ANTHROPIC_API_KEY"):
        try:
            from langchain_anthropic import ChatAnthropic  # type: ignore

            api_key = os.getenv("ANTHROPIC_API_KEY")
            if not api_key:
                raise EnvironmentError("ANTHROPIC_API_KEY .env dosyasinda bulunamadi.")
            logger.info("LLM: Anthropic claude-sonnet-4-5 secildi.")
            return ChatAnthropic(
                model="claude-sonnet-4-5",
                api_key=api_key,
                temperature=0.0,
                max_tokens=4096,
            )
        except ImportError:
            logger.warning("langchain-anthropic yuklu degil, OpenAI deneniyor.")

    if provider in ("openai", "auto"):
        try:
            from langchain_openai import ChatOpenAI  # type: ignore

            api_key = os.getenv("OPENAI_API_KEY")
            if not api_key:
                raise EnvironmentError("OPENAI_API_KEY .env dosyasinda bulunamadi.")
            logger.info("LLM: OpenAI gpt-4o-mini secildi.")
            return ChatOpenAI(model="gpt-4o-mini", api_key=api_key, temperature=0.0)
        except ImportError:
            raise ImportError("langchain-anthropic veya langchain-openai yuklu olmali.")

    raise ValueError(f"Gecersiz provider: '{provider}'.")


# ── Retriever Tool Fabrikasi ──────────────────────────────────────────────────
def _build_retriever_tool():
    """
    ChromaDB uzerinde kosturulan RAG retriever'i 'faaliyet_raporu_ara' aracina donusturur.
    LLM bu araci faaliyet raporu verileri gerektiginde otomatik cagirir.
    """
    if not os.path.exists(PERSIST_DIRECTORY):
        raise FileNotFoundError(
            f"ChromaDB dizini bulunamadi: '{PERSIST_DIRECTORY}'.\n"
            "Cozum: Once 'python vector_store.py' komutunu calistirin."
        )

    logger.info("ChromaDB retriever olusturuluyor...")
    embeddings   = HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL_NAME)
    vector_store = Chroma(
        persist_directory=PERSIST_DIRECTORY,
        embedding_function=embeddings,
        collection_name=COLLECTION_NAME,
    )
    retriever = vector_store.as_retriever(search_kwargs={"k": RETRIEVER_K})

    retriever_tool = create_retriever_tool(
        retriever=retriever,
        name="faaliyet_raporu_ara",
        description=(
            "Sirketin faaliyet raporundaki finansal durumlari, borclar ve riskleri "
            "aramak icin bu araci kullan. "
            "FAVOK, net borc, gelir, gider, risk faktoru veya herhangi bir finansal "
            "metrik soruldugunda bu araci kullan. "
            "Arama sonuclari sayfa referanslari icermektedir."
        ),
    )
    logger.info("'faaliyet_raporu_ara' araci hazir.")
    return retriever_tool


# ── Ajan Olusturucu ───────────────────────────────────────────────────────────
def build_agent(provider: str = "auto", callbacks: list | None = None) -> AgentExecutor:
    """
    Tum bilesenlerden tam agentic orkestrator'u olusturur.

    Araclar:
      1. faaliyet_raporu_ara  -> ChromaDB RAG (statik PDF verisi)
      2. get_stock_info       -> yfinance (canli borsa verisi)

    Args:
        provider: 'anthropic', 'openai' veya 'auto'.

    Returns:
        AgentExecutor nesnesi (.invoke() ile kullanilir).
    """
    llm            = _get_llm(provider)
    retriever_tool = _build_retriever_tool()
    tools          = [retriever_tool, get_stock_info]

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", SYSTEM_PROMPT),
            ("human", "{input}"),
            MessagesPlaceholder(variable_name="agent_scratchpad"),
        ]
    )

    agent = create_tool_calling_agent(llm, tools, prompt)

    agent_executor = AgentExecutor(
        agent=agent,
        tools=tools,
        verbose=True,
        max_iterations=8,
        handle_parsing_errors=True,
        callbacks=callbacks or [],
    )

    logger.info(
        "AgentExecutor hazir | Araclar: %s",
        [t.name for t in tools],
    )
    return agent_executor


# ── Sorgu Fonksiyonu ──────────────────────────────────────────────────────────
def ask_agent(question: str, provider: str = "auto", max_retries: int = 3) -> str:
    """
    Kullanicinin sorusunu agentic orkestrator ile yanitlar.
    Anthropic API gecici yuk hatalarinda otomatik olarak yeniden dener.

    Args:
        question:    Kullanicinin sorusu.
        provider:    'anthropic', 'openai' veya 'auto'.
        max_retries: Maksimum yeniden deneme sayisi (varsayilan 3).

    Returns:
        Ajanin urettigi yanit (str).
    """
    import time

    agent = build_agent(provider)

    for attempt in range(1, max_retries + 1):
        try:
            response = agent.invoke({"input": question})
            return response.get("output", "")
        except Exception as exc:
            err_str = str(exc).lower()
            is_overloaded = "overloaded" in err_str or "529" in err_str or "rate" in err_str
            if is_overloaded and attempt < max_retries:
                wait = 2 ** attempt  # 2s, 4s, 8s
                logger.warning(
                    "Anthropic API asiri yuklu (deneme %d/%d). %ds sonra yeniden deneniyor...",
                    attempt, max_retries, wait,
                )
                time.sleep(wait)
            else:
                raise

    return ""


# ── Sonuc Yazici ──────────────────────────────────────────────────────────────
def _print_result(question: str, answer: str) -> None:
    """Sorgu ve yaniti terminale duzenli bicimde yazdirir."""
    separator = "=" * 70
    thin_sep  = "-" * 70

    print(f"\n{separator}")
    print(f"[SORU]\n{question}")
    print(separator)
    print("\n[AJAN YANITI]\n")
    print(answer)
    print(f"\n{thin_sep}")
    print("[YASAL UYARI] Bu analiz yalnizca bilgi amaclidir; yatirim tavsiyesi degildir.")
    print(separator)


# ── CLI / Test Blogu ──────────────────────────────────────────────────────────
if __name__ == "__main__":
    logger.info("==================================================")
    logger.info("ASAMA 5 - AGENTIC ORKESTRATOR TESTI")
    logger.info("==================================================")

    # PRD Asama 5 zorlu test sorusu
    test_question = (
        "THYAO.IS sirketinin faaliyet raporundaki Net Borc durumu nedir? "
        "Ayrica guncel hisse fiyati ve F/K orani kactir? "
        "Bu iki veriyi (gecmis borc yuku ve guncel piyasa fiyatlamasi) birlestirerek "
        "yatirimci perspektifinden 3 maddelik kisa bir degerlendirme yap."
    )

    # Komut satirindan farkli soru verilebilir:
    #   python agentic_orchestrator.py "ASELS.IS hakkinda analiz yap"
    if len(sys.argv) > 1:
        test_question = " ".join(sys.argv[1:])

    try:
        answer = ask_agent(test_question)
        _print_result(test_question, answer)

    except FileNotFoundError as exc:
        logger.error(
            "Veritabani bulunamadi: %s\n"
            "Cozum: Once 'python vector_store.py' komutunu calistirin.",
            exc,
        )
        sys.exit(1)

    except EnvironmentError as exc:
        logger.error(
            "API anahtari hatasi: %s\n"
            "Cozum: .env dosyasinda ANTHROPIC_API_KEY veya OPENAI_API_KEY tanimli olmali.",
            exc,
        )
        sys.exit(1)

    except Exception as exc:
        logger.error("Beklenmeyen hata: %s", exc, exc_info=True)
        sys.exit(1)
