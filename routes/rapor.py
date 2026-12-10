"""Raporlar (işletme sahibi): kritik stok, aylık giriş-çıkış, tedarikçi özeti, en çok satanlar.
Hepsi JOIN + GROUP BY + aggregate (SUM, COUNT, MAX) sorgularıdır; ORM ile yazılmıştır."""
from flask import Blueprint, render_template
from sqlalchemy import func, select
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
                           en_cok_satan=en_cok_satan, grafik=grafik)
