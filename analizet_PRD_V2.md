**Analiz-et.com - AI-Native Finansal ve Borsa Analiz Asistanı**

_Agentic RAG Ürünü - Ürün Gereksinimleri Dokümanı (PRD)_

| Yazar: Samet<br><br>Durum: DRAFT<br><br>Güncelleme: 2026.07.07 | Strateji / Rakip Analizi Notu (Appendix)<br><br>UX Akış Taslağı (Appendix)<br><br>Teknik Mimari (Appendix) | PM: Samet<br><br>UX: Samet<br><br>ENG: Samet |
| -------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------- | -------------------------------------------- |

# Problem

Bireysel yatırımcılar, şirketlerin yayınladığı yüzlerce sayfalık faaliyet raporlarını (PDF) okurken ciddi zaman kaybeder ve kritik riskleri (dava, zarar, likidite sorunu vb.) gözden kaçırabilir. Üstelik rapordaki statik geçmiş verileri, piyasadaki canlı fiyatlama metrikleriyle (F/K oranı, anlık hisse fiyatı) anlık olarak birleştirip yorumlamak, ortalama bir yatırımcı için ciddi bir analitik darboğazdır.

- Bireysel yatırımcıların büyük çoğunluğu, kurumsal analistlerin sahip olduğu zaman ve araçlara sahip değil.
- BIST ve küresel piyasalarda faaliyet raporları genellikle 100+ sayfa ve teknik jargon içerir; kritik bir dipnotu kaçırmak maliyetli olabilir.
- Mevcut çözümler ya sadece statik rapor özetliyor (canlı veriyle sentezlemiyor) ya da sadece anlık fiyat gösteriyor (rapor bağlamı yok); ikisini birleştiren, kaynak gösteren bir araç eksik.

## Vision & Opportunity

Analiz-et.com: bireysel yatırımcılara ve öğrenci/analist adaylarına, yapay zeka ajanları aracılığıyla saatler süren rapor okuma ve veri karşılaştırma işlemini saniyeler içinde, kaynağı gösterilebilir ve veriye dayalı şekilde sunan bir "agentic" finansal analiz asistanı sağlamak.

- Türkiye'de bireysel yatırımcı sayısı son yıllarda hızla arttı; buna karşılık Türkçe ve BIST odaklı, kaynak gösteren bir AI analiz aracı henüz yaygın değil - bu net bir niş fırsatı.

## Target Use Cases

_Kullanıcı tipleri, çözüme değil soruna odaklı ve öncelik sırasına göre listelenmiştir._

- Zamanı kısıtlı bir bireysel yatırımcı olarak, karmaşık faaliyet raporlarındaki potansiyel "risk" ifadelerini hızlıca filtrelemek istiyorum.
- Analitik düşünen bir borsacı/analist olarak, şirketin geçmiş bilançosunu o anki canlı piyasa değerleriyle karşılaştırarak aksiyon almak istiyorum.
- Finans okur-yazarlığı gelişmekte olan bir öğrenci/yeni yatırımcı olarak, 100+ sayfalık bir raporu okumak yerine ona doğrudan soru sormak ve güvenilir, kaynaklı bir cevap almak istiyorum.
- (post-MVP) Bir portföy takip eden kullanıcı olarak, birden fazla şirketin raporunu karşılaştırmalı görmek istiyorum.

## Landscape

Mevcut alternatifler iki uçta kümeleniyor: (1) genel amaçlı sohbet asistanları (ChatGPT vb.) - rapor yükleyip soru sorulabiliyor ama canlı piyasa verisiyle tool-use entegrasyonu ve "Kaynak: Sayfa X" referansı yok; (2) klasik finans veri terminalleri (Bloomberg, Yahoo Finance, İş Yatırım/Fintables gibi yerli platformlar) - canlı veri güçlü ama doğal dilde rapor sorgulama ve sentez yeteneği yok.

