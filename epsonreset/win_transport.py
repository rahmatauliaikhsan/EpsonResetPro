"""
Transport USB Windows tanpa mengganti driver.

Pendekatan ini digabungkan dari dua proyek open-source:
  * `padzero` (AGPL-3.0) — enumerasi GUID_DEVINTERFACE_USBPRINT.
  * `ez-reset` (AGPL-3.0)      — flag CreateFileW + IOCTL_USBPRINT_SOFT_RESET.
`ez-reset` sendiri mengincorporasi konstanta Win32 dari `pywinusb` (BSD).

Windows mempublikasikan setiap printer USB di bawah
GUID_DEVINTERFACE_USBPRINT. Path-nya dibuka dengan CreateFileW dan diakses
dengan ReadFile/WriteFile memakai driver Epson bawaan (usbprint.sys) —
tanpa Zadig, WinUSB, WSL, atau hak admin.

Kelas `WinUsbPrintIO` kompatibel dengan antarmuka I/O `reinkpy`
(write/read/__enter__/__exit__/info), sehingga bisa langsung dipakai oleh
engine D4 reinkpy.
"""

from __future__ import annotations

import ctypes
import os
import re
import struct
import sys
import threading
from ctypes import wintypes

setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ctypes.POINTER(wintypes.ULONG)),
    ]


# {28D78FAD-5A12-11D1-AE5B-0000F803A8C2}
GUID_DEVINTERFACE_USBPRINT = GUID(
    0x28D78FAD, 0x5A12, 0x11D1,
    (ctypes.c_ubyte * 8)(0xAE, 0x5B, 0x00, 0x00, 0xF8, 0x03, 0xA8, 0xC2),
)

DIGCF_PRESENT = 0x02
DIGCF_DEVICEINTERFACE = 0x10
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x01
FILE_SHARE_WRITE = 0x02
OPEN_EXISTING = 3
FILE_FLAG_NO_BUFFERING = 0x20000000
FILE_FLAG_WRITE_THROUGH = 0x80000000

# IOCTL_USBPRINT_SOFT_RESET: reset jalur USB printer sebelum dipakai.
IOCTL_USBPRINT_SOFT_RESET = 2228288

THREAD_TERMINATE = 0x0001
ERROR_OPERATION_ABORTED = 995

IO_TIMEOUT = 15.0
MAX_TRANSFER = 4096

# Soft reset bersifat opsional: dapat mengganggu cetakan yang sedang berjalan.
# Aktifkan hanya bila printer tidak merespons D4:
#   set EPSONRESET_USB_SOFT_RESET=1
DEFAULT_SOFT_RESET = os.environ.get(
    "EPSONRESET_USB_SOFT_RESET", "").strip().lower() in (
        "1", "true", "yes", "on")

setupapi.SetupDiGetClassDevsW.restype = wintypes.HANDLE
setupapi.SetupDiGetClassDevsW.argtypes = [
    ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(GUID), wintypes.DWORD,
    ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)]
setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    wintypes.HANDLE, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p,
    wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]

kernel32.CreateFileW.restype = wintypes.HANDLE
kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
kernel32.WriteFile.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
kernel32.ReadFile.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetCurrentThreadId.restype = wintypes.DWORD
kernel32.OpenThread.restype = wintypes.HANDLE
kernel32.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.CancelSynchronousIo.restype = wintypes.BOOL
kernel32.CancelSynchronousIo.argtypes = [wintypes.HANDLE]
kernel32.DeviceIoControl.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p]
kernel32.DeviceIoControl.restype = wintypes.BOOL


class PrinterSilent(Exception):
    """Printer berhenti menjawab dan pembacaan dibatalkan."""


EPSON_VID = "04b8"

_ID_RE = re.compile(
    r"vid_([0-9a-f]{4})&pid_([0-9a-f]{4})(?:&mi_([0-9a-f]{2}))?", re.I)


def parse_ids(path):
    m = _ID_RE.search(path)
    if not m:
        return None, None, None
    vid, pid, mi = m.groups()
    return vid.lower(), pid.lower(), (mi.lower() if mi else None)


def is_epson(path):
    return parse_ids(path)[0] == EPSON_VID


def describe(path):
    vid, pid, mi = parse_ids(path)
    if vid is None:
        return "unrecognised path"
    who = "EPSON" if vid == EPSON_VID else "VID %s" % vid.upper()
    label = "%s  PID %s" % (who, pid.upper())
    if mi is not None:
        label += "  interface %s" % mi.upper()
    return label


