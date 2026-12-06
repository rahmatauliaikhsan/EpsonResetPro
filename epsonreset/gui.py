"""GUI Tkinter untuk EpsonResetPro (tanpa dependensi eksternal)."""

from __future__ import annotations

import ctypes
import queue
import sys
import threading
import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, messagebox, simpledialog, ttk

from . import engine

SAFETY_TEXT = (
    "Counter ini menjaga spons penyerap tinta buangan. Reset counter TIDAK "
    "mengosongkan spons. Jika spons jenuh, tinta bisa bocor. Ganti/bersihkan "
    "waste pad SEBELUM reset. Bisa menghanguskan garansi."
)


# --------------------------------------------------------------- Win11 look
def _setup_dpi() -> None:
    """Buat teks tajam di layar high-DPI (Windows 8.1+)."""
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
    except Exception:  # noqa: BLE001
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:  # noqa: BLE001
            pass


def _apply_dwm(root: tk.Tk, dark: bool) -> None:
    """Sudut membulat + title bar gelap ala Windows 11."""
    if sys.platform != "win32":
        return
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        corner = ctypes.c_int(2)  # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))
        val = ctypes.c_int(1 if dark else 0)
        # 20 = DWMWA_USE_IMMERSIVE_DARK_MODE; 19 untuk build lama.
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
        # Minta Windows menggambar ulang bingkai judul.
        swp = 0x0001 | 0x0002 | 0x0004 | 0x0020  # NOSIZE|NOMOVE|NOZORDER|FRAMECHANGED
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, swp)
    except Exception:  # noqa: BLE001
        pass  # Windows 10 / DWM lama: abaikan, tampilan tetap normal


def _apply_theme(root: tk.Tk) -> dict:
    """Terapkan font & warna yang menyatu dengan Windows 11."""
    dark = False
    style = ttk.Style(root)
    try:
        style.theme_use("vista")  # kontrol native Windows
    except tk.TclError:
        style.theme_use("clam")

    # Palet Fluent terang (Windows 11 light)
    bg, fg, field = "#f3f3f3", "#1b1b1b", "#ffffff"
    card, border, muted = "#ffffff", "#e6e6e6", "#5f5f5f"
    accent, accent_hover, accent_text = "#0067c0", "#1975c5", "#005fb8"
    danger, warn_bg = "#b3261e", "#fde7e9"
    ok, ok_bg, chip_bg = "#0f7b0f", "#dff6dd", "#f0f0f0"

    families = set(tkfont.families(root))
    family = next((f for f in ("Segoe UI Variable Text", "Segoe UI")
                   if f in families), None)
    if not family:
        family = tkfont.nametofont("TkDefaultFont").actual("family")
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                 "TkCaptionFont", "TkIconFont", "TkSmallCaptionFont",
                 "TkTooltipFont"):
        try:
            tkfont.nametofont(name).configure(family=family, size=10)
        except tk.TclError:
            pass
    mono = next((f for f in ("Cascadia Mono", "Consolas") if f in families),
                "Courier New")
    try:
        tkfont.nametofont("TkFixedFont").configure(family=mono, size=10)
    except tk.TclError:
        pass

    root.configure(bg=bg)
    lh = tkfont.nametofont("TkDefaultFont").metrics("linespace")

    style.configure(".", background=bg, foreground=fg, fieldbackground=field,
                    bordercolor=border, focuscolor=accent)
    style.configure("TFrame", background=bg)
    style.configure("TLabelframe", background=bg, bordercolor=border)
    style.configure("TLabelframe.Label", background=bg, foreground=fg)
    style.configure("TLabel", background=bg, foreground=fg)
    style.configure("Muted.TLabel", background=bg, foreground=muted)
    style.configure("Status.TLabel", background=bg, foreground=muted)
    style.configure("TButton", padding=(12, 5))
    style.configure("TEntry", padding=4)
    style.configure("TCombobox", padding=4)
    style.configure("Treeview", background=field, fieldbackground=field,
                    foreground=fg, rowheight=lh + 6, borderwidth=0)
    style.configure("Treeview.Heading", font=(family, 10, "bold"),
                    padding=(8, 6), background="#f9f9f9", foreground=fg)
    style.map("Treeview.Heading", background=[("active", "#ececec")])
    style.map("Treeview", background=[("selected", accent)],
              foreground=[("selected", "#ffffff")])

    return {
        "dark": dark, "bg": bg, "card": card, "fg": fg, "text": fg,
        "field": field, "border": border, "muted": muted, "accent": accent,
        "accent_hover": accent_hover, "danger": danger,
        "warn_bg": warn_bg, "ok": ok, "ok_bg": ok_bg, "chip_bg": chip_bg,
        "accent_text": accent_text, "family": family,
    }


