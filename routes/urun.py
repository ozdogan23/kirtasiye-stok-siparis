"""Ürün CRUD: listele (arama + kategori filtresi), detay, ekle, düzenle, sil (SQLAlchemy ORM).

Not: stok_miktari formda YOKTUR. Stok yalnızca stok_hareketi tablosuna
eklenen giriş/çıkış kayıtlarıyla, trigger tarafından değiştirilir.
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import or_, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import joinedload

from dogrulama import Dogrulayici
from hatalar import hata_mesaji
from models import Kategori, StokHareketi, Urun, db, kaydet
from yetki import giris_gerekli, rol, rol_gerekli

bp = Blueprint("urun", __name__, url_prefix="/urunler")


def _kategoriler():
    return db.session.scalars(select(Kategori).order_by(Kategori.ad)).all()


def urunleri_filtrele(arama="", kategori_id=None):
    """Liste sayfası ve REST API aynı filtreyi kullanır.
    ORM, arama metnini SQL'e parametre olarak verir (SQL Injection olmaz)."""
    sorgu = select(Urun).join(Urun.kategori).options(joinedload(Urun.kategori))
    if arama:
        desen = f"%{arama}%"
        sorgu = sorgu.where(or_(Urun.ad.ilike(desen), Urun.urun_kodu.ilike(desen)))
    if kategori_id:
        sorgu = sorgu.where(Urun.kategori_id == kategori_id)
    return db.session.scalars(sorgu.order_by(Kategori.ad, Urun.ad)).all()


@bp.route("/")
@giris_gerekli
def liste():
    arama = request.args.get("q", "").strip()
    kategori_id = request.args.get("kategori", type=int)
    return render_template("urun/liste.html", urunler=urunleri_filtrele(arama, kategori_id),
                           kategoriler=_kategoriler(), arama=arama, secili_kategori=kategori_id)


@bp.route("/<int:urun_id>")
@giris_gerekli
def detay(urun_id):
    urun = db.get_or_404(Urun, urun_id)
    hareketler = []
    if not rol("musteri"):  # müşteri maliyet ve stok hareketlerini görmez
        hareketler = db.session.scalars(
            select(StokHareketi)
            .where(StokHareketi.urun_id == urun_id)
            .options(joinedload(StokHareketi.tedarikci), joinedload(StokHareketi.kaydeden))
            .order_by(StokHareketi.hareket_tarihi.desc(), StokHareketi.hareket_id.desc())
        ).all()
    return render_template("urun/detay.html", urun=urun, hareketler=hareketler)


def urun_formunu_oku(form):
    """Web formu ve API için ortak doğrulama."""
    d = Dogrulayici(form)
    veri = {
        "kategori_id": d.tam_sayi("kategori_id", "Kategori"),
        "urun_kodu": d.metin("urun_kodu", "Ürün kodu", en_fazla=30),
        "ad": d.metin("ad", "Ürün adı", en_fazla=120),
        "birim": d.metin("birim", "Birim", en_fazla=20),
        "satis_fiyati": d.ondalik("satis_fiyati", "Satış fiyatı", en_az=0),
        "kritik_seviye": d.tam_sayi("kritik_seviye", "Kritik seviye", en_az=0),
    }
    if veri["urun_kodu"]:
        veri["urun_kodu"] = veri["urun_kodu"].upper()
    return veri, d.hatalar


@bp.route("/ekle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def ekle():
    if request.method == "POST":
        veri, hatalar = urun_formunu_oku(request.form)
        if not hatalar:
            try:
                urun = Urun(**veri)
                db.session.add(urun)
                kaydet()
                flash(f"“{urun.ad}” eklendi. Stok 0 ile başladı; stok girişiyle artırabilirsiniz.", "basari")
                return redirect(url_for("urun.detay", urun_id=urun.urun_id))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("urun/form.html", urun=request.form, kategoriler=_kategoriler(),
                               baslik="Yeni ürün"), 400
    return render_template("urun/form.html", urun={"birim": "adet", "kritik_seviye": 10},
                           kategoriler=_kategoriler(), baslik="Yeni ürün")


@bp.route("/<int:urun_id>/duzenle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def duzenle(urun_id):
    urun = db.get_or_404(Urun, urun_id)
    if request.method == "POST":
        veri, hatalar = urun_formunu_oku(request.form)
        if not hatalar:
            try:
                for alan, deger in veri.items():
                    setattr(urun, alan, deger)
                kaydet()
                flash("Ürün güncellendi.", "basari")
                return redirect(url_for("urun.detay", urun_id=urun_id))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("urun/form.html", urun=request.form, kategoriler=_kategoriler(),
                               baslik="Ürünü düzenle", urun_id=urun_id), 400
    return render_template("urun/form.html", urun=urun, kategoriler=_kategoriler(),
                           baslik="Ürünü düzenle", urun_id=urun_id)


@bp.route("/<int:urun_id>/sil", methods=["POST"])
@rol_gerekli("sahip")
def sil(urun_id):
    urun = db.get_or_404(Urun, urun_id)
    ad = urun.ad
    try:
        db.session.delete(urun)
        kaydet()
        flash(f"“{ad}” silindi.", "basari")
        return redirect(url_for("urun.liste"))
    except DBAPIError as e:
        # Stok hareketi veya sipariş kalemi olan ürün silinemez (geçmiş kayıtlar korunur)
        flash(hata_mesaji(e, silme=True) + " (Ürünün stok hareketi veya siparişi var.)", "hata")
        return redirect(url_for("urun.detay", urun_id=urun_id))
