"""Tedarikçi CRUD: listele, detay (alım geçmişi), ekle, düzenle, sil (SQLAlchemy ORM)."""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import joinedload

from dogrulama import Dogrulayici
from hatalar import hata_mesaji
from models import StokHareketi, Tedarikci, db, kaydet
from yetki import rol_gerekli

bp = Blueprint("tedarikci", __name__, url_prefix="/tedarikciler")


@bp.route("/")
@rol_gerekli("sahip", "personel")
def liste():
    h = StokHareketi
    sorgu = (
        select(
            Tedarikci,
            func.count(h.hareket_id).label("alim_sayisi"),
            func.coalesce(func.sum(h.miktar * h.birim_maliyet), 0).label("toplam_tutar"),
            func.max(h.hareket_tarihi).label("son_alim"),
        )
        .outerjoin(h, h.tedarikci_id == Tedarikci.tedarikci_id)
        .group_by(Tedarikci.tedarikci_id)
        .order_by(Tedarikci.aktif.desc(), Tedarikci.firma_adi)
    )
    return render_template("tedarikci/liste.html", tedarikciler=db.session.execute(sorgu).all())


@bp.route("/<int:tedarikci_id>")
@rol_gerekli("sahip", "personel")
def detay(tedarikci_id):
    tedarikci = db.get_or_404(Tedarikci, tedarikci_id)
    alimlar = db.session.scalars(
        select(StokHareketi)
        .where(StokHareketi.tedarikci_id == tedarikci_id)
        .options(joinedload(StokHareketi.urun), joinedload(StokHareketi.kaydeden))
        .order_by(StokHareketi.hareket_tarihi.desc())
    ).all()
    return render_template("tedarikci/detay.html", tedarikci=tedarikci, alimlar=alimlar)


def _formu_oku():
    d = Dogrulayici(request.form)
    veri = {
        "firma_adi": d.metin("firma_adi", "Firma adı", en_fazla=120),
        "yetkili_kisi": d.metin("yetkili_kisi", "Yetkili kişi", zorunlu=False, en_fazla=100),
        "telefon": d.metin("telefon", "Telefon", zorunlu=False, en_fazla=20),
        "email": d.metin("email", "E-posta", zorunlu=False, en_fazla=120),
        "aktif": request.form.get("aktif") == "on",
    }
    if veri["email"] and "@" not in veri["email"]:
        d.hatalar.append("E-posta adresi geçerli görünmüyor.")
    return veri, d.hatalar


@bp.route("/ekle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def ekle():
    if request.method == "POST":
        veri, hatalar = _formu_oku()
        if not hatalar:
            try:
                db.session.add(Tedarikci(**veri))
                kaydet()
                flash(f"“{veri['firma_adi']}” eklendi.", "basari")
                return redirect(url_for("tedarikci.liste"))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("tedarikci/form.html", tedarikci={**request.form, "aktif": veri["aktif"]},
                               baslik="Yeni tedarikçi"), 400
    return render_template("tedarikci/form.html", tedarikci={"aktif": True}, baslik="Yeni tedarikçi")


@bp.route("/<int:tedarikci_id>/duzenle", methods=["GET", "POST"])
@rol_gerekli("sahip")
def duzenle(tedarikci_id):
    tedarikci = db.get_or_404(Tedarikci, tedarikci_id)
    if request.method == "POST":
        veri, hatalar = _formu_oku()
        if not hatalar:
            try:
                for alan, deger in veri.items():
                    setattr(tedarikci, alan, deger)
                kaydet()
                flash("Tedarikçi güncellendi.", "basari")
                return redirect(url_for("tedarikci.detay", tedarikci_id=tedarikci_id))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        return render_template("tedarikci/form.html", tedarikci={**request.form, "aktif": veri["aktif"]},
                               baslik="Tedarikçiyi düzenle", tedarikci_id=tedarikci_id), 400
    return render_template("tedarikci/form.html", tedarikci=tedarikci,
                           baslik="Tedarikçiyi düzenle", tedarikci_id=tedarikci_id)


@bp.route("/<int:tedarikci_id>/sil", methods=["POST"])
@rol_gerekli("sahip")
def sil(tedarikci_id):
    tedarikci = db.get_or_404(Tedarikci, tedarikci_id)
    ad = tedarikci.firma_adi
    try:
        db.session.delete(tedarikci)
        kaydet()
        flash(f"“{ad}” silindi.", "basari")
        return redirect(url_for("tedarikci.liste"))
    except DBAPIError as e:
        # Alım geçmişi olan tedarikçi silinemez; bunun yerine "pasif" yapılır
        flash(hata_mesaji(e, silme=True)
              + " Bu firmadan alım yapılmış. Silmek yerine düzenleyip “pasif” yapabilirsiniz.", "hata")
        return redirect(url_for("tedarikci.detay", tedarikci_id=tedarikci_id))
