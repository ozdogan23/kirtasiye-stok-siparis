"""Ürün CRUD: listele (arama + kategori filtresi), detay, ekle, düzenle, sil.

Not: stok_miktari formda YOKTUR. Stok yalnızca stok_hareketi tablosuna
eklenen giriş/çıkış kayıtlarıyla, trigger tarafından değiştirilir.
"""
import psycopg2
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from db import calistir, hata_mesaji, sorgu
from dogrulama import Dogrulayici
from yetki import giris_gerekli, rol, rol_gerekli

bp = Blueprint("urun", __name__, url_prefix="/urunler")


def _urun_getir(urun_id):
    urun = sorgu(
        """
        SELECT u.*, k.ad AS kategori_adi
          FROM urun u JOIN kategori k ON k.kategori_id = u.kategori_id
         WHERE u.urun_id = %s
        """,
        (urun_id,), tek=True,
    )
    if urun is None:
        abort(404)
    return urun


def _kategoriler():
    return sorgu("SELECT kategori_id, ad FROM kategori ORDER BY ad")


@bp.route("/")
@giris_gerekli
def liste():
    arama = request.args.get("q", "").strip()
    kategori_id = request.args.get("kategori", type=int)

    # Filtreler parametre olarak eklenir; kullanıcı metni SQL'e hiç karışmaz
    kosullar, params = [], []
    if arama:
        kosullar.append("(u.ad ILIKE %s OR u.urun_kodu ILIKE %s)")
        params += [f"%{arama}%", f"%{arama}%"]
    if kategori_id:
        kosullar.append("u.kategori_id = %s")
        params.append(kategori_id)
    where = ("WHERE " + " AND ".join(kosullar)) if kosullar else ""

    urunler = sorgu(
        f"""
        SELECT u.urun_id, u.urun_kodu, u.ad, u.birim, u.satis_fiyati,
               u.stok_miktari, u.kritik_seviye, k.ad AS kategori_adi
          FROM urun u JOIN kategori k ON k.kategori_id = u.kategori_id
          {where}
         ORDER BY k.ad, u.ad
        """,
        params,
    )
    return render_template("urun/liste.html", urunler=urunler, kategoriler=_kategoriler(),
                           arama=arama, secili_kategori=kategori_id)


@bp.route("/<int:urun_id>")
@giris_gerekli
def detay(urun_id):
    urun = _urun_getir(urun_id)
    if rol("musteri"):  # müşteri maliyet ve stok hareketlerini görmez
        return render_template("urun/detay.html", urun=urun, hareketler=[])
    hareketler = sorgu(
        """
        SELECT h.hareket_tarihi, h.hareket_tipi, h.miktar, h.birim_maliyet,
               h.siparis_id, t.firma_adi, k.ad_soyad AS kaydeden
          FROM stok_hareketi h
          LEFT JOIN tedarikci t ON t.tedarikci_id = h.tedarikci_id
          LEFT JOIN kullanici k ON k.kullanici_id = h.kullanici_id
         WHERE h.urun_id = %s
         ORDER BY h.hareket_tarihi DESC, h.hareket_id DESC
        """,
        (urun_id,),
    )
    return render_template("urun/detay.html", urun=urun, hareketler=hareketler)


def _formu_oku():
    d = Dogrulayici(request.form)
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
        veri, hatalar = _formu_oku()
        if not hatalar:
            try:
                yeni = calistir(
                    """
                    INSERT INTO urun (kategori_id, urun_kodu, ad, birim, satis_fiyati, kritik_seviye)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING urun_id
                    """,
                    (veri["kategori_id"], veri["urun_kodu"], veri["ad"], veri["birim"],
                     veri["satis_fiyati"], veri["kritik_seviye"]),
                    donen=True,
                )
                flash(f"“{veri['ad']}” eklendi. Stok 0 ile başladı; stok girişiyle artırabilirsiniz.",
                      "basari")
                return redirect(url_for("urun.detay", urun_id=yeni["urun_id"]))
            except psycopg2.Error as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("urun/form.html", urun=request.form, kategoriler=_kategoriler(),
                               baslik="Yeni ürün")
    return render_template("urun/form.html", urun={"birim": "adet", "kritik_seviye": 10},
                           kategoriler=_kategoriler(), baslik="Yeni ürün")


@bp.route("/<int:urun_id>/duzenle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def duzenle(urun_id):
    urun = _urun_getir(urun_id)
    if request.method == "POST":
        veri, hatalar = _formu_oku()
        if not hatalar:
            try:
                calistir(
                    """
                    UPDATE urun
                       SET kategori_id = %s, urun_kodu = %s, ad = %s, birim = %s,
                           satis_fiyati = %s, kritik_seviye = %s
                     WHERE urun_id = %s
                    """,
                    (veri["kategori_id"], veri["urun_kodu"], veri["ad"], veri["birim"],
                     veri["satis_fiyati"], veri["kritik_seviye"], urun_id),
                )
                flash("Ürün güncellendi.", "basari")
                return redirect(url_for("urun.detay", urun_id=urun_id))
            except psycopg2.Error as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("urun/form.html", urun=request.form, kategoriler=_kategoriler(),
                               baslik="Ürünü düzenle", urun_id=urun_id)
    return render_template("urun/form.html", urun=urun, kategoriler=_kategoriler(),
                           baslik="Ürünü düzenle", urun_id=urun_id)


@bp.route("/<int:urun_id>/sil", methods=["POST"])
@rol_gerekli("sahip")
def sil(urun_id):
    urun = _urun_getir(urun_id)
    try:
        calistir("DELETE FROM urun WHERE urun_id = %s", (urun_id,))
        flash(f"“{urun['ad']}” silindi.", "basari")
        return redirect(url_for("urun.liste"))
    except psycopg2.Error as e:
        # Stok hareketi veya sipariş kalemi olan ürün silinemez (geçmiş kayıtlar korunur)
        flash(hata_mesaji(e, silme=True) + " (Ürünün stok hareketi veya siparişi var.)", "hata")
        return redirect(url_for("urun.detay", urun_id=urun_id))
