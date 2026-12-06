"""
EpsonResetPro - lapisan aman di atas engine open-source `reinkpy`.

Lisensi: AGPL-3.0-or-later (karena menautkan engine reinkpy yang AGPL).

Prinsip keamanan:
  * Selalu BACA dulu sebelum menulis.
  * Backup nilai EEPROM yang akan diubah sebelum menulis.
  * Dry-run untuk melihat rencana tanpa menyentuh printer.
  * Verifikasi dengan membaca ulang setelah menulis.
"""

from __future__ import annotations

import dataclasses
import json
import os
import re
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
VENDOR_DIR = PROJECT_ROOT / "vendor"
if str(VENDOR_DIR) not in sys.path:
    sys.path.insert(0, str(VENDOR_DIR))

# Saat dibungkus PyInstaller, __file__ berada di folder sementara (_MEIPASS)
# yang dihapus setelah aplikasi keluar. Simpan backup di samping .exe.
if getattr(sys, "frozen", False):
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = PROJECT_ROOT

DEFAULT_BACKUP_DIR = APP_DIR / "backups"


def _fallback_backup_dir() -> Path:
    d = Path.home() / "Documents" / "EpsonResetPro" / "backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_backup_json(path: Path | str) -> dict:
    """Baca file backup JSON dengan toleransi BOM/encoding.

    Notepad (Windows) sering menyimpan UTF-8 dengan BOM atau UTF-16;
    keduanya harus bisa dibaca agar restore tidak gagal sia-sia.
    """
    p = Path(path)
    raw = p.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "utf-16"):
        try:
            return json.loads(raw.decode(enc))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
    raise EngineError(
        f"Gagal membaca file backup: format encoding tidak dikenali ({p.name}).")


def _bootstrap_libusb() -> None:
    """Pastikan DLL libusb dari paket `libusb-package` dipakai pyusb di Windows."""
    try:
        import libusb_package
    except Exception:
        return

    try:
        import usb.backend.libusb1 as usb_libusb1

        backend = libusb_package.get_libusb1_backend()
        if backend is not None:
            # paksa pyusb memakai backend yang membawa DLL sendiri
            usb_libusb1.get_backend = lambda *a, **k: backend
    except Exception:
        pass

    try:
        dll = libusb_package.get_library_path()
        d = os.path.dirname(str(dll))
        if hasattr(os, "add_dll_directory"):
            os.add_dll_directory(d)
        os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
    except Exception:
        pass


_bootstrap_libusb()

import logging  # noqa: E402
import reinkpy  # noqa: E402

# Jangan tampilkan traceback internal engine kecuali diminta (DEBUG).
if os.environ.get("EPSONRESET_DEBUG"):
    logging.getLogger("reinkpy").setLevel(logging.DEBUG)
else:
    logging.getLogger("reinkpy").setLevel(logging.CRITICAL)


def _configure_interface_selector() -> None:
    """Pilih interface USB lewat env EPSONRESET_IFACE_CLASS.

    Nilai: "any" (semua interface) atau angka hex/desimal (mis. 0x07, 0xff).
    Berguna bila interface printer (0x07) dipegang usbprint, sedangkan
    interface vendor (0xff) sudah memakai WinUSB.
    """
    val = os.environ.get("EPSONRESET_IFACE_CLASS", "").strip().lower()
    if not val:
        return
    try:
        import reinkpy.usb as ru
    except Exception:
        return
    if val in ("any", "all", "*"):
        cls = None
    else:
        cls = int(val, 0)
    orig = ru.iter_interfaces

    def wrapped(bClass=cls, **kw):
        return orig(bClass=cls, **kw)

    ru.iter_interfaces = wrapped


_configure_interface_selector()


class EngineError(RuntimeError):
    """Kesalahan yang aman ditampilkan ke pengguna."""


@dataclasses.dataclass
class CounterRow:
    desc: str
    address: int
    current: int | None
    target: int


