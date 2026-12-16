"""
ORM modelleri (Aşama 5: ham SQL'den SQLAlchemy ORM'e geçiş)

Her sınıf veritabanındaki bir tabloya karşılık gelir. Tablolar, trigger'lar ve
siparis_onayla() fonksiyonu veritabani/01_sema.sql ile kurulur; ORM bu tabloları
kullanır ama yeniden oluşturmaz (db.create_all() çağrılmaz).
Böylece iş kuralları (stok trigger'ı, durum makinesi) veritabanında kalır ve
uygulama hangi yoldan gelirse gelsin (web, API, pgAdmin) korunur.
"""
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, Index, func

db = SQLAlchemy()


class Kullanici(db.Model):
    __tablename__ = "kullanici"
    __table_args__ = (CheckConstraint("rol IN ('sahip', 'personel', 'musteri')"),)

    kullanici_id = db.Column(db.Integer, primary_key=True)
    ad_soyad = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), nullable=False, unique=True)
    sifre_hash = db.Column(db.String(255), nullable=False)
    rol = db.Column(db.String(20), nullable=False)
    kayit_tarihi = db.Column(db.DateTime, nullable=False, server_default=func.now())

    # Kullanici 1:1 Musteri  (uselist=False -> liste değil tek nesne)
    musteri = db.relationship("Musteri", back_populates="kullanici", uselist=False,
                              cascade="all, delete-orphan", passive_deletes=True)


class Musteri(db.Model):
    __tablename__ = "musteri"

    # PK aynı zamanda FK: her müşteri tam olarak bir kullanıcıdır
    musteri_id = db.Column(db.Integer, db.ForeignKey("kullanici.kullanici_id", ondelete="CASCADE"),
                           primary_key=True)
    telefon = db.Column(db.String(20))
    adres = db.Column(db.String(250), nullable=False)
    firma_adi = db.Column(db.String(120))

    kullanici = db.relationship("Kullanici", back_populates="musteri")
    siparisler = db.relationship("Siparis", back_populates="musteri", passive_deletes="all")


class Kategori(db.Model):
    __tablename__ = "kategori"

    kategori_id = db.Column(db.Integer, primary_key=True)
    ad = db.Column(db.String(60), nullable=False, unique=True)
    aciklama = db.Column(db.Text)

    # Kategori 1:N Urun. passive_deletes="all": silmede ORM ürünlere dokunmaz,
    # karar veritabanındaki ON DELETE RESTRICT kuralına bırakılır.
    urunler = db.relationship("Urun", back_populates="kategori", passive_deletes="all")


class Tedarikci(db.Model):
    __tablename__ = "tedarikci"

    tedarikci_id = db.Column(db.Integer, primary_key=True)
    firma_adi = db.Column(db.String(120), nullable=False, unique=True)
    yetkili_kisi = db.Column(db.String(100))
    telefon = db.Column(db.String(20))
    email = db.Column(db.String(120))
    aktif = db.Column(db.Boolean, nullable=False, server_default="true")

    hareketler = db.relationship("StokHareketi", back_populates="tedarikci", passive_deletes="all")


class Urun(db.Model):
    __tablename__ = "urun"
    __table_args__ = (Index("idx_urun_kategori", "kategori_id"),)

    urun_id = db.Column(db.Integer, primary_key=True)
    kategori_id = db.Column(db.Integer, db.ForeignKey("kategori.kategori_id", ondelete="RESTRICT"),
                            nullable=False)
    urun_kodu = db.Column(db.String(30), nullable=False, unique=True)
    ad = db.Column(db.String(120), nullable=False)
    birim = db.Column(db.String(20), nullable=False, server_default="adet")
    satis_fiyati = db.Column(db.Numeric(10, 2), nullable=False)
    # stok_miktari YALNIZCA trigger tarafından değiştirilir; uygulama bu alana yazmaz
    stok_miktari = db.Column(db.Integer, nullable=False, server_default="0")
    kritik_seviye = db.Column(db.Integer, nullable=False, server_default="10")

    kategori = db.relationship("Kategori", back_populates="urunler")
    hareketler = db.relationship("StokHareketi", back_populates="urun", passive_deletes="all")

    @property
    def kritik_mi(self):
        return self.stok_miktari < self.kritik_seviye

    def sozluk(self, maliyet_bilgisi=True):
        """REST API için JSON'a çevrilecek sözlük."""
        veri = {
            "urun_id": self.urun_id,
            "urun_kodu": self.urun_kodu,
            "ad": self.ad,
            "kategori": {"kategori_id": self.kategori_id, "ad": self.kategori.ad},
            "birim": self.birim,
            "satis_fiyati": float(self.satis_fiyati),
            "stok_miktari": self.stok_miktari,
        }
        if maliyet_bilgisi:
            veri["kritik_seviye"] = self.kritik_seviye
            veri["kritik_mi"] = self.kritik_mi
        return veri


