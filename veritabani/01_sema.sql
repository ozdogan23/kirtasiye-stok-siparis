-- =====================================================================
--  Küçük İşletme Stok ve Sipariş Takibi — Veritabanı Şeması
--  PostgreSQL 14+  |  3NF  |  8 tablo
-- =====================================================================

DROP TABLE IF EXISTS stok_hareketi, siparis_kalemi, siparis, urun,
                     tedarikci, kategori, musteri, kullanici CASCADE;

-- ---------------------------------------------------------------------
-- 1) KULLANICI : sisteme giriş yapan herkes (3 rol)
-- ---------------------------------------------------------------------
CREATE TABLE kullanici (
    kullanici_id  SERIAL PRIMARY KEY,
    ad_soyad      VARCHAR(100) NOT NULL,
    email         VARCHAR(120) NOT NULL UNIQUE,
    sifre_hash    VARCHAR(255) NOT NULL,          -- düz şifre ASLA tutulmaz
    rol           VARCHAR(20)  NOT NULL
                  CHECK (rol IN ('sahip', 'personel', 'musteri')),
    kayit_tarihi  TIMESTAMP    NOT NULL DEFAULT NOW()
);

-- ---------------------------------------------------------------------
-- 2) MUSTERI : müşteriye özgü bilgiler (Kullanici 1:1 Musteri)
--    PK aynı zamanda FK -> her müşteri tam olarak bir kullanıcıdır
-- ---------------------------------------------------------------------
CREATE TABLE musteri (
    musteri_id  INT PRIMARY KEY
                REFERENCES kullanici(kullanici_id) ON DELETE CASCADE,
    telefon     VARCHAR(20),
    adres       VARCHAR(250) NOT NULL,
    firma_adi   VARCHAR(120)                      -- kurumsal müşteri ise
);

-- ---------------------------------------------------------------------
-- 3) KATEGORI  (Kategori 1:N Urun)
-- ---------------------------------------------------------------------
CREATE TABLE kategori (
    kategori_id  SERIAL PRIMARY KEY,
    ad           VARCHAR(60) NOT NULL UNIQUE,
    aciklama     TEXT
);

-- ---------------------------------------------------------------------
-- 4) TEDARIKCI
-- ---------------------------------------------------------------------
CREATE TABLE tedarikci (
    tedarikci_id  SERIAL PRIMARY KEY,
    firma_adi     VARCHAR(120) NOT NULL UNIQUE,
    yetkili_kisi  VARCHAR(100),
    telefon       VARCHAR(20),
    email         VARCHAR(120),
    aktif         BOOLEAN NOT NULL DEFAULT TRUE
);

-- ---------------------------------------------------------------------
-- 5) URUN
--    stok_miktari: stok_hareketi'nden türetilebilir bir değerdir; hız ve
--    satır kilidi (FOR UPDATE) için bilinçli olarak tutulur, yalnızca
--    trigger ile güncellenir. CHECK (>= 0) eksi stoğu imkânsız kılar.
-- ---------------------------------------------------------------------
CREATE TABLE urun (
    urun_id        SERIAL PRIMARY KEY,
    kategori_id    INT NOT NULL
                   REFERENCES kategori(kategori_id) ON DELETE RESTRICT,
    urun_kodu      VARCHAR(30)   NOT NULL UNIQUE,
    ad             VARCHAR(120)  NOT NULL,
    birim          VARCHAR(20)   NOT NULL DEFAULT 'adet',
    satis_fiyati   NUMERIC(10,2) NOT NULL CHECK (satis_fiyati >= 0),
    stok_miktari   INT NOT NULL DEFAULT 0 CHECK (stok_miktari >= 0),
    kritik_seviye  INT NOT NULL DEFAULT 10 CHECK (kritik_seviye >= 0),
    aktif          BOOLEAN NOT NULL DEFAULT TRUE
);

