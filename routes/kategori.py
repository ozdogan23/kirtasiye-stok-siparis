"""Kategori CRUD: listele, ekle, düzenle, sil."""
import psycopg2
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from db import calistir, hata_mesaji, sorgu
from dogrulama import Dogrulayici
from yetki import rol_gerekli

bp = Blueprint("kategori", __name__, url_prefix="/kategoriler")


def _kategori_getir(kategori_id):
    kategori = sorgu("SELECT * FROM kategori WHERE kategori_id = %s", (kategori_id,), tek=True)
    if kategori is None:
        abort(404)
    return kategori


@bp.route("/")
@rol_gerekli("sahip", "personel")
def liste():
    # LEFT JOIN + GROUP BY: hiç ürünü olmayan kategori de listede 0 ile görünür
    kategoriler = sorgu(
        """
        SELECT k.kategori_id, k.ad, k.aciklama, COUNT(u.urun_id) AS urun_sayisi
          FROM kategori k
          LEFT JOIN urun u ON u.kategori_id = k.kategori_id
         GROUP BY k.kategori_id, k.ad, k.aciklama
         ORDER BY k.ad
        """
    )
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
                calistir("INSERT INTO kategori (ad, aciklama) VALUES (%s, %s)",
                         (veri["ad"], veri["aciklama"]))
                flash(f"“{veri['ad']}” kategorisi eklendi.", "basari")
                return redirect(url_for("kategori.liste"))
            except psycopg2.Error as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("kategori/form.html", kategori=request.form, baslik="Yeni kategori")
    return render_template("kategori/form.html", kategori={}, baslik="Yeni kategori")


@bp.route("/<int:kategori_id>/duzenle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def duzenle(kategori_id):
    kategori = _kategori_getir(kategori_id)
    if request.method == "POST":
        veri, hatalar = _formu_oku()
        if not hatalar:
            try:
                calistir("UPDATE kategori SET ad = %s, aciklama = %s WHERE kategori_id = %s",
                         (veri["ad"], veri["aciklama"], kategori_id))
                flash("Kategori güncellendi.", "basari")
                return redirect(url_for("kategori.liste"))
            except psycopg2.Error as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("kategori/form.html", kategori=request.form, baslik="Kategoriyi düzenle")
    return render_template("kategori/form.html", kategori=kategori, baslik="Kategoriyi düzenle")


@bp.route("/<int:kategori_id>/sil", methods=["POST"])
@rol_gerekli("sahip")
def sil(kategori_id):
    kategori = _kategori_getir(kategori_id)
    try:
        calistir("DELETE FROM kategori WHERE kategori_id = %s", (kategori_id,))
        flash(f"“{kategori['ad']}” kategorisi silindi.", "basari")
    except psycopg2.Error as e:
        # ON DELETE RESTRICT: içinde ürün olan kategori silinemez
        flash(hata_mesaji(e, silme=True) + " (Önce bu kategorideki ürünleri taşıyın.)", "hata")
    return redirect(url_for("kategori.liste"))
