"""Kategori CRUD: listele, ekle, düzenle, sil (SQLAlchemy ORM)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError

from dogrulama import Dogrulayici
from hatalar import hata_mesaji
from models import Kategori, Urun, db, kaydet
from yetki import rol_gerekli

bp = Blueprint("kategori", __name__, url_prefix="/kategoriler")


@bp.route("/")
@rol_gerekli("sahip", "personel")
def liste():
    # LEFT JOIN + GROUP BY: hiç ürünü olmayan kategori de listede 0 ile görünür
    sorgu = (
        select(Kategori, func.count(Urun.urun_id).label("urun_sayisi"))
        .outerjoin(Urun, Urun.kategori_id == Kategori.kategori_id)
        .group_by(Kategori.kategori_id)
        .order_by(Kategori.ad)
    )
    kategoriler = db.session.execute(sorgu).all()  # [(Kategori, urun_sayisi), ...]
    return render_template("kategori/liste.html", kategoriler=kategoriler)


def _formu_oku():
    d = Dogrulayici(request.form)
    veri = {
        "ad": d.metin("ad", "Kategori adı", en_fazla=60),
        "aciklama": d.metin("aciklama", "Açıklama", zorunlu=False),
    }
    return veri, d.hatalar


@bp.route("/ekle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def ekle():
    if request.method == "POST":
        veri, hatalar = _formu_oku()
        if not hatalar:
            try:
                db.session.add(Kategori(**veri))
                kaydet()
                flash(f"“{veri['ad']}” kategorisi eklendi.", "basari")
                return redirect(url_for("kategori.liste"))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("kategori/form.html", kategori=request.form, baslik="Yeni kategori"), 400
    return render_template("kategori/form.html", kategori={}, baslik="Yeni kategori")


@bp.route("/<int:kategori_id>/duzenle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def duzenle(kategori_id):
    kategori = db.get_or_404(Kategori, kategori_id)
    if request.method == "POST":
        veri, hatalar = _formu_oku()
        if not hatalar:
            try:
                kategori.ad, kategori.aciklama = veri["ad"], veri["aciklama"]
                kaydet()  # ORM değişikliği fark eder ve UPDATE üretir
                flash("Kategori güncellendi.", "basari")
                return redirect(url_for("kategori.liste"))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("kategori/form.html", kategori=request.form, baslik="Kategoriyi düzenle"), 400
    return render_template("kategori/form.html", kategori=kategori, baslik="Kategoriyi düzenle")


@bp.route("/<int:kategori_id>/sil", methods=["POST"])
@rol_gerekli("sahip")
def sil(kategori_id):
    kategori = db.get_or_404(Kategori, kategori_id)
    ad = kategori.ad
    try:
        db.session.delete(kategori)
        kaydet()
        flash(f"“{ad}” kategorisi silindi.", "basari")
    except DBAPIError as e:
        # ON DELETE RESTRICT: içinde ürün olan kategori silinemez
        flash(hata_mesaji(e, silme=True) + " (Önce bu kategorideki ürünleri taşıyın.)", "hata")
    return redirect(url_for("kategori.liste"))