-- ---------------------------------------------------------------------
-- 6) SIPARIS  (Musteri 1:N Siparis, Kullanici(personel) 1:N Siparis)
--    Toplam tutar TUTULMAZ -> siparis_kalemi'nden SUM ile hesaplanır (3NF)
-- ---------------------------------------------------------------------
CREATE TABLE siparis (
    siparis_id      SERIAL PRIMARY KEY,
    musteri_id      INT NOT NULL
                    REFERENCES musteri(musteri_id) ON DELETE RESTRICT,
    isleyen_personel_id INT
                    REFERENCES kullanici(kullanici_id) ON DELETE SET NULL,
    siparis_tarihi  TIMESTAMP   NOT NULL DEFAULT NOW(),
    durum           VARCHAR(20) NOT NULL DEFAULT 'beklemede'
                    CHECK (durum IN ('beklemede', 'onaylandi', 'reddedildi',
                                     'iptal', 'teslim_edildi')),
    islem_tarihi    TIMESTAMP,
    red_nedeni      VARCHAR(250)
);

-- ---------------------------------------------------------------------
-- 7) SIPARIS_KALEMI : ara tablo  (Siparis N:N Urun)
--    birim_fiyat burada tutulur çünkü sipariş anındaki fiyattır;
--    ürün fiyatı sonradan değişse de eski siparişler bozulmaz.
-- ---------------------------------------------------------------------
CREATE TABLE siparis_kalemi (
    siparis_id   INT NOT NULL REFERENCES siparis(siparis_id) ON DELETE CASCADE,
    urun_id      INT NOT NULL REFERENCES urun(urun_id)       ON DELETE RESTRICT,
    miktar       INT           NOT NULL CHECK (miktar > 0),
    birim_fiyat  NUMERIC(10,2) NOT NULL CHECK (birim_fiyat >= 0),
    PRIMARY KEY (siparis_id, urun_id)
);

-- ---------------------------------------------------------------------
-- 8) STOK_HAREKETI : her giriş/çıkışın değişmez kaydı
--    giris -> tedarikçiden alım (tedarikci_id + birim_maliyet zorunlu)
--    cikis -> onaylanan sipariş (siparis_id zorunlu)
-- ---------------------------------------------------------------------
CREATE TABLE stok_hareketi (
    hareket_id      SERIAL PRIMARY KEY,
    urun_id         INT NOT NULL REFERENCES urun(urun_id) ON DELETE RESTRICT,
    hareket_tipi    VARCHAR(10) NOT NULL CHECK (hareket_tipi IN ('giris', 'cikis')),
    miktar          INT NOT NULL CHECK (miktar > 0),
    birim_maliyet   NUMERIC(10,2) CHECK (birim_maliyet >= 0),
    tedarikci_id    INT REFERENCES tedarikci(tedarikci_id) ON DELETE RESTRICT,
    siparis_id      INT REFERENCES siparis(siparis_id)     ON DELETE RESTRICT,
    kullanici_id    INT REFERENCES kullanici(kullanici_id) ON DELETE SET NULL,
    hareket_tarihi  TIMESTAMP NOT NULL DEFAULT NOW(),
    aciklama        VARCHAR(250),
    CONSTRAINT chk_hareket_kaynagi CHECK (
        (hareket_tipi = 'giris' AND tedarikci_id IS NOT NULL
                                AND birim_maliyet IS NOT NULL
                                AND siparis_id IS NULL)
     OR (hareket_tipi = 'cikis' AND siparis_id IS NOT NULL
                                AND tedarikci_id IS NULL)
    )
);

-- ---------------------------------------------------------------------
-- INDEX'ler (sık filtrelenen / JOIN'lenen sütunlar)
-- ---------------------------------------------------------------------
CREATE INDEX idx_urun_kategori        ON urun(kategori_id);
CREATE INDEX idx_siparis_musteri      ON siparis(musteri_id);
CREATE INDEX idx_siparis_durum        ON siparis(durum);
CREATE INDEX idx_kalem_urun           ON siparis_kalemi(urun_id);
CREATE INDEX idx_hareket_urun_tarih   ON stok_hareketi(urun_id, hareket_tarihi);
CREATE INDEX idx_hareket_tedarikci    ON stok_hareketi(tedarikci_id);

-- =====================================================================
--  İŞ KURALLARI
-- =====================================================================

