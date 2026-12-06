"""CLI EpsonResetPro: baca, backup, dry-run, reset, restore."""

from __future__ import annotations

import argparse
import os
import sys

from . import engine


WARN_BANNER = """\
==========================================================================
  PERINGATAN KESELAMATAN
  Counter ini menjaga spons penyerap tinta buangan. Reset counter TIDAK
  mengosongkan spons. Jika spons sudah jenuh, tinta bisa meluap/bocor.
  Ganti atau bersihkan waste pad (atau pasang tangki buangan) SEBELUM reset.
  Gunakan hanya untuk printer milik Anda. Bisa menghanguskan garansi.
==========================================================================
"""


def _print_models(models: list[str]) -> None:
    if not models:
        print("Tidak ada model yang cocok.")
        return
    print(f"{len(models)} model:")
    for i in range(0, len(models), 6):
        print("  " + "  ".join(f"{m:<10}" for m in models[i:i + 6]))


def _discover_or_die() -> list:
    devices = engine.discover()
    if not devices:
        raise engine.EngineError(
            "Tidak ada printer Epson terdeteksi lewat USB.\n"
            "  - Pastikan printer menyala dan kabel USB tersambung.\n"
            "  - Pastikan driver libusb/WinUSB terpasang (lihat README, bagian Zadig).\n"
            "  - Tutup aplikasi lain yang sedang memakai printer (Epson Status Monitor, dll)."
        )
    return devices


def _pick_device(devices: list, index: int | None):
    if index is None:
        if len(devices) > 1:
            print("Beberapa printer terdeteksi:")
            for i, d in enumerate(devices):
                print(f"  [{i}] {d}")
            raise engine.EngineError(
                "Pilih salah satu dengan --device <nomor>.")
        return devices[0]
    if index < 0 or index >= len(devices):
        raise engine.EngineError(
            f"--device {index} di luar jangkauan (0..{len(devices) - 1}).")
    return devices[index]


def _open(args) -> engine.Printer:
    devices = _discover_or_die()
    device = _pick_device(devices, getattr(args, "device", None))
    printer = engine.Printer(device)
    model = getattr(args, "model", None)
    if model:
        resolved = printer.configure(model)
        if not resolved:
            raise engine.EngineError(f"Model '{model}' tidak ada di database.")
        print(f"Model dipaksa: {resolved}")
    else:
        try:
            printer.configure(True)
        except Exception as e:
            raise engine.EngineError(
                f"Autodetect model gagal: {e}\n"
                "Gunakan --model <MODEL> (lihat: list-models).") from e
        if not printer.model:
            raise engine.EngineError(
                "Model tidak terdeteksi otomatis.\n"
                "  - Jika 'scan' melihat printer tetapi gagal membaca model, "
                "interface USB kemungkinan masih dipegang driver Windows.\n"
                "    Jalankan 'doctor' dan lihat README bagian 'Driver USB' "
                "(Zadig), atau jalankan di Linux/VM.\n"
                "  - Atau paksa model dengan --model <MODEL> (lihat list-models).")
        print(f"Model terdeteksi: {printer.model}")

    # Uji koneksi ringan (read-only) agar error driver muncul sebagai pesan jelas.
    try:
        printer.epson.read_eeprom(printer.epson.spec.mem_low)
    except Exception as e:  # noqa: BLE001
        raise engine.EngineError(
            "Printer terdeteksi tetapi tidak bisa diakses (kemungkinan driver USB).\n"
            f"  Detail: {e}\n"
            "  Jalankan 'doctor'. Lihat README bagian 'Driver USB' (Zadig), "
            "atau jalankan di Linux/VM."
        ) from e
    return printer


def _print_plan(plan: engine.ResetPlan) -> None:
    print()
    print(f"Printer : {plan.model or plan.detected_model or '?'}"
          f"  (terdeteksi: {plan.detected_model or '?'})"
          + (f"  SN:{plan.serial}" if plan.serial else ""))
    print(f"{'Deskripsi':<28} {'Alamat':>7} {'Sekarang':>9} {'Target':>7}")
    print("-" * 56)
    for r in plan.rows:
        cur = "-" if r.current is None else str(r.current)
        mark = "" if r.current is None or r.current == r.target else "  <-- ubah"
        print(f"{r.desc[:28]:<28} 0x{r.address:04X} {cur:>9} {r.target:>7}{mark}")
    print("-" * 56)
    n = len(plan.writes)
    print(f"{n} alamat berbeda dari target"
          + ("" if n else " (tidak perlu ditulis)"))
    if plan.unreadable:
        addrs = ", ".join(f"0x{r.address:04X}" for r in plan.unreadable)
        print(f"PERINGATAN: {len(plan.unreadable)} counter tidak terbaca "
              f"({addrs}) — tidak akan ditulis.")


def _confirm_or_abort() -> None:
    print(WARN_BANNER)
    try:
        answer = input('Ketik "RESET" untuk melanjutkan, atau Enter untuk batal: ')
    except EOFError:
        answer = ""
    if answer.strip() != "RESET":
        print("Dibatalkan. Tidak ada yang ditulis.")
        raise SystemExit(2)


