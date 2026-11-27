#!/usr/bin/env python3
"""Aether MD Forge desktop app (pywebview, no Chrome). Author: Eloquent."""
from __future__ import annotations

import ctypes
import msvcrt
import os
import sys
import tempfile
import threading
import time
from ctypes import wintypes
from pathlib import Path

import webview

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from engine import intake, normalizer, spell_engine  # noqa: E402

TITLE = "Aether MD Forge"
APP_ID = "Eloquent.AetherMDForge"
ICON = ROOT / "ui" / "assets" / "aether-forge-icon.ico"
EXE = ROOT / "AetherMDForge.exe"
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_u32 = ctypes.WinDLL("user32", use_last_error=True)
_shell32 = ctypes.WinDLL("shell32", use_last_error=True)
_ole32 = ctypes.WinDLL("ole32", use_last_error=True)

_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

_k32.GlobalAlloc.restype = wintypes.HGLOBAL
_k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
_k32.GlobalLock.restype = ctypes.c_void_p
_k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
_k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
_k32.GlobalSize.restype = ctypes.c_size_t
_k32.GlobalSize.argtypes = [wintypes.HGLOBAL]
_k32.GlobalFree.argtypes = [wintypes.HGLOBAL]
_u32.OpenClipboard.argtypes = [wintypes.HWND]
_u32.OpenClipboard.restype = wintypes.BOOL
_u32.EmptyClipboard.restype = wintypes.BOOL
_u32.CloseClipboard.restype = wintypes.BOOL
_u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
_u32.SetClipboardData.restype = wintypes.HANDLE
_u32.GetClipboardData.argtypes = [wintypes.UINT]
_u32.GetClipboardData.restype = wintypes.HANDLE
_u32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
_u32.IsClipboardFormatAvailable.restype = wintypes.BOOL
_u32.CountClipboardFormats.restype = ctypes.c_int
_u32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
_u32.EnumWindows.restype = wintypes.BOOL
_u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
_u32.GetWindowThreadProcessId.restype = wintypes.DWORD
_u32.IsWindowVisible.argtypes = [wintypes.HWND]
_u32.IsWindowVisible.restype = wintypes.BOOL
_u32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
_u32.GetWindowTextW.restype = ctypes.c_int
_u32.LoadImageW.argtypes = [wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT]
_u32.LoadImageW.restype = wintypes.HANDLE
_u32.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
_u32.SendMessageW.restype = ctypes.c_ssize_t
_u32.GetSystemMetrics.argtypes = [ctypes.c_int]
_u32.GetSystemMetrics.restype = ctypes.c_int
_set_class_long_ptr = getattr(_u32, "SetClassLongPtrW", _u32.SetClassLongW)
_set_class_long_ptr.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
_set_class_long_ptr.restype = ctypes.c_size_t
_shell32.SetCurrentProcessExplicitAppUserModelID.argtypes = [wintypes.LPCWSTR]
_shell32.SetCurrentProcessExplicitAppUserModelID.restype = ctypes.c_long
_shell32.SHGetPropertyStoreForWindow.argtypes = [wintypes.HWND, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_shell32.SHGetPropertyStoreForWindow.restype = ctypes.c_long
_ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, wintypes.DWORD]
_ole32.CoInitializeEx.restype = ctypes.c_long
_ole32.CoUninitialize.argtypes = []
_ole32.CoUninitialize.restype = None

_lock_handles: list = []
_icon_handles: list = []


class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", _GUID), ("pid", wintypes.DWORD)]


class _PROPVARIANT(ctypes.Structure):
    _fields_ = [
        ("vt", wintypes.WORD),
        ("wReserved1", wintypes.WORD),
        ("wReserved2", wintypes.WORD),
        ("wReserved3", wintypes.WORD),
        ("pwszVal", wintypes.LPWSTR),
        ("_pad", ctypes.c_uint64),
    ]


_IID_IPROPERTYSTORE = _GUID(0x886D8EEB, 0x8CF2, 0x4446, (ctypes.c_ubyte * 8)(0x8D, 0x02, 0xCD, 0xBA, 0x1D, 0xBD, 0xCF, 0x99))
_FMTID_APPUSERMODEL = _GUID(0x9F4C2855, 0x9F79, 0x4B39, (ctypes.c_ubyte * 8)(0xA8, 0xD0, 0xE1, 0xD4, 0x2D, 0xE1, 0xD5, 0xF3))


def _open_clipboard() -> bool:
    for _ in range(10):
        if _u32.OpenClipboard(None):
            return True
        time.sleep(0.015)
    return False