class Siparis(db.Model):
    __tablename__ = "siparis"
    __table_args__ = (
        CheckConstraint("durum IN ('beklemede', 'onaylandi', 'reddedildi', 'iptal', 'teslim_edildi')"),
        Index("idx_siparis_musteri", "musteri_id"),
        Index("idx_siparis_durum", "durum"),
    )

    siparis_id = db.Column(db.Integer, primary_key=True)
    musteri_id = db.Column(db.Integer, db.ForeignKey("musteri.musteri_id", ondelete="RESTRICT"),
                           nullable=False)
    isleyen_personel_id = db.Column(db.Integer,
                                    db.ForeignKey("kullanici.kullanici_id", ondelete="SET NULL"))
    siparis_tarihi = db.Column(db.DateTime, nullable=False, server_default=func.now())
    durum = db.Column(db.String(20), nullable=False, server_default="beklemede")
    islem_tarihi = db.Column(db.DateTime)
    red_nedeni = db.Column(db.String(250))

    musteri = db.relationship("Musteri", back_populates="siparisler")
    isleyen_personel = db.relationship("Kullanici", foreign_keys=[isleyen_personel_id])
    # cascade: sipariş silinince kalemleri de silinir (veritabanındaki ON DELETE CASCADE ile aynı)
    kalemler = db.relationship("SiparisKalemi", back_populates="siparis",
                               cascade="all, delete-orphan", passive_deletes=True)

    @property
    def toplam(self):
        # Toplam tutar tabloda SAKLANMAZ, kalemlerden hesaplanır (3NF)
        return sum((k.tutar for k in self.kalemler), 0)

    def sozluk(self, kalemlerle=True):
        veri = {
            "siparis_id": self.siparis_id,
            "musteri": {"musteri_id": self.musteri_id, "ad_soyad": self.musteri.kullanici.ad_soyad},
            "durum": self.durum,
            "siparis_tarihi": self.siparis_tarihi.isoformat(),
            "islem_tarihi": self.islem_tarihi.isoformat() if self.islem_tarihi else None,
            "red_nedeni": self.red_nedeni,
            "toplam": float(self.toplam),
        }
        if kalemlerle:
            veri["kalemler"] = [
                {"urun_id": k.urun_id, "ad": k.urun.ad, "miktar": k.miktar,
                 "birim_fiyat": float(k.birim_fiyat), "tutar": float(k.tutar)}
                for k in self.kalemler
            ]
        return veri


class SiparisKalemi(db.Model):
    """Ara tablo: Siparis N:N Urun. Birleşik PK (siparis_id, urun_id)."""
    __tablename__ = "siparis_kalemi"
    __table_args__ = (Index("idx_kalem_urun", "urun_id"),)

    siparis_id = db.Column(db.Integer, db.ForeignKey("siparis.siparis_id", ondelete="CASCADE"),
                           primary_key=True)
    urun_id = db.Column(db.Integer, db.ForeignKey("urun.urun_id", ondelete="RESTRICT"),
                        primary_key=True)
    miktar = db.Column(db.Integer, nullable=False)
    birim_fiyat = db.Column(db.Numeric(10, 2), nullable=False)  # sipariş anındaki fiyat

    siparis = db.relationship("Siparis", back_populates="kalemler")
    urun = db.relationship("Urun")

    @property
    def tutar(self):
        return self.miktar * self.birim_fiyat


class StokHareketi(db.Model):
    __tablename__ = "stok_hareketi"
    __table_args__ = (
        Index("idx_hareket_urun_tarih", "urun_id", "hareket_tarihi"),
        Index("idx_hareket_tedarikci", "tedarikci_id"),
    )

    hareket_id = db.Column(db.Integer, primary_key=True)
    urun_id = db.Column(db.Integer, db.ForeignKey("urun.urun_id", ondelete="RESTRICT"), nullable=False)
    hareket_tipi = db.Column(db.String(10), nullable=False)  # 'giris' | 'cikis'
    miktar = db.Column(db.Integer, nullable=False)
    birim_maliyet = db.Column(db.Numeric(10, 2))
    tedarikci_id = db.Column(db.Integer, db.ForeignKey("tedarikci.tedarikci_id", ondelete="RESTRICT"))
    siparis_id = db.Column(db.Integer, db.ForeignKey("siparis.siparis_id", ondelete="RESTRICT"))
    kullanici_id = db.Column(db.Integer, db.ForeignKey("kullanici.kullanici_id", ondelete="SET NULL"))
    hareket_tarihi = db.Column(db.DateTime, nullable=False, server_default=func.now())
    aciklama = db.Column(db.String(250))

    urun = db.relationship("Urun", back_populates="hareketler")
    tedarikci = db.relationship("Tedarikci", back_populates="hareketler")
    kaydeden = db.relationship("Kullanici")

    @property
    def tutar(self):
        return self.miktar * self.birim_maliyet if self.birim_maliyet is not None else None


def kaydet():
    """Oturumdaki değişiklikleri kaydeder (COMMIT). Hata olursa hepsini geri alır
    (ROLLBACK) ve hatayı yukarı iletir. Bir commit = bir transaction."""
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