@dataclasses.dataclass
class ResetPlan:
    model: str | None
    detected_model: str | None
    serial: str | None
    rows: list[CounterRow]

    @property
    def writes(self) -> list[tuple[int, int]]:
        # Baris yang tidak terbaca (current None) TIDAK masuk rencana tulis:
        # write_eeprom(atomic=True) akan membatalkan SELURUH tulis bila ada
        # nilai lama yang tidak terbaca, jadi lebih baik dilewati + dilaporkan.
        return [(r.address, r.target) for r in self.writes_rows]

    @property
    def writes_rows(self) -> list[CounterRow]:
        """Baris yang benar-benar akan ditulis (current terbaca & berbeda)."""
        return [r for r in self.rows
                if r.current is not None and r.current != r.target]

    @property
    def unreadable(self) -> list[CounterRow]:
        """Counter yang gagal dibaca — tidak aman untuk ditulis."""
        return [r for r in self.rows if r.current is None]

    @property
    def needs_write(self) -> bool:
        return bool(self.writes)


def list_models() -> list[str]:
    """Daftar semua model yang dikenal database."""
    from reinkpy.epson import Epson

    return sorted(Epson.list_models(), key=lambda s: str(s).lower())


def search_models(pattern: str) -> list[str]:
    pat = pattern.strip().lower()
    if not pat:
        return list_models()
    return [m for m in list_models() if pat in str(m).lower()]


def _discover_usbprint() -> list:
    """Cari printer Epson lewat device-interface usbprint (Windows)."""
    if sys.platform != "win32":
        return []
    try:
        from reinkpy import UsbDevice

        from . import win_transport
    except Exception:
        return []
    try:
        paths = [p for p in win_transport.list_usb_printers()
                 if win_transport.is_epson(p)]
    except Exception:
        return []
    return [UsbDevice(win_transport.WinUsbPrintIO(p)) for p in paths]


def _discover_libusb() -> list:
    """Cari printer Epson lewat libusb (Linux/macOS atau WinUSB)."""
    try:
        from reinkpy import UsbDevice

        return list(UsbDevice.ifind())
    except Exception:
        return []


def discover() -> list:
    """Cari printer Epson lewat USB. Mengembalikan list objek device reinkpy.

    Di Windows, prioritas memakai device-interface `usbprint` (driver Epson
    bawaan) karena tidak perlu mengganti driver. Jika tidak ada, coba libusb.
    """
    devices = _discover_usbprint()
    if devices:
        return devices
    return _discover_libusb()


def diagnose() -> dict:
    """Info diagnostik USB untuk membantu troubleshooting driver."""
    out: dict = {
        "platform": sys.platform,
        "libusb_backend": False,
        "devices": [],
        "usbprint": [],
        "usbprint_error": None,
        "error": None,
    }

    # Jalur utama di Windows: device-interface usbprint (tanpa ganti driver).
    if sys.platform == "win32":
        try:
            from . import win_transport

            for path in win_transport.list_usb_printers():
                out["usbprint"].append(
                    {
                        "path": path,
                        "epson": win_transport.is_epson(path),
                        "label": win_transport.describe(path),
                    }
                )
        except Exception as e:  # noqa: BLE001
            out["usbprint_error"] = str(e)

    try:
        import usb.backend.libusb1 as lb

        out["libusb_backend"] = lb.get_backend() is not None
    except Exception as e:  # noqa: BLE001
        out["error"] = f"backend: {e}"
        return out
    try:
        import usb.core
        import usb.util

        devs = list(usb.core.find(find_all=True, idVendor=0x04B8))
    except Exception as e:  # noqa: BLE001
        out["error"] = f"find: {e}"
        return out
    for d in devs:
        info = {
            "bus": getattr(d, "bus", None),
            "address": getattr(d, "address", None),
            "idProduct": f"0x{d.idProduct:04X}",
            "product": None,
            "openable": False,
            "open_error": None,
            "interfaces": [],
        }
        try:
            info["product"] = usb.util.get_string(d, d.iProduct)
        except Exception:
            pass
        try:
            d.set_configuration()
            info["openable"] = True
        except Exception as e:  # noqa: BLE001
            info["open_error"] = str(e)
        for cfg in d:
            for iface in cfg:
                eps = [
                    {
                        "addr": f"0x{ep.bEndpointAddress:02X}",
                        "type": ep.bmAttributes & 0x03,
                        "max": ep.wMaxPacketSize,
                    }
                    for ep in iface
                ]
                info["interfaces"].append(
                    {
                        "number": iface.bInterfaceNumber,
                        "class": f"0x{iface.bInterfaceClass:02X}",
                        "subclass": iface.bInterfaceSubClass,
                        "protocol": iface.bInterfaceProtocol,
                        "endpoints": eps,
                    }
                )
        out["devices"].append(info)
    return out


