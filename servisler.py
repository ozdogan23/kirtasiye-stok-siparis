"""
Sipariş iş mantığı. Web sayfaları (routes/siparis.py) ve REST API (routes/api.py)
aynı fonksiyonları kullanır; böylece kural tek yerde yazılır.
"""
from sqlalchemy import func, select

from models import Kullanici, Musteri, Siparis, SiparisKalemi, Urun, db, kaydet


class IsKuraliHatasi(Exception):
    """Kullanıcıya gösterilecek, veritabanına gitmeden yakalanan hata (ör. ürün yok)."""


def musteri_mi(musteri_id):
    return db.session.scalar(
        select(func.count()).select_from(Musteri)
        .join(Kullanici, Kullanici.kullanici_id == Musteri.musteri_id)
        .where(Musteri.musteri_id == musteri_id, Kullanici.rol == "musteri")
    ) == 1


def kalemleri_birlestir(satirlar):
    """[(urun_id, miktar), ...] listesini doğrular; aynı ürün iki kez varsa miktarları toplar
    (siparis_kalemi'nin PK'si (siparis_id, urun_id) olduğu için aynı ürün iki satır olamaz)."""
    kalemler, hatalar = {}, []
    for sira, (urun_id, miktar) in enumerate(satirlar, start=1):
        try:
            urun_id, miktar = int(urun_id), int(miktar)
        except (TypeError, ValueError):
            hatalar.append(f"{sira}. satırdaki değerler geçersiz.")
            continue
        if miktar < 1:
            hatalar.append(f"{sira}. satırda miktar en az 1 olmalı.")
            continue
        kalemler[urun_id] = kalemler.get(urun_id, 0) + miktar
    if not kalemler and not hatalar:
        hatalar.append("Siparişe en az bir ürün eklenmeli.")
    return kalemler, hatalar


def siparis_olustur(musteri_id, kalemler):
    """TRANSACTION: sipariş ve bütün kalemleri tek commit ile kaydedilir.
    Herhangi biri başarısız olursa rollback yapılır, yarım sipariş kalmaz."""
    urunler = {u.urun_id: u for u in db.session.scalars(
        select(Urun).where(Urun.urun_id.in_(kalemler.keys())))}
    eksik = set(kalemler) - set(urunler)
    if eksik:
        raise IsKuraliHatasi(f"Ürün bulunamadı: {', '.join(map(str, sorted(eksik)))}")

    siparis = Siparis(musteri_id=musteri_id)
    for urun_id, miktar in kalemler.items():
        # Birim fiyat istemciden değil, ürünün o anki satış fiyatından alınır
        siparis.kalemler.append(
            SiparisKalemi(urun_id=urun_id, miktar=miktar, birim_fiyat=urunler[urun_id].satis_fiyati))
    db.session.add(siparis)
    kaydet()
    return siparis


def siparis_onayla(siparis_id, personel_id):
    """Veritabanındaki siparis_onayla() fonksiyonunu ORM üzerinden çağırır.
    Fonksiyon kendi içinde satırları kilitler (FOR UPDATE), stoğu kontrol eder;
    yeterliyse çıkış hareketlerini yazar, değilse siparişi reddeder.
    Dönüş: 'onaylandi' veya 'reddedildi'."""
    try:
        sonuc = db.session.scalar(select(func.siparis_onayla(siparis_id, personel_id)))
        kaydet()
    except Exception:
        db.session.rollback()
        raise
    db.session.expire_all()  # trigger'ların değiştirdiği stok ve durum yeniden okunsun
    return sonuc


def durum_degistir(siparis, yeni_durum, personel_id=None):
    """Geçersiz geçişleri (ör. iptal -> onaylandi) veritabanındaki trigger engeller."""
    siparis.durum = yeni_durum
    siparis.islem_tarihi = func.now()
    if personel_id:
        siparis.isleyen_personel_id = personel_id
    kaydet()


def siparis_kalemlerini_guncelle(siparis_id, kalemler):
    """Bekleyen bir siparişin ürünlerini ve adetlerini değiştirir.
    Sipariş satırı kilitlenir (SELECT ... FOR UPDATE): aynı anda personel onaylamaya
    çalışırsa ikisinden biri bekler, onaylanmış bir sipariş değiştirilemez.
    Eski kalemler silinip yenileri ürünlerin o anki fiyatıyla eklenir (tek transaction)."""
    siparis = db.session.get(Siparis, siparis_id, with_for_update=True)
    if siparis.durum != "beklemede":
        db.session.rollback()
        raise IsKuraliHatasi("Yalnızca beklemedeki sipariş düzenlenebilir.")
    urunler = {u.urun_id: u for u in db.session.scalars(
        select(Urun).where(Urun.urun_id.in_(kalemler.keys())))}
    eksik = set(kalemler) - set(urunler)
    if eksik:
        db.session.rollback()
        raise IsKuraliHatasi(f"Ürün bulunamadı: {', '.join(map(str, sorted(eksik)))}")
    siparis.kalemler.clear()
    db.session.flush()  # eski kalemler önce silinsin (aynı ürün yeniden eklenebilsin)
    for urun_id, miktar in kalemler.items():
        siparis.kalemler.append(
            SiparisKalemi(urun_id=urun_id, miktar=miktar, birim_fiyat=urunler[urun_id].satis_fiyati))
    kaydet()
    return siparis
