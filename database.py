"""SQLite katmanı: kullanıcıları, yüz vektörlerini ve erişim olaylarını saklar."""
# Path, Pathlib işlemleri ve proje dosyasına göre mutlak veritabanı yolu için kullanılır.
from pathlib import Path
# Context manager, bağlantının işlem sonunda güvenle kapatılmasını sağlar.
from contextlib import contextmanager
# sqlite3, Python ile birlikte gelen yerel SQLite sürücüsüdür.
import sqlite3
# struct, 128 sayıdan oluşan vektörü veritabanına yazılabilir baytlara çevirir.
import struct

# DB_NAME çalışma dizinine değil bu Python dosyasının bulunduğu klasöre bakar.
DB_NAME = Path(__file__).resolve().with_name("smarthome.db")


@contextmanager
def get_connection():
    """Her işlem için yabancı anahtarları etkin bir SQLite bağlantısı açar."""
    # timeout, başka bir işlem kısa süreli kilit tutarsa SQLite'ın beklemesini sağlar.
    conn = sqlite3.connect(DB_NAME, timeout=10)
    # SQLite'ta foreign key denetimi varsayılan kapalı olabildiğinden açıyoruz.
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        # Bağlam bloğu başarılı işlemi commit, hata olursa rollback eder.
        with conn:
            # Bağlantıyı çağıran fonksiyona veriyoruz.
            yield conn
    finally:
        # Hata olsa bile açık dosya/bağlantı bırakmıyoruz.
        conn.close()


def init_db():
    """Üç tabloyu oluşturur ve eski log tablosuna eksik alanı ekler."""
    with get_connection() as conn:
        # Users, kayıtlı kişilerin kimlik ve yüz vektörü bilgilerini tutar.
        conn.execute("""CREATE TABLE IF NOT EXISTS Users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            gender TEXT NOT NULL,
            role TEXT DEFAULT 'Ev Sahibi',
            face_encoding BLOB NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )""")
        # AccessLogs, tanınan ve bilinmeyen her erişim olayını tarih/saat ile saklar.
        conn.execute("""CREATE TABLE IF NOT EXISTS AccessLogs (
            log_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            status TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL
        )""")
        # FaceSamples, aynı kişi için alınan 24 adet SFace vektörünü BLOB olarak saklar.
        # image sütun adı eski sürümden kalmıştır; güncel içerik ham embedding baytlarıdır.
        conn.execute("""CREATE TABLE IF NOT EXISTS FaceSamples (
            sample_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            image BLOB NOT NULL,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE CASCADE
        )""")
        # Migrate older project databases without losing existing logs.
        columns = {row[1] for row in conn.execute("PRAGMA table_info(AccessLogs)")}
        if "image_path" not in columns:
            conn.execute("ALTER TABLE AccessLogs ADD COLUMN image_path TEXT")


def add_user(name, gender, encoding_array, role="Ev Sahibi"):
    """Kişi kaydını SQL parametreleriyle ekler ve otomatik ID'sini döndürür."""
    # Baş/son boşlukları temizler; None gelirse boş isim kabul edilir.
    name = (name or "").strip()
    # İsimsiz kullanıcıyı veritabanına yazmıyoruz.
    if not name:
        raise ValueError("Kullanıcı adı boş olamaz.")
    # Store numeric descriptors as float64 without requiring NumPy in the DB layer.
    if hasattr(encoding_array, "tolist"):
        # NumPy dizisiyse düz Python listesine çevirerek struct ile uyumlu yapar.
        encoding_array = encoding_array.tolist()
    # Kodlama yoksa geçersiz yüz kaydı oluşmasını önler.
    if not encoding_array:
        raise ValueError("Yüz kodlaması boş olamaz.")
    # Her sayı 8 baytlık double biçiminde saklanır; 128 sayı toplam 1024 bayttır.
    encoding_bytes = struct.pack(f"{len(encoding_array)}d", *(float(value) for value in encoding_array))
    with get_connection() as conn:
        # ? işaretleri SQL enjeksiyonunu önler; değerler sorgu metninden ayrı gider.
        cur = conn.execute(
            "INSERT INTO Users (name, gender, role, face_encoding) VALUES (?, ?, ?, ?)",
            (name, (gender or "Belirtilmedi").strip(), role, sqlite3.Binary(encoding_bytes)),
        )
        # SQLite'ın yeni satıra verdiği otomatik kimliği döndürür.
        return cur.lastrowid


