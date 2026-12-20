# base64, OpenCV'nin ürettiği PNG baytlarını Tk PhotoImage'ın anlayacağı metne dönüştürür.
import base64
# queue, kamera worker'ından gelen görüntü/durum olaylarını Tk ana thread'ine taşır.
import queue
# threading, yüz örneklerini alırken arayüzün donmasını engeller.
import threading
# tkinter, masaüstü pencerelerini ve temel kontrolleri oluşturur.
import tkinter as tk
# messagebox ve simpledialog, kullanıcıya bildirim ve kısa bilgi pencereleri sağlar.
from tkinter import messagebox, simpledialog, ttk

# SFace vektörünün sayısal biçimini yorumlar ve ilk kullanıcı kaydına aktarır.
import numpy as np
# Projenin SQLite işlemleri bu modülden çağrılır.
import database as db

try:
    # Kamera ve ONNX model katmanı; eksikse giriş ekranı hatayı açıklayabilir.
    from face_recognition_module import FaceMonitor
    CAMERA_IMPORT_ERROR = None
except ImportError as exc:
    FaceMonitor = None
    CAMERA_IMPORT_ERROR = str(exc)


class FaceLoginScreen:
    """Locked landing screen. The management panel appears only after a match."""
    NAVY = "#14213d"
    BLUE = "#2563eb"

    def __init__(self, root, on_login):
        """Paneli göstermeden önce yüz doğrulama ekranını ve kamera olay kuyruğunu kurar."""
        self.root = root
        self.on_login = on_login
        self.events = queue.Queue()
        self.monitor = None
        self.camera_running = False
        self.active = True
        self.after_id = None
        self.auto_start_id = None
        # Tamamen boş DB'de ilk kişiyi cihaz sahibi olarak kaydetmeye izin verir.
        self.first_setup = len(db.get_user_list()) == 0
        self.root.title("Akıllı Ev — Güvenli Giriş")
        self.root.geometry("880x740")
        self.root.minsize(760, 650)
        self.root.configure(bg="#f3f6fa")
        self.create_widgets()
        self.after_id = self.root.after(100, self.process_events)
        self.auto_start_id = self.root.after(400, self._auto_start_camera)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def _auto_start_camera(self):
        """İlk ekrandan kısa süre sonra kamerayı otomatik başlatır."""
        self.auto_start_id = None
        if self.active:
            self.toggle_camera()

    def create_widgets(self):
        """Kilitleme ekranındaki başlığı, önizlemeyi, uyarıyı ve ilk kurulum düğmesini çizer."""
        header = tk.Frame(self.root, bg=self.NAVY, padx=26, pady=22)
        header.pack(fill="x")
        tk.Label(header, text="AKILLI EV YÖNETİM SİSTEMİ", bg=self.NAVY,
                 fg="white", font=("Segoe UI", 19, "bold")).pack(anchor="w")
        tk.Label(header, text="Yönetim paneline erişmek için kayıtlı yüzünüzü kameraya gösterin.",
                 bg=self.NAVY, fg="#cbd5e1", font=("Segoe UI", 10)).pack(anchor="w", pady=(6, 0))

        card = tk.Frame(self.root, bg="white", padx=20, pady=18,
                        highlightbackground="#dbe3ee", highlightthickness=1)
        card.pack(fill="both", expand=True, padx=40, pady=22)
        tk.Label(card, text="Yüzle güvenli giriş", bg="white", fg=self.NAVY,
                 font=("Segoe UI", 16, "bold")).pack(anchor="w")
        tk.Label(card, text="Kayıtlı kullanıcı tanınana kadar yönetim paneli kilitli kalır.",
                 bg="white", fg="#64748b", font=("Segoe UI", 9)).pack(anchor="w", pady=(3, 12))
        self.preview = tk.Label(card, text="Kamera başlatılıyor…", bg="#0b1220", fg="#cbd5e1",
                                font=("Segoe UI", 11), height=19)
        self.preview.pack(fill="both", expand=True)
        self.status = tk.Label(card, text="Yüzünüzü kameraya çevirin", bg="white", fg="#475569",
                               font=("Segoe UI", 11, "bold"), pady=12)
        self.status.pack(anchor="w")
        self.alert = tk.Label(card, text="", bg="#fee2e2", fg="#991b1b", anchor="w",
                              padx=12, pady=8, font=("Segoe UI", 10, "bold"))
        self.alert.pack(fill="x")
        self.alert.pack_forget()
        controls = tk.Frame(card, bg="white", pady=10)
        controls.pack(fill="x")
        self.camera_button = tk.Button(controls, text="Kamerayı durdur", command=self.toggle_camera,
                                       bg=self.BLUE, fg="white", relief="flat", padx=14, pady=8,
                                       font=("Segoe UI", 9, "bold"), cursor="hand2")
        self.camera_button.pack(side="left")
        if self.first_setup:
            tk.Button(controls, text="İlk Ev Sahibini kaydet", command=self.enroll_first_owner,
                      bg="#dcfce7", fg="#166534", relief="flat", padx=14, pady=8,
                      font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side="right")
            tk.Label(card, text="İlk kurulum: bu cihazda henüz kullanıcı olmadığı için ilk kayıt Ev Sahibi rolü alır.",
                     bg="white", fg="#64748b", wraplength=720, justify="left",
                     font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 0))

    def toggle_camera(self):
        """Giriş ekranında kamerayı açıp kapatır; tanıma yokken panel erişimi vermez."""
        if FaceMonitor is None:
            self.status.config(text="Yüz tanıma bileşeni yüklenemedi.", fg="#b91c1c")
            self.alert.config(text=CAMERA_IMPORT_ERROR or "Modeller bulunamadı.")
            self.alert.pack(fill="x")
            return
        if self.camera_running:
            self.monitor.stop()
            self.camera_running = False
            self.camera_button.config(text="Kamerayı başlat")
            self.status.config(text="Kamera kapatılıyor…", fg="#64748b")
            return
        try:
            self.alert.pack_forget()
            self.monitor = FaceMonitor(
                on_frame=lambda data: self.events.put(("frame", data)),
                on_event=lambda kind, value: self.events.put((kind, value)),
            )
            self.camera_running = True
            self.camera_button.config(text="Kamerayı durdur")
            self.status.config(text="Yüzünüzü kameraya çevirin", fg="#475569")
            self.monitor.start()
        except Exception as exc:
            self.camera_running = False
            self.camera_button.config(text="Kamerayı başlat")
            self.status.config(text=str(exc), fg="#b91c1c")

    def enroll_first_owner(self):
        """Yalnızca kullanıcı tablosu boşken ilk Ev Sahibi için 24 vektör toplar."""
        if not self.first_setup:
            return
        name = simpledialog.askstring("İlk kurulum", "İlk Ev Sahibi kullanıcı adı:", parent=self.root)
        if not name or not name.strip():
            return
        if self.auto_start_id:
            self.root.after_cancel(self.auto_start_id)
            self.auto_start_id = None
        was_running = self.camera_running
        old_monitor = self.monitor
        if was_running:
            old_monitor.stop()
            self.camera_running = False
            self.camera_button.config(text="Kamera hazırlanıyor…", state="disabled")
        self.status.config(text="İlk Ev Sahibi için 24 yüz örneği toplanıyor…", fg=self.BLUE)

        # Kamera açma ve ONNX çıkarımı yavaş olabileceği için worker thread'de yapılır.
        def capture():
            try:
                if was_running and old_monitor._thread:
                    old_monitor._thread.join()
                samples = FaceMonitor.capture_samples(
                    on_progress=lambda done, total: self.events.put(("progress", (done, total)))
                )
                first_embedding = np.frombuffer(samples[0], dtype=np.float32).astype(np.float64)
                user_id = db.add_user(name.strip(), "Belirtilmedi", first_embedding, role="Ev Sahibi")
                db.save_face_samples(user_id, samples)
                self.events.put(("first_owner_saved", user_id))
            except Exception as exc:
                self.events.put(("enroll_error", str(exc)))
            finally:
                if was_running:
                    self.events.put(("restart_camera", None))

        threading.Thread(target=capture, daemon=True).start()

    def process_events(self):
        """Kamera kuyruğundaki olayları Tk ana thread'inde ekrana uygular."""
        if not self.active:
            return
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "frame":
                    photo = tk.PhotoImage(data=base64.b64encode(value).decode("ascii"))
                    self.preview.configure(image=photo, text="")
                    self.preview.image = photo
                elif kind == "status":
                    self.status.config(text=value, fg="#15803d" if value.startswith("Kamera açık") else "#475569")
                elif kind == "unknown":
                    self.status.config(text="Erişim verilmedi", fg="#b91c1c")
                    self.alert.config(text="Yabancı İnsan — kayıtlı yüz eşleşmedi. Yönetim paneli kilitli.")
                    self.alert.pack(fill="x")
                elif kind == "recognized":
                    # Bu olay yalnızca kayıtlı yüz eşiği geçtiğinde gelir; kilit açılır.
                    self.finish_login(value)
                    return
                elif kind == "error":
                    self.camera_running = False
                    self.camera_button.config(text="Kamerayı başlat", state="normal")
                    self.status.config(text=value, fg="#b91c1c")
                elif kind == "progress":
                    done, total = value
                    self.status.config(text=f"İlk kayıt: {done}/{total} yüz örneği alındı…", fg=self.BLUE)
                elif kind == "enroll_error":
                    self.camera_button.config(state="normal")
                    self.status.config(text="İlk kayıt tamamlanamadı.", fg="#b91c1c")
                    messagebox.showerror("Kayıt hatası", value)
                elif kind == "first_owner_saved":
                    user = next((u for u in db.get_all_users() if u["id"] == value), None)
                    if user:
                        self.finish_login({"id": value, "name": user["name"], "role": "Ev Sahibi"})
                        return
                elif kind == "restart_camera":
                    self.camera_button.config(state="normal")
                    self.toggle_camera()
        except queue.Empty:
            pass
        if self.active:
            self.after_id = self.root.after(100, self.process_events)

    def finish_login(self, user):
        """Kamera işini durdurup doğrulanan kullanıcının rolüyle paneli açar."""
        self.active = False
        if self.auto_start_id:
            self.root.after_cancel(self.auto_start_id)
        if self.after_id:
            self.root.after_cancel(self.after_id)
        if self.monitor:
            self.monitor.stop()
            if self.monitor._thread:
                self.monitor._thread.join(timeout=3)
        self.on_login(user)

    def close(self):
        """Pencere kapatılırken kamera thread'ine durma sinyali gönderir."""
        self.active = False
        if self.auto_start_id:
            self.root.after_cancel(self.auto_start_id)
        if self.monitor:
            self.monitor.stop()
        self.root.destroy()