# ------------------------------------------------------------------ commands
def cmd_list_models(args) -> int:
    _print_models(engine.search_models(args.pattern or ""))
    return 0


def cmd_scan(args) -> int:
    devices = engine.discover()
    if not devices:
        print("Tidak ada printer Epson terdeteksi lewat USB.")
        return 1
    for i, d in enumerate(devices):
        try:
            p = engine.Printer(d)
            p.configure(True)
            print(f"[{i}] {p.label}  -> model: {p.model or '?'}")
        except Exception as e:
            print(f"[{i}] {d}  (gagal membaca model: {e})")
    return 0


def cmd_doctor(args) -> int:
    info = engine.diagnose()
    print("Diagnostik USB EpsonResetPro")
    print(f"  platform       : {info.get('platform') or sys.platform}")

    usbprint = info.get("usbprint") or []
    print(f"  usbprint Epson : {len(usbprint)}")
    for d in usbprint:
        print(f"  - {d['label']}")
        print(f"      {d['path']}")
    if info.get("usbprint_error"):
        print(f"      error: {info['usbprint_error']}")

    print(f"  libusb backend : "
          f"{'OK' if info['libusb_backend'] else 'TIDAK ADA'}")
    if info.get("error"):
        print(f"      error: {info['error']}")
    devs = info.get("devices") or []
    print(f"  perangkat libusb (VID 04B8): {len(devs)}")
    for d in devs:
        print(f"  - bus {d['bus']} addr {d['address']} idProduct "
              f"{d['idProduct']} {d['product'] or ''}")
        print(f"      bisa dibuka libusb: "
              f"{'YA' if d.get('openable') else 'TIDAK'}"
              + (f"  ({d['open_error']})" if d.get("open_error") else ""))
        for i in d["interfaces"]:
            eps = ", ".join(
                f"{e['addr']}(type={e['type']},max={e['max']})"
                for e in i["endpoints"])
            print(f"      iface {i['number']} class={i['class']}"
                  f" sub={i['subclass']} proto={i['protocol']} eps=[{eps}]")

    print()
    if usbprint:
        print("  -> OK: printer Epson bisa diakses lewat driver Epson bawaan "
              "(usbprint).")
        print("     Tidak perlu Zadig/WinUSB. Jalankan: scan, lalu status.")
    elif sys.platform == "win32":
        print("  -> Tidak ada antarmuka usbprint Epson. Cek kabel/daya dan "
              "pastikan driver Epson terpasang.")
        if devs and not any(d.get("openable") for d in devs):
            print("     Alternatif: pasang WinUSB lewat Zadig (README) atau "
                  "jalankan di Linux/VM.")
    elif not devs:
        print("  -> Printer tidak terlihat. Cek kabel/daya.")
    return 0


def cmd_status(args) -> int:
    printer = _open(args)
    plan = printer.plan()
    _print_plan(plan)
    return 0


def cmd_backup(args) -> int:
    printer = _open(args)
    path = printer.backup(args.out)
    print(f"Backup disimpan: {path}")
    return 0


def cmd_reset(args) -> int:
    printer = _open(args)
    plan = printer.plan()
    _print_plan(plan)

    if args.dry_run:
        print("\nDRY-RUN: tidak ada yang ditulis ke printer.")
        return 0

    if not plan.needs_write:
        if plan.unreadable:
            print("\nTidak ada counter yang bisa dibaca dengan aman. "
                  "Tidak ada yang ditulis. Jalankan 'doctor' lalu ulangi.")
            return 1
        print("\nSemua counter sudah pada nilai target. Tidak perlu reset.")
        return 0

    if plan.unreadable:
        addrs = ", ".join(f"0x{r.address:04X}" for r in plan.unreadable)
        print(f"\nPERINGATAN: counter berikut tidak terbaca dan akan "
              f"DIlewati: {addrs}")
        print("Jalankan 'doctor' bila ini berulang.")

    print(f"\nAkan menulis {len(plan.writes)} alamat (backup dibuat otomatis).")
    if not args.yes:
        _confirm_or_abort()

    print("\nMenulis...")
    result = printer.reset(dry_run=False, backup_dir=args.out)
    print(f"Backup     : {result['backup']}")
    print(f"Tulis OK   : {result['ok']}")
    print(f"Verifikasi : {result['verified']}")
    if result["ok"] is None:
        print("\nDIBATALKAN: nilai lama tidak terbaca, tidak ada yang ditulis.")
        print("Coba lagi; jika berulang, jalankan 'doctor'.")
        return 1
    if not (result["ok"] and result["verified"]):
        print("\nGAGAL atau verifikasi tidak cocok. Jangan matikan printer; "
              "coba pulihkan dari backup dengan perintah 'restore'.")
        return 1

    print("\nBerhasil. Matikan printer, tunggu ~10 detik, lalu nyalakan lagi.")
    return 0


