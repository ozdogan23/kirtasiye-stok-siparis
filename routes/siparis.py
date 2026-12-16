"""Sipariş akışı: listele, detay, yeni sipariş, onayla, iptal, teslim, sil (SQLAlchemy ORM).

Durum makinesi veritabanındaki trg_durum_gecisi trigger'ı ile korunur:
    beklemede -> onaylandi | reddedildi | iptal
    onaylandi -> teslim_edildi
Onay işlemi veritabanındaki siparis_onayla() fonksiyonunu çağırır:
stok yeterliyse stok düşer, bir kalem bile yetmezse sipariş reddedilir.

Yetkiler:
    müşteri  -> yalnızca KENDİ siparişlerini görür, sipariş verir, bekleyen siparişini iptal eder
    personel -> tüm siparişleri görür, onaylar, teslim eder, telefonla gelen siparişi girer
    sahip    -> personelin yaptıkları + sipariş silme
"""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import joinedload, selectinload

from hatalar import hata_mesaji
from models import Kullanici, Musteri, Siparis, SiparisKalemi, Urun, db, kaydet
from servisler import (IsKuraliHatasi, durum_degistir, kalemleri_birlestir, musteri_mi,
                       siparis_kalemlerini_guncelle, siparis_olustur, siparis_onayla)
from yetki import giris_gerekli, rol, rol_gerekli

bp = Blueprint("siparis", __name__, url_prefix="/siparisler")

BOS_SATIR_SAYISI = 5  # yeni sipariş formundaki ürün satırı sayısı
DURUMLAR = ("beklemede", "onaylandi", "reddedildi", "iptal", "teslim_edildi")


def siparis_getir(siparis_id):
    """Siparişi getirir. Müşteri başkasının siparişini açmaya çalışırsa 404 döner
    (403 bile denmez: böylece hangi sipariş numaralarının var olduğu da anlaşılmaz)."""
    siparis = db.session.get(Siparis, siparis_id, options=[
        joinedload(Siparis.musteri).joinedload(Musteri.kullanici),
        joinedload(Siparis.isleyen_personel),
        selectinload(Siparis.kalemler).joinedload(SiparisKalemi.urun),
    ])
    if siparis is None or (rol("musteri") and siparis.musteri_id != g.kullanici["id"]):
        abort(404)
    return siparis


def siparis_sorgusu(durum=None):
    """Kullanıcının görebileceği siparişler (müşteri: yalnız kendisininkiler)."""
    sorgu = select(Siparis)
    if rol("musteri"):
        sorgu = sorgu.where(Siparis.musteri_id == g.kullanici["id"])
    if durum in DURUMLAR:
        sorgu = sorgu.where(Siparis.durum == durum)
    return sorgu


@bp.route("/")
@giris_gerekli
def liste():
    durum = request.args.get("durum", "")
    sk = SiparisKalemi
    # JOIN + GROUP BY + SUM: toplam tutar saklanmaz, her seferinde hesaplanır
    alt = siparis_sorgusu(durum).subquery()
    sorgu = (
        select(alt.c.siparis_id, alt.c.siparis_tarihi, alt.c.durum,
               Kullanici.ad_soyad.label("musteri"),
               func.count(sk.urun_id).label("kalem_sayisi"),
               func.coalesce(func.sum(sk.miktar * sk.birim_fiyat), 0).label("toplam"))
        .join(Kullanici, Kullanici.kullanici_id == alt.c.musteri_id)
        .outerjoin(sk, sk.siparis_id == alt.c.siparis_id)
        .group_by(alt.c.siparis_id, alt.c.siparis_tarihi, alt.c.durum, Kullanici.ad_soyad)
        .order_by(alt.c.siparis_id.desc())
    )
    siparisler = db.session.execute(sorgu).all()

    tum = siparis_sorgusu().subquery()
    sayilar = dict(db.session.execute(
        select(tum.c.durum, func.count()).group_by(tum.c.durum)).all())
    return render_template("siparis/liste.html", siparisler=siparisler, secili_durum=durum,
                           sayilar=sayilar)


