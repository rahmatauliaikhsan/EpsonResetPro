# Vendored engine: reinkpy

Folder `reinkpy/` di sini adalah **salinan sumber** dari proyek open-source
[reinkpy](https://codeberg.org/atufi/reinkpy) oleh Daniel Gerber.

- Lisensi: **AGPL-3.0-or-later** (lihat `../reinkpy_LICENSE.txt`).
- Fungsi: implementasi protokol Epson IEEE 1284.4 (D4) + database model
  `epson.toml` (rkey/wkey/alamat EEPROM).
- Disalin apa adanya agar aplikasi ini bisa berjalan tanpa perlu `pip install`
  dari internet, dan agar kodenya bisa diaudit.

Aplikasi `EpsonResetPro` hanya **membungkus** engine ini dengan lapisan
keamanan (baca-dulu, backup, dry-run, verifikasi). Karena engine-nya AGPL,
distribusi versi modifikasi harus tetap mematuhi AGPL-3.0-or-later.
