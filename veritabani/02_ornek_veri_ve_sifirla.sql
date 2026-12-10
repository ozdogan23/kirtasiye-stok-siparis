-- =====================================================================
--  02_ORNEK_VERI_VE_SIFIRLA.sql  —  SUNUMDAN HEMEN ÖNCE BİR KEZ ÇALIŞTIR
--  Kullanım: kirtasiye > Query Tool > dosyayı aç > hiçbir şey seçmeden F5
--  Ne yapar: tabloların içini boşaltır, numaraları 1'e çeker,
--            örnek veriyi baştan yükler. Tablolar ve kurallar silinmez.
-- =====================================================================

TRUNCATE kategori, urun, tedarikci, kullanici, musteri,
         siparis, siparis_kalemi, stok_hareketi
RESTART IDENTITY CASCADE;

-- Kullanıcılar: tüm demo hesapların şifresi  Demo1234
-- Hash'ler werkzeug.security.generate_password_hash() ile üretildi (scrypt).
INSERT INTO kullanici (ad_soyad, email, sifre_hash, rol) VALUES
 ('Mehmet Yılmaz', 'sahip@kirtasiye.test',   'scrypt:32768:8:1$MejTlhYPJIeaLykq$55d309596869ab208a3cc366b94caea356d197a6a8256fa0551d011b23f1f3c3f6d601a044bc270b8389536ab17ea7a74cbb4a7a1fbf9ff16347f1d45ee087ad', 'sahip'),     -- 1
 ('Ayşe Demir',    'ayse@kirtasiye.test',    'scrypt:32768:8:1$eWggaiNTvYLCEkqb$0fdae6efbc02807a9e1f3e772ff48d263a282ad1dd0123b3eff505241c743d236e08a0914fd531f4bd3b41fa0c0a99b23be8a9200618f34eac83c24148e2a182', 'personel'),  -- 2
 ('Can Kaya',      'can@kirtasiye.test',     'scrypt:32768:8:1$htr5yqaa1yMSZewp$8980b723b5fc97bca2b458d6a404fae89dd823c7cf61b3dc30947fa6539275688b60f84cf38c5298c3c1ac05c7b94e2245f5fd2f2d226a2015fd08abbf8a7b3b', 'personel'),  -- 3
 ('Zeynep Arslan', 'zeynep@ornek.test',      'scrypt:32768:8:1$jH5t9FcBrZ0dJMpx$11531e66cffc14707d4767f6a27cf6b6360f48ad21a92f208d711319c000876f03291d22b83e7dd31eac9217b53bdf42045667e42951e01902ef240e65ff4133', 'musteri'),   -- 4
 ('Ali Öztürk',    'ali@ornek.test',         'scrypt:32768:8:1$Rv5dhGLUEADzwu1h$c34705147840740e4718ed026e36bae8425e16082529b76d6ef5f587f8ae22937c28533169e10e1c461a9416c70a974ff6336d275165d8300c694859993d7b27', 'musteri'),   -- 5
 ('Elif Şahin',    'elif@ornek.test',        'scrypt:32768:8:1$CeQ79gk2fgIuJkbB$cae5b45c6c6b9238363694652bb549848b1c6809a1bb83738173b91b4c393b364e1470f0514754d76289c9aef291e6aad820e17792196ae24f17456dcfb54ce3', 'musteri'),   -- 6
 ('Burak Çelik',   'burak@ornek.test',       'scrypt:32768:8:1$WYCfHid3Rkvkxojm$12e6ff7a2bf1ac0cee0d8adf6903cc9b94f05fe276aaebc3c27c39c0a905e33a301a6e86268081212c92fe91848ca5ff1aa2b4bbc95d373230c03755f4fe17e2', 'musteri');   -- 7

INSERT INTO musteri (musteri_id, telefon, adres, firma_adi) VALUES
 (4, '0532 000 00 01', 'Merkez Mah. 12. Sk. No:4', NULL),
 (5, '0532 000 00 02', 'Yeni Mah. Okul Cd. No:8',  'Öztürk Muhasebe'),
 (6, '0532 000 00 03', 'Bahçelievler Mah. No:21', NULL),
 (7, '0532 000 00 04', 'Kooperatif Mah. No:3',    'Çelik Hukuk Bürosu');

INSERT INTO kategori (ad, aciklama) VALUES
 ('Kağıt Ürünleri',   'Fotokopi kağıdı, defter, bloknot'),   -- 1
 ('Yazı Gereçleri',   'Kalem, silgi, kalemtıraş'),           -- 2
 ('Dosyalama',        'Klasör, dosya, poşet dosya'),          -- 3
 ('Ofis Sarf',        'Toner, zımba teli, bant');             -- 4

INSERT INTO tedarikci (firma_adi, yetkili_kisi, telefon, email) VALUES
 ('Anadolu Kağıt A.Ş.',      'Hasan Er',    '0412 111 11 11', 'satis@anadolukagit.test'),   -- 1
 ('Doğu Kırtasiye Toptan',   'Fatma Koç',   '0412 222 22 22', 'info@dogukirtasiye.test'),   -- 2
 ('Ofis Market Dağıtım',     'Serkan Ay',   '0216 333 33 33', 'siparis@ofismarket.test');   -- 3