@bp.route("/<int:siparis_id>")
@giris_gerekli
def detay(siparis_id):
    siparis = siparis_getir(siparis_id)
    kalemler = sorted(siparis.kalemler, key=lambda k: k.urun.ad)
    return render_template("siparis/detay.html", siparis=siparis, kalemler=kalemler,
                           toplam=siparis.toplam)


# ---------------------------------------------------------------------------
# Yeni sipariş
# ---------------------------------------------------------------------------
def _yeni_form_secenekleri():
    secenekler = {"urunler": db.session.scalars(select(Urun).order_by(Urun.ad)).all(), "musteriler": []}
    if not rol("musteri"):
        # Personel telefonla gelen siparişi müşteri adına girer
        secenekler["musteriler"] = db.session.scalars(
            select(Musteri).join(Musteri.kullanici).options(joinedload(Musteri.kullanici))
            .where(Kullanici.rol == "musteri").order_by(Kullanici.ad_soyad)
        ).all()
    return secenekler


def _form_kalemleri():
    """Formdaki ürün satırlarını okur: tamamen boş satırlar atlanır, yarım dolu olanlar hata verir."""
    satirlar, yarim_satirlar = [], []
    for sira, (u, m) in enumerate(zip(request.form.getlist("urun_id"),
                                      request.form.getlist("miktar")), start=1):
        u, m = u.strip(), m.strip()
        if not u and not m:
            continue
        if not u or not m:
            yarim_satirlar.append(f"{sira}. satırda hem ürün hem miktar seçilmeli.")
            continue
        satirlar.append((u, m))
    kalemler, kalem_hatalari = kalemleri_birlestir(satirlar)
    return kalemler, (yarim_satirlar or kalem_hatalari)


@bp.route("/yeni", methods=["GET", "POST"])
@giris_gerekli
def yeni():
    if request.method == "POST":
        hatalar = []
        if rol("musteri"):
            musteri_id = g.kullanici["id"]  # müşteri yalnızca kendi adına sipariş verebilir
        else:
            musteri_id = request.form.get("musteri_id", type=int)
            if not musteri_id:
                hatalar.append("Müşteri seçilmeli.")
        if musteri_id and not musteri_mi(musteri_id):
            hatalar.append("Seçilen kişi müşteri değil.")

        kalemler, kalem_hatalari = _form_kalemleri()
        hatalar += kalem_hatalari

        if not hatalar:
            try:
                siparis = siparis_olustur(musteri_id, kalemler)
                flash(f"Sipariş #{siparis.siparis_id} oluşturuldu, durumu “beklemede”.", "basari")
                return redirect(url_for("siparis.detay", siparis_id=siparis.siparis_id))
            except IsKuraliHatasi as e:
                hatalar.append(str(e))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))

        for h in hatalar:
            flash(h, "hata")
        satirlar = list(zip(request.form.getlist("urun_id"), request.form.getlist("miktar")))
        return render_template("siparis/yeni.html", secili_musteri=request.form.get("musteri_id", ""),
                               satirlar=satirlar, **_yeni_form_secenekleri()), 400

    satirlar = [("", "")] * BOS_SATIR_SAYISI
    # Ürün sayfasından "Sipariş ver" ile gelindiyse ilk satırda o ürün seçili olsun
    if request.args.get("urun"):
        satirlar = [(request.args["urun"], "1")] + satirlar[1:]
    return render_template("siparis/yeni.html", secili_musteri="", satirlar=satirlar,
                           **_yeni_form_secenekleri())


