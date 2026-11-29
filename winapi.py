"""Win32 helpers (ctypes ล้วน ไม่ต้องลงไลบรารีเพิ่ม)"""
import ctypes
import ctypes.wintypes as wt
import os

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

ULONG_PTR = ctypes.c_size_t
LRESULT = ctypes.c_ssize_t

WH_KEYBOARD_LL = 13
WH_MOUSE_LL = 14
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x100, 0x101, 0x104, 0x105
WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN = 0x201, 0x204, 0x207
WM_INPUTLANGCHANGEREQUEST = 0x0050
LLKHF_INJECTED = 0x10
MAGIC = 0x4C46  # 'LF' ติดไว้กับคีย์ที่โปรแกรมส่งเอง

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x2
KEYEVENTF_UNICODE = 0x4


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wt.DWORD), ("scanCode", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


class GUITHREADINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("flags", wt.DWORD), ("hwndActive", wt.HWND),
                ("hwndFocus", wt.HWND), ("hwndCapture", wt.HWND), ("hwndMenuOwner", wt.HWND),
                ("hwndMoveSize", wt.HWND), ("hwndCaret", wt.HWND), ("rcCaret", wt.RECT)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetKeyboardLayout.argtypes = [wt.DWORD]
user32.GetKeyboardLayout.restype = wt.HKL
user32.GetKeyboardLayoutList.argtypes = [ctypes.c_int, ctypes.POINTER(wt.HKL)]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.GetKeyState.argtypes = [ctypes.c_int]
user32.GetKeyState.restype = ctypes.c_short
user32.GetGUIThreadInfo.argtypes = [wt.DWORD, ctypes.POINTER(GUITHREADINFO)]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM]
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.OpenProcess.restype = wt.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]

# --- virtual key -> ปุ่ม US (ไม่ shift) -------------------------------------
VK_TO_KEY = {0xC0: "`", 0xBD: "-", 0xBB: "=", 0xDB: "[", 0xDD: "]", 0xDC: "\\",
             0xBA: ";", 0xDE: "'", 0xBC: ",", 0xBE: ".", 0xBF: "/"}
for _c in "0123456789":
    VK_TO_KEY[ord(_c)] = _c
for _c in "abcdefghijklmnopqrstuvwxyz":
    VK_TO_KEY[ord(_c.upper())] = _c

VK_BACK, VK_TAB, VK_RETURN, VK_SPACE = 0x08, 0x09, 0x0D, 0x20
VK_SHIFTS = {0x10, 0xA0, 0xA1}
VK_CTRLS = {0x11, 0xA2, 0xA3}
VK_ALTS = {0x12, 0xA4, 0xA5}
VK_WINS = {0x5B, 0x5C}
VK_CAPITAL = 0x14

VK_NAMES = {"pause": 0x13, "space": 0x20, "enter": 0x0D, "tab": 0x09, "esc": 0x1B,
            "insert": 0x2D, "scrolllock": 0x91, "`": 0xC0, "capslock": 0x14,
            "apps": 0x5D, "menu": 0x5D, "printscreen": 0x2C}
for _i in range(1, 25):
    VK_NAMES[f"f{_i}"] = 0x6F + _i
for _c in "abcdefghijklmnopqrstuvwxyz0123456789":
    VK_NAMES[_c] = ord(_c.upper())
for _vk, _k in VK_TO_KEY.items():
    VK_NAMES.setdefault(_k, _vk)


def parse_hotkey(s):
    """'ctrl+alt+z' -> (frozenset({'ctrl','alt'}), vk)"""
    parts = [p.strip().lower() for p in s.split("+") if p.strip()]
    mods = frozenset(p for p in parts[:-1] if p in ("ctrl", "alt", "shift", "win"))
    vk = VK_NAMES.get(parts[-1])
    if vk is None:
        raise ValueError(f"ไม่รู้จักปุ่ม: {s}")
    return mods, vk


# --- keyboard layout -------------------------------------------------------
LANG_TH = 0x041E


def foreground():
    return user32.GetForegroundWindow()


