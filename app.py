"""
LangFix — แก้ข้อความที่พิมพ์ผิดภาษา (ลืมสลับ ไทย/อังกฤษ) สำหรับ Windows 10/11

รัน:  pythonw app.py      (หรือดับเบิลคลิก run.bat)
"""
import ctypes
import json
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
import winreg

import core
import winapi as w

APP = "LangFix"
CFG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP)
CFG_PATH = os.path.join(CFG_DIR, "settings.json")
LOG_PATH = os.path.join(CFG_DIR, "history.log")

DEFAULTS = {
    "enabled": True,
    # auto = แก้ให้ทันที | suggest = แสดงคำแนะนำ รอกดปุ่ม | manual = ไม่ตรวจจับ ใช้ปุ่มลัดอย่างเดียว
    "mode": "auto",
    "hotkey_convert_last": ["pause", "ctrl+alt+z"],
    "hotkey_convert_selection": ["shift+pause", "ctrl+alt+x"],
    "hotkey_toggle": ["ctrl+alt+p"],
    "switch_layout_after_convert": True,
    "autocorrect_incomplete_words": True,
    "detect_while_typing": True,
    "fix_capslock": True,              # แก้คำที่พิมพ์ตอน Caps Lock ค้าง แล้วปิด Caps Lock ให้
    "warn_capslock_on": True,          # แสดงป๊อปอัปเมื่อ Caps Lock ถูกเปิด
    "capslock_streak_warning": 2,      # พิมพ์ตัวใหญ่ทั้งคำติดกันกี่คำ ถึงจะถามว่าลืมปิด Caps Lock (0 = ปิด)
    "disable_capslock_key": False,     # True = ปุ่ม Caps Lock ใช้ไม่ได้ ต้องกด Shift+Caps Lock
    "thai_capslock_acts_as_shift": True,
    "auto_on_enter": True,
    "min_word_length_auto": 3,
    "min_word_length_suggest": 2,
    "grave_key_switches_language": True,
    "suggestion_seconds": 4,
    "show_popup_after_auto": True,
    "beep_on_suggest": False,
    "log_history": True,
    "never_convert": [],
    "custom_words": [],
    "excluded_apps": ["keepass.exe", "1password.exe", "bitwarden.exe", "mstsc.exe"],
}


# ---------------------------------------------------------------------------
def load_settings():
    os.makedirs(CFG_DIR, exist_ok=True)
    s = dict(DEFAULTS)
    if os.path.exists(CFG_PATH):
        try:
            with open(CFG_PATH, encoding="utf-8") as f:
                s.update(json.load(f))
        except Exception as e:
            print("settings error:", e)
    save_settings(s)
    return s


def save_settings(s):
    os.makedirs(CFG_DIR, exist_ok=True)
    tmp = CFG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CFG_PATH)


def log(line):
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + line + "\n")
    except Exception:
        pass