class Card(tk.Frame):
    """Kartu putih ala Windows 11 (latar putih + garis tipis)."""

    def __init__(self, master, colors: dict, title: str | None = None, **kw):
        super().__init__(master, bg=colors["card"], highlightthickness=1,
                         highlightbackground=colors["border"], **kw)
        self.colors = colors
        self.head = tk.Frame(self, bg=colors["card"])
        self.head.pack(fill="x", padx=14, pady=(6, 0))
        if title:
            tk.Label(self.head, text=title, bg=colors["card"],
                     fg=colors["text"],
                     font=(colors["family"], 10, "bold")).pack(side="left")


class App(tk.Tk):
    def __init__(self):
        _setup_dpi()
        super().__init__()
        self.title("EpsonResetPro - Reset Waste Ink Counter")
        self.geometry("880x640")
        self.minsize(780, 540)

        self.colors = _apply_theme(self)

        self.devices: list = []
        self._models_all = engine.search_models("")
        self.models = ["(autodetect)"] + self._models_all
        self.printer: engine.Printer | None = None
        self.last_plan: engine.ResetPlan | None = None

        # Semua hasil pekerjaan thread dikirim lewat antrean ini, lalu dibaca
        # oleh thread utama. Jangan menyentuh widget Tk dari thread lain.
        self._q: queue.Queue = queue.Queue()
        self._busy_flag = False

        self._build_ui()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(50, self._poll)
        self.after(80, lambda: _apply_dwm(self, self.colors["dark"]))
        self.after(400, lambda: _apply_dwm(self, self.colors["dark"]))
        self.log("Selamat datang di EpsonResetPro.")
        self.log("Alur aman: Scan -> Baca Counter -> Backup -> Dry-run -> RESET.")
        self.log("Counter dibaca lebih dulu; tidak ada yang ditulis tanpa konfirmasi.")
        self.log("PERINGATAN: " + SAFETY_TEXT + "\n")
        self.after(250, self.scan)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        c = self.colors
        fam = c["family"]

        # ---------------------------------------------------------- header
        header = tk.Frame(self, bg=c["card"], highlightthickness=1,
                          highlightbackground=c["border"])
        header.pack(fill="x")
        head_l = tk.Frame(header, bg=c["card"])
        head_l.pack(side="left", padx=16, pady=(6, 5))
        tk.Label(head_l, text="EpsonResetPro", bg=c["card"], fg=c["text"],
                 font=(fam, 14, "bold")).pack(anchor="w")
        tk.Label(head_l,
                 text="Reset waste ink counter Epson — open source, tanpa driver khusus",
                 bg=c["card"], fg=c["muted"], font=(fam, 9)).pack(anchor="w")
        head_r = tk.Frame(header, bg=c["card"])
        head_r.pack(side="right", padx=16, pady=(6, 5))
        self.chip = tk.Label(head_r, text="● Menyiapkan...",
                             bg=c["chip_bg"], fg=c["muted"], font=(fam, 9),
                             padx=10, pady=3)
        self.chip.pack(anchor="e")
        tk.Label(head_r, text="v1.0", bg=c["card"], fg=c["muted"],
                 font=(fam, 8)).pack(anchor="e", pady=(4, 0))

        body = tk.Frame(self, bg=c["bg"])
        body.pack(fill="both", expand=True, padx=14, pady=(10, 10))

        # --------------------------------------------------- kartu printer
        pc = Card(body, c, "Printer & Model")
        pc.pack(fill="x", pady=(0, 10))
        gridf = tk.Frame(pc, bg=c["card"])
        gridf.pack(fill="x", padx=6, pady=(2, 8))

        tk.Label(gridf, text="Device", bg=c["card"], fg=c["muted"],
                 font=(fam, 9)).grid(row=0, column=0, sticky="e",
                                     padx=(8, 6), pady=(4, 3))
        self.device_var = tk.StringVar()
        self.device_combo = ttk.Combobox(
            gridf, textvariable=self.device_var, state="readonly")
        self.device_combo.grid(row=0, column=1, sticky="we", padx=(0, 10),
                               pady=(4, 3))
        tk.Label(gridf, text="Model", bg=c["card"], fg=c["muted"],
                 font=(fam, 9)).grid(row=1, column=0, sticky="e",
                                     padx=(8, 6), pady=(3, 5))
        self.model_var = tk.StringVar(value="(autodetect)")
        self.model_combo = ttk.Combobox(
            gridf, textvariable=self.model_var, values=self.models, width=20)
        self.model_combo.grid(row=1, column=1, sticky="w", padx=(0, 10),
                              pady=(3, 5))
        tk.Label(gridf, text="Cari", bg=c["card"], fg=c["muted"],
                 font=(fam, 9)).grid(row=1, column=2, sticky="e",
                                     padx=(0, 6), pady=(3, 5))
        self.model_filter_var = tk.StringVar()
        self.model_filter_var.trace_add("write", lambda *_: self._filter_models())
        self.model_filter_entry = ttk.Entry(
            gridf, textvariable=self.model_filter_var, width=20)
        self.model_filter_entry.grid(row=1, column=3, sticky="w",
                                     padx=(0, 6), pady=(3, 5))
        tk.Label(gridf, text="autodetect gagal? ketik model manual",
                 bg=c["card"], fg=c["muted"], font=(fam, 9)).grid(
            row=0, column=2, columnspan=2, sticky="w", pady=(4, 3))

        self.btn_scan = ttk.Button(gridf, text="Scan", command=self.scan)
        self.btn_scan.grid(row=0, column=4, rowspan=2, sticky="ns",
                           padx=(8, 8), pady=4)
        gridf.columnconfigure(1, weight=1)

        # ---------------------------------------------- kartu counter
        cc = Card(body, c, "Waste ink counters")
        cc.pack(fill="both", expand=True, pady=(0, 10))
        self.summary_var = tk.StringVar(value="")
        tk.Label(cc.head, textvariable=self.summary_var, bg=c["card"],
                 fg=c["muted"], font=(fam, 9)).pack(side="right")

        tframe = tk.Frame(cc, bg=c["card"])
        tframe.pack(fill="both", expand=True, padx=12, pady=(4, 12))
        cols = ("desc", "addr", "current", "target", "state")
        self.tree = ttk.Treeview(tframe, columns=cols, show="headings",
                                 height=6)
        for key, label, w in (
            ("desc", "Deskripsi", 250),
            ("addr", "Alamat", 85),
            ("current", "Sekarang", 90),
            ("target", "Target", 80),
            ("state", "Status", 115),
        ):
            self.tree.heading(key, text=label)
            self.tree.column(key, width=w,
                             anchor="w" if key == "desc" else "center")
        vs = ttk.Scrollbar(tframe, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vs.set)
        self.tree.tag_configure("change", foreground=c["accent_text"])
        self.tree.tag_configure("unread", foreground=c["danger"])
        self.tree.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")

        # ------------------------------------------------- baris aksi
        ab = tk.Frame(body, bg=c["bg"])
        ab.pack(fill="x", pady=(0, 10))
        self.btn_read = ttk.Button(ab, text="Baca Counter",
                                   command=self.read_counters)
        self.btn_backup = ttk.Button(ab, text="Backup EEPROM",
                                     command=self.backup)
        self.btn_dry = ttk.Button(ab, text="Dry-run", command=self.dry_run)
        self.btn_reset = tk.Button(
            ab, text="RESET", command=self.reset,
            bg=c["accent"], fg="#ffffff", activebackground=c["accent_hover"],
            activeforeground="#ffffff", disabledforeground="#cfcfcf",
            relief="flat", bd=0, padx=20, pady=4, cursor="hand2",
            font=(fam, 10, "bold"))
        self.btn_restore = ttk.Button(ab, text="Restore dari Backup",
                                      command=self.restore)
        self.btn_doctor = ttk.Button(ab, text="Diagnostik USB",
                                     command=self.doctor)
        for b in (self.btn_read, self.btn_backup, self.btn_dry,
                  self.btn_reset, self.btn_restore, self.btn_doctor):
            b.pack(side="left", padx=(0, 6))
        self.status_var = tk.StringVar(value="Siap")
        ttk.Label(ab, textvariable=self.status_var, style="Status.TLabel"
                  ).pack(side="right", padx=6)

        # --------------------------------------------------- kartu log
        lc = Card(body, c, "Log")
        lc.pack(fill="x")
        self.btn_clear = ttk.Button(lc.head, text="Bersihkan", width=10,
                                    command=self.clear_log)
        self.btn_clear.pack(side="right")
        lf = tk.Frame(lc, bg=c["card"])
        lf.pack(fill="x", padx=12, pady=(4, 8))
        self.logbox = tk.Text(
            lf, height=3, wrap="word", state="disabled",
            bg=c["field"], fg=c["text"], relief="flat", bd=0,
            highlightthickness=1, highlightbackground=c["border"],
            highlightcolor=c["accent"], insertbackground=c["text"],
            selectbackground=c["accent"], selectforeground="#ffffff",
            font="TkFixedFont", padx=8, pady=6)
        ls = ttk.Scrollbar(lf, orient="vertical", command=self.logbox.yview)
        self.logbox.configure(yscrollcommand=ls.set)
        self.logbox.pack(side="left", fill="both", expand=True)
        ls.pack(side="right", fill="y")

        # ------------------------------------------------ banner peringatan
        warn = tk.Frame(self, bg=c["warn_bg"], highlightthickness=1,
                        highlightbackground="#f7c2c7")
        warn.pack(fill="x", padx=14, pady=(0, 10))
        tk.Label(warn,
                 text="⚠  Reset counter TIDAK mengosongkan waste pad fisik — "
                      "ganti/bersihkan spons dulu. Bisa menghanguskan garansi.",
                 bg=c["warn_bg"], fg=c["danger"], font=(fam, 9),
                 wraplength=830, justify="left", padx=12,
                 pady=4).pack(fill="x")

    # --------------------------------------------------------------- helpers
    def log(self, msg: str) -> None:
        self.logbox.configure(state="normal")
        self.logbox.insert("end", msg.rstrip() + "\n")
        self.logbox.see("end")
        self.logbox.configure(state="disabled")

    def clear_log(self) -> None:
        self.logbox.configure(state="normal")
        self.logbox.delete("1.0", "end")
        self.logbox.configure(state="disabled")

    def set_chip(self, connected: bool, info: str = "") -> None:
        """Perbarui indikator status printer di header."""
        c = self.colors
        if connected:
            self.chip.configure(
                text="● Tersambung" + (f" — {info}" if info else ""),
                bg=c["ok_bg"], fg=c["ok"])
        else:
            self.chip.configure(text="● Tidak tersambung",
                                bg=c["chip_bg"], fg=c["muted"])

    def _busy(self, busy: bool) -> None:
        self._busy_flag = busy
        state = "disabled" if busy else "normal"
        for b in (self.btn_scan, self.btn_read, self.btn_backup, self.btn_dry,
                  self.btn_reset, self.btn_restore, self.btn_doctor):
            b.configure(state=state)
        # Model/device tidak boleh berganti di tengah operasi.
        self.model_combo.configure(state=state)
        self.model_filter_entry.configure(state=state)
        self.device_combo.configure(
            state="disabled" if busy else "readonly")
        self.status_var.set("Bekerja..." if busy else "Siap")

    def _run(self, fn, on_done) -> None:
        """Jalankan fn() di thread latar; hasilnya dikirim ke thread utama.

        Widget Tk tidak boleh disentuh dari thread latar, jadi semua hasil
        lewat antrean yang dibaca _poll() di thread utama.
        """
        if self._busy_flag:
            self.log("Masih ada operasi berjalan. Tunggu selesai dulu.")
            return
        self._busy(True)

        def work():
            try:
                res, err = fn(), None
            except Exception as e:  # noqa: BLE001
                res, err = None, e
            self._q.put((res, err, on_done))

        threading.Thread(target=work, daemon=True).start()

    def _poll(self) -> None:
        """Serap hasil pekerjaan di thread utama (panggil lewat after())."""
        try:
            while True:
                res, err, on_done = self._q.get_nowait()
                self._finish(res, err, on_done)
        except queue.Empty:
            pass
        try:
            self.after(50, self._poll)
        except tk.TclError:
            pass  # jendela sudah ditutup

    def _finish(self, res, err, on_done) -> None:
        self._busy(False)
        if err is not None:
            self.log(f"ERROR: {err}")
            messagebox.showerror("EpsonResetPro", str(err))
            return
        try:
            on_done(res)
        except Exception as e:  # noqa: BLE001
            self.log(f"ERROR: {e}")
            messagebox.showerror("EpsonResetPro", str(e))

    def _on_close(self) -> None:
        if self._busy_flag:
            if not messagebox.askyesno(
                    "Masih bekerja",
                    "Ada operasi USB yang sedang berjalan.\n"
                    "Menutup sekarang bisa membatalkan tulis EEPROM.\n\n"
                    "Tetap tutup?"):
                return
        self.destroy()

    def _selected_model(self) -> str | None:
        v = self.model_var.get().strip()
        return None if v in ("", "(autodetect)") else v

    def _filter_models(self) -> None:
        pat = self.model_filter_var.get().strip()
        matches = engine.search_models(pat) if pat else self._models_all
        values = ["(autodetect)"] + matches[:300]
        self.model_combo["values"] = values
        if pat and len(matches) == 1:
            self.model_var.set(matches[0])
            self.log(f"Model dipilih: {matches[0]}")
        elif pat and not matches:
            self.log(f"Tidak ada model yang cocok dengan '{pat}'.")

    def _selection(self):
        """Baca pilihan device/model dari widget.

        HARUS dipanggil dari thread utama (widget Tk tidak thread-safe).
        Mengembalikan (device, model) yang akan dipakai di thread latar.
        """
        if not self.devices:
            raise engine.EngineError("Belum ada printer. Klik 'Scan' dulu.")
        idx = self.device_combo.current()
        if idx < 0 or idx >= len(self.devices):
            raise engine.EngineError("Pilih device printer terlebih dahulu.")
        return self.devices[idx], self._selected_model()

    def _open_printer(self, selection) -> engine.Printer:
        """Bangun Printer dari hasil _selection(); aman di thread latar."""
        device, model = selection
        printer = engine.Printer(device)
        if model:
            if model not in self._models_all:
                raise engine.EngineError(
                    f"Model '{model}' tidak ada di database.\n"
                    "Gunakan kolom 'Cari model' untuk menemukan nama yang tepat.")
            printer.configure(model)
        else:
            printer.configure(True)
        if not printer.model:
            raise engine.EngineError(
                "Model tidak terdeteksi. Ketik model di kolom 'Cari model' "
                "(mis. L3210), lalu pilih di kolom Model.")
        try:
            printer.epson.read_eeprom(printer.epson.spec.mem_low)
        except Exception as e:  # noqa: BLE001
            raise engine.EngineError(
                "Printer terdeteksi tetapi tidak bisa diakses (kemungkinan driver USB).\n"
                f"Detail: {e}\n"
                "Klik 'Diagnostik USB' dan lihat README bagian 'Driver USB'."
            ) from e
        self.printer = printer
        return printer

    def _run_printer(self, op, on_done) -> None:
        """op(printer) dijalankan di thread latar dengan pilihan dari UI."""
        try:
            selection = self._selection()
        except engine.EngineError as e:
            self.log(f"ERROR: {e}")
            messagebox.showerror("EpsonResetPro", str(e))
            return
        self._run(lambda: op(self._open_printer(selection)), on_done)

    def _fill_plan(self, plan: engine.ResetPlan) -> None:
        self.last_plan = plan
        for i in self.tree.get_children():
            self.tree.delete(i)
        for r in plan.rows:
            cur = "-" if r.current is None else str(r.current)
            state = "sama" if r.current == r.target else "akan diubah"
            tags: tuple[str, ...] = ()
            if r.current is None:
                state = "tidak terbaca"
                tags = ("unread",)
            elif r.current != r.target:
                tags = ("change",)
            self.tree.insert("", "end", values=(
                r.desc, f"0x{r.address:04X}", cur, r.target, state), tags=tags)
        n_unread = len(plan.unreadable)
        self.summary_var.set(
            f"{len(plan.writes)} dari {len(plan.rows)} counter perlu diubah"
            + (f"  ·  {n_unread} tak terbaca" if n_unread else ""))
        self.log(f"Model: {plan.model or plan.detected_model or '?'}  "
                 f"SN:{plan.serial or '?'}")
        self.log(f"Terbaca {len(plan.rows)} counter; "
                 f"{len(plan.writes)} alamat akan diubah.")
        if plan.unreadable:
            addrs = ", ".join(f"0x{r.address:04X}" for r in plan.unreadable)
            self.log(f"PERINGATAN: {len(plan.unreadable)} counter tidak "
                     f"terbaca ({addrs}) — tidak akan ditulis.")
        self.log("")

    # -------------------------------------------------------------- actions
    def doctor(self) -> None:
        self.log("Menjalankan diagnostik USB...")

        def done(info):
            self.log(f"platform       : {info.get('platform') or '?'}")
            usbprint = info.get("usbprint") or []
            self.log(f"usbprint Epson : {len(usbprint)}")
            for d in usbprint:
                self.log(f"  - {d['label']}")
                self.log(f"    {d['path']}")
            if info.get("usbprint_error"):
                self.log(f"    error: {info['usbprint_error']}")
            self.log(f"libusb backend : "
                     f"{'OK' if info['libusb_backend'] else 'TIDAK ADA'}")
            if info.get("error"):
                self.log(f"  error          : {info['error']}")
            devs = info.get("devices") or []
            self.log(f"perangkat libusb: {len(devs)}")
            for d in devs:
                self.log(f"  bus {d['bus']} addr {d['address']} "
                         f"idProduct {d['idProduct']} {d['product'] or ''}")
                self.log(f"    bisa dibuka libusb: "
                         f"{'YA' if d.get('openable') else 'TIDAK'}"
                         + (f"  ({d['open_error']})" if d.get("open_error") else ""))
                for i in d["interfaces"]:
                    self.log(f"    iface {i['number']} class={i['class']}")
            if usbprint:
                self.log("=> OK: printer bisa diakses lewat driver Epson bawaan "
                         "(usbprint). Tidak perlu Zadig.")
            elif devs and not any(x.get("openable") for x in devs):
                self.log("=> Printer tidak bisa dibuka libusb. Cek kabel/daya; "
                         "pasang WinUSB via Zadig (README) atau jalankan di Linux/VM.")
            self.log("")

        self._run(engine.diagnose, done)

    def scan(self) -> None:
        self.log("Mencari printer...")

        def work():
            # Label memicu pembacaan model lewat USB, jadi harus di thread
            # latar agar jendela tidak membeku.
            devs = engine.discover()
            labels = []
            for d in devs:
                try:
                    labels.append(engine.Printer(d).label)
                except Exception:
                    labels.append(str(d))
            return devs, labels

        def done(res):
            devs, labels = res
            self.devices = devs
            self.device_combo["values"] = labels
            if labels:
                self.device_combo.current(0)
                self.set_chip(True, labels[0].split("  ")[0].strip())
                self.log(f"Ditemukan {len(labels)} printer.")
                for l in labels:
                    self.log("  - " + l)
                # Langsung baca counter supaya tabel terisi tanpa klik.
                self.read_counters()
            else:
                self.set_chip(False)
                self.log("Tidak ada printer Epson terdeteksi lewat USB.")

        self._run(work, done)

    def read_counters(self) -> None:
        self.log("Membaca counter (read-only)...")
        self._run_printer(lambda p: p.plan(),
                          lambda plan: (self._fill_plan(plan),
                                        self.log("Selesai membaca.\n")))

    def dry_run(self) -> None:
        self.log("Dry-run: hanya menampilkan rencana...")

        def done(r):
            self._fill_plan(engine.ResetPlan(
                r["model"], r["detected_model"], r["serial"], r["rows"]))
            self.log("DRY-RUN: tidak ada yang ditulis.\n")

        self._run_printer(lambda p: p.reset(dry_run=True), done)

    def backup(self) -> None:
        self.log("Membuat backup EEPROM...")

        def done(path):
            self.log(f"Backup disimpan: {path}\n")

        self._run_printer(lambda p: p.backup(), done)

    def reset(self) -> None:
        if self._busy_flag:
            self.log("Masih ada operasi berjalan.")
            return
        self.log("Membaca rencana reset (read-only)...")
        # Baca dulu, tampilkan perubahan, BARU minta konfirmasi.
        self._run_printer(lambda p: p.plan(), self._reset_confirm)

    def _reset_confirm(self, plan: engine.ResetPlan) -> None:
        self._fill_plan(plan)
        if not plan.writes:
            if plan.unreadable:
                self.log("Tidak ada counter yang bisa dibaca dengan aman. "
                         "Tidak ada yang ditulis. Jalankan 'Diagnostik USB'.\n")
                messagebox.showwarning(
                    "EpsonResetPro",
                    "Counter tidak terbaca, jadi tidak ada yang ditulis.\n"
                    "Jalankan 'Diagnostik USB' lalu coba lagi.")
                return
            self.log("Semua counter sudah pada nilai target. Tidak perlu reset.\n")
            return

        changes = "\n".join(
            f"  0x{r.address:04X}: {r.current} -> {r.target}"
            for r in plan.writes_rows)
        if plan.unreadable:
            skipped = ", ".join(f"0x{r.address:04X}" for r in plan.unreadable)
            changes += (f"\n\n(Dilewati karena tidak terbaca: {skipped})")
        if not messagebox.askyesno(
                "Konfirmasi reset",
                SAFETY_TEXT + "\n\nPerubahan yang akan ditulis:\n"
                f"{changes}\n\n"
                "Sudahkah waste pad diganti/dibersihkan?\n"
                "Lanjutkan reset counter?"):
            self.log("Reset dibatalkan.")
            return

        answer = simpledialog.askstring(
            "Konfirmasi terakhir",
            'Ketik RESET (huruf besar) untuk benar-benar menulis ke printer:',
            parent=self)
        if (answer or "").strip() != "RESET":
            self.log("Reset dibatalkan (konfirmasi tidak cocok).")
            return

        self.log("Melakukan reset...")

        def done(r):
            self.log(f"Backup     : {r['backup']}")
            self.log(f"Tulis OK   : {r['ok']}")
            self.log(f"Verifikasi : {r['verified']}")
            if r["ok"] is None:
                self.log("DIBATALKAN: nilai lama tidak terbaca, tidak ada yang "
                         "ditulis.\n")
                messagebox.showwarning(
                    "EpsonResetPro",
                    "Reset dibatalkan: nilai counter lama tidak terbaca,\n"
                    "sehingga tidak ada yang ditulis ke printer.")
            elif r["ok"] and r["verified"]:
                self.log("BERHASIL. Matikan printer, tunggu ~10 detik, nyalakan lagi.\n")
                messagebox.showinfo(
                    "EpsonResetPro",
                    "Reset berhasil dan terverifikasi.\n\n"
                    "Matikan printer, tunggu ~10 detik, lalu nyalakan lagi.")
                self.read_counters()
            else:
                self.log("GAGAL/verifikasi tidak cocok. Coba 'Restore dari Backup'.\n")
                messagebox.showerror(
                    "EpsonResetPro",
                    "Reset gagal atau verifikasi tidak cocok.\n"
                    "Coba pulihkan dari backup.")

        self._run_printer(lambda p: p.reset(dry_run=False), done)

    def restore(self) -> None:
        path = filedialog.askopenfilename(
            title="Pilih file backup",
            initialdir=str(engine.DEFAULT_BACKUP_DIR),
            filetypes=[("JSON backup", "*.json"), ("Semua file", "*.*")])
        if not path:
            return
        try:
            data = engine.read_backup_json(path)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("EpsonResetPro", f"Gagal membaca backup:\n{e}")
            return
        if data.get("format") != "epsonresetpro-backup-v1":
            messagebox.showerror(
                "EpsonResetPro", "File backup tidak dikenali (format tidak cocok).")
            return
        self.log(f"Backup: {path}")
        self.log(f"  model={data.get('model')}  dibuat={data.get('created')}  "
                 f"alamat={len(data.get('eeprom') or {})}")
        self.log("Menganalisis backup (read-only)...")
        # Hitung dulu alamat yang akan ditulis, BARU minta konfirmasi.
        self._run_printer(lambda p: p.restore(path, dry_run=True),
                          lambda r: self._restore_confirm(path, r))

    def _restore_confirm(self, path, preview) -> None:
        pairs = preview.get("pairs") or []
        if not pairs:
            self.log(preview.get("note") or
                     "Tidak ada perubahan yang perlu dipulihkan.\n")
            return
        lines = "\n".join(f"  0x{a:04X} -> {v}" for a, v in pairs)
        if not messagebox.askyesno(
                "Konfirmasi restore",
                f"File: {path}\n\nAlamat yang akan ditulis ({len(pairs)}):\n"
                f"{lines}\n\nPulihkan nilai ini?"):
            self.log("Restore dibatalkan.")
            return
        answer = simpledialog.askstring(
            "Konfirmasi terakhir",
            'Ketik RESTORE untuk benar-benar menulis ke printer:',
            parent=self)
        if (answer or "").strip() != "RESTORE":
            self.log("Restore dibatalkan (konfirmasi tidak cocok).")
            return
        self.log(f"Memulihkan {len(pairs)} alamat dari {path} ...")

        def done(r):
            self.log(f"Dipulihkan : {r.get('restored')} alamat")
            self.log(f"Tulis OK   : {r.get('ok')}")
            self.log(f"Verifikasi : {r.get('verified')}")
            if r.get("note"):
                self.log(r["note"])
            self.log("")
            self.read_counters()

        self._run_printer(lambda p: p.restore(path), done)


def main() -> int:
    App().mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
