# Küçük İşletme Stok ve Sipariş Takibi

Web Programlama ve Veritabanı Sistemleri · Proje 5 · Pınar Özdoğan (230304040)

Bir kırtasiyenin tedarikçi alımlarını ve müşteri siparişlerini stok üzerinden yöneten web uygulaması.
Sipariş onaylandığında stok otomatik düşer; stok yetmezse sipariş otomatik reddedilir.
Geçmiş satışlara göre hangi üründen ne kadar sipariş verilmesi gerektiğini de önerir.

**Teknolojiler:** Flask · PostgreSQL · SQLAlchemy ORM (Flask-SQLAlchemy) · Jinja2 · werkzeug.security · Chart.js · pytest · Postman · gunicorn · Render

**Canlı adres:** https://kirtasiye.onrender.com

## Kurulum (Windows)

1. PostgreSQL'de `kirtasiye` veritabanı kurulu olmalı. pgAdmin'de sırayla çalıştırın:
   - `veritabani/01_sema.sql` (tablolar, trigger'lar, `siparis_onayla()` fonksiyonu) — veritabanı zaten kuruluysa atlayın
   - `veritabani/02_ornek_veri_ve_sifirla.sql` (örnek veri, gerçek şifre hash'leriyle)
   - `veritabani/03_indexler.sql` (index'ler)

   Alternatif: veritabanı boşsa `python veritabani_kur.py` üç dosyayı sırayla çalıştırır (3. adımdan sonra).
2. Proje klasöründe bir terminal açıp sanal ortam kurun:
   ```
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. `.env.example` dosyasını kopyalayıp adını `.env` yapın ve `DB_PASSWORD` satırına
   pgAdmin şifrenizi yazın.
4. Uygulamayı başlatın:
   ```
   python app.py
   ```
5. Tarayıcıda `http://127.0.0.1:5000` adresini açın.

### Demo hesaplar (hepsinin şifresi `Demo1234`)

| Rol | E-posta |
|---|---|
| İşletme sahibi | sahip@kirtasiye.test |
| Personel | ayse@kirtasiye.test, can@kirtasiye.test |
| Müşteri | zeynep@ornek.test, ali@ornek.test, elif@ornek.test, burak@ornek.test |

## Klasör yapısı

```
app.py              Uygulama: ayarlar, güvenlik başlıkları, ana sayfa, hata sayfaları
veritabani_kur.py   SQL dosyalarından veritabanını kurar / örnek veriyi sıfırlar
render.yaml         Render yayın ayarları (web servisi + PostgreSQL)
YAYINA_ALMA.md      Adım adım yayına alma rehberi
models.py           SQLAlchemy ORM modelleri (8 tablo, ilişkiler, index'ler)
servisler.py        Sipariş iş mantığı (web ve API ortak kullanır)
hatalar.py          Veritabanı hatalarını Türkçe mesaja ve HTTP koduna çevirme
dogrulama.py        Sunucu tarafı form doğrulama
yetki.py            Oturum, rol kontrolü (dekoratörler), CSRF koruması
routes/             Sayfa grupları (Blueprint)
  auth.py           Kayıt ol, giriş, çıkış
  kategori.py       Kategori CRUD
  urun.py           Ürün CRUD + stok hareketleri
  tedarikci.py      Tedarikçi CRUD + alım geçmişi
  stok.py           Stok girişi + filtrelenebilir hareketler
  siparis.py        Sipariş oluşturma, onay, iptal, teslim
  musteri.py        Müşteri listesi ve sipariş geçmişi
  rapor.py          Kritik stok, yeniden sipariş önerisi, aylık giriş-çıkış, tedarikçi, en çok satanlar
  kullanici.py      Kullanıcı yönetimi (işletme sahibi)
  api.py            REST API (/api/...)
templates/          Jinja2 şablonları (base.html'den miras alır)
static/             CSS, app.js ve Chart.js
veritabani/         Şema, örnek veri ve index SQL dosyaları
tests/              Otomatik testler (pytest)
postman/            Postman koleksiyonu
```

## Sayfalar

- `/` herkese açık karşılama sayfası (tanıtım, ürün vitrini, nasıl çalışır)
- `/panel` personel ve işletme sahibinin özet paneli
- `/hesabim/sifre` şifre değiştirme

## İş kuralları nerede?

- **Stok senkronizasyonu:** `stok_hareketi` tablosuna yazılan her satır, `trg_stok_guncelle`
  trigger'ı ile ürün stoğunu günceller. Uygulama stok sayısını hiçbir zaman doğrudan değiştirmez.
- **Sipariş onayı:** `siparis_onayla()` veritabanı fonksiyonu çağrılır. Fonksiyon ürün satırlarını
  kilitler (`FOR UPDATE`), stok yeterliyse stok düşer; bir kalem bile yetmezse sipariş reddedilir
  ve hiçbir stok düşmez.
- **Yeniden sipariş önerisi:** son 90 günün satışından günlük satış hızı hesaplanır; stoğun kaç gün yeteceği
  ve 30 gün + kritik seviye kadar stok için önerilen sipariş miktarı raporlanır (`routes/rapor.py`).
- **Durum makinesi:** `trg_durum_gecisi` trigger'ı geçersiz geçişleri engeller (ör. iptal → onaylandı).
- **Sipariş anındaki fiyat:** Yeni siparişte birim fiyat istemciden değil, ürünün o anki fiyatından alınır.

Kurallar veritabanında olduğu için web arayüzü, REST API veya pgAdmin, hangi yoldan gelinirse gelinsin geçerlidir.

---

## Aşama 3 — Backend prototipi ve CRUD

| Rubrik maddesi | Karşılığı |
|---|---|
| Ana varlıklar için CRUD | Kategori, ürün, tedarikçi: listele / detay / ekle / düzenle / sil. Sipariş: oluştur / listele / detay / durum değiştir / sil |
| Güvenli entegrasyon | Aşama 3'te tüm SQL'ler `%s` ile parametreliydi; Aşama 5'te ORM aynı korumayı sağlar |
| Route / form düzeni, hata yönetimi | Blueprint'ler; GET form gösterir, POST kaydeder ve yönlendirir. UNIQUE / FK / CHECK / trigger hataları Türkçe mesaja çevrilir; 400, 403, 404, 500 sayfaları |
| Kod organizasyonu | Modeller, iş mantığı, doğrulama, yetki ve route'lar ayrı dosyalarda |

## Aşama 4 — Kullanıcı yönetimi ve güvenlik

| Rubrik maddesi | Karşılığı |
|---|---|
| Register / login / logout / session | `/kayit` müşteri hesabı açar (kullanici + musteri tek transaction'da). `/giris` oturum açar, `/cikis` oturumu siler. Oturum 8 saat geçerli |
| Rol bazlı yetkilendirme | `@rol_gerekli("sahip")` gibi dekoratörler; yetkisiz sayfa 403 döner. Müşteri yalnızca kendi siparişlerini görür, başkasınınkini açmaya çalışırsa 404 alır |
| Şifre hashleme | `werkzeug.security.generate_password_hash` (scrypt + rastgele salt), girişte `check_password_hash` |
| SQL Injection | ORM sorguları değerleri her zaman parametre olarak gönderir; kullanıcı metni SQL'e eklenmez |
| XSS | Jinja2 otomatik escape; `|safe` hiç kullanılmadı; Content-Security-Policy yalnızca kendi script dosyalarımıza izin verir |
| Ek önlemler | CSRF token (her formda), API'de JSON zorunluluğu, art arda 5 yanlış girişte 10 dakika bekleme, HttpOnly + SameSite çerez, açık yönlendirme koruması, girişte hangi bilginin yanlış olduğu söylenmez |

| İşlem | Sahip | Personel | Müşteri |
|---|:-:|:-:|:-:|
| Ürünleri görme | ✓ | ✓ | ✓ (kritik seviye ve hareketler gizli) |
| Ürün / kategori / tedarikçi ekleme, düzenleme, silme | ✓ | | |
| Stok girişi, stok hareketleri, tedarikçi alım geçmişi | ✓ | ✓ | |
| Sipariş verme | ✓ (müşteri adına) | ✓ (müşteri adına) | ✓ (kendi adına) |
| Sipariş onaylama, teslim | ✓ | ✓ | |
| Siparişi iptal etme | ✓ | ✓ | yalnız kendi bekleyen siparişi |
| Siparişi düzenleme (beklemedeyken) | ✓ | ✓ | yalnız kendi siparişi |
| Kendi şifresini değiştirme | ✓ | ✓ | ✓ |
| Raporlar, yeniden sipariş önerisi | ✓ | | |
| Kullanıcı yönetimi (personel ekleme, rol değiştirme, şifre sıfırlama, silme) | ✓ | | |

## Aşama 5 — REST API ve ORM

| Rubrik maddesi | Karşılığı |
|---|---|
| REST API, doğru metod ve durum kodu | `routes/api.py`: GET / POST / PUT / PATCH / DELETE; 200, 201 (+ `Location`), 204, 400, 401, 403, 404, 405, 409, 422 |
| Ham SQL'den ORM'e geçiş | `models.py` 8 tabloyu ve ilişkilerini tanımlar; bütün route'lar `select()`, `db.session.add()`, `db.get_or_404()` kullanır. Ham SQL kalmadı |
| Transaction ve index | Transaction: sipariş + kalemleri ve kayıt (kullanici + musteri) tek commit, hata olursa rollback (`servisler.py`, `models.kaydet()`); `siparis_onayla()` satır kilidi kullanır. Index: `models.py` `__table_args__` ve `veritabani/03_indexler.sql` |
| Postman / otomatik test | `tests/` içinde 55 pytest testi; `postman/` içinde 30 istekli koleksiyon |

### API uç noktaları

| Metod | Adres | Kim | Açıklama |
|---|---|---|---|
| POST | `/api/giris` | herkes | `{"email", "sifre"}` → oturum açar |
| POST | `/api/cikis` | herkes | 204 |
| GET | `/api/ben` | giriş yapmış | oturumdaki kullanıcı |
| GET | `/api/kategoriler` | giriş yapmış | kategori listesi |
| GET | `/api/urunler?q=&kategori=` | giriş yapmış | ürün listesi (arama, filtre) |
| GET | `/api/urunler/<id>` | giriş yapmış | ürün detayı |
| POST | `/api/urunler` | sahip | ürün ekler → 201 |
| PUT | `/api/urunler/<id>` | sahip | ürünü günceller |
| DELETE | `/api/urunler/<id>` | sahip | 204, geçmişi varsa 409 |
| GET | `/api/siparisler?durum=` | giriş yapmış | müşteri yalnız kendi siparişlerini görür |
| GET | `/api/siparisler/<id>` | giriş yapmış | sipariş + kalemler |
| PUT | `/api/siparisler/<id>` | giriş yapmış | bekleyen siparişin kalemlerini değiştirir; onaylanmışsa 409 |
| POST | `/api/siparisler` | giriş yapmış | `{"kalemler": [{"urun_id", "miktar"}], "musteri_id"}` → 201 |
| POST | `/api/siparisler/<id>/onayla` | sahip, personel | onaylar veya stok yetmezse reddeder |
| PATCH | `/api/siparisler/<id>` | giriş yapmış | `{"durum": "iptal"}` / `{"durum": "teslim_edildi"}` |
| GET | `/api/raporlar/kritik-stok` | sahip | kritik seviyenin altındaki ürünler |
| GET | `/api/raporlar/aylik-stok` | sahip | aylık giriş-çıkış toplamları |
| GET | `/api/raporlar/yeniden-siparis` | sahip | geçmiş satışlara göre yeniden sipariş önerisi |

Durum değiştiren tüm API istekleri `Content-Type: application/json` olmalıdır, aksi halde 415 döner (CSRF önlemi).

### Testleri çalıştırma

**Otomatik testler (pytest):** Testler `kirtasiye_test` adında ayrı bir veritabanı kurar, asıl veriye dokunmaz.
```
python -m pytest -v
```

**Postman:** Postman'de *Import* ile `postman/kirtasiye_api.postman_collection.json` dosyasını açın.
Uygulama çalışırken koleksiyonu *Run* ile sırayla çalıştırın. Başlamadan önce
`02_ornek_veri_ve_sifirla.sql` ile veriyi sıfırlayın.

## Aşama 6 — Yayına alma

Uygulama Render'da yayınlanır; Render `*.onrender.com` adresine otomatik HTTPS sertifikası verir.
Adım adım anlatım: **[YAYINA_ALMA.md](YAYINA_ALMA.md)**.

| Yayın ortamında | Nasıl |
|---|---|
| Sunucu | `gunicorn app:app` (Flask'ın geliştirme sunucusu yayında kullanılmaz, `debug` kapalı) |
| HTTPS | Render'ın sertifikası; `ProxyFix` ile Flask isteğin HTTPS olduğunu bilir; HSTS başlığı |
| Gizli bilgiler | `SECRET_KEY` ve `DATABASE_URL` koda yazılmaz, ortam değişkenidir; `SECRET_KEY` tanımlı değilse uygulama yayında başlamaz |
| Çerez | Yayında `Secure` (yalnız HTTPS), her ortamda `HttpOnly` ve `SameSite=Lax` |
| Veritabanı | Render PostgreSQL; `python veritabani_kur.py` şema + trigger + örnek veri + index kurar |