- Regülasyon riski: Sistemin "yatırım tavsiyesi" olarak algılanmaması için net bir yasal uyarı (disclaimer) ve "sadece veri analizi" konumlandırması şart (SPK mevzuatı kapsamında yetkisiz yatırım danışmanlığı hassasiyeti var).
- Veri kaynağı riski: yfinance gibi ücretsiz API'ler BIST hisseleri için zaman zaman tutarsız/gecikmeli veri dönebilir; canlı veri sağlayıcısı seçimi kritik bir mimari karardır.

# Proposed Solution

Kullanıcıların statik finansal raporları (PDF) yükleyebildiği, sistemin bunu RAG ile bağlama oturttuğu ve gerektiğinde canlı borsa verisini (Agentic Tool Use) çekerek sentezlenmiş, kaynağı gösterilen raporlar ürettiği uçtan uca bir AI asistanı.

**En önemli 3 MVP değer önerisi:**

**1\. Belirli bir hissenin anlık fiyatını ve temel özetini hızlıca getirebilme** _(the vitamin)_

**2\. Yüzlerce sayfalık PDF içinde spesifik bir soruya "Kaynak: Sayfa X" referansıyla halüsinasyonsuz anında cevap bulabilme** _(the painkiller)_

**3\. Statik rapor verisiyle canlı API verisini birleştirip kıdemli bir analist gibi SWOT sentezi yapabilme** _(the steroid)_

## Goals

- Finansal döküman analiz süresini %90 oranında kısaltmak.
- RAG mimarisi ile sıfır halüsinasyonlu (tamamen rapora dayalı, kaynak gösteren) yanıtlar üretmek.
- Bir kullanılabilir demo/portföy ürünü olarak analizet.com üzerinden canlıya alınmak ve OBSS stajı için agentic mimari + model seçimi kararlarını somut şekilde göstermek.

**Non-Goals**