# ---------------------------------------------------------------------------
class Engine:
    """ทำงานใน hook thread: เก็บปุ่มที่กด ตรวจคำ และสั่งงานไปยัง worker"""

    def __init__(self, app):
        self.app = app
        self.lock = threading.RLock()
        self.held = set()        # VK ของ modifier ที่กดค้าง
        self.caps = w.capslock_on()
        self.caps_down = False
        self.last_event = time.time()
        self.caps_streak = 0
        self.reset_all()
        self.stats = {"auto": 0, "manual": 0, "undo": 0}

    def reset_all(self):
        self.buf = []            # [(key, shift)]
        self.buf_lang = None
        self.hwnd = None
        self.last = None         # คำที่เพิ่งพิมพ์จบ (ก่อนเว้นวรรค)
        self.last_action = None  # การแปลงล่าสุด (ไว้ย้อนกลับ)
        self.pending = None      # คำแนะนำที่ยังไม่ได้ยืนยัน
        self.force_lang = None   # บังคับภาษาชั่วคราวหลังแปลง (ระหว่างรอ Windows สลับภาษา)
        self.force_until = 0

    def force(self, lang, seconds=1.5):
        self.force_lang = lang
        self.force_until = time.time() + seconds

    def _clear_followups(self):
        self.last = None
        self.last_action = None
        if self.pending:
            self.pending = None
            self.app.ui("hide")

    # --- modifiers ---
    def mods(self):
        m = set()
        if self.held & w.VK_CTRLS: m.add("ctrl")
        if self.held & w.VK_ALTS: m.add("alt")
        if self.held & w.VK_SHIFTS: m.add("shift")
        if self.held & w.VK_WINS: m.add("win")
        return frozenset(m)

    # --- hook callbacks ---
    def on_mouse(self):
        with self.lock:
            self.buf = []
            self._clear_followups()

    def on_key(self, vk, down, injected, extra):
        if injected:
            return False
        now = time.time()
        if now - self.last_event > 1.5:       # ว่างนาน -> อ่านสถานะ Caps Lock จาก Windows ใหม่
            self.caps = w.capslock_on()
        self.last_event = now
        if vk == w.VK_CAPITAL:
            return self._on_capslock(down)
        is_mod = vk in w.VK_SHIFTS | w.VK_CTRLS | w.VK_ALTS | w.VK_WINS
        if is_mod:
            (self.held.add if down else self.held.discard)(vk)
            return False
        if not down:
            return False
        with self.lock:
            return self._on_down(vk)

    def _on_capslock(self, down):
        s = self.app.settings
        if not down:
            self.caps_down = False
            return False
        if self.caps_down:          # กดค้าง (auto-repeat)
            return False
        self.caps_down = True
        if s.get("disable_capslock_key") and not (self.held & w.VK_SHIFTS) and not self.caps:
            self.app.ui("info", "Caps Lock ถูกปิดไว้ — ใช้ Shift+Caps Lock ถ้าต้องการ")
            return True
        self.caps = not self.caps
        self.caps_streak = 0
        if self.caps and s.get("warn_capslock_on", True):
            self.app.ui("info", "⇪ Caps Lock เปิดอยู่")
        return False

    def caps_off(self):
        """ปิด Caps Lock (เรียกจาก worker)"""
        if w.capslock_on() or self.caps:
            w.send(w.ev_vk(w.VK_CAPITAL))
        self.caps = False
        self.caps_streak = 0

    def _on_down(self, vk):
        s = self.app.settings
        mods = self.mods()
        # 1) ปุ่มลัด
        action = self.app.hotkeys.get((mods, vk))
        if action:
            self.app.work(action, frozenset(self.held))
            return True
        if not s["enabled"]:
            return False
        hwnd = w.foreground()
        if hwnd != self.hwnd:
            self.reset_all()
            self.hwnd = hwnd
            self.app.analyzer.reset_context()
            self.excluded = self.app.is_excluded(hwnd)
        if self.excluded:
            return False
        if mods & {"ctrl", "alt", "win"}:
            self.force_lang = None   # อาจเป็นปุ่มสลับภาษาเอง
            self.buf = []
            self._clear_followups()
            return False
        lang = w.current_lang(hwnd)
        shift = "shift" in mods

        # 2) Backspace
        if vk == w.VK_BACK:
            if self.buf:
                self.buf.pop()
            self._clear_followups()
            return False

        # 3) จบคำ (Space / Enter)
        if vk in (w.VK_SPACE, w.VK_RETURN):
            bchar = " " if vk == w.VK_SPACE else "\n"
            swallow = False
            if self.buf and self.buf_lang and s["mode"] != "manual":
                swallow = self._judge(bchar)
            if self.buf:
                self.last = {"keys": list(self.buf), "lang": self.buf_lang, "b": bchar}
            else:
                self._clear_followups()
            self.buf = []
            return swallow

        # 4) ตัวอักษร
        key = w.VK_TO_KEY.get(vk)
        if key is not None and lang:
            if key == "`" and not shift and s["grave_key_switches_language"]:
                self.force_lang = None
                self.buf = []
                self._clear_followups()
                return False
            # หลังเพิ่งแปลง ภาษาของ Windows อาจยังสลับไม่ทัน -> พิมพ์ตัวอักษรภาษาใหม่ให้เองชั่วคราว
            if self.force_lang and lang != self.force_lang:
                if time.time() < self.force_until:
                    if self.buf_lang != self.force_lang:
                        self.buf = []
                    self._clear_followups()
                    self.buf.append((key, shift))
                    self.buf_lang = self.force_lang
                    ch = core.render([(key, shift)], self.force_lang, self.caps)
                    self.app.work(("type", ch), frozenset())
                    return True
                self.force_lang = None
            elif self.force_lang and lang == self.force_lang:
                self.force_lang = None
            if self.buf and lang != self.buf_lang:
                self.buf = []
            self._clear_followups()
            self.buf.append((key, shift))
            self.buf_lang = lang
            if len(self.buf) > 40:
                self.buf = []
                return False
            # ตรวจระหว่างพิมพ์ (อังกฤษ -> ไทย) ไม่ต้องรอเว้นวรรค
            if s["mode"] == "auto" and lang == "en" and s.get("detect_while_typing", True):
                th = self.app.analyzer.early_check(self.buf, self.caps)
                if th:
                    prev = core.render(self.buf[:-1], "en", self.caps)
                    self.app.work(("replace", len(self.buf) - 1, th, "th",
                                   core.Decision(core.Decision.AUTO, prev + core.render(self.buf[-1:], "en"),
                                                 th, "th", reason="while typing")),
                                  frozenset(self.held))
                    self.buf_lang = "th"
                    self.last_action = {"orig": prev + core.render(self.buf[-1:], "en"), "new": th,
                                        "orig_lang": "en", "new_lang": "th",
                                        "typed": prev + core.render(self.buf[-1:], "en"), "auto": True}
                    self.force("th")
                    self.stats["auto"] += 1
                    return True
            return False

        # 5) ปุ่มอื่น (ลูกศร, Delete, Tab, Home ...) -> ตำแหน่งเคอร์เซอร์อาจเปลี่ยน
        self.buf = []
        self._clear_followups()
        return False

    def _caps_streak_check(self, bchar):
        """พิมพ์ตัวใหญ่ทั้งคำหลายคำติดกันตอน Caps Lock เปิด -> น่าจะลืมปิด ถามก่อน (ไม่แก้เอง)"""
        s = self.app.settings
        limit = s.get("capslock_streak_warning", 2)
        if not (self.caps and limit and self.buf_lang == "en"):
            self.caps_streak = 0
            return
        typed = core.render(self.buf, "en", True)
        if re.fullmatch(r"[A-Z]{2,}[.,!?]?", typed) and not any(sh for _, sh in self.buf):
            self.caps_streak += 1
        else:
            self.caps_streak = 0
            return
        if self.caps_streak >= limit:
            low = core.render(self.buf, "en", False)
            d = core.Decision(core.Decision.SUGGEST, typed, low, "en", reason="capslock streak", caps_fix=True)
            self.pending = {"caps_fix": True, "n": len(self.buf) + len(bchar), "text": low + bchar,
                            "lang": "en", "orig": typed + bchar, "orig_lang": "en", "d": d}
            self.app.ui("caps_suggest", typed, low)

    def _judge(self, bchar):
        """คืน True ถ้าจะกลืนปุ่มเว้นวรรค (เพราะจะพิมพ์ใหม่เองหลังแปลง)"""
        s = self.app.settings
        caps = self.caps and s.get("fix_capslock", True)
        d = self.app.analyzer.analyze(self.buf, self.buf_lang, caps)
        if d.action == core.Decision.NONE:
            self._caps_streak_check(bchar)
            return False
        if d.caps_fix:
            self.caps_streak = 0
        n = len(self.buf)
        if d.action == core.Decision.AUTO and s["mode"] == "auto" and (bchar == " " or s["auto_on_enter"]):
            self.last_action = {"orig": d.typed + bchar, "new": d.target + bchar,
                                "orig_lang": self.buf_lang, "new_lang": d.target_lang,
                                "typed": d.typed, "auto": True}
            self.app.work(("replace", n, d.target + bchar, d.target_lang, d), frozenset(self.held))
            self.app.analyzer.note_lang(d.target_lang)
            if d.target_lang != self.buf_lang:
                self.force(d.target_lang)
            self.stats["auto"] += 1
            return True
        # แนะนำ
        self.pending = {"caps_fix": d.caps_fix, "n": n + len(bchar), "text": d.target + bchar, "lang": d.target_lang,
                        "orig": d.typed + bchar, "orig_lang": self.buf_lang, "d": d}
        self.app.ui("suggest", d.typed, d.target, d.corrected)
        return False