class SmartHomePanel:
    BG = "#f3f6fa"
    NAVY = "#14213d"
    BLUE = "#2563eb"

    def __init__(self, root, authenticated_user, on_logout):
        """Kimliği doğrulanmış kullanıcıyla paneli başlatır ve rol izinlerini belirler."""
        self.root = root
        self.authenticated_user = authenticated_user
        self.on_logout = on_logout
        self.role = authenticated_user.get("role") or "Ev Sahibi"
        # Kullanıcı ekleme/silme yetkisi sadece sahip ve yönetici rollerindedir.
        self.can_manage_users = self.role in ("Ev Sahibi", "Yönetici")
        self.active = True
        self.after_id = None
        self.root.title("Akıllı Ev Yönetim Sistemi")
        self.root.geometry("1120x760")
        self.root.minsize(940, 660)
        self.root.configure(bg=self.BG)
        db.init_db()
        self.events = queue.Queue()
        self.monitor = None
        self.camera_running = False
        self.create_widgets()
        self.refresh_users()
        self.after_id = self.root.after(100, self.process_events)
        self.root.protocol("WM_DELETE_WINDOW", self.close)

    def create_widgets(self):
        """Başlık, oturum bilgisi, kullanıcı listesi ve kamera önizlemesini oluşturur."""
        style = ttk.Style()
        style.configure("Treeview", rowheight=30, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        style.configure("TProgressbar", thickness=14)

        header = tk.Frame(self.root, bg=self.NAVY, padx=24, pady=18)
        header.pack(fill="x")
        tk.Label(header, text="AKILLI EV", bg=self.NAVY, fg="#93c5fd",
                 font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(header, text="Yönetim ve yüz tanıma paneli", bg=self.NAVY, fg="white",
                 font=("Segoe UI", 20, "bold")).pack(anchor="w", pady=(3, 0))
        tk.Label(header, text="Kamera erişimlerini izleyin, kullanıcıları yönetin ve yabancı tespitlerini inceleyin.",
                 bg=self.NAVY, fg="#cbd5e1", font=("Segoe UI", 10)).pack(anchor="w", pady=(4, 0))
        tk.Label(header, text=f"Oturum: {self.authenticated_user['name']}  ·  Rol: {self.role}",
                 bg=self.NAVY, fg="#bfdbfe", font=("Segoe UI", 10, "bold")).pack(anchor="e")

        toolbar = tk.Frame(self.root, bg=self.BG, padx=18, pady=12)
        toolbar.pack(fill="x")
        self.camera_button = tk.Button(toolbar, text="▶  Kamerayı Başlat", command=self.toggle_camera,
                                       bg=self.BLUE, fg="white", activebackground="#1d4ed8",
                                       activeforeground="white", relief="flat", padx=18, pady=9,
                                       font=("Segoe UI", 10, "bold"), cursor="hand2")
        self.camera_button.pack(side="left")
        self.logs_button = tk.Button(toolbar, text="Erişim kayıtları", command=self.show_logs, relief="flat",
                  bg="white", padx=14, pady=9, font=("Segoe UI", 9), cursor="hand2")
        self.logs_button.pack(side="left", padx=8)
        self.status = tk.Label(toolbar, text="● Kamera kapalı", bg=self.BG, fg="#64748b",
                               font=("Segoe UI", 10, "bold"))
        self.status.pack(side="right")
        tk.Button(toolbar, text="Oturumu kapat", command=self.logout, relief="flat",
                  bg="#fee2e2", fg="#991b1b", padx=12, pady=9,
                  font=("Segoe UI", 9, "bold"), cursor="hand2").pack(side="right", padx=10)
        if self.role == "Misafir":
            self.logs_button.config(state="disabled")

        self.alert = tk.Label(self.root, text="", anchor="w", padx=18, pady=8,
                              bg="#fee2e2", fg="#991b1b", font=("Segoe UI", 10, "bold"))
        self.alert.pack(fill="x", padx=18, pady=(0, 10))
        self.alert.pack_forget()

        self.content = tk.Frame(self.root, bg=self.BG, padx=18, pady=2)
        self.content.pack(fill="both", expand=True)
        self.content.columnconfigure(0, weight=4, minsize=360)
        self.content.columnconfigure(1, weight=6, minsize=500)
        self.content.rowconfigure(0, weight=1)

        people = tk.Frame(self.content, bg="white", highlightbackground="#dbe3ee", highlightthickness=1)
        people.grid(row=0, column=0, sticky="nsew", padx=(0, 9))
        people.rowconfigure(2, weight=1)
        people.columnconfigure(0, weight=1)
        people_head = tk.Frame(people, bg="white", padx=16, pady=15)
        people_head.grid(row=0, column=0, sticky="ew")
        tk.Label(people_head, text="Kayıtlı kişiler", bg="white", fg=self.NAVY,
                 font=("Segoe UI", 14, "bold")).pack(side="left")
        self.user_count = tk.Label(people_head, text="0 kişi", bg="#eff6ff", fg=self.BLUE,
                                   padx=9, pady=4, font=("Segoe UI", 9, "bold"))
        self.user_count.pack(side="right")
        tk.Label(people, text="Tanıma için yüz örneği alınan kullanıcılar burada listelenir.",
                 bg="white", fg="#64748b", anchor="w", padx=16,
                 font=("Segoe UI", 9)).grid(row=1, column=0, sticky="ew")

        table_wrap = tk.Frame(people, bg="white", padx=12, pady=10)
        table_wrap.grid(row=2, column=0, sticky="nsew")
        table_wrap.rowconfigure(0, weight=1)
        table_wrap.columnconfigure(0, weight=1)
        self.user_table = ttk.Treeview(table_wrap, columns=("name", "role", "samples"),
                                       show="headings", selectmode="browse")
        self.user_table.heading("name", text="Ad Soyad")
        self.user_table.heading("role", text="Rol")
        self.user_table.heading("samples", text="Örnek")
        self.user_table.column("name", width=135, anchor="w")
        self.user_table.column("role", width=115, anchor="w")
        self.user_table.column("samples", width=60, anchor="center")
        yscroll = ttk.Scrollbar(table_wrap, orient="vertical", command=self.user_table.yview)
        self.user_table.configure(yscrollcommand=yscroll.set)
        self.user_table.grid(row=0, column=0, sticky="nsew")
        yscroll.grid(row=0, column=1, sticky="ns")

        people_actions = tk.Frame(people, bg="white", padx=14, pady=12)
        people_actions.grid(row=3, column=0, sticky="ew")
        self.add_button = tk.Button(people_actions, text="＋  Kameradan kişi ekle", command=self.add_user_ui,
                  bg=self.BLUE, fg="white", relief="flat", padx=10, pady=8,
                  font=("Segoe UI", 9, "bold"), cursor="hand2")
        self.add_button.pack(fill="x")
        self.retrain_button = tk.Button(people_actions, text="Seçili kişinin yüzünü yeniden kaydet", command=self.retrain_selected_user,
                  bg="#eff6ff", fg="#1d4ed8", relief="flat", padx=10, pady=8,
                  font=("Segoe UI", 9, "bold"), cursor="hand2")
        self.retrain_button.pack(fill="x", pady=(7, 0))
        self.delete_button = tk.Button(people_actions, text="Seçili kişiyi sil", command=self.delete_user_ui,
                  bg="#f1f5f9", fg="#334155", relief="flat", padx=10, pady=8,
                  font=("Segoe UI", 9), cursor="hand2")
        self.delete_button.pack(fill="x", pady=(7, 0))
        # Kontrolü yalnızca fonksiyon içinde değil arayüzde de görünür biçimde uygular.
        if not self.can_manage_users:
            for button in (self.add_button, self.retrain_button, self.delete_button):
                button.config(state="disabled")
        tk.Button(people_actions, text="Listeyi yenile", command=self.refresh_users,
                  bg="white", fg="#475569", relief="flat", padx=10, pady=6,
                  font=("Segoe UI", 9), cursor="hand2").pack(fill="x", pady=(4, 0))

        camera_panel = tk.Frame(self.content, bg="white", highlightbackground="#dbe3ee", highlightthickness=1)
        camera_panel.grid(row=0, column=1, sticky="nsew", padx=(9, 0))
        camera_panel.rowconfigure(1, weight=1)
        camera_panel.columnconfigure(0, weight=1)
        camera_head = tk.Frame(camera_panel, bg="white", padx=16, pady=14)
        camera_head.grid(row=0, column=0, sticky="ew")
        tk.Label(camera_head, text="Canlı kamera", bg="white", fg=self.NAVY,
                 font=("Segoe UI", 14, "bold")).pack(side="left")
        tk.Label(camera_head, text="YuNet + SFace derin öğrenme", bg="#ecfdf5", fg="#047857",
                 padx=8, pady=4, font=("Segoe UI", 8, "bold")).pack(side="right")
        preview_wrap = tk.Frame(camera_panel, bg="#0b1220", padx=2, pady=2)
        preview_wrap.grid(row=1, column=0, sticky="nsew", padx=14, pady=(0, 12))
        self.preview = tk.Label(preview_wrap, text="Kamerayı başlattığınızda canlı görüntü burada görünür",
                                bg="#0b1220", fg="#cbd5e1", font=("Segoe UI", 11))
        self.preview.pack(fill="both", expand=True)
        self.training_note = tk.Label(camera_panel,
            text="Kayıt sırasında yaklaşık 24 yüz karesi alınır. Daha iyi sonuç için kameraya dönün ve başınızı yavaşça sağa-sola çevirin.",
            bg="white", fg="#64748b", wraplength=570, justify="left",
            font=("Segoe UI", 9), padx=16, pady=8)
        self.training_note.grid(row=2, column=0, sticky="ew")
        self.progress = ttk.Progressbar(camera_panel, mode="determinate", maximum=24)
        self.progress.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 14))

        footer = tk.Frame(self.root, bg=self.BG, padx=20, pady=8)
        footer.pack(fill="x")
        tk.Label(footer, text="Haberleşme", bg=self.BG, fg="#64748b",
                 font=("Segoe UI", 9, "bold")).pack(side="left")
        tk.Label(footer, text="Telegram ve Bluetooth entegrasyonu yapılandırılmamış",
                 bg=self.BG, fg="#94a3b8", font=("Segoe UI", 9)).pack(side="left", padx=9)

    def refresh_users(self):
        """SQLite'taki kişi listesini ve geçerli 24 örnek sayısını Treeview'de yeniler."""
        for item in self.user_table.get_children():
            self.user_table.delete(item)
        users = db.get_user_list()
        for user_id, name, gender, role, created, samples in users:
            # Users added before multi-image recognition need fresh samples.
            count_text = f"{samples}/24" if samples else "Eksik"
            self.user_table.insert("", "end", iid=str(user_id),
                                   values=(name, role or "Ev Sahibi", count_text))
        self.user_count.config(text=f"{len(users)} kişi")

    def add_user_ui(self):
        """Yetkili panel kullanıcısından ad/rol alıp kamera kaydını başlatır."""
        if not self.can_manage_users:
            messagebox.showwarning("Yetki yok", "Kullanıcı yönetimi yalnızca Ev Sahibi ve Yönetici rollerine açıktır.")
            return
        if FaceMonitor is None:
            messagebox.showerror("Eksik paket", "Yüz tanıma paketleri yüklenemedi.\n\n" + (CAMERA_IMPORT_ERROR or ""))
            return
        name = simpledialog.askstring("Yeni kişi", "Kullanıcı adı:", parent=self.root)
        if not name or not name.strip():
            return
        role = self.ask_role()
        if role is None:
            return
        self._begin_enrollment(name.strip(), role, None)

    def ask_role(self):
        """Dört tanımlı rol arasından salt-okunur seçim penceresi açar."""
        dialog = tk.Toplevel(self.root)
        dialog.title("Kullanıcı rolü")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        dialog.configure(bg="white")
        tk.Label(dialog, text="Bu kullanıcı için rol seçin", bg="white", fg=self.NAVY,
                 font=("Segoe UI", 11, "bold"), padx=18, pady=14).pack(anchor="w")
        role = tk.StringVar(value="Ev Sahibi")
        selector = ttk.Combobox(dialog, textvariable=role, state="readonly", width=28,
                                values=("Ev Sahibi", "Aile Üyesi", "Misafir", "Yönetici"))
        selector.pack(padx=18, pady=(0, 14), fill="x")
        selector.current(0)
        result = {"role": None}

        def choose():
            result["role"] = role.get()
            dialog.destroy()

        buttons = tk.Frame(dialog, bg="white", padx=18, pady=12)
        buttons.pack(fill="x")
        tk.Button(buttons, text="İptal", command=dialog.destroy, relief="flat",
                  bg="#f1f5f9", padx=12, pady=6).pack(side="right")
        tk.Button(buttons, text="Devam", command=choose, relief="flat",
                  bg=self.BLUE, fg="white", padx=12, pady=6).pack(side="right", padx=(0, 8))
        dialog.grab_set()
        selector.focus_set()
        self.root.wait_window(dialog)
        return result["role"]

    def retrain_selected_user(self):
        """Seçili kişinin rolünü koruyarak eski yüz örneklerini yeni örneklerle değiştirir."""
        if not self.can_manage_users:
            return
        selected = self.user_table.selection()
        if not selected:
            messagebox.showinfo("Kişi seçilmedi", "Yüzünü yeniden kaydetmek için listeden bir kullanıcı seçin.")
            return
        user_id = int(selected[0])
        values = self.user_table.item(selected[0], "values")
        name, role = values[0], values[1]
        self._begin_enrollment(name, role, user_id)

    def _begin_enrollment(self, name, role, existing_user_id):
        """24 örneği arka planda alır; yeni kullanıcı ekler veya örnekleri yeniler."""
        was_running = self.camera_running
        if was_running:
            self.monitor.stop()
            self.camera_running = False
            self.camera_button.config(text="▶  Kamerayı Başlat")
        self.progress.configure(value=0)
        self.training_note.config(text="Kayıt başlıyor: kameraya bakın, ardından başınızı yavaşça sağa-sola çevirin.")

        def register():
            try:
                if was_running and self.monitor._thread:
                    self.monitor._thread.join()
                samples = FaceMonitor.capture_samples(
                    on_progress=lambda done, total: self.events.put(("progress", (done, total)))
                )
                if existing_user_id is None:
                    # Keep the first real 128D deep embedding in the legacy user column.
                    first_embedding = np.frombuffer(samples[0], dtype=np.float32).astype(np.float64)
                    user_id = db.add_user(name.strip(), "Belirtilmedi", first_embedding, role=role)
                else:
                    user_id = existing_user_id
                db.save_face_samples(user_id, samples)
                self.events.put(("registered", (name.strip(), user_id, len(samples))))
            except Exception as exc:
                self.events.put(("register_error", str(exc)))
            finally:
                if was_running:
                    self.events.put(("restart_camera", None))

        threading.Thread(target=register, daemon=True).start()

    def delete_user_ui(self):
        """Yetki ve kullanıcı seçimini doğrular, onaydan sonra kişiyi siler."""
        if not self.can_manage_users:
            messagebox.showwarning("Yetki yok", "Kullanıcı yönetimi yalnızca Ev Sahibi ve Yönetici rollerine açıktır.")
            return
        selected = self.user_table.selection()
        if not selected:
            messagebox.showinfo("Kişi seçilmedi", "Silmek için listeden bir kullanıcı seçin.")
            return
        user_id = int(selected[0])
        if not messagebox.askyesno("Kullanıcı sil", "Seçili kişiyi ve kayıtlı yüz örneklerini silmek istiyor musunuz?\nGeçmiş loglar korunur."):
            return
        was_running = self.camera_running
        old_monitor = self.monitor
        if was_running:
            old_monitor.stop()
            self.camera_running = False
            self.camera_button.config(text="▶  Kamerayı Başlat")
        if db.delete_user(user_id):
            self.refresh_users()
            messagebox.showinfo("Silindi", "Kullanıcı ve yüz örnekleri silindi.")
            if was_running and old_monitor._thread:
                def restart_after_camera_release():
                    old_monitor._thread.join()
                    self.events.put(("restart_camera", None))
                threading.Thread(target=restart_after_camera_release, daemon=True).start()

    def toggle_camera(self):
        """Panelde canlı izleme kamerasını açar/kapatır; giriş kontrolünden ayrıdır."""
        if FaceMonitor is None:
            messagebox.showerror("Eksik paket", "Kamera için requirements.txt içindeki paketleri kurun.\n\n" + (CAMERA_IMPORT_ERROR or ""))
            return
        if self.camera_running:
            self.monitor.stop()
            self.camera_running = False
            self.camera_button.config(text="▶  Kamerayı Başlat")
            self.status.config(text="● Kamera kapatılıyor…", fg="#64748b")
            return
        self.alert.pack_forget()
        try:
            self.monitor = FaceMonitor(
                on_frame=lambda data: self.events.put(("frame", data)),
                on_event=lambda kind, value: self.events.put((kind, value)),
            )
            self.camera_running = True
            self.camera_button.config(text="■  Kamerayı Durdur")
            self.monitor.start()
        except Exception as exc:
            self.camera_running = False
            messagebox.showerror("Kamera hatası", str(exc))

    def process_events(self):
        """Tk thread'inde önizleme, giriş uyarısı, durum ve kayıt sonuçlarını işler."""
        if not self.active:
            return
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "frame":
                    photo = tk.PhotoImage(data=base64.b64encode(value).decode("ascii"))
                    self.preview.configure(image=photo, text="")
                    self.preview.image = photo
                elif kind == "status":
                    good = value.startswith("Kamera açık")
                    self.status.config(text=f"● {value}", fg="#15803d" if good else "#64748b")
                elif kind == "unknown":
                    self.alert.config(text="⚠  " + value)
                    self.alert.pack(fill="x", padx=18, pady=(0, 10), before=self.content)
                elif kind == "recognized":
                    self.status.config(text=f"● Tanınan kişi: {value['name']}", fg="#15803d")
                elif kind == "error":
                    self.status.config(text=f"● {value}", fg="#b91c1c")
                    self.camera_running = False
                    self.camera_button.config(text="▶  Kamerayı Başlat")
                elif kind == "progress":
                    done, total = value
                    self.progress.configure(maximum=total, value=done)
                    self.training_note.config(text=f"Yüz örneği toplanıyor: {done}/{total} — başınızı yavaşça farklı yönlere çevirin.")
                elif kind == "registered":
                    name, user_id, count = value
                    self.refresh_users()
                    self.progress.configure(value=count)
                    self.training_note.config(text=f"{name} için {count} farklı kare kaydedildi.")
                    messagebox.showinfo("Kayıt tamamlandı", f"{name} tanıma sistemine eklendi.\n{count} yüz örneği kaydedildi.\nID: {user_id}")
                elif kind == "register_error":
                    self.training_note.config(text="Kayıt tamamlanamadı. Kameraya bakıp tekrar deneyin.")
                    messagebox.showerror("Kayıt hatası", value)
                elif kind == "restart_camera":
                    self.toggle_camera()
        except queue.Empty:
            pass
        if self.active:
            self.after_id = self.root.after(100, self.process_events)

    def show_logs(self):
        """Yetkili rollere tarih, kişi, durum ve yabancı fotoğraf yolu tablosu gösterir."""
        if self.role == "Misafir":
            messagebox.showwarning("Yetki yok", "Erişim kayıtları Misafir rolüne açık değil.")
            return
        logs = db.get_access_logs()
        window = tk.Toplevel(self.root)
        window.title("Erişim kayıtları")
        window.geometry("860x460")
        window.configure(bg="white")
        tk.Label(window, text="Son erişim ve algılama kayıtları", bg="white", fg=self.NAVY,
                 font=("Segoe UI", 14, "bold"), padx=14, pady=12).pack(anchor="w")
        frame = tk.Frame(window, bg="white", padx=12, pady=8)
        frame.pack(fill="both", expand=True)
        columns = ("time", "name", "status", "photo")
        listing = ttk.Treeview(frame, columns=columns, show="headings")
        for col, title, width in (("time", "Tarih / Saat", 155), ("name", "Kişi", 160),
                                  ("status", "Durum", 145), ("photo", "Yabancı fotoğraf dosyası", 350)):
            listing.heading(col, text=title)
            listing.column(col, width=width, anchor="w")
        for log_id, name, status, timestamp, image_path in logs:
            listing.insert("", "end", values=(timestamp, name, status, image_path or "—"))
        scroll = ttk.Scrollbar(frame, orient="vertical", command=listing.yview)
        listing.configure(yscrollcommand=scroll.set)
        listing.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

    def logout(self):
        """Kamera thread'ini durdurur ve kimlik doğrulama ekranına geri döner."""
        self.active = False
        if self.after_id:
            self.root.after_cancel(self.after_id)
        if self.monitor:
            self.monitor.stop()
            if self.monitor._thread:
                self.monitor._thread.join(timeout=3)
        self.on_logout()

    def close(self):
        """Uygulama kapatılırken arayüz zamanlayıcısını ve kamerayı durdurur."""
        self.active = False
        if self.after_id:
            self.root.after_cancel(self.after_id)
        if self.monitor:
            self.monitor.stop()
        self.root.destroy()


class ApplicationController:
    """Giriş ekranı ile yönetim paneli arasındaki pencere geçişini yönetir."""

    def __init__(self, root):
        """Uygulama başladığında ilk olarak kilitli giriş ekranını gösterir."""
        self.root = root
        self.show_login()

    def clear_window(self):
        """Önceki ekranın widget'larını kaldırıp aynı pencereyi yeniden kullanır."""
        for child in self.root.winfo_children():
            child.destroy()

    def show_login(self):
        """Başarılı oturum kapandıktan sonra tekrar yüz giriş ekranını oluşturur."""
        self.clear_window()
        FaceLoginScreen(self.root, self.show_panel)

    def show_panel(self, user):
        """Sadece yüz tanıma callback'i çağırdığında yönetim panelini açar."""
        self.clear_window()
        SmartHomePanel(self.root, user, self.show_login)


if __name__ == "__main__":
    # Dosya PyCharm'dan doğrudan çalıştırıldığında uygulama döngüsünü başlatır.
    root = tk.Tk()
    db.init_db()
    ApplicationController(root)
    root.mainloop()
