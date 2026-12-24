# 🏠 Akıllı Ev Yönetim ve Yüz Tanıma Sistemi

Kamera üzerinden yüz tanıma yaparak kullanıcı oturumunu yöneten, rol tabanlı erişim kontrolü sağlayan ve erişim olaylarını SQLite veritabanında saklayan Python masaüstü uygulaması.

Proje; OpenCV, YuNet ve SFace kullanarak kameradaki yüzleri algılar ve kayıtlı kullanıcı örnekleriyle karşılaştırır. Tanınan kullanıcı kendi rolüne göre yönetim paneline erişirken, eşleşmeyen yüzler yabancı olarak kaydedilir.

## ✨ Özellikler

- **Yüz algılama:** OpenCV YuNet modeliyle kamera görüntüsündeki yüzleri bulur.
- **Yüz tanıma:** OpenCV SFace modeliyle yüzlerden 128 boyutlu özellik vektörleri çıkarır.
- **Çoklu yüz örneği:** Kullanıcı kaydı sırasında 24 yüz örneği toplar.
- **Benzerlik karşılaştırması:** Normalize edilmiş vektörleri kosinüs benzerliğiyle karşılaştırır.
- **Rol tabanlı yetkilendirme:** Ev Sahibi, Yönetici, Aile Üyesi ve Misafir rolleri bulunur.
- **Erişim kayıtları:** Başarılı girişler ve yabancı algılamaları tarih/saat bilgisiyle SQLite veritabanına kaydedilir.
- **Yabancı algılama:** Eşleşmeyen yüzler için uyarı oluşturur ve görüntüyü yerel klasöre kaydeder.
- **Kullanıcı yönetimi:** Yetkili roller kullanıcı ekleyebilir, silebilir ve yüz örneklerini yenileyebilir.
- **Masaüstü arayüzü:** Tkinter ile hazırlanan kilitli giriş ekranı ve yönetim paneli.
- **Arka plan kamera işlemi:** Kamera takibi ayrı bir iş parçacığında çalışır; arayüzün yanıt vermeye devam etmesine yardımcı olur.

## 🧰 Kullanılan Teknolojiler

| Teknoloji | Kullanım amacı |
|---|---|
| Python | Uygulama geliştirme dili |
| Tkinter / ttk | Masaüstü kullanıcı arayüzü |
| OpenCV | Kamera erişimi ve görüntü işleme |
| YuNet | Yüz algılama |
| SFace | Yüz özellik vektörü çıkarımı ve karşılaştırma |
| NumPy | Sayısal işlemler ve vektör hesaplamaları |
| SQLite | Kullanıcı, yüz örneği ve erişim kayıtlarının saklanması |
| threading / queue | Kamera işlemlerinin arayüzden ayrı yürütülmesi ve olay aktarımı |

## 📁 Proje Yapısı

```text
Akıllı_Ev_Yönetim/
├── main.py                         # Uygulama arayüzü ve ekran geçişleri
├── database.py                     # SQLite veritabanı işlemleri
├── face_recognition_module.py      # Kamera, yüz algılama ve tanıma işlemleri
├── requirements.txt                # Python bağımlılıkları
├── models/
│   ├── face_detection_yunet_2023mar.onnx
│   ├── face_recognition_sface_2021dec.onnx
│   └── README.md
├── smarthome.db                    # İlk çalıştırmada oluşturulur (Git'e eklenmez)
└── unknown_faces/                  # Yabancı algılama görüntüleri (Git'e eklenmez)
```

## ⚙️ Kurulum

### 1. Depoyu klonlayın

```bash
git clone https://github.com/KULLANICI_ADIN/REPO_ADI.git
cd REPO_ADI
```

`KULLANICI_ADIN` ve `REPO_ADI` alanlarını kendi GitHub kullanıcı adınız ve depo adınızla değiştirin.

### 2. Sanal ortam oluşturun

Windows:

```powershell
python -m venv .venv
.venv\Scripts\activate
```

macOS / Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Gerekli paketleri yükleyin

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Uygulamayı başlatın

```bash
python main.py
```

İlk çalıştırmada SQLite veritabanı ve gerekli tablolar uygulama tarafından oluşturulur. Kamera erişimi için işletim sisteminizin kamera izinlerinin açık olması gerekir.