-- (A) Stok senkronizasyonu: her hareket ürün stoğunu otomatik günceller.
--     Çıkış stoğu eksiye düşürecekse CHECK hata verir, işlem geri alınır.
CREATE OR REPLACE FUNCTION fn_stok_guncelle() RETURNS TRIGGER AS $$
BEGIN
    UPDATE urun
       SET stok_miktari = stok_miktari +
           CASE WHEN NEW.hareket_tipi = 'giris' THEN NEW.miktar ELSE -NEW.miktar END
     WHERE urun_id = NEW.urun_id;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_stok_guncelle
AFTER INSERT ON stok_hareketi
FOR EACH ROW EXECUTE FUNCTION fn_stok_guncelle();

-- (B) Sipariş durum makinesi: yalnızca izin verilen geçişler yapılabilir.
--     beklemede -> onaylandi | reddedildi | iptal
--     onaylandi -> teslim_edildi
CREATE OR REPLACE FUNCTION fn_durum_gecisi_kontrol() RETURNS TRIGGER AS $$
BEGIN
    IF NEW.durum = OLD.durum THEN
        RETURN NEW;
    END IF;
    IF NOT (
        (OLD.durum = 'beklemede' AND NEW.durum IN ('onaylandi', 'reddedildi', 'iptal'))
     OR (OLD.durum = 'onaylandi' AND NEW.durum = 'teslim_edildi')
    ) THEN
        RAISE EXCEPTION 'Geçersiz durum geçişi: % -> %', OLD.durum, NEW.durum;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_durum_gecisi
BEFORE UPDATE OF durum ON siparis
FOR EACH ROW EXECUTE FUNCTION fn_durum_gecisi_kontrol();

-- (C) Sipariş onayı (tek transaction):
--     stok yeterliyse -> çıkış hareketleri yazılır, durum 'onaylandi'
--     yetersizse      -> hiçbir stok düşmez, durum 'reddedildi'
CREATE OR REPLACE FUNCTION siparis_onayla(p_siparis_id INT, p_personel_id INT)
RETURNS VARCHAR AS $$
DECLARE
    v_durum    VARCHAR(20);
    v_eksikler TEXT;
BEGIN
    SELECT durum INTO v_durum FROM siparis
     WHERE siparis_id = p_siparis_id FOR UPDATE;

    IF v_durum IS NULL THEN
        RAISE EXCEPTION 'Sipariş bulunamadı: %', p_siparis_id;
    ELSIF v_durum <> 'beklemede' THEN
        RAISE EXCEPTION 'Sipariş zaten işlenmiş (durum: %)', v_durum;
    ELSIF NOT EXISTS (SELECT 1 FROM siparis_kalemi WHERE siparis_id = p_siparis_id) THEN
        RAISE EXCEPTION 'Siparişte hiç kalem yok';
    END IF;

    -- İlgili ürün satırlarını kilitle (eşzamanlı iki onay aynı stoğu düşemesin)
    PERFORM 1 FROM urun
     WHERE urun_id IN (SELECT urun_id FROM siparis_kalemi WHERE siparis_id = p_siparis_id)
     ORDER BY urun_id
       FOR UPDATE;

    SELECT string_agg(u.ad || ' (istenen ' || k.miktar || ', stok ' || u.stok_miktari || ')', ', ')
      INTO v_eksikler
      FROM siparis_kalemi k JOIN urun u ON u.urun_id = k.urun_id
     WHERE k.siparis_id = p_siparis_id AND u.stok_miktari < k.miktar;

    IF v_eksikler IS NOT NULL THEN
        UPDATE siparis
           SET durum = 'reddedildi', isleyen_personel_id = p_personel_id,
               islem_tarihi = NOW(), red_nedeni = 'Yetersiz stok: ' || v_eksikler
         WHERE siparis_id = p_siparis_id;
        RETURN 'reddedildi';
    END IF;

    INSERT INTO stok_hareketi (urun_id, hareket_tipi, miktar, siparis_id, kullanici_id, aciklama)
    SELECT urun_id, 'cikis', miktar, p_siparis_id, p_personel_id, 'Sipariş #' || p_siparis_id
      FROM siparis_kalemi WHERE siparis_id = p_siparis_id;

    UPDATE siparis
       SET durum = 'onaylandi', isleyen_personel_id = p_personel_id, islem_tarihi = NOW()
     WHERE siparis_id = p_siparis_id;

    RETURN 'onaylandi';
END;
$$ LANGUAGE plpgsql;