def list_usb_printers():
    """Kembalikan device-interface path untuk semua printer USB."""
    paths = []
    hdev = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(GUID_DEVINTERFACE_USBPRINT), None, None,
        DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if hdev == INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        idx = 0
        while True:
            iface = SP_DEVICE_INTERFACE_DATA()
            iface.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not setupapi.SetupDiEnumDeviceInterfaces(
                    hdev, None, ctypes.byref(GUID_DEVINTERFACE_USBPRINT),
                    idx, ctypes.byref(iface)):
                break

            need = wintypes.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(
                hdev, ctypes.byref(iface), None, 0, ctypes.byref(need), None)
            buf = ctypes.create_string_buffer(need.value)
            ctypes.memmove(buf, struct.pack(
                "I", 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6), 4)
            if setupapi.SetupDiGetDeviceInterfaceDetailW(
                    hdev, ctypes.byref(iface), buf, need.value,
                    ctypes.byref(need), None):
                paths.append(ctypes.wstring_at(
                    ctypes.addressof(buf) + ctypes.sizeof(wintypes.DWORD)))
            idx += 1
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(hdev)
    return paths


class UsbPrinter:
    """Handle bidirectional ke device-interface printer USB.

    Setiap read/write sinkron; usbprint.sys tidak memasang batas waktu,
    jadi panggilan dijaga timer yang memanggil CancelSynchronousIo bila
    printer berhenti menjawab.
    """

    timeout = IO_TIMEOUT

    def __init__(self, path, soft_reset=None):
        self.path = path
        self._seq = 0
        self._dead = False
        if soft_reset is None:
            soft_reset = DEFAULT_SOFT_RESET
        self.h = kernel32.CreateFileW(
            path, GENERIC_READ | GENERIC_WRITE,
            FILE_SHARE_READ | FILE_SHARE_WRITE, None,
            OPEN_EXISTING,
            FILE_FLAG_NO_BUFFERING | FILE_FLAG_WRITE_THROUGH, None)
        if self.h == INVALID_HANDLE_VALUE:
            raise ctypes.WinError(ctypes.get_last_error())
        if soft_reset:
            self._soft_reset()

    def _soft_reset(self):
        got = wintypes.DWORD(0)
        kernel32.DeviceIoControl(
            self.h, IOCTL_USBPRINT_SOFT_RESET, None, 0, None, 0,
            ctypes.byref(got), None)

    def _guarded(self, what, call):
        if self._dead:
            raise PrinterSilent(
                "Printer berhenti menjawab dan belum kembali.")

        self._seq += 1
        seq = self._seq
        fired = threading.Event()
        thread = kernel32.OpenThread(THREAD_TERMINATE, False,
                                     kernel32.GetCurrentThreadId())

        def abandon():
            if self._seq == seq and not self._dead:
                fired.set()
                kernel32.CancelSynchronousIo(thread)

        timer = threading.Timer(self.timeout, abandon)
        timer.daemon = True
        timer.start()
        try:
            ok = call()
            err = ctypes.get_last_error()
        finally:
            timer.cancel()
            if thread:
                kernel32.CloseHandle(thread)
        if ok:
            return True
        if fired.is_set() or err == ERROR_OPERATION_ABORTED:
            self._dead = True
            raise PrinterSilent(
                "Printer berhenti menjawab: tidak ada balasan untuk %s "
                "selama %d detik." % (what, self.timeout))
        raise ctypes.WinError(err)

    def write(self, data: bytes) -> int:
        wrote = wintypes.DWORD(0)
        self._guarded("write", lambda: kernel32.WriteFile(
            self.h, data, len(data), ctypes.byref(wrote), None))
        return wrote.value

    def read(self, size=MAX_TRANSFER) -> bytes:
        buf = ctypes.create_string_buffer(size)
        got = wintypes.DWORD(0)
        self._guarded("read", lambda: kernel32.ReadFile(
            self.h, buf, size, ctypes.byref(got), None))
        return buf.raw[: got.value]

    def drain(self):
        """Buang data yang tertunda tanpa memblokir lama."""
        old = self.timeout
        self.timeout = 0.5
        try:
            while True:
                try:
                    data = self.read(MAX_TRANSFER)
                except PrinterSilent:
                    self._dead = False
                    break
                if not data:
                    break
        finally:
            self.timeout = old

    def close(self):
        if self.h and self.h != INVALID_HANDLE_VALUE:
            kernel32.CloseHandle(self.h)
            self.h = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class WinUsbPrintIO:
    """Transport berbentuk reinkpy di atas USB printer interface Windows."""

    def __init__(self, path, soft_reset=None):
        self.path = path
        self.soft_reset = soft_reset
        self._dev = None
        self._nctx = 0

    @property
    def info(self):
        return {"file_path": self.path, "transport": "winusbprint"}

    def __enter__(self):
        if self._nctx == 0:
            self._dev = UsbPrinter(self.path, soft_reset=self.soft_reset)
        self._nctx += 1
        return self

    def __exit__(self, *exc):
        self._nctx -= 1
        if self._nctx == 0 and self._dev:
            self._dev.close()
            self._dev = None

    def write(self, data):
        return self._dev.write(bytes(data))

    def read(self, size=None):
        return self._dev.read(size or MAX_TRANSFER)

    def __str__(self):
        return "usbprint"

    def __repr__(self):
        return "WinUsbPrintIO(%r)" % self.path


def available() -> bool:
    return sys.platform == "win32"