> **Model dosyaları:** `models/` klasöründeki ONNX dosyaları yüz algılama ve tanıma için gereklidir. Depoyu klonladıktan sonra bu dosyaların klasörde bulunduğundan emin olun.

## 🔄 Çalışma Mantığı

1. Uygulama açıldığında veritabanı başlatılır ve kilitli yüz giriş ekranı gösterilir.
2. Kamera görüntüsü alınır ve YuNet modeliyle yüzler algılanır.
3. Algılanan yüz SFace tarafından hizalanır ve 128 boyutlu bir vektöre dönüştürülür.
4. Elde edilen vektör kayıtlı kullanıcıların yüz örnekleriyle karşılaştırılır.
5. Projedeki `0.40` benzerlik eşiği aşılırsa kullanıcı tanınmış kabul edilir ve rolüne uygun panel açılır.
6. Eşleşme bulunamazsa yabancı uyarısı oluşturulur; olay ve görüntü yolu erişim kayıtlarına eklenir.
7. Oturum kapatıldığında uygulama yeniden kilitli giriş ekranına döner.

## 👥 Kullanıcı Rolleri

Uygulamada aşağıdaki roller tanımlanmıştır:

- **Ev Sahibi:** Kullanıcı ve sistem yönetimi yetkileri.
- **Yönetici:** Kullanıcı yönetimi ve ilgili yönetim işlemleri.
- **Aile Üyesi:** Yönetim panelini görüntüleme; yönetim işlemleri kısıtlıdır.
- **Misafir:** Sınırlı erişim; erişim kayıtlarını görüntüleyemez.

Rol izinleri uygulamanın mevcut kodundaki yetkilendirme davranışını ifade eder.

## 🗄️ Veritabanı

SQLite veritabanında üç temel tablo kullanılır:

- `Users`: Kullanıcı bilgileri, rol ve ilk yüz vektörü.
- `FaceSamples`: Kullanıcıların yüz tanıma örnekleri.
- `AccessLogs`: Başarılı giriş ve yabancı algılama olayları.

Yüz örnekleri BLOB alanlarında saklanır. Yabancı görüntüleri veritabanına gömülmez; `unknown_faces/` klasörüne kaydedilir ve dosya yolu ilgili erişim kaydında tutulur.

## ⚠️ Önemli Notlar ve Sınırlamalar

- `0.40` benzerlik eşiği bu projede kullanılan başlangıç değeridir; her kamera, ışık ve ortamda aynı doğruluğu garanti etmez.
- Sistem bu sürümde canlılık kontrolü (liveness detection) veya fotoğraf/video ile yanıltma tespiti içermez. Tek başına yüksek güvenlikli fiziksel erişim kontrolü olarak kullanılmamalıdır.
- Yüz verileri biyometrik nitelikte kişisel veridir. Gerçek kişiler üzerinde kullanmadan önce açık bilgilendirme, uygun hukuki dayanak, erişim güvenliği ve veri saklama/silme süreçleri değerlendirilmelidir.
- Kamera ve yüz tanıma performansı donanıma, sürücülere, ışık koşullarına ve kamera kalitesine bağlıdır.

## 🔒 GitHub'a Yüklemeden Önce

Aşağıdaki dosyalar/klasörler kişisel veya yerel çalışma verisi içerebileceği için depoya eklenmemelidir:

- `.venv/` — yerel Python sanal ortamı
- `__pycache__/` ve `*.pyc` — Python önbellek dosyaları
- `.idea/` — IDE'ye özel yerel ayarlar
- `smarthome.db` — kullanıcı ve biyometrik yüz örneklerini içerebilen veritabanı
- `unknown_faces/` — kamera tarafından kaydedilen kişi görüntüleri

Bu dosyaları hariç tutmak için projeye `.gitignore` ekleyin. Model ONNX dosyaları uygulamanın çalışması için gerekli olduğundan depoda tutulmalıdır (GitHub'ın dosya boyutu sınırlarını dikkate alın).

## 📌 Geliştirme Durumu

Bu depo, Python ile geliştirilmiş akıllı ev yönetimi ve yüz tanıma projesidir. Yeni özellikler ve iyileştirmeler geliştirme sürecinde eklenebilir.

## 📄 Lisans

Henüz bir açık kaynak lisansı belirlenmemiştir. Lisans eklenene kadar kodun kullanım ve yeniden dağıtım koşulları için depo sahibinden izin alınmalıdır.