def cmd_restore(args) -> int:
    printer = _open(args)
    # Analisis dulu (read-only) supaya pengguna melihat alamat yang akan
    # ditulis SEBELUM mengetik konfirmasi.
    preview = printer.restore(args.file, full=args.full, dry_run=True)
    pairs = preview.get("pairs") or []
    if not pairs:
        if preview.get("note"):
            print(preview["note"])
        print("Tidak ada alamat yang perlu dipulihkan.")
        return 0
    print("Alamat yang akan dipulihkan:")
    for a, v in pairs:
        print(f"  0x{a:04X} -> {v}")

    if args.dry_run:
        print("\nDRY-RUN: tidak ada yang ditulis ke printer.")
        return 0

    if not args.yes:
        print(WARN_BANNER)
        try:
            answer = input(
                f'Ketik "RESTORE" untuk memulihkan {len(pairs)} alamat, '
                "atau Enter untuk batal: ")
        except EOFError:
            answer = ""
        if answer.strip() != "RESTORE":
            print("Dibatalkan.")
            return 2

    result = printer.restore(args.file, full=args.full)
    print(f"Dipulihkan : {result.get('restored')} alamat")
    print(f"Tulis OK   : {result.get('ok')}")
    print(f"Verifikasi : {result.get('verified')}")
    if result.get("ok") is None:
        print("\nDIBATALKAN: nilai lama tidak terbaca, tidak ada yang ditulis.")
        return 1
    return 0 if result.get("ok") and result.get("verified") else 1


def cmd_selftest(args) -> int:
    printer = _open(args)
    plan = printer.plan()
    _print_plan(plan)
    if not args.yes:
        print(WARN_BANNER)
        try:
            answer = input(
                'Uji tulis akan menulis kembali nilai yang SUDAH ada '
                '(tidak mengubah counter).\n'
                'Ketik "TEST" untuk melanjutkan, atau Enter untuk batal: ')
        except EOFError:
            answer = ""
        if answer.strip() != "TEST":
            print("Dibatalkan. Tidak ada yang ditulis.")
            return 2
    result = printer.write_selftest(args.address)
    print(f"\nUji tulis 0x{result['address']:04X} = {result['value']}")
    print(f"Tulis OK   : {result['ok']}")
    print(f"Verifikasi : {result['verified']}")
    return 0 if result["ok"] and result["verified"] else 1


def cmd_gui(args) -> int:
    from .gui import main as gui_main

    return gui_main()


# ------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="epsonreset",
        description="Reset waste ink counter Epson (open-source, aman).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("list-models", help="Daftar model yang didukung")
    p.add_argument("pattern", nargs="?", help="Filter nama model")
    p.set_defaults(func=cmd_list_models)

    p = sub.add_parser("scan", help="Cari printer Epson USB")
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("doctor", help="Diagnostik USB/libusb")
    p.set_defaults(func=cmd_doctor)

    def add_common(sp):
        sp.add_argument("--model", help="Paksa model (mis. L3210)")
        sp.add_argument("--device", type=int, help="Indeks printer jika lebih dari satu")
        sp.add_argument("--out", help="Folder penyimpanan backup")

    p = sub.add_parser("status", help="Baca counter (read-only)")
    add_common(p)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("backup", help="Backup nilai counter ke JSON")
    add_common(p)
    p.set_defaults(func=cmd_backup)

    p = sub.add_parser("reset", help="Reset waste counter")
    add_common(p)
    p.add_argument("--dry-run", action="store_true", help="Tampilkan rencana saja")
    p.add_argument("--yes", action="store_true", help="Lewati konfirmasi ketik")
    p.set_defaults(func=cmd_reset)

    p = sub.add_parser("restore", help="Pulihkan dari file backup")
    p.add_argument("file", help="Path file backup JSON")
    add_common(p)
    p.add_argument("--full", action="store_true",
                   help="Pulihkan semua alamat (bukan hanya waste counter)")
    p.add_argument("--dry-run", action="store_true",
                   help="Tampilkan rencana pemulihan saja")
    p.add_argument("--yes", action="store_true", help="Lewati konfirmasi ketik")
    p.set_defaults(func=cmd_restore)

    p = sub.add_parser("selftest", help="Uji jalur tulis (tulis nilai yang sama)")
    add_common(p)
    p.add_argument("--address", type=lambda s: int(s, 0),
                   help="Alamat uji (mis. 0x34); default alamat pertama")
    p.add_argument("--yes", action="store_true", help="Lewati konfirmasi ketik")
    p.set_defaults(func=cmd_selftest)

    p = sub.add_parser("gui", help="Buka antarmuka grafis")
    p.set_defaults(func=cmd_gui)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except engine.EngineError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nDibatalkan.", file=sys.stderr)
        return 130
    except Exception as e:  # noqa: BLE001
        if os.environ.get("EPSONRESET_DEBUG"):
            raise
        print(f"ERROR tak terduga: {e}", file=sys.stderr)
        print("Jalankan dengan EPSONRESET_DEBUG=1 untuk detail.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