# ---------------------------------------------------------------------------
class App:
    def __init__(self):
        self.settings = load_settings()
        self.lex = core.Lexicon()
        self.lex.add_user_words(self.settings["custom_words"])
        self.analyzer = core.Analyzer(self.lex, self.settings)
        core.TH_CAPSLOCK_ACTS_AS_SHIFT = self.settings.get("thai_capslock_acts_as_shift", True)
        self.engine = Engine(self)
        self.jobs = queue.Queue()
        self.uiq = queue.Queue()
        self._excl_cache = {}
        self.build_hotkeys()

    # --- settings helpers ---
    def build_hotkeys(self):
        self.hotkeys = {}
        for name, act in (("hotkey_convert_last", "convert_last"),
                          ("hotkey_convert_selection", "convert_selection"),
                          ("hotkey_toggle", "toggle")):
            for hk in self.settings.get(name, []):
                try:
                    self.hotkeys[w.parse_hotkey(hk)] = act
                except ValueError as e:
                    print(e)

    def reload(self):
        self.settings = load_settings()
        self.lex.add_user_words(self.settings["custom_words"])
        self.analyzer = core.Analyzer(self.lex, self.settings)
        core.TH_CAPSLOCK_ACTS_AS_SHIFT = self.settings.get("thai_capslock_acts_as_shift", True)
        self._excl_cache.clear()
        self.build_hotkeys()
        self.refresh_tray()

    def is_excluded(self, hwnd):
        if hwnd not in self._excl_cache:
            name = w.process_name(hwnd)
            self._excl_cache[hwnd] = name in [x.lower() for x in self.settings["excluded_apps"]]
        return self._excl_cache[hwnd]

    def learn_ignore(self, word):
        word = word.strip()
        if word and word not in self.settings["never_convert"]:
            self.settings["never_convert"].append(word)
            save_settings(self.settings)
            self.analyzer.ignore.add(word.lower())

    # --- queues ---
    def work(self, job, held):
        self.jobs.put((job, held))

    def ui(self, *msg):
        self.uiq.put(msg)

    # --- worker thread: ส่งคีย์ ---
    def worker(self):
        while True:
            job, held = self.jobs.get()
            try:
                self.do_job(job, held)
            except Exception as e:
                print("job error:", e)

    def do_job(self, job, held):
        s = self.settings
        e = self.engine
        if isinstance(job, tuple) and job[0] == "replace":
            _, n, text, lang, d = job
            w.replace_text(n, text, held)
            if getattr(d, "caps_fix", False):
                self.engine.caps_off()
            if s["switch_layout_after_convert"]:
                w.switch_lang(lang)
            if s["show_popup_after_auto"]:
                self.ui("done", d.typed, d.target, "caps" if getattr(d, "caps_fix", False) else d.corrected)
            if s["log_history"]:
                log(f"AUTO  {d.typed!r} -> {d.target!r}  ({d.reason})")
            return
        if isinstance(job, tuple) and job[0] == "type":
            w.send(w.ev_text(job[1]))
            return
        if job == "toggle":
            s["enabled"] = not s["enabled"]
            save_settings(s)
            self.ui("info", "LangFix: เปิด" if s["enabled"] else "LangFix: ปิดชั่วคราว")
            self.refresh_tray()
            return
        if job == "convert_selection":
            self.ui("convert_selection", held)
            return
        if job == "convert_last":
            with e.lock:
                la, pe, buf, last = e.last_action, e.pending, list(e.buf), e.last
                blang = e.buf_lang
                e.last_action = None
                e.pending = None
            if la:  # ย้อนกลับการแปลงอัตโนมัติ + จำไว้ว่าคำนี้ไม่ต้องแปลง
                w.replace_text(len(la["new"]), la["orig"], held)
                if s["switch_layout_after_convert"]:
                    w.switch_lang(la["orig_lang"])
                e.stats["undo"] += 1
                if la.get("auto"):
                    self.learn_ignore(la["typed"])
                    self.ui("info", f"ย้อนกลับแล้ว — จะไม่แปลง “{la['typed'].strip()}” อัตโนมัติอีก")
                else:
                    self.ui("info", "ย้อนกลับแล้ว")
                log(f"UNDO  {la['new']!r} -> {la['orig']!r}")
                return
            if pe:  # ยืนยันคำแนะนำ
                w.replace_text(pe["n"], pe["text"], held)
                if pe.get("caps_fix"):
                    e.caps_off()
                if s["switch_layout_after_convert"]:
                    w.switch_lang(pe["lang"])
                with e.lock:
                    e.last_action = {"orig": pe["orig"], "new": pe["text"], "orig_lang": pe["orig_lang"],
                                     "new_lang": pe["lang"], "typed": pe["d"].typed}
                self.ui("hide")
                e.stats["manual"] += 1
                log(f"ACCEPT {pe['orig']!r} -> {pe['text']!r}")
                return
            if buf and blang:  # คำที่กำลังพิมพ์ (ยังไม่เว้นวรรค)
                other = "th" if blang == "en" else "en"
                new = core.render(buf, other, e.caps)
                w.replace_text(len(buf), new, held)
                with e.lock:
                    e.buf_lang = other
                if s["switch_layout_after_convert"]:
                    w.switch_lang(other)
                e.stats["manual"] += 1
                log(f"MANUAL {core.render(buf, blang)!r} -> {new!r}")
                return
            if last:  # คำล่าสุดที่เพิ่งเว้นวรรค
                other = "th" if last["lang"] == "en" else "en"
                old = core.render(last["keys"], last["lang"]) + last["b"]
                new = core.render(last["keys"], other) + last["b"]
                w.replace_text(len(old), new, held)
                if s["switch_layout_after_convert"]:
                    w.switch_lang(other)
                with e.lock:
                    e.last_action = {"orig": old, "new": new, "orig_lang": last["lang"],
                                     "new_lang": other, "typed": old.strip()}
                    e.last = None
                e.stats["manual"] += 1
                log(f"MANUAL {old!r} -> {new!r}")
                return
            # ไม่มีคำในหน่วยความจำ (เช่น คลิกเมาส์/เลือกข้อความไปแล้ว) -> แปลงข้อความที่เลือกแทน
            self.ui("convert_selection", held)

    # --- main thread: UI ---
    def convert_selection(self, held):
        root = self.root
        try:
            saved = root.clipboard_get()
        except tk.TclError:
            saved = None
        marker = "⁣LangFix⁣"
        root.clipboard_clear()
        root.clipboard_append(marker)
        root.update()
        w.send_ctrl(ord("C"), held)

        def step2(tries=0):
            try:
                txt = root.clipboard_get()
            except tk.TclError:
                txt = marker
            if txt == marker and tries < 10:
                root.after(40, lambda: step2(tries + 1))
                return
            if txt == marker or not txt:
                self.show("ไม่มีคำให้แปลง", "พิมพ์คำ หรือเลือกข้อความก่อนแล้วกดอีกครั้ง", 2.2)
                restore()
                return
            new, src, dst = core.convert_text(txt)
            root.clipboard_clear()
            root.clipboard_append(new)
            root.update()
            w.send_ctrl(ord("V"))
            if self.settings["switch_layout_after_convert"]:
                w.switch_lang(dst)
            log(f"SELECT {txt!r} -> {new!r}")
            root.after(400, restore)

        def restore():
            if saved is not None:
                root.clipboard_clear()
                root.clipboard_append(saved)
                root.update()

        root.after(60, step2)

    def build_ui(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.pop = tk.Toplevel(self.root)
        self.pop.overrideredirect(True)
        self.pop.attributes("-topmost", True)
        self.pop.attributes("-alpha", 0.95)
        self.pop.configure(bg="#1f2430")
        frm = tk.Frame(self.pop, bg="#1f2430", padx=10, pady=6)
        frm.pack()
        self.lbl_main = tk.Label(frm, text="", fg="#ffffff", bg="#1f2430", font=("Leelawadee UI", 13, "bold"))
        self.lbl_main.pack(anchor="w")
        self.lbl_sub = tk.Label(frm, text="", fg="#9aa4b8", bg="#1f2430", font=("Leelawadee UI", 9))
        self.lbl_sub.pack(anchor="w")
        self.pop.withdraw()
        self.pop.update_idletasks()
        try:
            w.make_noactivate(int(self.pop.wm_frame(), 16))
        except Exception:
            pass
        self._hide_job = None
        self.root.after(30, self.poll_ui)

    def hk_label(self, name):
        hk = self.settings.get(name, [])
        return " / ".join(x.title() for x in hk[:2]) or "-"

    def show(self, main, sub, seconds):
        self.lbl_main.config(text=main)
        self.lbl_sub.config(text=sub or "")
        x, y = w.caret_pos()
        self.pop.geometry(f"+{x}+{y}")
        self.pop.deiconify()
        self.pop.lift()
        if self._hide_job:
            self.root.after_cancel(self._hide_job)
        self._hide_job = self.root.after(int(seconds * 1000), self.pop.withdraw)

    def poll_ui(self):
        try:
            while True:
                msg = self.uiq.get_nowait()
                kind = msg[0]
                if kind == "suggest":
                    _, typed, target, corrected = msg
                    tag = " (แก้คำให้)" if corrected else ""
                    self.show(f"{typed.strip()}  →  {target.strip()}{tag}",
                              f"กด {self.hk_label('hotkey_convert_last')} เพื่อแปลง",
                              self.settings["suggestion_seconds"])
                    if self.settings["beep_on_suggest"]:
                        ctypes.windll.user32.MessageBeep(0x40)
                elif kind == "caps_suggest":
                    _, typed, low = msg
                    self.show(f"⇪ Caps Lock ค้างอยู่?  {typed.strip()} → {low.strip()}",
                              f"กด {self.hk_label('hotkey_convert_last')} เพื่อแก้คำนี้และปิด Caps Lock",
                              self.settings["suggestion_seconds"] + 1)
                elif kind == "done":
                    _, typed, target, corrected = msg
                    tag = " (แก้คำให้)" if corrected is True else (" (ปิด Caps Lock ให้แล้ว)" if corrected == "caps" else "")
                    self.show(f"✓ {target.strip()}{tag}",
                              f"จาก “{typed.strip()}” — กด {self.hk_label('hotkey_convert_last')} เพื่อย้อนกลับ", 2.0)
                elif kind == "info":
                    self.show(msg[1], None, 1.8)
                elif kind == "hide":
                    self.pop.withdraw()
                elif kind == "convert_selection":
                    self.convert_selection(msg[1])
                elif kind == "quit":
                    self.root.quit()
        except queue.Empty:
            pass
        self.root.after(30, self.poll_ui)

    # --- tray ---
    def make_icon(self):
        from PIL import Image, ImageDraw, ImageFont
        on = self.settings["enabled"]
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((2, 2, 62, 62), 14, fill=(37, 99, 235) if on else (120, 120, 120))
        try:
            f = ImageFont.truetype("tahoma.ttf", 30)
        except Exception:
            f = ImageFont.load_default()
        try:
            d.text((32, 33), "ก/A", font=f, fill="white", anchor="mm")
        except Exception:
            d.text((14, 24), "LF", fill="white")
        return img

    def build_tray(self):
        import pystray
        from pystray import Menu, MenuItem as Item
        s = self.settings

        def set_mode(m):
            def f(icon, item):
                s["mode"] = m
                save_settings(s)
                self.refresh_tray()
            return f

        def toggle(icon, item):
            self.work("toggle", frozenset())

        def open_path(p):
            return lambda icon, item: os.startfile(p)

        def toggle_startup(icon, item):
            set_startup(not get_startup())

        def quit_(icon, item):
            icon.stop()
            self.ui("quit")

        menu = Menu(
            Item("เปิดใช้งาน", toggle, checked=lambda i: s["enabled"], default=True),
            Menu.SEPARATOR,
            Item("โหมด: แก้อัตโนมัติ", set_mode("auto"), checked=lambda i: s["mode"] == "auto", radio=True),
            Item("โหมด: แนะนำก่อน (กดยืนยัน)", set_mode("suggest"), checked=lambda i: s["mode"] == "suggest", radio=True),
            Item("โหมด: กดปุ่มลัดเองเท่านั้น", set_mode("manual"), checked=lambda i: s["mode"] == "manual", radio=True),
            Menu.SEPARATOR,
            Item("เปิดไฟล์ตั้งค่า", open_path(CFG_PATH)),
            Item("โหลดตั้งค่าใหม่", lambda i, it: self.reload()),
            Item("ดูประวัติการแปลง", open_path(LOG_PATH)),
            Item("เริ่มพร้อม Windows", toggle_startup, checked=lambda i: get_startup()),
            Menu.SEPARATOR,
            Item("ออก", quit_),
        )
        self.icon = pystray.Icon(APP, self.make_icon(), self.tray_title(), menu)
        self.icon.run_detached()

    def tray_title(self):
        st = self.engine.stats
        return (f"LangFix — {'เปิด' if self.settings['enabled'] else 'ปิด'} "
                f"| แก้อัตโนมัติ {st['auto']} ครั้ง")

    def refresh_tray(self):
        ic = getattr(self, "icon", None)
        if ic:
            ic.icon = self.make_icon()
            ic.title = self.tray_title()
            ic.update_menu()

    # --- run ---
    def run(self):
        self.build_ui()
        threading.Thread(target=self.worker, daemon=True).start()
        self.hook = w.HookThread(self.engine.on_key, self.engine.on_mouse)
        threading.Thread(target=self.hook.run, daemon=True).start()
        self.build_tray()
        self.ui("info", f"LangFix พร้อมใช้งาน — {self.hk_label('hotkey_convert_last')} = แปลงคำล่าสุด")
        self.root.after(5000, self._tray_tick)
        self.root.mainloop()
        self.hook.stop()

    def _tray_tick(self):
        self.refresh_tray()
        self.root.after(5000, self._tray_tick)


# ---------------------------------------------------------------------------
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def startup_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'
    exe = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{exe}" "{os.path.abspath(__file__)}"'


def get_startup():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP)
            return True
    except OSError:
        return False


def set_startup(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(k, APP)
            except OSError:
                pass


def main():
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "LangFix_single_instance")
    if ctypes.windll.kernel32.GetLastError() == 183:
        ctypes.windll.user32.MessageBoxW(None, "LangFix กำลังทำงานอยู่แล้ว (ดูที่ไอคอนมุมขวาล่าง)", APP, 0x40)
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    App().run()
    del mutex


if __name__ == "__main__":
    main()
