"""
document_processor.py
=====================
Analiz-et.com | Aşama 2 – Veri Hazırlığı ve RAG Temelleri

PRD Gereksinimleri:
  [P0] PDF dosyalarını kabul et, chunking ile vektör deposuna hazırla.
  [P0] Cevaplarda "Kaynak: Sayfa X" referansı için metadata koru.
  [P1] Okunamayan / şifreli PDF'ler için çökmeden anlaşılır uyarı dön.

Chunking parametreleri (PRD Aşama 2 spesifikasyonu):
  chunk_size    = 1000 karakter
  chunk_overlap = 200  karakter
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from langchain_community.document_loaders import PyMuPDFLoader
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

# ── Loglama ──────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("analiz-et.document_processor")

# ── Chunking sabitleri (PRD Aşama 2) ─────────────────────────────────────────
CHUNK_SIZE: int = 1000
CHUNK_OVERLAP: int = 200


# ── Veri sınıfları ────────────────────────────────────────────────────────────
@dataclass
class ProcessingResult:
    """PDF işleme sonucunu taşıyan yapı."""

    success: bool
    source_path: str
    chunks: List[Document] = field(default_factory=list)
    total_pages: int = 0
    total_chunks: int = 0
    error_message: Optional[str] = None

    def __str__(self) -> str:  # pragma: no cover
        if self.success:
            return (
                f"[OK] {Path(self.source_path).name} → "
                f"{self.total_pages} sayfa, {self.total_chunks} chunk"
            )
        return f"[HATA] {Path(self.source_path).name} → {self.error_message}"


# ── Yardımcı fonksiyonlar ─────────────────────────────────────────────────────
def _validate_pdf_path(pdf_path: str) -> Path:
    """
    Verilen yolun var olan bir PDF dosyasına işaret ettiğini doğrular.

    Raises:
        FileNotFoundError : Dosya bulunamadığında.
        ValueError        : Dosya uzantısı .pdf değilse.
    """
    path = Path(pdf_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"PDF dosyası bulunamadı: {pdf_path}")
    if path.suffix.lower() != ".pdf":
        raise ValueError(f"Geçersiz dosya uzantısı (yalnızca .pdf kabul edilir): {pdf_path}")
    return path


def _is_content_empty(documents: List[Document]) -> bool:
    """Yüklenen tüm sayfalarda çıkarılabilir metin olup olmadığını kontrol eder."""
    return all(
        not doc.page_content or doc.page_content.strip() == ""
        for doc in documents
    )


def _enrich_metadata(doc: Document, source_path: str) -> Document:
    """
    Her chunk'a PRD [P0] gereksinimi olan "Kaynak: Sayfa X" için
    kaynak_dosya ve sayfa_no alanlarını ekler.
    """
    meta = doc.metadata or {}
    # PyMuPDFLoader 0-tabanlı 'page' değeri döndürür → kullanıcıya 1-tabanlı göster
    page_number = meta.get("page", 0) + 1
    meta["kaynak_dosya"] = Path(source_path).name
    meta["sayfa_no"] = page_number
    # LangChain standart alanı olarak da tut
    meta["source"] = source_path
    doc.metadata = meta
    return doc


# ── Ana işleyici sınıfı ───────────────────────────────────────────────────────
class DocumentProcessor:
    """
    Finansal faaliyet raporlarını (PDF) yükleyip chunk'lara bölen sınıf.

    Kullanım::

        processor = DocumentProcessor()
        result = processor.process("ARCLK_2024_faaliyet_raporu.pdf")
        if result.success:
            for chunk in result.chunks:
                print(chunk.metadata["sayfa_no"], chunk.page_content[:80])
    """

    def __init__(
        self,
        chunk_size: int = CHUNK_SIZE,
        chunk_overlap: int = CHUNK_OVERLAP,
    ) -> None:
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self._splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            length_function=len,
            # Finansal metinler için tercihli ayraçlar
            separators=["\n\n", "\n", ".", "!", "?", ",", " ", ""],
        )
        logger.info(
            "DocumentProcessor başlatıldı — chunk_size=%d, chunk_overlap=%d",
            self.chunk_size,
            self.chunk_overlap,
        )

    # ── Yükleme ──────────────────────────────────────────────────────────────
    def _load_pdf(self, pdf_path: str) -> List[Document]:
        """
        PyMuPDFLoader ile PDF sayfalarını yükler.

        PRD [P1] Edge Case — Okunamayan / Şifreli PDF:
          - fitz (PyMuPDF) şifreli ya da bozuk PDF açmaya çalıştığında
            Exception fırlatır; bu istisnayı yakalayıp anlaşılır mesaja çeviririz.
          - İçerik tamamen boşsa (taranmış görsel PDF) kullanıcıyı uyarırız.
        """
        logger.info("PDF yükleniyor: %s", pdf_path)
        try:
            loader = PyMuPDFLoader(pdf_path)
            documents = loader.load()
        except Exception as exc:  # noqa: BLE001
            # fitz'in fırlattığı hatayı (şifre, bozuk dosya vb.) yakala
            raw_msg = str(exc).lower()
            if "password" in raw_msg or "encrypted" in raw_msg or "cannot open" in raw_msg:
                raise PermissionError(
                    f"PDF okunamadı: dosya şifreli veya erişim kısıtlı olabilir. "
                    f"(Orijinal hata: {exc})"
                ) from exc
            raise RuntimeError(
                f"PDF yüklenirken beklenmeyen hata oluştu: {exc}"
            ) from exc

        if not documents:
            raise ValueError("PDF yüklendi fakat hiçbir sayfa içeriği bulunamadı.")

        # Taranmış (OCR gerektiren) görsel PDF kontrolü [P1]
        if _is_content_empty(documents):
            raise ValueError(
                "PDF sayfalarında çıkarılabilir metin bulunamadı. "
                "Dosya taranmış bir görsel PDF olabilir; OCR ön işlemesi gerekebilir."
            )

        logger.info("%d sayfa başarıyla yüklendi.", len(documents))
        return documents

    # ── Chunking ─────────────────────────────────────────────────────────────
    def _split_documents(
        self, documents: List[Document], source_path: str
    ) -> List[Document]:
        """Belgeleri chunk'lara böler ve her chunk'a kaynak metadata'sını ekler."""
        chunks = self._splitter.split_documents(documents)
        # Metadata zenginleştirme (PRD [P0]: "Kaynak: Sayfa X")
        chunks = [_enrich_metadata(chunk, source_path) for chunk in chunks]
        logger.info("%d chunk oluşturuldu.", len(chunks))
        return chunks

    # ── Ana giriş noktası ─────────────────────────────────────────────────────
    def process(self, pdf_path: str) -> ProcessingResult:
        """
        PDF'i yükler, doğrular ve chunk'lara böler.

        Args:
            pdf_path: İşlenecek PDF dosyasının yolu.

        Returns:
            ProcessingResult — başarı/hata durumu, chunk listesi ve istatistikler.
        """
        # ── 1. Dosya doğrulama ────────────────────────────────────────────────
        try:
            validated_path = _validate_pdf_path(pdf_path)
        except (FileNotFoundError, ValueError) as exc:
            logger.error("Dosya doğrulama hatası: %s", exc)
            return ProcessingResult(
                success=False,
                source_path=pdf_path,
                error_message=str(exc),
            )

        str_path = str(validated_path)

        # ── 2. PDF yükleme ────────────────────────────────────────────────────
        try:
            documents = self._load_pdf(str_path)
        except PermissionError as exc:
            # [P1] Şifreli / okunamayan PDF
            logger.warning("Okunamayan PDF: %s", exc)
            return ProcessingResult(
                success=False,
                source_path=str_path,
                error_message=(
                    "⚠️  Bu PDF dosyası okunamadı. "
                    "Lütfen şifresiz veya metin tabanlı bir PDF yükleyin. "
                    f"Detay: {exc}"
                ),
            )
        except (ValueError, RuntimeError) as exc:
            logger.error("PDF yükleme hatası: %s", exc)
            return ProcessingResult(
                success=False,
                source_path=str_path,
                error_message=str(exc),
            )

        total_pages = len(documents)

        # ── 3. Chunking ───────────────────────────────────────────────────────
        try:
            chunks = self._split_documents(documents, str_path)
        except Exception as exc:  # noqa: BLE001
            logger.error("Chunking hatası: %s", exc)
            return ProcessingResult(
                success=False,
                source_path=str_path,
                total_pages=total_pages,
                error_message=f"Metin parçalama sırasında hata oluştu: {exc}",
            )

        return ProcessingResult(
            success=True,
            source_path=str_path,
            chunks=chunks,
            total_pages=total_pages,
            total_chunks=len(chunks),
        )

    # ── Toplu işleme ─────────────────────────────────────────────────────────
    def process_batch(self, pdf_paths: List[str]) -> List[ProcessingResult]:
        """
        Birden fazla PDF'i sırayla işler (post-MVP çoklu rapor karşılaştırması için).

        Args:
            pdf_paths: İşlenecek PDF yollarının listesi.

        Returns:
            Her dosya için bir ProcessingResult listesi.
        """
        results: List[ProcessingResult] = []
        for path in pdf_paths:
            logger.info("Toplu işleme: %s", path)
            results.append(self.process(path))
        successful = sum(1 for r in results if r.success)
        logger.info(
            "Toplu işleme tamamlandı: %d/%d başarılı.", successful, len(results)
        )
        return results


# ── CLI / Hızlı Test ──────────────────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Kullanım: python document_processor.py <pdf_dosyasi.pdf>")
        sys.exit(1)

    target_pdf = sys.argv[1]
    processor = DocumentProcessor()
    result = processor.process(target_pdf)

    print("\n" + "=" * 60)
    print(result)
    print("=" * 60)

    if result.success and result.chunks:
        print("\n── İlk 3 Chunk Önizlemesi ──")
        for i, chunk in enumerate(result.chunks[:3], start=1):
            meta = chunk.metadata
            print(
                f"\n[Chunk {i}] Sayfa: {meta.get('sayfa_no', '?')} | "
                f"Karakter: {len(chunk.page_content)}"
            )
            print(chunk.page_content[:200].replace("\n", " ") + "…")
