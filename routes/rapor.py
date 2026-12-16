"""Raporlar (işletme sahibi): kritik stok, yeniden sipariş önerisi, aylık giriş-çıkış,
tedarikçi özeti, en çok satanlar.
Hepsi JOIN + GROUP BY + aggregate (SUM, COUNT, MAX) sorgularıdır; ORM ile yazılmıştır."""
import math

from flask import Blueprint, render_template
from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import joinedload

from models import Siparis, SiparisKalemi, StokHareketi, Tedarikci, Urun, db
from yetki import rol_gerekli

bp = Blueprint("rapor", __name__, url_prefix="/raporlar")


def kritik_stoklar():
    """Stoğu kendi kritik seviyesinin altındaki ürünler (ana sayfa ve API de kullanır)."""
    return db.session.scalars(
        select(Urun).options(joinedload(Urun.kategori))
        .where(Urun.stok_miktari < Urun.kritik_seviye)
        .order_by(Urun.stok_miktari)
    ).all()


def aylik_hareketler():
    h = StokHareketi
    ay = func.to_char(func.date_trunc("month", h.hareket_tarihi), "YYYY-MM")
    return db.session.execute(
        select(
            ay.label("ay"),
            func.coalesce(func.sum(h.miktar).filter(h.hareket_tipi == "giris"), 0).label("giris"),
            func.coalesce(func.sum(h.miktar).filter(h.hareket_tipi == "cikis"), 0).label("cikis"),
        ).group_by(ay).order_by(ay)
    ).all()


GECMIS_GUN = 90   # satış hızı son kaç güne bakılarak hesaplanır
HEDEF_GUN = 30    # öneri, bu kadar gün yetecek stok + kritik seviye kadar olacak şekilde


def yeniden_siparis_onerileri():
    """Ek modül: geçmiş satışlara göre yeniden sipariş önerisi.

    Her ürün için son 90 gündeki çıkışlar (onaylanan siparişler) toplanır:
        günlük satış     = son 90 gündeki çıkış / 90
        kaç güne yeter   = stok / günlük satış
        hedef stok       = günlük satış × 30 + kritik seviye
        önerilen sipariş = hedef stok − mevcut stok  (0'dan büyükse listelenir)
    Ayrıca o ürünü en son hangi tedarikçiden, kaça aldığımız da gösterilir.
    """
    h = StokHareketi
    baslangic = func.now() - literal_column(f"INTERVAL '{GECMIS_GUN} days'")
    satis = (
        select(h.urun_id, func.sum(h.miktar).label("satilan"))
        .where(h.hareket_tipi == "cikis", h.hareket_tarihi >= baslangic)
        .group_by(h.urun_id).subquery()
    )
    son_alim = (
        select(h.urun_id, h.tedarikci_id, h.birim_maliyet,
               func.row_number().over(partition_by=h.urun_id,
                                      order_by=h.hareket_tarihi.desc()).label("sira"))
        .where(h.hareket_tipi == "giris").subquery()
    )
    satirlar = db.session.execute(
        select(Urun, func.coalesce(satis.c.satilan, 0).label("satilan"),
               Tedarikci.firma_adi, son_alim.c.birim_maliyet)
        .outerjoin(satis, satis.c.urun_id == Urun.urun_id)
        .outerjoin(son_alim, (son_alim.c.urun_id == Urun.urun_id) & (son_alim.c.sira == 1))
        .outerjoin(Tedarikci, Tedarikci.tedarikci_id == son_alim.c.tedarikci_id)
    ).all()

    oneriler = []
    for urun, satilan, firma, maliyet in satirlar:
        gunluk = satilan / GECMIS_GUN
        hedef = math.ceil(gunluk * HEDEF_GUN) + urun.kritik_seviye
        miktar = hedef - urun.stok_miktari
        if miktar <= 0:
            continue
        oneriler.append({
            "urun_id": urun.urun_id, "urun": urun.ad, "birim": urun.birim,
            "stok": urun.stok_miktari, "kritik_seviye": urun.kritik_seviye,
            "son_90_gun_satis": int(satilan), "gunluk_satis": round(gunluk, 2),
            "kac_gune_yeter": round(urun.stok_miktari / gunluk) if gunluk else None,
            "onerilen_miktar": miktar, "tedarikci": firma,
            "tahmini_maliyet": float(maliyet * miktar) if maliyet is not None else None,
        })
    # En acil olan (en az gün yetecek) en üstte; satışı olmayanlar sona
    return sorted(oneriler, key=lambda o: (o["kac_gune_yeter"] is None, o["kac_gune_yeter"] or 0))


@bp.route("/")
@rol_gerekli("sahip")
def index():
    h, sk = StokHareketi, SiparisKalemi
    aylik = aylik_hareketler()

    tedarikci_maliyet = func.sum(h.miktar * h.birim_maliyet)
    tedarikci = db.session.execute(
        select(
            Tedarikci.tedarikci_id, Tedarikci.firma_adi,
            func.count().label("alim_sayisi"),
            func.sum(h.miktar).label("toplam_adet"),
            tedarikci_maliyet.label("toplam_maliyet"),
            func.max(h.hareket_tarihi).label("son_alim"),
        )
        .join(h, h.tedarikci_id == Tedarikci.tedarikci_id)
        .where(h.hareket_tipi == "giris")
        .group_by(Tedarikci.tedarikci_id, Tedarikci.firma_adi)
        .order_by(tedarikci_maliyet.desc())
    ).all()

    ciro = func.sum(sk.miktar * sk.birim_fiyat)
    en_cok_satan = db.session.execute(
        select(Urun.urun_id, Urun.ad, Urun.birim,
               func.sum(sk.miktar).label("satilan"), ciro.label("ciro"))
        .join(sk, sk.urun_id == Urun.urun_id)
        .join(Siparis, Siparis.siparis_id == sk.siparis_id)
        .where(Siparis.durum.in_(["onaylandi", "teslim_edildi"]))
        .group_by(Urun.urun_id, Urun.ad, Urun.birim)
        .order_by(ciro.desc())
        .limit(5)
    ).all()

    # Grafik verisi Python listesine çevrilir; şablonda |tojson ile JavaScript'e aktarılır
    grafik = {
        "aylar": [s.ay for s in aylik],
        "giris": [int(s.giris) for s in aylik],
        "cikis": [int(s.cikis) for s in aylik],
    }
    return render_template("rapor/index.html", kritik=kritik_stoklar(), aylik=aylik, tedarikci=tedarikci,
                           en_cok_satan=en_cok_satan, grafik=grafik, oneriler=yeniden_siparis_onerileri(),
                           GECMIS_GUN=GECMIS_GUN, HEDEF_GUN=HEDEF_GUN)