def _win_clipboard_set(text: str) -> bool:
    data = (text + "\0").encode("utf-16le")
    handle = _k32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        return False
    ptr = _k32.GlobalLock(handle)
    if not ptr:
        _k32.GlobalFree(handle)
        return False
    ctypes.memmove(ptr, data, len(data))
    _k32.GlobalUnlock(handle)
    if not _open_clipboard():
        _k32.GlobalFree(handle)
        return False
    try:
        _u32.EmptyClipboard()
        if _u32.SetClipboardData(CF_UNICODETEXT, handle):
            return True  # the clipboard now owns the memory
        _k32.GlobalFree(handle)
        return False
    finally:
        _u32.CloseClipboard()


def _win_clipboard_get_info() -> dict:
    if not _open_clipboard():
        return {"ok": False, "text": "", "reason": "locked"}
    try:
        if not _u32.IsClipboardFormatAvailable(CF_UNICODETEXT):
            if _u32.CountClipboardFormats() == 0:
                return {"ok": True, "text": "", "reason": "empty"}
            return {"ok": False, "text": "", "reason": "non-text"}
        handle = _u32.GetClipboardData(CF_UNICODETEXT)
        ptr = _k32.GlobalLock(handle) if handle else None
        if not ptr:
            return {"ok": False, "text": "", "reason": "locked"}
        try:
            text = ctypes.wstring_at(ptr, _k32.GlobalSize(handle) // 2).split("\0", 1)[0]
        finally:
            _k32.GlobalUnlock(handle)
        return {"ok": True, "text": text, "reason": "" if text else "empty"}
    finally:
        _u32.CloseClipboard()


def _set_app_user_model_id() -> int:
    try:
        return int(_shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID))
    except Exception:
        return -1


def _set_window_relaunch_props(hwnd: int) -> bool:
    if not hwnd:
        return False
    hr_co = _ole32.CoInitializeEx(None, 0x2)
    need_uninit = hr_co in (0, 1)
    store_ptr = ctypes.c_void_p()
    try:
        hr = _shell32.SHGetPropertyStoreForWindow(hwnd, ctypes.byref(_IID_IPROPERTYSTORE), ctypes.byref(store_ptr))
        if hr != 0 or not store_ptr.value:
            return False
        vtbl = ctypes.cast(ctypes.cast(store_ptr, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        release_fn = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(vtbl[2])
        set_value_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_PROPERTYKEY), ctypes.POINTER(_PROPVARIANT))(vtbl[6])
        commit_fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(vtbl[7])
        try:
            relaunch_cmd = f'"{EXE}"' if EXE.is_file() else f'"{sys.executable}" -B "{ROOT / "app.py"}"'
            entries = (
                (5, APP_ID),
                (2, relaunch_cmd),
                (3, f"{ICON},0"),
                (4, TITLE),
            )
            keep_alive = []
            for pid, val in entries:
                key = _PROPERTYKEY(_FMTID_APPUSERMODEL, pid)
                pv = _PROPVARIANT()
                pv.vt = 31  # VT_LPWSTR
                pv.pwszVal = val
                keep_alive.append((key, pv))
                if set_value_fn(store_ptr, ctypes.byref(key), ctypes.byref(pv)) != 0:
                    return False
            return commit_fn(store_ptr) == 0
        finally:
            release_fn(store_ptr)
    except Exception:
        return False
    finally:
        if need_uninit:
            _ole32.CoUninitialize()


def _find_hwnd() -> int:
    found: list = []
    pid = os.getpid()

    def cb(hwnd, _lp):
        owner = wintypes.DWORD()
        _u32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and _u32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            _u32.GetWindowTextW(hwnd, buf, 256)
            if buf.value.startswith(TITLE):
                found.append(hwnd)
                return False
        return True

    _u32.EnumWindows(_WNDENUMPROC(cb), 0)
    return found[0] if found else 0


