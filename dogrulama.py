"""
Sunucu tarafı girdi doğrulama yardımcıları.

Tarayıcıdaki HTML5 kontrolleri (required, min, type="number") kolayca
atlatılabilir; bu yüzden her değer sunucuda tekrar kontrol edilir.
Her fonksiyon (deger, hata) döndürür: hata None ise değer geçerlidir.
"""
from decimal import Decimal, InvalidOperation


def metin(form, alan, etiket, zorunlu=True, en_fazla=None):
    deger = (form.get(alan) or "").strip()
    if zorunlu and not deger:
        return None, f"{etiket} boş bırakılamaz."
    if en_fazla and len(deger) > en_fazla:
        return None, f"{etiket} en fazla {en_fazla} karakter olabilir."
    return (deger or None), None


def tam_sayi(form, alan, etiket, en_az=None, zorunlu=True):
    ham = (form.get(alan) or "").strip()
    if not ham:
        return (None, f"{etiket} boş bırakılamaz.") if zorunlu else (None, None)
    try:
        deger = int(ham)
    except ValueError:
        return None, f"{etiket} tam sayı olmalı."
    if en_az is not None and deger < en_az:
        return None, f"{etiket} en az {en_az} olmalı."
    return deger, None


def ondalik(form, alan, etiket, en_az=None, zorunlu=True):
    ham = (form.get(alan) or "").strip().replace(",", ".")
    if not ham:
        return (None, f"{etiket} boş bırakılamaz.") if zorunlu else (None, None)
    try:
        deger = Decimal(ham)
    except InvalidOperation:
        return None, f"{etiket} sayı olmalı."
    if not deger.is_finite():
        return None, f"{etiket} sayı olmalı."
    if en_az is not None and deger < en_az:
        return None, f"{etiket} en az {en_az} olmalı."
    return deger.quantize(Decimal("0.01")), None


class Dogrulayici:
    """Birden fazla alanı kontrol edip hataları tek listede toplar.

    d = Dogrulayici(request.form)
    ad = d.metin("ad", "Kategori adı", en_fazla=60)
    if d.hatalar: ...
    """

    def __init__(self, form):
        self.form = form
        self.hatalar = []

    def _ekle(self, sonuc):
        deger, hata = sonuc
        if hata:
            self.hatalar.append(hata)
        return deger

    def metin(self, alan, etiket, **kw):
        return self._ekle(metin(self.form, alan, etiket, **kw))

    def tam_sayi(self, alan, etiket, **kw):
        return self._ekle(tam_sayi(self.form, alan, etiket, **kw))

    def ondalik(self, alan, etiket, **kw):
        return self._ekle(ondalik(self.form, alan, etiket, **kw))