@bp.route("/<int:siparis_id>/duzenle", methods=["GET", "POST"])
@giris_gerekli
def duzenle(siparis_id):
    """Bekleyen siparişin ürünlerini ve adetlerini değiştirir.
    Müşteri yalnızca kendi siparişini, personel ve sahip hepsini düzenleyebilir."""
    siparis = siparis_getir(siparis_id)
    if siparis.durum != "beklemede":
        flash("Yalnızca beklemedeki sipariş düzenlenebilir.", "hata")
        return redirect(url_for("siparis.detay", siparis_id=siparis_id))
    if request.method == "POST":
        kalemler, hatalar = _form_kalemleri()
        if not hatalar:
            try:
                siparis_kalemlerini_guncelle(siparis_id, kalemler)
                flash(f"Sipariş #{siparis_id} güncellendi.", "basari")
                return redirect(url_for("siparis.detay", siparis_id=siparis_id))
            except IsKuraliHatasi as e:
                hatalar.append(str(e))
            except DBAPIError as e:
                hatalar.append(hata_mesaji(e))
        for h in hatalar:
            flash(h, "hata")
        satirlar = list(zip(request.form.getlist("urun_id"), request.form.getlist("miktar")))
        return render_template("siparis/yeni.html", duzenlenen=siparis, satirlar=satirlar,
                               secili_musteri="", **_yeni_form_secenekleri()), 400
    satirlar = [(str(k.urun_id), str(k.miktar)) for k in siparis.kalemler]
    satirlar += [("", "")] * max(2, BOS_SATIR_SAYISI - len(satirlar))
    return render_template("siparis/yeni.html", duzenlenen=siparis, satirlar=satirlar,
                           secili_musteri="", **_yeni_form_secenekleri())


# ---------------------------------------------------------------------------
# Durum değiştiren işlemler (hepsi POST)
# ---------------------------------------------------------------------------
@bp.route("/<int:siparis_id>/onayla", methods=["POST"])
@rol_gerekli("sahip", "personel")
def onayla(siparis_id):
    siparis_getir(siparis_id)
    try:
        # Onaylayan personel formdan değil, oturumdan alınır
        sonuc = siparis_onayla(siparis_id, g.kullanici["id"])
        if sonuc == "onaylandi":
            flash(f"Sipariş #{siparis_id} onaylandı, stoklar düşüldü.", "basari")
        else:
            neden = db.session.get(Siparis, siparis_id).red_nedeni
            flash(f"Sipariş #{siparis_id} reddedildi. {neden}. Hiçbir stok düşülmedi.", "uyari")
    except DBAPIError as e:
        flash(hata_mesaji(e), "hata")
    return redirect(url_for("siparis.detay", siparis_id=siparis_id))


def _durum_route(siparis_id, yeni_durum, mesaj):
    siparis = siparis_getir(siparis_id)  # müşteri başkasının siparişine erişemez
    try:
        durum_degistir(siparis, yeni_durum, None if rol("musteri") else g.kullanici["id"])
        flash(mesaj, "basari")
    except DBAPIError as e:
        flash(hata_mesaji(e), "hata")
    return redirect(url_for("siparis.detay", siparis_id=siparis_id))


@bp.route("/<int:siparis_id>/iptal", methods=["POST"])
@giris_gerekli
def iptal(siparis_id):
    return _durum_route(siparis_id, "iptal", f"Sipariş #{siparis_id} iptal edildi.")


@bp.route("/<int:siparis_id>/teslim", methods=["POST"])
@rol_gerekli("sahip", "personel")
def teslim(siparis_id):
    return _durum_route(siparis_id, "teslim_edildi", f"Sipariş #{siparis_id} teslim edildi.")


@bp.route("/<int:siparis_id>/sil", methods=["POST"])
@rol_gerekli("sahip")
def sil(siparis_id):
    siparis = siparis_getir(siparis_id)
    # Onaylanmış/teslim edilmiş siparişin stok hareketi vardır; geçmiş kayıt silinmez
    if siparis.durum not in ("beklemede", "iptal"):
        flash("Yalnızca beklemedeki veya iptal edilmiş sipariş silinebilir.", "hata")
        return redirect(url_for("siparis.detay", siparis_id=siparis_id))
    try:
        db.session.delete(siparis)  # kalemler cascade ile birlikte silinir
        kaydet()
        flash(f"Sipariş #{siparis_id} silindi.", "basari")
        return redirect(url_for("siparis.liste"))
    except DBAPIError as e:
        flash(hata_mesaji(e, silme=True), "hata")
        return redirect(url_for("siparis.detay", siparis_id=siparis_id))
