"""REST API testleri: doğru HTTP metodu ve durum kodları."""
from conftest import db_deger

YENI_URUN = {"kategori_id": 4, "urun_kodu": "OS-BNT-45", "ad": "Koli Bandı 45 mm",
             "birim": "adet", "satis_fiyati": 35.5, "kritik_seviye": 10}


# --------------------------------------------------------------- Oturum
def test_giris_yapmadan_401(client):
    yanit = client.get("/api/urunler")
    assert yanit.status_code == 401
    assert "hata" in yanit.get_json()


def test_api_giris_yanlis_sifre_401(client):
    assert client.post("/api/giris", json={"email": "sahip@kirtasiye.test", "sifre": "x"}).status_code == 401


def test_api_giris_json_yok_400(client):
    assert client.post("/api/giris", data="bozuk").status_code == 400


def test_ben_ve_cikis(personel):
    assert personel.get("/api/ben").get_json()["rol"] == "personel"
    assert personel.post("/api/cikis").status_code == 204
    assert personel.get("/api/ben").status_code == 401


# --------------------------------------------------------------- Ürünler
def test_urun_listesi_ve_filtre(musteri):
    yanit = musteri.get("/api/urunler?q=kalem")
    assert yanit.status_code == 200
    adlar = [u["ad"] for u in yanit.get_json()]
    assert adlar == ["Kurşun Kalem HB", "Tükenmez Kalem Mavi"]
    assert "kritik_seviye" not in yanit.get_json()[0]  # müşteri iç bilgileri görmez


def test_urun_bulunamadi_404_json(sahip):
    yanit = sahip.get("/api/urunler/999")
    assert yanit.status_code == 404
    assert yanit.get_json()["hata"] == "Kayıt bulunamadı."


def test_urun_ekle_201_ve_location(sahip):
    yanit = sahip.post("/api/urunler", json=YENI_URUN)
    assert yanit.status_code == 201
    yeni = yanit.get_json()
    assert yeni["stok_miktari"] == 0
    assert yanit.headers["Location"].endswith(f"/api/urunler/{yeni['urun_id']}")


def test_urun_ekle_dogrulama_422(sahip):
    yanit = sahip.post("/api/urunler", json={**YENI_URUN, "satis_fiyati": -1, "ad": ""})
    assert yanit.status_code == 422
    assert len(yanit.get_json()["ayrintilar"]) == 2


def test_ayni_urun_kodu_409(sahip):
    yanit = sahip.post("/api/urunler", json={**YENI_URUN, "urun_kodu": "KG-A4-500"})
    assert yanit.status_code == 409
    assert yanit.get_json()["hata"] == "Bu ürün kodu zaten kullanılıyor."


def test_personel_urun_ekleyemez_403(personel):
    assert personel.post("/api/urunler", json=YENI_URUN).status_code == 403


def test_urun_guncelle_put(sahip):
    yanit = sahip.put("/api/urunler/3", json={"kategori_id": 2, "urun_kodu": "YZ-TK-MAV",
                                              "ad": "Tükenmez Kalem Mavi", "birim": "adet",
                                              "satis_fiyati": 13.75, "kritik_seviye": 50})
    assert yanit.status_code == 200
    assert yanit.get_json()["satis_fiyati"] == 13.75


def test_urun_sil_204_ve_gecmisi_olan_urun_409(sahip):
    yeni = sahip.post("/api/urunler", json=YENI_URUN).get_json()
    assert sahip.delete(f"/api/urunler/{yeni['urun_id']}").status_code == 204
    assert sahip.delete("/api/urunler/1").status_code == 409  # stok hareketi var


def test_yanlis_metod_405_ve_olmayan_adres_404(sahip):
    assert sahip.delete("/api/urunler").status_code == 405
    yanit = sahip.get("/api/olmayan-adres")
    assert yanit.status_code == 404 and "hata" in yanit.get_json()


# --------------------------------------------------------------- Siparişler
def test_musteri_siparis_verir_201(musteri):
    yanit = musteri.post("/api/siparisler", json={"kalemler": [{"urun_id": 3, "miktar": 10},
                                                               {"urun_id": 2, "miktar": 1}]})
    assert yanit.status_code == 201
    siparis = yanit.get_json()
    assert siparis["durum"] == "beklemede"
    assert siparis["musteri"]["musteri_id"] == 6
    assert siparis["toplam"] == 10 * 12.5 + 65.0


def test_siparis_dogrulama_422(musteri):
    assert musteri.post("/api/siparisler", json={"kalemler": []}).status_code == 422
    assert musteri.post("/api/siparisler", json={"kalemler": [{"urun_id": 999, "miktar": 1}]}).status_code == 422
    assert musteri.post("/api/siparisler", json={"kalemler": [{"urun_id": 3, "miktar": 0}]}).status_code == 422


def test_onay_stok_yeterli_200(personel):
    yanit = personel.post("/api/siparisler/5/onayla")
    assert yanit.status_code == 200
    assert yanit.get_json()["durum"] == "onaylandi"
    assert db_deger("SELECT stok_miktari FROM urun WHERE urun_id = 2") == 45


def test_onay_stok_yetersiz_reddedilir(personel):
    yanit = personel.post("/api/siparisler/6/onayla")
    assert yanit.get_json()["durum"] == "reddedildi"
    assert "Lazer Toner" in yanit.get_json()["red_nedeni"]
    assert db_deger("SELECT stok_miktari FROM urun WHERE urun_id = 1") == 55


def test_ayni_siparis_iki_kez_onaylanamaz_409(personel):
    personel.post("/api/siparisler/5/onayla")
    yanit = personel.post("/api/siparisler/5/onayla")
    assert yanit.status_code == 409
    assert "zaten işlenmiş" in yanit.get_json()["hata"]


def test_gecersiz_durum_gecisi_409(personel):
    assert personel.patch("/api/siparisler/7", json={"durum": "iptal"}).status_code == 200
    yanit = personel.patch("/api/siparisler/7", json={"durum": "teslim_edildi"})
    assert yanit.status_code == 409
    assert "Geçersiz durum geçişi" in yanit.get_json()["hata"]


def test_musteri_yalniz_kendi_siparislerini_gorur(musteri):
    siparisler = musteri.get("/api/siparisler").get_json()
    assert {s["musteri"]["musteri_id"] for s in siparisler} == {6}
    assert musteri.get("/api/siparisler/6").status_code == 404


def test_musteri_teslim_edemez_403(musteri):
    assert musteri.patch("/api/siparisler/5", json={"durum": "teslim_edildi"}).status_code == 403


# --------------------------------------------------------------- Raporlar
def test_kritik_stok_raporu(sahip):
    yanit = sahip.get("/api/raporlar/kritik-stok")
    assert [u["urun_kodu"] for u in yanit.get_json()] == ["OS-TNR-85A"]


def test_aylik_rapor_yalniz_sahip(personel, sahip):
    assert personel.get("/api/raporlar/aylik-stok").status_code == 403
    aylar = sahip.get("/api/raporlar/aylik-stok").get_json()
    assert aylar[0] == {"ay": "2026-08", "giris": 730, "cikis": 0}
