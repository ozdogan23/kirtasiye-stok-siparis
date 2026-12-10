"""Müşteri listesi ve müşteri detayı (siparişleri) — SQLAlchemy ORM."""
from flask import Blueprint, render_template
from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from models import Kullanici, Musteri, Siparis, SiparisKalemi, db
from yetki import rol_gerekli

bp = Blueprint("musteri", __name__, url_prefix="/musteriler")


@bp.route("/")
@rol_gerekli("sahip", "personel")
def liste():
    sk = SiparisKalemi
    # Harcama yalnızca onaylanan/teslim edilen siparişlerden hesaplanır (SUM ... FILTER)
    harcama = func.coalesce(
        func.sum(sk.miktar * sk.birim_fiyat).filter(Siparis.durum.in_(["onaylandi", "teslim_edildi"])), 0)
    sorgu = (
        select(Musteri, Kullanici,
               func.count(func.distinct(Siparis.siparis_id)).label("siparis_sayisi"),
               harcama.label("harcama"))
        .join(Kullanici, Kullanici.kullanici_id == Musteri.musteri_id)
        .outerjoin(Siparis, Siparis.musteri_id == Musteri.musteri_id)
        .outerjoin(sk, sk.siparis_id == Siparis.siparis_id)
        .group_by(Musteri.musteri_id, Kullanici.kullanici_id)
        .order_by(harcama.desc())
    )
    return render_template("musteri/liste.html", musteriler=db.session.execute(sorgu).all())


@bp.route("/<int:musteri_id>")
@rol_gerekli("sahip", "personel")
def detay(musteri_id):
    musteri = db.get_or_404(Musteri, musteri_id)
    siparisler = db.session.scalars(
        select(Siparis).where(Siparis.musteri_id == musteri_id)
        .options(selectinload(Siparis.kalemler))
        .order_by(Siparis.siparis_tarihi.desc())
    ).all()
    return render_template("musteri/detay.html", musteri=musteri, siparisler=siparisler)