class Printer:
    """Pembungkus satu device dengan operasi yang aman."""

    def __init__(self, device):
        self.device = device
        self._epson = None

    # ------------------------------------------------------------------ info
    @property
    def epson(self):
        if self._epson is None:
            self._epson = self.device.epson
        return self._epson

    @property
    def info(self):
        d = self.device

        def safe(fn, default=None):
            try:
                return fn()
            except Exception:
                return default

        product = None
        usb_dev = getattr(getattr(d, "io", None), "dev", None)
        if usb_dev is not None:
            try:
                import usb.util

                product = usb.util.get_string(usb_dev, usb_dev.iProduct)
            except Exception:
                product = None

        brand = safe(lambda: d.brand) or "EPSON"
        model = safe(lambda: d.model)
        serial = safe(lambda: d.serial_number)
        name = product or safe(lambda: str(d.name)) or "EPSON printer"
        if brand and not str(name).lower().startswith(str(brand).lower()):
            name = f"{brand} {name}"
        return {
            "name": name,
            "brand": brand,
            "model": model,
            "serial": serial,
            "transport": str(getattr(d, "io", getattr(d, "ip", ""))),
        }

    @property
    def label(self) -> str:
        i = self.info
        bits = [i["name"]]
        if i["serial"]:
            bits.append(f"SN:{i['serial']}")
        if i["transport"]:
            bits.append(f"[{i['transport']}]")
        return "  ".join(bits)

    def configure(self, model: str | bool | None = None) -> str | None:
        """Pilih model manual / autodetect."""
        ep = self.epson
        if model is None or model is True:
            ep.configure(True)
        elif model is False or model == "":
            ep.configure(False)
        else:
            ep.configure(str(model))
        return ep.spec.model

    @property
    def model(self) -> str | None:
        return self.epson.spec.model or self.epson.detected_model

    @property
    def detected_model(self) -> str | None:
        try:
            return self.epson.detected_model
        except Exception:
            return None

    # -------------------------------------------------------------- counters
    def _waste_groups(self):
        """Kelompok alamat waste/platen counter dari spesifikasi model."""
        spec = self.epson.spec
        groups = []
        for m in spec.mem:
            desc = str(m.get("desc", ""))
            if not re.search(r"waste|platen", desc, re.I):
                continue
            addr = [int(a) for a in m.get("addr", [])]
            if not addr:
                continue
            reset = m.get("reset") or m.get("min") or [0] * len(addr)
            reset = [int(x) for x in reset]
            if len(reset) < len(addr):
                reset = reset + [0] * (len(addr) - len(reset))
            groups.append((desc, addr, reset[: len(addr)]))
        return groups

    def _waste_addresses(self) -> list[int]:
        seen: list[int] = []
        for _, addr, _ in self._waste_groups():
            for a in addr:
                if a not in seen:
                    seen.append(a)
        return seen

    def read_counters(self) -> list[CounterRow]:
        groups = self._waste_groups()
        if not groups:
            raise EngineError(
                "Model belum dikenali atau tidak punya data waste counter. "
                "Pilih model secara manual dengan --model <MODEL>."
            )
        addresses = self._waste_addresses()
        values = dict(self.epson.read_eeprom(*addresses))
        rows: list[CounterRow] = []
        for desc, addr, reset in groups:
            for a, t in zip(addr, reset):
                rows.append(CounterRow(desc, a, values.get(a), t))
        return rows

    def plan(self) -> ResetPlan:
        rows = self.read_counters()
        ep = self.epson
        return ResetPlan(
            model=ep.spec.model,
            detected_model=self.detected_model,
            serial=self.device.serial_number,
            rows=rows,
        )

    def status_raw(self) -> bytes | None:
        try:
            return self.epson.do_status()
        except Exception:
            return None

    # ----------------------------------------------------------------- backup
    def backup(self, out_dir: Path | str | None = None,
               addresses: list[int] | None = None) -> Path:
        if addresses is None:
            addresses = self._waste_addresses()
        if not addresses:
            raise EngineError("Tidak ada alamat waste counter untuk di-backup.")
        pairs = self.epson.read_eeprom(*addresses)
        ep = self.epson
        data = {
            "format": "epsonresetpro-backup-v1",
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "model": ep.spec.model,
            "detected_model": self.detected_model,
            "serial": self.device.serial_number,
            "eeprom": {f"{a:04X}": v for a, v in pairs},
        }
        out = Path(out_dir) if out_dir else DEFAULT_BACKUP_DIR
        try:
            out.mkdir(parents=True, exist_ok=True)
        except OSError:
            out = _fallback_backup_dir()
            out.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"[^A-Za-z0-9._-]+", "_", str(ep.spec.model or "unknown"))
        base = f"backup_{safe}_{time.strftime('%Y%m%d_%H%M%S')}"
        fn = out / f"{base}.json"
        n = 1
        while fn.exists():  # jangan timpa backup dari detik yang sama
            fn = out / f"{base}_{n}.json"
            n += 1
        fn.write_text(json.dumps(data, indent=2), encoding="utf-8")
        return fn

    # ------------------------------------------------------------------ reset
    def reset(self, dry_run: bool = False,
              backup_dir: Path | str | None = None) -> dict:
        plan = self.plan()
        result = {
            "model": plan.model,
            "detected_model": plan.detected_model,
            "serial": plan.serial,
            "rows": plan.rows,
            "writes": plan.writes,
            "unreadable": [r.address for r in plan.unreadable],
            "backup": None,
            "ok": None,
            "verified": None,
            "dry_run": dry_run,
        }
        if dry_run:
            return result
        if not plan.writes:
            if plan.unreadable:
                # Semua/kolom sisa tidak terbaca: jangan klaim sukses.
                raise EngineError(
                    "Tidak ada counter yang bisa dibaca dengan aman "
                    f"(gagal: {', '.join('0x%04X' % r.address for r in plan.unreadable)}).\n"
                    "Tidak ada yang ditulis. Jalankan 'doctor' dan ulangi.")
            result["ok"] = True
            result["verified"] = True
            return result

        result["backup"] = str(self.backup(backup_dir))
        writes = plan.writes
        # write_eeprom mengembalikan None bila atomic membatalkan tulis
        # (nilai lama tidak terbaca) — jangan diubah jadi False agar
        # pengguna bisa dibedakan "dibatalkan" vs "tulis gagal".
        ok = self.epson.write_eeprom(*writes, atomic=True)
        result["ok"] = ok
        if ok is None:
            result["verified"] = None
        else:
            after = dict(self.epson.read_eeprom(*[a for a, _ in writes]))
            result["verified"] = all(after.get(a) == v for a, v in writes)
        return result

    def write_selftest(self, address: int | None = None) -> dict:
        """Uji jalur tulis dengan menulis kembali nilai yang SUDAH ada.

        Tidak mengubah isi counter; hanya membuktikan bahwa perintah tulis
        diterima printer dan bisa diverifikasi. Tetap merupakan operasi tulis
        EEPROM, jadi panggil hanya dengan persetujuan pengguna.
        """
        rows = self.read_counters()
        candidates = [r for r in rows if r.current is not None]
        if not candidates:
            raise EngineError("Tidak ada counter yang bisa dibaca untuk uji tulis.")
        if address is None:
            row = candidates[0]
        else:
            row = next((r for r in candidates if r.address == address), None)
            if row is None:
                raise EngineError(
                    f"Alamat 0x{address:04X} bukan waste counter yang terbaca.")
        ok = self.epson.write_eeprom((row.address, row.current), atomic=True)
        after = dict(self.epson.read_eeprom(row.address))
        return {
            "address": row.address,
            "value": row.current,
            "ok": bool(ok),
            "verified": after.get(row.address) == row.current,
        }

    # ---------------------------------------------------------------- restore
    def restore(self, backup_file: Path | str, full: bool = False,
                dry_run: bool = False) -> dict:
        path = Path(backup_file)
        try:
            data = read_backup_json(path)
        except EngineError:
            raise
        except Exception as e:
            raise EngineError(f"Gagal membaca file backup: {e}") from e
        if data.get("format") != "epsonresetpro-backup-v1":
            raise EngineError("File backup tidak dikenali (format tidak cocok).")

        # Backup dari model lain TIDAK boleh dipaksakan: alamat EEPROM tiap
        # model berbeda, menulisnya bisa merusak konfigurasi printer.
        bak_model = str(data.get("model") or "")
        cur_model = str(self.model or "")
        if bak_model and cur_model and bak_model.lower() != cur_model.lower():
            raise EngineError(
                f"Backup ini untuk model '{bak_model}', sedangkan printer "
                f"terdeteksi '{cur_model}'.\n"
                "Menulisnya bisa merusak EEPROM. Jika ini memang printer yang "
                "sama, paksa modelnya dulu (--model) agar nama cocok.")

        allowed = None
        if not full:
            allowed = set(self._waste_addresses())
            if not allowed:
                raise EngineError(
                    "Model belum dikenali atau tidak punya data waste counter, "
                    "jadi alamat yang aman untuk dipulihkan tidak diketahui.\n"
                    "Gunakan --model <MODEL> (lihat list-models), atau --full "
                    "jika Anda yakin backup ini untuk printer ini.")

        current = dict(self.epson.read_eeprom(*self._waste_addresses())) if not full else {}
        lo = int(getattr(self.epson.spec, "mem_low", 0) or 0)
        hi = int(getattr(self.epson.spec, "mem_high", 0xFFFF) or 0xFFFF)
        pairs: list[tuple[int, int]] = []
        skipped_range: list[str] = []
        for k, v in data.get("eeprom", {}).items():
            if v is None:
                continue
            try:
                a = int(k, 16)
            except (TypeError, ValueError) as e:
                raise EngineError(f"Alamat backup tidak valid: {k!r}") from e
            if not (0 <= a <= 0xFFFF) or not (0 <= int(v) <= 0xFF):
                raise EngineError(
                    f"Nilai backup diluar rentang wajar: {k}={v}")
            if allowed is not None and a not in allowed:
                continue
            if a < lo or a > hi:
                # Di luar jendela memori model ini: jangan pernah ditulis.
                skipped_range.append(f"{k}={v}")
                continue
            if a in current and current[a] == v:
                continue
            pairs.append((a, int(v)))

        extra = (f"\n{len(skipped_range)} alamat di luar jendela memori model "
                 f"ini diabaikan: {', '.join(skipped_range[:8])}"
                 + ("..." if len(skipped_range) > 8 else "")
                 if skipped_range else "")

        if not pairs:
            return {"ok": True, "restored": 0, "verified": True,
                    "pairs": [], "dry_run": dry_run,
                    "note": "Tidak ada perubahan yang perlu dipulihkan." + extra}

        if dry_run:
            return {"ok": None, "restored": 0, "verified": None,
                    "pairs": pairs, "dry_run": True,
                    "note": "DRY-RUN: tidak ada yang ditulis ke printer." + extra}

        ok = self.epson.write_eeprom(*pairs, atomic=True)
        if ok is None:
            return {"ok": None, "restored": 0, "verified": None,
                    "pairs": pairs, "dry_run": False,
                    "note": "DIBATALKAN: nilai lama tidak terbaca, "
                            "tidak ada yang ditulis." + extra}
        after = dict(self.epson.read_eeprom(*[a for a, _ in pairs]))
        return {
            "ok": bool(ok),
            "restored": len(pairs),
            "verified": all(after.get(a) == v for a, v in pairs),
            "pairs": pairs,
            "dry_run": False,
            "note": extra or None,
        }