- Otomatik alım-satım (trading) işlemleri yapmak.
- Kesin yatırım tavsiyesi (al/tut/sat) vermek - sistem yalnızca veriye dayalı analiz sunar, yasal uyarı her ekranda gösterilir.
- MVP kapsamında portföy yönetimi veya çoklu-şirket karşılaştırması (post-MVP'ye bırakıldı).

**Y1 Success Metrics**

| **GOALS**             | **SIGNALS**                                           | **METRICS**                    | **TARGETS** |
| --------------------- | ----------------------------------------------------- | ------------------------------ | ----------- |
| Teknik Güvenilirlik   | Modelin kaynak göstererek doğru cevap vermesi         | Halüsinasyon Oranı             | < %5        |
| Sistem Stabilitesi    | Dış API'lerle (yfinance/borsa) kesintisiz haberleşme  | Tool Use Başarı Oranı          | \> %95      |
| Bütçe Optimizasyonu   | Token harcamasının kontrolü                           | Sorgu Başına Maliyet           | < \$0.05    |
| Kullanıcı Benimsemesi | Beta kullanıcılarının tekrar kullanması               | Haftalık Aktif Kullanıcı (WAU) | İlk ay > 50 |
| Ürün Değeri           | Kullanıcı bir soruyu manuel rapor okumadan cevaplıyor | Oturum başına ort. soru sayısı | \> 3        |

## Conceptual Model

- Doküman: LangChain ile "chunk"lara bölünüp vektör veritabanına (ChromaDB) aktarılan statik PDF faaliyet raporu.
- Araç: Ajanın dış dünyaya bağlandığı Python fonksiyonu (örn. yfinance ile anlık fiyat/temel oran çekme.
- Ajan: Sistemin karar alıcı LLM beyni - hangi tool'un ne zaman çağrılacağına, RAG'e mi yoksa canlı veriye mi başvurulacağına karar verir.
- Oturum: Kullanıcının bir rapor etrafında yürüttüğü çok turlu, bağlamı korunan sohbet.

## Requirements

Gereksinimler, en yaygın kullanıcı yolculuğuna (CUJ) göre önceliklendirilmiştir:

**Legend: \[P0\] = MVP için zorunlu \[P1\] = İyi bir deneyim için önemli \[P2\] = Olsa iyi olur (nice-to-have)**

### CUJ 1 - Faaliyet Raporu Analizi ve Sorgulama (RAG)

- **\[P0\]** Sistem PDF dosyalarını kabul etmeli ve metni parçalayarak (chunking) vektör veritabanına kaydetmelidir.
- **\[P0\]** Kullanıcı rapora dair spesifik sorular sorabilmelidir.
- **\[P0\]** Sistem, cevapların sonuna mutlaka "Kaynak: Sayfa X" referansını eklemelidir.
- **\[P1\]** Sistem okunamayan veya şifreli PDF'ler için çökmeden anlaşılır bir uyarı mesajı dönmelidir.
- **\[P2\]** Kullanıcı, birden fazla raporu (örn. 2023 ve 2024 faaliyet raporu) aynı oturumda karşılaştırmalı sorgulayabilmelidir.

### CUJ 2 - Canlı Piyasa Verisiyle Sentez (Tool Use)

- **\[P0\]** Model, kullanıcının talebi üzerine yfinance (veya eşdeğeri) aracını tetikleyerek canlı hisse fiyatını çekebilmelidir.
- **\[P0\]** Model, statik PDF verisiyle çekilen anlık veriyi karşılaştırmalı olarak yorumlayabilmelidir.
- **\[P1\]** API limit aşımlarında (rate limit) veya yanlış hisse kodlarında (ticker) sistem "graceful degradation" ile kullanıcıyı bilgilendirmelidir.
- **\[P2\]** Kullanıcıya fiyat hareketleri basit bir grafik olarak sunulabilmelidir.

### CUJ 3 - Risk Tespiti ve Özet Raporlama

- **\[P0\]** Prompt injection (sistem komutlarını kırma) denemelerinde sistem bağlamın dışına çıkmayı reddetmelidir.
- **\[P1\]** Sistem istendiğinde 3 maddelik (Güçlü Yönler / Zayıf Yönler / Fırsatlar) SWOT özeti üretebilmelidir.
- **\[P2\]** PDF yüklendiğinde "risk", "dava", "zarar" gibi kritik kelimeleri tarayarak otomatik bir ön uyarı raporu oluşturabilmelidir.

### CUJ 4 - Hesap ve Erişim (analiz-et.com)

- **\[P0\]** Kullanıcılar giriş yapmadan demo bir rapor üzerinde ürünü deneyebilmelidir (aktivasyon sürtünmesini azaltmak için).
- **\[P1\]** Kayıtlı kullanıcılar geçmiş sorgu/oturum geçmişlerine tekrar erişebilmelidir.
- **\[P2\]** Kullanıcı başına günlük sorgu/kota limiti (maliyet kontrolü için) uygulanabilmelidir.

# Appendix

## Product/design considerations

- Mimari Seçim: Ağır mantıksal çıkarım ve RAG orkestrasyonu için Claude Sonnet kullanılacaktır; maliyet-performans dengesi için basit sorgularda daha küçük bir model değerlendirilebilir (model routing).
- Veri Gizliliği: Kullanıcı dökümanları (PDF'ler) yalnızca oturum bazlı / lokal ChromaDB üzerinde tutulacak, üçüncü taraflarla paylaşılmayacaktır.
- Yasal Uyarı: Uygulama, "yatırım danışmanlığı değildir" ibaresini her rapor çıktısında görünür şekilde gösterecektir.
- Standalone site mi entegrasyon mu: MVP'de standalone web uygulaması (analiz-et.com); post-MVP'de tarayıcı eklentisi veya API olarak üçüncü taraf uygulamalara sunulabilir.

## GTM (Yayına Alma)

- Konumlandırma: "Faaliyet raporunu okuma, ona soru sor." - Türkçe, BIST-odaklı, kaynak gösteren ilk agentic finans asistanı.
- İlk kullanıcı kitlesi: üniversite finans/ekonomi toplulukları, yatırım forumları (r/YatirimTurkiye vb.).
- Fiyatlandırma: MVP'de ücretsiz beta (kota limitli); post-MVP'de kullanım bazlı (sorgu başına) veya aylık abonelik modeli değerlendirilebilir.