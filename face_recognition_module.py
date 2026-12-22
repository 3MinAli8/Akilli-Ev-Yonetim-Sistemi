"""YuNet ile yüzü bulur, SFace ile derin yüz vektörü çıkarıp kimliği eşleştirir."""
# Path proje içindeki model ağırlıklarını Windows dahil platformlarda bulmamızı sağlar.
from pathlib import Path
# datetime dosya adına; threading ve time ise kamera döngüsünü arayüzden ayırmak için kullanılır.
from datetime import datetime
import threading
import time

import cv2
import numpy as np

import database as db


# Model dosyaları koddan ayrı tutulur; böylece aynı ağırlıklar kullanıcı koduna karışmaz.
MODEL_DIR = Path(__file__).resolve().with_name("models")
YUNET_MODEL = MODEL_DIR / "face_detection_yunet_2023mar.onnx"
SFACE_MODEL = MODEL_DIR / "face_recognition_sface_2021dec.onnx"


class FaceMonitor:
    # Yeni kullanıcı kaydında farklı anlardan 24 embedding toplanır.
    SAMPLE_COUNT = 24
    # Cosine threshold follows OpenCV's SFace verification guidance; slightly
    # stricter than the published same-person cutoff to limit false accepts.
    MATCH_THRESHOLD = 0.40

    def __init__(self, on_frame, on_event, camera_index=0):
        """Kamera kimliğini, callback'leri ve iki ONNX yüz modelini hazırlar."""
        # Callback'ler arayüze görüntü ve durum olayı iletir; burada Tk çağrısı yapılmaz.
        self.on_frame = on_frame
        self.on_event = on_event
        self.camera_index = camera_index
        # Event, ana arayüzden kamera iş parçacığına durma talebi göndermenin güvenli yoludur.
        self._stop = threading.Event()
        self._thread = None
        self._last_logged = {}
        self._last_snapshot = 0.0
        # Yabancı kareleri ve log yolunu proje klasöründeki bu dizinde saklarız.
        self._unknown_dir = Path(__file__).resolve().with_name("unknown_faces")
        if not YUNET_MODEL.is_file() or not SFACE_MODEL.is_file():
            raise RuntimeError("YuNet/SFace modelleri models klasöründe bulunamadı.")
        # Load from byte buffers so OpenCV works even when the project folder
        # contains non-ASCII characters such as Turkish letters.
        # Dosyayı Python ile okuyoruz; OpenCV'ye bayt verince Türkçe yol sorunu yaşamaz.
        detector_bytes = YUNET_MODEL.read_bytes()
        recognizer_bytes = SFACE_MODEL.read_bytes()
        self._detector = cv2.FaceDetectorYN_create(
            "onnx", detector_bytes, b"", (320, 320), 0.70, 0.30, 5000
        )
        self._recognizer = cv2.FaceRecognizerSF_create(
            "onnx", recognizer_bytes, b""
        )

    def _detect_faces(self, frame):
        """Karedeki yüzleri bulur, hizalar ve her biri için normalize embedding çıkarır."""
        # YuNet giriş boyutu her kamera karesine uydurulmalıdır.
        height, width = frame.shape[:2]
        self._detector.setInputSize((width, height))
        # faces her yüz için kutu, beş landmark (göz/burun/ağız) ve güven puanı içerir.
        _, faces = self._detector.detect(frame)
        # None, YuNet'in bu karede yüz bulmadığı anlamına gelir.
        if faces is None:
            return []
        results = []
        for face in faces:
            # Landmark'larla yüzü döndürüp hizalayarak kıyaslamayı daha tutarlı yapar.
            aligned = self._recognizer.alignCrop(frame, face)
            # SFace hizalı yüzden 128 boyutlu vektör çıkarır.
            feature = self._recognizer.feature(aligned).reshape(-1).astype(np.float32)
            # L2 normalizasyonu, büyüklük farkını kaldırıp kosinüs benzerliğini anlamlı yapar.
            norm = float(np.linalg.norm(feature))
            if norm:
                feature /= norm
            x, y, w, h = [int(v) for v in face[:4]]
            results.append(((x, y, x + w, y + h), feature))
        return results

    @classmethod
    def capture_samples(cls, camera_index=0, on_progress=None):
        """Kamerayı açıp tek kişiden 24 ayrı SFace vektörü toplar."""
        # Kamera açılamazsa anlaşılır bir hata üretir ve yüz kaydını durdurur.
        camera = cv2.VideoCapture(camera_index)
        try:
            if not camera.isOpened():
                raise RuntimeError("Kamera açılamadı. Kamera bağlantısını ve izinlerini kontrol edin.")
            # Aynı model ve hizalama fonksiyonlarını yeni kayıt sırasında da kullanır.
            monitor = cls(lambda _: None, lambda *_: None, camera_index)
            samples, frame_count, failed_reads, last_sample_frame = [], 0, 0, -5
            # 900 kare sınırı yüz bulunamaması durumunda döngünün sonsuza gitmesini önler.
            while len(samples) < cls.SAMPLE_COUNT and frame_count < 900:
                ok, frame = camera.read()
                if not ok:
                    failed_reads += 1
                    if failed_reads >= 30:
                        break
                    continue
                failed_reads = 0
                frame_count += 1
                # Ardışık kareleri almak yerine her 5 karede bir örnek alıp çeşitlilik sağlar.
                if frame_count - last_sample_frame < 5:
                    continue
                faces = monitor._detect_faces(frame)
                # Kadrajda tam bir yüz bulunması yanlış kişinin kaydını engeller.
                if len(faces) == 1:
                    embedding = faces[0][1]
                    # 128 float32 değerini SQLite BLOB alanına yazılacak baytlara çevirir.
                    samples.append(embedding.tobytes())
                    last_sample_frame = frame_count
                    if on_progress:
                        on_progress(len(samples), cls.SAMPLE_COUNT)
            # Eksik sayıda örnek varsa yarım kullanıcı profili oluşturmuyoruz.
            if len(samples) < cls.SAMPLE_COUNT:
                raise RuntimeError(
                    f"Yeterli yüz örneği alınamadı ({len(samples)}/{cls.SAMPLE_COUNT}). "
                    "Kameraya yaklaşın, ışığı artırın ve tek başınıza kadrajda olun."
                )
            return samples
        finally:
            camera.release()

    def start(self):
        """Kamera döngüsünü arayüzü bloklamayan daemon thread'de başlatır."""
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        """Çalışan döngüye ilk uygun anda durması için sinyal verir."""
        self._stop.set()

    def _load_embeddings(self):
        """SQLite'tan kişileri ve mevcut 128 boyutlu SFace vektörlerini okur."""
        users = {user["id"]: user for user in db.get_all_users()}
        embeddings = {}
        for user_id, blob in db.get_face_samples():
            # Eski JPEG/LBPH kaydının boyu 512 değildir; sessizce yeni modele sokmuyoruz.
            if user_id not in users or len(blob) != 128 * np.dtype(np.float32).itemsize:
                continue  # Ignore old LBPH/HOG samples; the UI offers re-enrollment.
            # BLOB'u tekrar float32 vektörüne çevirir; copy bağımsız belleğe alır.
            vector = np.frombuffer(blob, dtype=np.float32).copy()
            norm = float(np.linalg.norm(vector))
            if norm:
                embeddings.setdefault(user_id, []).append(vector / norm)
        return users, embeddings

    @staticmethod
    def _match(feature, users, embeddings):
        """Canlı yüzü kişi başına en yakın üç kayıt vektörüyle kıyaslar."""
        best_user_id, best_name, best_score = None, None, -1.0
        for user_id, templates in embeddings.items():
            # Vektörler normalize edildiği için dot product kosinüs benzerliğidir.
            scores = sorted((float(np.dot(feature, sample)) for sample in templates), reverse=True)
            if not scores:
                continue
            # Average several closest enrollment frames for stability.
            # Tek en iyi kareye bağlı kalmamak için en iyi üç benzerliğin ortalaması alınır.
            score = float(np.mean(scores[:min(3, len(scores))]))
            if score > best_score:
                best_user_id, best_name, best_score = user_id, users[user_id]["name"], score
        # Eşik altındaki yüz tanınmamış kabul edilir; hiçbir kişiye zorla eşleştirilmez.
        if best_score < FaceMonitor.MATCH_THRESHOLD:
            return None, None, best_score
        return best_user_id, best_name, best_score

    def _run(self):
        """Kamera karelerini işler, tanıma/loglama olaylarını üretir, kamera kaynağını kapatır."""
        # Kameraya yalnızca bu worker thread erişir.
        camera = cv2.VideoCapture(self.camera_index)
        if not camera.isOpened():
            camera.release()
            self.on_event("error", "Kamera açılamadı. Kamera bağlantısını ve izinlerini kontrol edin.")
            return
        self.on_event("status", "SFace modeli hazırlanıyor…")
        try:
            # Uygulama başlarken kayıtlı örnekleri belleğe alır.
            users, embeddings = self._load_embeddings()
            self.on_event("status", "Kamera açık" if embeddings else "Kamera açık — kullanıcı yüzünü yeniden kaydedin")
            frame_number = 0
            while not self._stop.is_set():
                ok, frame = camera.read()
                if not ok:
                    self.on_event("error", "Kameradan görüntü alınamadı.")
                    break
                frame_number += 1
                # Her ikinci karede DNN çalıştırmak CPU yükünü azaltır.
                if frame_number % 2 == 0:
                    now = time.monotonic()
                    for (x, y, right, bottom), feature in self._detect_faces(frame):
                        user_id, name, score = self._match(feature, users, embeddings) if embeddings else (None, None, -1.0)
                        # SFace eşiğini geçen kişi kayıtlıdır ve kendi rolüyle login olayı gönderilir.
                        if name:
                            label, color = f"{name}  {score:.2f}", (45, 170, 75)
                            key = f"user:{user_id}"
                            # Aynı kullanıcı için saniyede onlarca log yerine dakikada bir olay yazılır.
                            if now - self._last_logged.get(key, 0) >= 60:
                                db.log_access(user_id, "Başarılı")
                                self._last_logged[key] = now
                                self.on_event("recognized", {
                                    "id": user_id,
                                    "name": name,
                                    "role": users[user_id]["role"] or "Ev Sahibi",
                                    "score": score,
                                })
                        else:
                            # Eşleşmeyen kişi yetkili sayılmaz; fotoğraf ve zaman loglanır.
                            label, color = "Yabancı İnsan", (0, 0, 230)
                            # Aynı yabancı için sürekli fotoğraf yazmamak üzere 30 sn sınırı.
                            if now - self._last_snapshot >= 30:
                                self._unknown_dir.mkdir(parents=True, exist_ok=True)
                                stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
                                path = self._unknown_dir / f"yabanci_{stamp}.jpg"
                                saved, image_data = cv2.imencode(".jpg", frame)
                                if saved:
                                    path.write_bytes(image_data.tobytes())
                                    db.log_access(None, "Yabancı İnsan", path)
                                    self._last_snapshot = now
                                    self.on_event("unknown", f"Yabancı İnsan algılandı — fotoğraf kaydedildi: {path.name}")
                        cv2.rectangle(frame, (x, y), (right, bottom), color, 2)
                        cv2.putText(frame, label, (x, max(24, y - 8)),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
                # Tk arayüzüne ham kare değil, işaretlenmiş PNG baytları aktarılır.
                ok, encoded = cv2.imencode(".png", frame)
                if ok:
                    self.on_frame(encoded.tobytes())
        except Exception as exc:
            # Worker hatasını UI kuyruğuna iletir; ana thread'de hata metni gösterilir.
            self.on_event("error", str(exc))
        finally:
            # Kamera hata veya normal duruşta her koşulda serbest bırakılır.
            camera.release()
            self.on_event("status", "Kamera kapalı")
