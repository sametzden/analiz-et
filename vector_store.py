"""
vector_store.py
===============
Analiz-et.com | Aşama 2 - RAG Temelleri

Belgelerden çıkarılan chunk'ları vektörlere dönüştürür ve ChromaDB'ye kaydeder.
Vektörleştirme için LangChain HuggingFaceEmbeddings ve all-MiniLM-L6-v2 modeli kullanılır.
"""

import logging
import sys
from typing import List

from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_core.documents import Document

# ── Loglama ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("analiz-et.vector_store")

# ── Konfigürasyon ────────────────────────────────────────────────────────────
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
PERSIST_DIRECTORY = "./chroma_db"
COLLECTION_NAME = "analiz_et_reports"

def get_embeddings() -> HuggingFaceEmbeddings:
    """HuggingFace embedding modelini yükler."""
    return HuggingFaceEmbeddings(model_name=EMBEDDING_MODEL_NAME)

def create_or_update_vector_store(chunks: List[Document]) -> Chroma:
    """
    Gelen Document nesnelerini vektörleştirerek ChromaDB'ye kaydeder.
    
    Args:
        chunks: LangChain Document nesnelerinin listesi.
        
    Returns:
        Chroma: Oluşturulan veya güncellenen Chroma vector store objesi.
    """
    logger.info("%d chunk ChromaDB'ye ekleniyor...", len(chunks))
    
    embeddings = get_embeddings()
    
    # LangChain Chroma from_documents persist_directory alarak otomatik kaydeder
    vector_store = Chroma.from_documents(
        documents=chunks,
        embedding=embeddings,
        persist_directory=PERSIST_DIRECTORY,
        collection_name=COLLECTION_NAME
    )
    
    logger.info("Vektörleştirme tamamlandı. Veritabanı %s dizinine kaydedildi.", PERSIST_DIRECTORY)
    return vector_store

def search_documents(query: str, k: int = 3) -> List[Document]:
    """
    Veritabanında verilen sorgu için en alakalı dokümanları arar.
    
    Args:
        query: Kullanıcı sorgusu.
        k: Döndürülecek en alakalı doküman sayısı.
        
    Returns:
        List[Document]: Arama sonuçları.
    """
    logger.info("Sorgu aranıyor: '%s' (İlk %d sonuç)", query, k)
    
    embeddings = get_embeddings()
    
    vector_store = Chroma(
        persist_directory=PERSIST_DIRECTORY, 
        embedding_function=embeddings,
        collection_name=COLLECTION_NAME
    )
    
    results = vector_store.similarity_search(query, k=k)
    return results

if __name__ == "__main__":
    from document_processor import DocumentProcessor
    
    # Varsayılan test dosyası ya da argümandan alınan dosya
    target_pdf = "THYAO_2026-07-03_87505.pdf"
    if len(sys.argv) > 1:
        target_pdf = sys.argv[1]
        
    logger.info("==================================================")
    logger.info("AŞAMA 2 - ADIM 2: VEKTÖRLEŞTİRME VE KAYDETME TESTİ")
    logger.info("==================================================")
    
    try:
        # 1. DocumentProcessor ile PDF'i oku ve chunk'lara böl
        processor = DocumentProcessor()
        result = processor.process(target_pdf)
        
        if not result.success:
            logger.error("PDF işlenirken hata oluştu: %s", result.error_message)
            sys.exit(1)
            
        # 2. Vektör veritabanını oluştur/güncelle
        vector_store = create_or_update_vector_store(result.chunks)
        
        # 3. Örnek bir arama gerçekleştir
        test_query = "THYAO FAVÖK değeri nedir?"
        print(f"\n[Soru] {test_query}\n")
        
        search_results = search_documents(test_query, k=3)
        
        print("-- En Alakalı 3 Parça (Chunk) --")
        for i, doc in enumerate(search_results, start=1):
            meta = doc.metadata
            print(f"\n[Sonuç {i}] Kaynak: {meta.get('kaynak_dosya', '?')} - Sayfa: {meta.get('sayfa_no', '?')}")
            print(doc.page_content.replace("\n", " ")[:300] + "...")
            print("-" * 60)
            
    except Exception as e:
        logger.error("Test sırasında bir hata oluştu: %s", e, exc_info=True)
