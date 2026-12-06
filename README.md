# EpsonResetPro

Resetter **waste ink counter** Epson yang aman, gratis, dan open-source.
Dibangun di atas engine open-source [reinkpy](https://codeberg.org/atufi/reinkpy)
(tanpa `AdjProg.exe` crack, tanpa keygen, tanpa mematikan antivirus).

> **Bukan** afiliasi Seiko Epson. Gunakan untuk printer milik Anda sendiri.

---

## Kenapa ini lebih aman

| Hal | `AdjProg.exe` crack | EpsonResetPro |
|-----|---------------------|---------------|
| Sumber kode | Tertutup, di-pack Enigma | Terbuka & bisa diaudit |
| Aktivasi | Key/HWID, minta matikan AV | Tidak ada |
| Proteksi | Heuristik AV menandai `Malgent` | Kode jelas, tanpa packer |
| Sebelum menulis | Langsung tulis | **Baca dulu**, **backup otomatis**, **dry-run**, **verifikasi** |
| Pemulihan | Tidak ada | `restore` dari file backup |

Fitur keamanan:
- **Read-only first** — `status` hanya membaca.
- **Backup otomatis** nilai EEPROM yang akan diubah (JSON) sebelum reset.
- **Dry-run** — lihat rencana tanpa menyentuh printer.
- **Konfirmasi** — harus mengetik `RESET`.
- **Verifikasi** — membaca ulang setelah menulis; gagal → sarankan restore.
- **Restore** — mengembalikan nilai dari backup.

---

## Model yang didukung

Database `reinkpy` mencakup **1588 model** Epson. Untuk paket yang Anda miliki,
model berikut sudah ada di database:

```
L1210  L1216  L1218  L1219  L1230  L1236  L1238  L1239
L1250  L1256  L1258  L1259  L1270  L1276  L1278  L1279
L3200  L3210  L3211  L3216  L3250  L3251  L3256  L3260
L5290  L5296  L5298  L5310  L5316  L5318
```

Lihat daftar lengkap:

```bat
run_cli.bat list-models
run_cli.bat list-models L32
```

### Status pengujian di mesin ini (nyata)

- Printer **EPSON L3210 Series** (`VID 04B8`, `PID 1188`) terdeteksi otomatis.
- Database **1588 model** berhasil dimuat; model terdeteksi **L3210**.
- **Pembacaan counter berhasil** lewat driver Epson bawaan (usbprint) —
  **tanpa Zadig, tanpa WinUSB, tanpa hak admin**.
- `backup` membuat file JSON; `reset --dry-run` menampilkan rencana tanpa
  menulis; `restore --dry-run` memeriksa backup tanpa menulis.
- **Jalur tulis terverifikasi**: `selftest --address 0x34` menulis kembali
  nilai yang sudah ada (`37`) → `Tulis OK: True`, `Verifikasi: True`, dan
  counter tetap `37` (tidak berubah).
- Penulisan reset sungguhan **belum** dijalankan otomatis oleh pengembang —
  itu tindakan pengguna yang harus dikonfirmasi, setelah waste pad aman.

Contoh hasil baca pada L3210:

```
Alamat  Sekarang  Target
0x0034        37       0   <- akan diubah
0x0030        36       0   <- akan diubah
0x00FC        10       0   <- akan diubah
```

---

## Persyaratan

- Windows 10/11 (64-bit)
- Python 3.11+ ([python.org](https://www.python.org/downloads/)) — atau pakai
  versi `.exe` bila tersedia
- Kabel USB + printer Epson menyala (driver Epson resmi terpasang, seperti
  biasa untuk mencetak)

> Di Windows, aplikasi memakai **antarmuka usbprint milik driver Epson**.
> Tidak perlu mengganti driver, tidak perlu Zadig.

---

## Instalasi

Buka **PowerShell** di folder ini, lalu:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

Perintah itu membuat `.venv` dan memasang `pyusb` + `libusb-package`
(dipakai sebagai jalur cadangan; di Windows aplikasi otomatis memakai usbprint).

### Versi .exe (paling mudah, tanpa Python)

Jika folder `dist\` tersedia, cukup jalankan:

```bat
dist\EpsonResetPro.exe        REM GUI
dist\EpsonResetPro-CLI.exe    REM command line
```

Untuk membangun ulang `.exe` (butuh Python + PyInstaller):

```powershell
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

---

## Akses USB di Windows (otomatis, tanpa ganti driver)

Aplikasi ini memakai **device interface `GUID_DEVINTERFACE_USBPRINT`** yang
disediakan driver Epson/Windows. Artinya:

- **Tidak perlu Zadig / WinUSB.**
- **Tidak perlu mengganti driver** dan pencetakan biasa tetap berjalan.
- **Tidak perlu hak admin.**
- Tidak perlu mematikan antivirus.

Cara kerjanya:

1. Enumasi printer USB lewat SetupAPI (`usbprint`).
2. Buka path `\\?\usb#vid_04b8&pid_...&mi_01#...` dengan `CreateFileW`.
3. Kirim/terima protokol **D4** Epson lewat `WriteFile`/`ReadFile`.
4. Verifikasi dengan `run_cli.bat doctor` — harus muncul:

```
usbprint Epson : 1
- EPSON  PID 1188  interface 01
```

Pendekatan ini diadaptasi dari proyek open-source **`padzero`** dan
**`ez-reset`**, yang membuktikan akses dua arah bisa dilakukan lewat driver
Epson bawaan.

> Pada L3210 di mesin uji, `doctor` menampilkan `usbprint Epson: 1`,
> `scan` mendeteksi **L3210**, dan `status` berhasil membaca 14 counter.

### Jika `usbprint Epson: 0`

- Pastikan **driver Epson resmi** terpasang dan printer bisa mencetak normal.
- Cabut/sambung ulang kabel USB atau ganti port.
- Periksa `Get-PnpDevice` di PowerShell untuk memastikan printer muncul.
- Jika printer hanya terlihat lewat libusb (mis. di Linux atau setelah WinUSB),
  aplikasi otomatis memakai jalur libusb.

### Opsi cadangan (hanya bila usbprint tidak tersedia)

- **Linux / VM**: di Linux printer langsung bisa diakses lewat `/dev/usb/lp*`;
  tidak ada masalah driver seperti di Windows.
- **Zadig → WinUSB**: pilih interface printer (`MI_01`), target **WinUSB**.
  Ini **mengganti driver**; pencetakan bisa berhenti sampai driver Epson
  dipasang ulang. Gunakan hanya jika benar-benar perlu.

**Mengembalikan driver setelah memakai WinUSB:**
1. **Device Manager** → klik kanan **EPSON L3210 Series** → **Uninstall device**.
2. Cabut dan sambungkan ulang kabel USB (Windows memasang ulang driver Epson).
3. Jalankan `run_cli.bat doctor`; pencetakan harus normal lagi.

---

## Cara pakai (CLI)

Selalu mulai dari yang **read-only**:

```bat
REM 1. Cari printer
run_cli.bat scan

REM 2. Baca counter saja (tidak menulis apa pun)
run_cli.bat status

REM 3. Kalau model tidak terdeteksi, paksa manual
run_cli.bat status --model L3210

REM 4. Backup nilai counter
run_cli.bat backup

REM 5. Lihat rencana reset tanpa menyentuh printer
run_cli.bat reset --dry-run

REM 6. Reset sungguhan (akan minta ketik RESET)
run_cli.bat reset

REM 7. (Opsional) uji jalur tulis tanpa mengubah nilai counter
run_cli.bat selftest

REM 8. Pratinjau pemulihan (tidak menulis)
run_cli.bat restore backups\backup_L3210_YYYYMMDD_HHMMSS.json --dry-run

REM 9. Jika ada masalah, pulihkan dari backup (minta ketik RESTORE)
run_cli.bat restore backups\backup_L3210_YYYYMMDD_HHMMSS.json
```

Jika ada lebih dari satu printer: tambahkan `--device 0`, `--device 1`, dst.

Setelah reset berhasil: **matikan printer, tunggu ±10 detik, nyalakan lagi.**

---

## Cara pakai (GUI)

```bat
run_gui.bat
```

GUI otomatis mencari printer saat dibuka.

Alur aman: **Scan → Baca Counter → Backup → Dry-run → RESET**.

- Kolom **Cari model** membantu menemukan model (mis. ketik `L3210`); jika
  hanya satu yang cocok, otomatis dipilih. Model terdeteksi biasanya sudah benar.
- Tombol `RESET` meminta dua konfirmasi: pernyataan waste pad + mengetik
  `RESET`. Backup dibuat otomatis sebelum menulis.
- `Restore dari Backup` memulihkan nilai dari file JSON yang dipilih.
- `Diagnostik USB` menampilkan jalur usbprint/libusb yang terdeteksi.

---

## ⚠️ Peringatan keselamatan

Counter ini menjaga **spons penyerap tinta buangan** di dalam printer.

- **Reset counter ≠ mengosongkan spons.**
- Jika spons sudah jenuh lalu Anda terus mencetak, **tinta bisa meluap/bocor**.
- **Ganti atau bersihkan waste pad** (atau pasang tangki buangan eksternal)
  **sebelum** reset.
- Menulis EEPROM bisa **menghanguskan garansi** dan — bila salah — merusak printer.
- Semua risiko ditanggung pengguna.

---

## Troubleshooting

| Gejala | Solusi |
|--------|--------|
| `usbprint Epson: 0` | Pastikan driver Epson resmi terpasang & printer bisa mencetak; cabut/sambung USB; coba port lain |
| `Tidak ada printer Epson terdeteksi` | Cek kabel/daya; jalankan `doctor`; lihat apakah `usbprint Epson` > 0 |
| `bisa dibuka libusb: TIDAK` / `[Errno 2] Entity not found` | Normal di Windows — aplikasi memakai jalur usbprint, bukan libusb |
| `libusb backend: TIDAK ADA` | Tidak fatal di Windows; jalankan `setup.ps1` bila ingin jalur libusb juga tersedia |
| `Model tidak terdeteksi` | Ketik model di kolom **Cari model** / pakai `--model L3210` |
| `Model belum dikenali / tidak punya data waste counter` | Model belum ada di database; coba tool lain (lihat bawah) |
| Printer tetap minta service setelah reset | Pastikan model benar; coba `--model` yang tepat; periksa waste pad |
| Verifikasi gagal | Jalankan `restore` dari file backup yang tercatat di log |
| `Printer berhenti menjawab` | Cabut/sambung USB, tunggu 5 detik, ulangi `status` |
| Printer tidak merespons D4 setelah operasi gagal | Jalankan `set EPSONRESET_USB_SOFT_RESET=1` lalu ulangi perintah (soft reset hanya bila perlu) |

Alternatif open-source lain jika model Anda tidak ada:
`CiRIP/ez-reset`, `jxnata/epson-ink-pad-reset`, `RxNaison/Epson-Waste-Reset`,
`Damnitbran/padzero`.

---

## Struktur proyek

```
EpsonResetPro/
├─ epsonreset/
│  ├─ engine.py        # pembungkus aman engine reinkpy
│  ├─ win_transport.py # akses USB lewat driver Epson (usbprint), tanpa Zadig
│  ├─ cli.py           # antarmuka command-line
│  ├─ gui.py           # antarmuka Tkinter
│  └─ __main__.py
├─ vendor/
│  ├─ reinkpy/         # engine open-source (AGPL-3.0)
│  └─ reinkpy_LICENSE.txt
├─ backups/            # backup EEPROM (dibuat otomatis)
├─ dist/               # hasil build .exe (GUI + CLI)
├─ gui_launcher.py
├─ cli_launcher.py
├─ build_exe.ps1
├─ requirements.txt
├─ setup.ps1
├─ run_cli.bat
├─ run_gui.bat
├─ LICENSE
├─ THIRD_PARTY_NOTICES.md
└─ README.md
```

---

## Lisensi & kredit

- Aplikasi ini: **AGPL-3.0-or-later**, karena menautkan engine **reinkpy**
  (© Daniel Gerber, AGPL-3.0) yang disalin di `vendor/reinkpy/`.
- Transport USB Windows (`epsonreset/win_transport.py`) mengadaptasi teknik dari
  **`padzero`** (AGPL-3.0) dan **`ez-reset`** (AGPL-3.0): enumerasi
  `GUID_DEVINTERFACE_USBPRINT`, flag `CreateFileW`, dan soft reset usbprint.
  Rincian lisensi pihak ketiga ada di `THIRD_PARTY_NOTICES.md`.
- Database protokol/model berasal dari proyek `reinkpy` dan `epson_print_conf`.
- "Epson" hanya dipakai untuk menandai printer yang kompatibel.

## Penafian

Perangkat lunak ini disediakan **tanpa jaminan apa pun**. Menulis ke EEPROM
printer dapat merusak perangkat. Anda bertanggung jawab penuh atas penggunaan.