def window_thread(hwnd):
    return user32.GetWindowThreadProcessId(hwnd, None)


def current_lang(hwnd=None):
    hwnd = hwnd or foreground()
    hkl = user32.GetKeyboardLayout(window_thread(hwnd)) or 0
    lid = int(hkl) & 0xFFFF
    if lid == LANG_TH:
        return "th"
    if lid & 0x3FF == 0x09:  # ภาษาอังกฤษทุกประเทศ
        return "en"
    return None  # ภาษาอื่น (ญี่ปุ่น ฯลฯ) -> ไม่ยุ่ง


def installed_layouts():
    n = user32.GetKeyboardLayoutList(0, None)
    arr = (wt.HKL * n)()
    user32.GetKeyboardLayoutList(n, arr)
    return [int(h or 0) for h in arr]


def focus_window():
    hwnd = foreground()
    gti = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if user32.GetGUIThreadInfo(window_thread(hwnd), ctypes.byref(gti)) and gti.hwndFocus:
        return gti.hwndFocus
    return hwnd


def switch_lang(lang, hwnd=None, verify=True):
    """สลับภาษาคีย์บอร์ดของหน้าต่างที่ใช้อยู่ แล้วตรวจว่าสลับจริง
    ถ้าไม่สำเร็จ (บางแอป เช่น เบราว์เซอร์/แอป UWP) และมีแค่ 2 ภาษา -> กด Win+Space ให้"""
    import time
    fg = hwnd or foreground()
    layouts = installed_layouts()
    target = None
    for hkl in layouts:
        lid = hkl & 0xFFFF
        if (lang == "th" and lid == LANG_TH) or (lang == "en" and lid & 0x3FF == 0x09):
            target = hkl
            break
    if target is None:
        return False
    for h in {fg, focus_window()}:
        user32.PostMessageW(h, WM_INPUTLANGCHANGEREQUEST, 0, target)
    if not verify:
        return True
    import threading
    threading.Thread(target=_verify_switch, args=(fg, lang, len(layouts)), daemon=True).start()
    return True


def _verify_switch(fg, lang, n_layouts):
    import time
    for _ in range(6):
        time.sleep(0.05)
        if current_lang(fg) == lang:
            return True
    if n_layouts == 2 and foreground() == fg:
        send([_key(vk=0x5B), _key(vk=0x20), _key(vk=0x20, flags=KEYEVENTF_KEYUP),
              _key(vk=0x5B, flags=KEYEVENTF_KEYUP)])
        time.sleep(0.1)
        return current_lang(fg) == lang
    return False


def capslock_on():
    return bool(user32.GetKeyState(VK_CAPITAL) & 1)


def process_name(hwnd):
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wt.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
        return ""
    finally:
        kernel32.CloseHandle(h)


def caret_pos():
    """ตำแหน่งเคอร์เซอร์ข้อความ (ถ้าโปรแกรมรองรับ) ไม่งั้นใช้ตำแหน่งเมาส์"""
    hwnd = foreground()
    gti = GUITHREADINFO(cbSize=ctypes.sizeof(GUITHREADINFO))
    if user32.GetGUIThreadInfo(window_thread(hwnd), ctypes.byref(gti)) and gti.hwndCaret:
        pt = wt.POINT(gti.rcCaret.left, gti.rcCaret.bottom)
        user32.ClientToScreen(gti.hwndCaret, ctypes.byref(pt))
        if pt.x or pt.y:
            return pt.x, pt.y + 4
    pt = wt.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x + 12, pt.y + 20


# --- SendInput -------------------------------------------------------------
def _key(vk=0, scan=0, flags=0):
    i = INPUT(type=INPUT_KEYBOARD)
    i.u.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=MAGIC)
    return i


def send(events):
    if not events:
        return
    arr = (INPUT * len(events))(*events)
    user32.SendInput(len(events), arr, ctypes.sizeof(INPUT))


def ev_vk(vk):
    return [_key(vk=vk), _key(vk=vk, flags=KEYEVENTF_KEYUP)]