def delete_user(user_id):
    """Kişiyi silerken yüz örneklerini kaldırır, geçmiş logları korur."""
    with get_connection() as conn:
        # Keep historical events while allowing the referenced user to be removed,
        # including in databases created by the earlier schema.
        conn.execute("UPDATE AccessLogs SET user_id = NULL WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM FaceSamples WHERE user_id = ?", (user_id,))
        cur = conn.execute("DELETE FROM Users WHERE id = ?", (user_id,))
        return cur.rowcount > 0


def get_all_users():
    """Tanıma modeli için kullanıcı kimliklerini, rollerini ve ana vektörleri getirir."""
    with get_connection() as conn:
        # Sadece ihtiyaç duyulan kolonları okur; tüm tabloyu ham biçimde döndürmez.
        rows = conn.execute("SELECT id, name, gender, role, face_encoding FROM Users").fetchall()
    # Sözlük biçimi, diğer modüllerin kullanıcı bilgilerine isimle erişmesini sağlar.
    users = []
    for user_id, name, gender, role, raw in rows:
        if not raw:
            continue
        if raw and len(raw) % 8 == 0:
            encoding = struct.unpack(f"{len(raw) // 8}d", raw)
            users.append({"id": user_id, "name": name, "gender": gender,
                          "role": role, "encoding": encoding})
    return users


def get_user_list():
    """Arayüzde gösterilecek kişileri ve geçerli SFace örnek sayılarını döndürür."""
    with get_connection() as conn:
        # length(image)=512, 128 adet float32 SFace vektörünün bayt uzunluğudur.
        # Eski JPEG/LBPH örnekleri bu sayaca dahil edilmez; kullanıcı yeniden kaydedilir.
        return conn.execute("""SELECT u.id, u.name, u.gender, u.role, u.created_at,
            (SELECT COUNT(*) FROM FaceSamples f WHERE f.user_id = u.id AND length(f.image) = 512) AS sample_count
            FROM Users u ORDER BY u.name COLLATE NOCASE""").fetchall()


def save_face_samples(user_id, samples):
    """Bir kullanıcı için eski yüz vektörlerini yenileriyle atomik olarak değiştirir."""
    with get_connection() as conn:
        # Yeniden kayıt sırasında eski/kullanılamaz örnekleri temizler.
        conn.execute("DELETE FROM FaceSamples WHERE user_id = ?", (user_id,))
        # executemany aynı SQL'i örneklerin her biri için verimli biçimde çalıştırır.
        conn.executemany("INSERT INTO FaceSamples (user_id, image) VALUES (?, ?)",
                         [(user_id, sqlite3.Binary(bytes(sample))) for sample in samples])


def get_face_samples():
    """Tanıma modeli eğitimi için tüm kullanıcıların embedding baytlarını getirir."""
    with get_connection() as conn:
        return conn.execute("SELECT user_id, image FROM FaceSamples ORDER BY user_id, sample_id").fetchall()


def log_access(user_id, status, image_path=None):
    """Bir erişim olayını kaydeder; yabancı için user_id None ve fotoğraf yolu verilir."""
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO AccessLogs (user_id, status, image_path) VALUES (?, ?, ?)",
            (user_id, status, str(image_path) if image_path else None),
        )
        return cur.lastrowid


def get_access_logs(limit=200):
    """Logları kişi adıyla birleştirir, en yeni kayıttan başlayıp sayıyı sınırlar."""
    with get_connection() as conn:
        # LEFT JOIN, kullanıcı silinse bile geçmiş logun görünür kalmasını sağlar.
        # COALESCE, artık kullanıcıya bağlı olmayan loga okunabilir ad koyar.
        return conn.execute("""SELECT AccessLogs.log_id,
            COALESCE(Users.name, 'Bilinmeyen Kişi'), AccessLogs.status,
            AccessLogs.timestamp, AccessLogs.image_path
            FROM AccessLogs LEFT JOIN Users ON AccessLogs.user_id = Users.id
            ORDER BY AccessLogs.timestamp DESC LIMIT ?""", (limit,)).fetchall()