def _set_window_icon() -> dict:
    """Best-effort taskbar/title icon and relaunch identity; never blocks startup."""
    res = {"ok": False, "hwnd": 0, "h_big": 0, "h_small": 0, "relaunch": False}
    try:
        if not ICON.is_file():
            return res
        hwnd = 0
        for _ in range(25):
            hwnd = _find_hwnd()
            if hwnd:
                break
            time.sleep(0.2)
        res["hwnd"] = int(hwnd)
        if not hwnd:
            return res
        big_sz = _u32.GetSystemMetrics(11) or 48
        small_sz = _u32.GetSystemMetrics(49) or 16
        h_big = _u32.LoadImageW(None, str(ICON), 1, big_sz, big_sz, 0x10)
        h_small = _u32.LoadImageW(None, str(ICON), 1, small_sz, small_sz, 0x10)
        if h_big:
            _icon_handles.append(h_big)
            res["h_big"] = int(h_big)
            _u32.SendMessageW(hwnd, 0x0080, 1, int(h_big))
            _set_class_long_ptr(hwnd, -14, int(h_big))
        if h_small:
            _icon_handles.append(h_small)
            res["h_small"] = int(h_small)
            _u32.SendMessageW(hwnd, 0x0080, 0, int(h_small))
            _set_class_long_ptr(hwnd, -34, int(h_small))
        res["relaunch"] = _set_window_relaunch_props(hwnd)
        res["ok"] = bool(res["h_big"] and res["h_small"] and res["relaunch"])
        return res
    except Exception:
        return res


def _storage_path() -> str:
    """Primary WebView2 profile when free; a per-PID profile when another Forge window already holds it."""
    base = Path(tempfile.gettempdir())
    try:
        fh = open(base / "aether_md_forge_wv.lock", "a+b")
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        _lock_handles.append(fh)
        return str(base / "aether_md_forge_wv")
    except OSError:
        return str(base / f"aether_md_forge_wv_{os.getpid()}")


class ForgeAPI:
    def __init__(self) -> None:
        self._window = None

    def process_batch(self, files, preset="ai-intake", lod="full", scrub=True, spell_mode="review",
                      max_files=10, normalize_punctuation=True):
        try:
            max_files = max(1, min(25, int(max_files)))
            return normalizer.forge(files, preset, lod, bool(scrub), spell_mode, max_files, bool(normalize_punctuation))
        except (intake.IntakeError, ValueError, OSError) as e:
            return {"error": str(e)}

    def analyze_markdown(self, text, spell_mode="review"):
        try:
            return normalizer.analyze_markdown(str(text), spell_mode)
        except ValueError as e:
            return {"error": str(e)}

    def _save_dialog(self, name, types):
        res = self._window.create_file_dialog(webview.SAVE_DIALOG, save_filename=name, file_types=types)
        if not res:
            return None
        return Path(res if isinstance(res, str) else res[0])

    def save_markdown(self, text):
        p = self._save_dialog("aether-intake.md", ("Markdown (*.md)",))
        if p:
            p.write_text(text, encoding="utf-8")
        return str(p) if p else None

    def export_offline_html(self, markdown, font="system", theme="dark"):
        p = self._save_dialog("aether-intake.html", ("HTML (*.html)",))
        if p:
            p.write_text(normalizer.export_offline_html({"markdown": markdown}, font, theme), encoding="utf-8")
        return str(p) if p else None

    def export_agp_plate(self, markdown):
        p = self._save_dialog("aether-intake.agp.png", ("ROBP plate (*.agp.png)",))
        if not p:
            return {"error": "cancelled"}
        try:
            result = {"markdown": markdown, "token_estimate": max(1, len(markdown) // 4),
                      "files": [{"name": "intake.md", "kind": "text", "bytes": len(markdown.encode("utf-8")), "sha256": ""}],
                      "variables": []}
            return normalizer.export_agp_plate(result, str(p))
        except Exception as e:  # surfaced to the UI
            return {"error": str(e)}

    def add_lexicon_word(self, word):
        try:
            spell_engine.add_to_lexicon(word)
            return True
        except ValueError:
            return False

    def get_lexicon(self):
        return spell_engine.get_lexicon()

    def clear_lexicon(self):
        spell_engine.clear_lexicon()
        return True

    def copy_text(self, text):
        return _win_clipboard_set(str(text))

    def read_clipboard(self):
        return _win_clipboard_get_info()["text"]

    def read_clipboard_info(self):
        return _win_clipboard_get_info()

    def spell_check_markdown(self, text, mode="review"):
        try:
            return spell_engine.spell_check_markdown(text, mode)
        except ValueError as e:
            return {"error": str(e)}

    def get_prefs(self):
        return spell_engine.load_prefs()

    def save_prefs(self, updates):
        return spell_engine.save_prefs(updates)

    def reset_prefs(self):
        return spell_engine.reset_prefs()


def main() -> None:
    _set_app_user_model_id()
    api = ForgeAPI()
    api._window = webview.create_window(TITLE, str(ROOT / "ui" / "index.html"), js_api=api,
                                        width=1400, height=880, min_size=(1024, 680), background_color="#0C0E12")
    threading.Thread(target=_set_window_icon, daemon=True).start()
    webview.start(private_mode=False, storage_path=_storage_path())


if __name__ == "__main__":
    main()