-- Ürünler stok 0 ile başlar; stok yalnızca hareketlerle oluşur
INSERT INTO urun (kategori_id, urun_kodu, ad, birim, satis_fiyati, kritik_seviye) VALUES
 (1, 'KG-A4-500',  'A4 Fotokopi Kağıdı 500''lü', 'paket', 185.00, 20),  -- 1
 (1, 'KG-DFT-80',  'Spiralli Defter 80 Yaprak',  'adet',   65.00, 15),  -- 2
 (2, 'YZ-TK-MAV',  'Tükenmez Kalem Mavi',        'adet',   12.50, 50),  -- 3
 (2, 'YZ-KRS-HB',  'Kurşun Kalem HB',            'adet',    8.00, 40),  -- 4
 (3, 'DS-KLS-GN',  'Geniş Klasör',               'adet',   55.00, 15),  -- 5
 (3, 'DS-POS-100', 'Poşet Dosya 100''lü',        'paket',  90.00, 10),  -- 6
 (4, 'OS-TNR-85A', 'Lazer Toner 85A Muadil',     'adet',  650.00,  5),  -- 7
 (4, 'OS-ZMB-24',  'Zımba Teli 24/6',            'kutu',   18.00, 20);  -- 8

-- Tedarikçi alımları (giriş hareketleri) -> trigger stokları oluşturur
INSERT INTO stok_hareketi (urun_id, hareket_tipi, miktar, birim_maliyet, tedarikci_id, kullanici_id, hareket_tarihi) VALUES
 (1, 'giris', 100, 140.00, 1, 2, '2026-08-05 10:00'),
 (2, 'giris',  60,  42.00, 1, 2, '2026-08-05 10:05'),
 (3, 'giris', 300,   7.00, 2, 2, '2026-08-12 14:00'),
 (4, 'giris', 200,   4.50, 2, 2, '2026-08-12 14:05'),
 (5, 'giris',  40,  38.00, 2, 3, '2026-08-20 09:30'),
 (6, 'giris',  30,  60.00, 3, 3, '2026-08-20 09:40'),
 (7, 'giris',  12, 480.00, 3, 3, '2026-09-02 11:00'),
 (8, 'giris', 100,  11.00, 3, 3, '2026-09-02 11:10'),
 (1, 'giris',  50, 145.00, 1, 2, '2026-09-25 10:00'),
 (3, 'giris', 100,   7.20, 2, 2, '2026-10-10 15:00');

-- Geçmiş siparişler (eylül-ekim)
INSERT INTO siparis (musteri_id, isleyen_personel_id, siparis_tarihi, durum, islem_tarihi) VALUES
 (5, 2, '2026-09-08 09:15', 'onaylandi', '2026-09-08 10:00'),   -- 1
 (7, 3, '2026-09-15 13:40', 'onaylandi', '2026-09-15 14:10'),   -- 2
 (4, 2, '2026-10-03 16:20', 'onaylandi', '2026-10-03 16:45'),   -- 3
 (5, 3, '2026-10-14 10:05', 'onaylandi', '2026-10-14 11:00');   -- 4

INSERT INTO siparis_kalemi (siparis_id, urun_id, miktar, birim_fiyat) VALUES
 (1, 1, 30, 180.00), (1, 3, 100, 12.50), (1, 5, 10, 55.00),
 (2, 1, 25, 180.00), (2, 7,   4, 650.00), (2, 6,  8, 90.00),
 (3, 2, 10,  65.00), (3, 4,  20,   8.00),
 (4, 1, 40, 185.00), (4, 3, 150, 12.50), (4, 8, 30, 18.00), (4, 7, 5, 650.00);

INSERT INTO stok_hareketi (urun_id, hareket_tipi, miktar, siparis_id, kullanici_id, hareket_tarihi, aciklama)
SELECT k.urun_id, 'cikis', k.miktar, s.siparis_id, s.isleyen_personel_id, s.islem_tarihi,
       'Sipariş #' || s.siparis_id
  FROM siparis_kalemi k JOIN siparis s ON s.siparis_id = k.siparis_id;

-- Teslim edilen siparişler (durum makinesi: onaylandi -> teslim_edildi)
UPDATE siparis SET durum = 'teslim_edildi' WHERE siparis_id IN (1, 2);

-- Sunumda canlı onaylanacak BEKLEYEN siparişler
INSERT INTO siparis (musteri_id, siparis_tarihi) VALUES
 (6, '2026-10-28 09:30'),   -- 5 : stok yeterli  -> onaylanacak
 (7, '2026-10-28 11:00'),   -- 6 : toner yetersiz -> reddedilecek
 (4, '2026-10-29 08:45');   -- 7 : müşteri iptal edecek

INSERT INTO siparis_kalemi (siparis_id, urun_id, miktar, birim_fiyat) VALUES
 (5, 2, 5, 65.00), (5, 3, 20, 12.50), (5, 6, 2, 90.00),
 (6, 1, 10, 185.00), (6, 7, 6, 650.00),
 (7, 5, 3, 55.00);
