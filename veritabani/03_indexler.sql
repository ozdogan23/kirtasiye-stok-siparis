-- =====================================================================
--  03_INDEXLER.sql  —  Sık filtrelenen / JOIN'lenen sütunlara index
--  Kurulu veritabanında bir kez çalıştırılır. IF NOT EXISTS sayesinde
--  index zaten varsa hata vermez, tekrar çalıştırmak güvenlidir.
--  Aynı index'ler models.py içinde de tanımlıdır (__table_args__).
-- =====================================================================

CREATE INDEX IF NOT EXISTS idx_urun_kategori      ON urun(kategori_id);            -- kategoriye göre ürün listesi
CREATE INDEX IF NOT EXISTS idx_siparis_musteri    ON siparis(musteri_id);          -- "Siparişlerim" sayfası
CREATE INDEX IF NOT EXISTS idx_siparis_durum      ON siparis(durum);               -- bekleyen siparişler
CREATE INDEX IF NOT EXISTS idx_kalem_urun         ON siparis_kalemi(urun_id);      -- en çok satan ürünler
CREATE INDEX IF NOT EXISTS idx_hareket_urun_tarih ON stok_hareketi(urun_id, hareket_tarihi); -- ürün geçmişi
CREATE INDEX IF NOT EXISTS idx_hareket_tedarikci  ON stok_hareketi(tedarikci_id);  -- tedarikçi alım geçmişi

-- Index'leri listeleme:
SELECT tablename, indexname, indexdef
  FROM pg_indexes
 WHERE schemaname = 'public' AND indexname LIKE 'idx_%'
 ORDER BY tablename, indexname;

-- Index'in kullanıldığını görmek için (sunumda gösterilebilir).
-- Tablo çok küçük olduğu için PostgreSQL normalde tüm tabloyu tarar;
-- enable_seqscan kapatılınca index'i seçtiği görülür:
--   SET enable_seqscan = off;
--   EXPLAIN SELECT * FROM siparis WHERE musteri_id = 5;
--   -> "Index Scan using idx_siparis_musteri on siparis"
--   RESET enable_seqscan;