def ev_text(text):
    out = []
    for ch in text:
        if ch == "\n":
            out += ev_vk(VK_RETURN)
        elif ch == "\t":
            out += ev_vk(VK_TAB)
        else:
            code = ord(ch)
            out.append(_key(scan=code, flags=KEYEVENTF_UNICODE))
            out.append(_key(scan=code, flags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
    return out


def ev_release(vks):
    return [_key(vk=vk, flags=KEYEVENTF_KEYUP) for vk in vks]


def replace_text(n_backspace, text, held_mods=()):
    """ลบ n ตัว แล้วพิมพ์ text แทน"""
    ev = ev_release(held_mods)
    for _ in range(n_backspace):
        ev += ev_vk(VK_BACK)
    ev += ev_text(text)
    send(ev)


def send_ctrl(letter_vk, held_mods=()):
    ev = ev_release(held_mods)
    ev += [_key(vk=0xA2), _key(vk=letter_vk), _key(vk=letter_vk, flags=KEYEVENTF_KEYUP),
           _key(vk=0xA2, flags=KEYEVENTF_KEYUP)]
    send(ev)


# --- hooks -----------------------------------------------------------------
class HookThread:
    """ติดตั้ง low-level keyboard/mouse hook และรัน message loop (เรียกใน thread แยก)"""

    def __init__(self, on_key, on_mouse):
        self.on_key = on_key      # (vk, is_down, injected, extra) -> True เพื่อกลืนปุ่ม
        self.on_mouse = on_mouse  # () -> None
        self.thread_id = None
        self._kb = HOOKPROC(self._kb_proc)
        self._ms = HOOKPROC(self._ms_proc)

    def _kb_proc(self, code, wparam, lparam):
        if code == 0:
            k = ctypes.cast(lparam, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
            down = wparam in (WM_KEYDOWN, WM_SYSKEYDOWN)
            injected = bool(k.flags & LLKHF_INJECTED)
            try:
                if self.on_key(k.vkCode, down, injected, k.dwExtraInfo):
                    return 1
            except Exception as e:  # อย่าให้ hook ล่ม
                print("hook error:", e)
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _ms_proc(self, code, wparam, lparam):
        if code == 0 and wparam in (WM_LBUTTONDOWN, WM_RBUTTONDOWN, WM_MBUTTONDOWN):
            try:
                self.on_mouse()
            except Exception:
                pass
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def run(self):
        self.thread_id = kernel32.GetCurrentThreadId()
        hmod = kernel32.GetModuleHandleW(None)
        h1 = user32.SetWindowsHookExW(WH_KEYBOARD_LL, self._kb, hmod, 0)
        h2 = user32.SetWindowsHookExW(WH_MOUSE_LL, self._ms, hmod, 0)
        if not h1:
            raise OSError(f"SetWindowsHookEx failed: {ctypes.get_last_error()}")
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        user32.UnhookWindowsHookEx(h1)
        if h2:
            user32.UnhookWindowsHookEx(h2)

    def stop(self):
        if self.thread_id:
            user32.PostThreadMessageW(self.thread_id, 0x0012, 0, 0)  # WM_QUIT


def make_noactivate(hwnd):
    """ให้หน้าต่าง popup ไม่แย่ง focus"""
    GWL_EXSTYLE = -20
    WS_EX_NOACTIVATE, WS_EX_TOOLWINDOW, WS_EX_TOPMOST = 0x08000000, 0x80, 0x8
    get = user32.GetWindowLongPtrW if hasattr(user32, "GetWindowLongPtrW") else user32.GetWindowLongW
    setf = user32.SetWindowLongPtrW if hasattr(user32, "SetWindowLongPtrW") else user32.SetWindowLongW
    get.restype = ctypes.c_ssize_t
    get.argtypes = [wt.HWND, ctypes.c_int]
    setf.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
    style = get(hwnd, GWL_EXSTYLE)
    setf(hwnd, GWL_EXSTYLE, style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW | WS_EX_TOPMOST)
