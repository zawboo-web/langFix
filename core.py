"""
LangFix core — ส่วนตรวจจับ/แปลงภาษา (ไม่ขึ้นกับ Windows ทดสอบได้ทุกระบบ)

แนวคิด: เก็บ "ปุ่มที่กดจริง" (physical key + shift) แทนตัวอักษร
แล้วเรนเดอร์ปุ่มชุดเดียวกันออกมาเป็นทั้ง US-QWERTY และ Thai Kedmanee
จากนั้นตัดสินว่าฝั่งไหนเป็นคำจริง
"""
import os
import re
import sys

# ---------------------------------------------------------------------------
# Keyboard layouts  (key id = ตัวอักษร US แบบไม่กด shift)
# ---------------------------------------------------------------------------
US_KEYS = "`1234567890-=qwertyuiop[]\\asdfghjkl;'zxcvbnm,./"
US_SHIFT = '~!@#$%^&*()_+QWERTYUIOP{}|ASDFGHJKL:"ZXCVBNM<>?'
TH_NORMAL = "_ๅ/-ภถุึคตจขชๆไำพะัีรนยบลฃฟหกดเ้่าสวงผปแอิืทมใฝ"
TH_SHIFT = "%+๑๒๓๔ู฿๕๖๗๘๙๐\"ฎฑธํ๊ณฯญฐ,ฅฤฆฏโฌ็๋ษศซ.()ฉฮฺ์?ฒฬฦ"
assert len(US_KEYS) == len(US_SHIFT) == len(TH_NORMAL) == len(TH_SHIFT) == 47

# key = (key_char, shift)
EN_MAP = {}
TH_MAP = {}
for i, k in enumerate(US_KEYS):
    EN_MAP[(k, False)] = k
    EN_MAP[(k, True)] = US_SHIFT[i]
    TH_MAP[(k, False)] = TH_NORMAL[i]
    TH_MAP[(k, True)] = TH_SHIFT[i]
EN_MAP[(" ", False)] = EN_MAP[(" ", True)] = " "
TH_MAP[(" ", False)] = TH_MAP[(" ", True)] = " "

# reverse: char -> key  (ใช้ตอนแปลงข้อความที่เลือก)
EN_REV = {}
TH_REV = {}
for key, ch in EN_MAP.items():
    EN_REV.setdefault(ch, key)
for key, ch in TH_MAP.items():
    TH_REV.setdefault(ch, key)

# ปุ่มข้างเคียงบนคีย์บอร์ด (ใช้เดาคำที่พิมพ์พลาดไปโดนปุ่มข้าง ๆ)
_ROWS = ["`1234567890-=", "qwertyuiop[]\\", "asdfghjkl;'", "zxcvbnm,./"]
_POS = {}
for r, row in enumerate(_ROWS):
    for c, ch in enumerate(row):
        _POS[ch] = (r, c + (0.5 * r if r > 0 else 0))
NEIGHBORS = {}
for a, (ra, ca) in _POS.items():
    NEIGHBORS[a] = [b for b, (rb, cb) in _POS.items()
                    if b != a and abs(ra - rb) <= 1 and abs(ca - cb) <= 1.1]


# แป้นไทยเกษมณีบน Windows: Caps Lock ทำงานเหมือนกด Shift ค้าง (ตั้งค่าได้)
TH_CAPSLOCK_ACTS_AS_SHIFT = True


def render(keys, lang, capslock=False):
    """keys: list[(key_char, shift)] -> string"""
    m = EN_MAP if lang == "en" else TH_MAP
    out = []
    for k, sh in keys:
        if capslock and lang == "en" and k.isalpha():
            sh = not sh
        elif capslock and lang == "th" and TH_CAPSLOCK_ACTS_AS_SHIFT:
            sh = not sh
        out.append(m.get((k, sh), ""))
    return "".join(out)


def text_to_keys(text):
    """แปลงข้อความกลับเป็นปุ่ม โดยดูว่าแต่ละตัวมาจาก layout ไหน
    คืนค่า (keys, source_lang)"""
    th_count = sum(1 for ch in text if "฀" <= ch <= "๿")
    en_count = sum(1 for ch in text if ch.isascii() and ch.isalpha())
    src = "th" if th_count >= en_count else "en"
    primary = TH_REV if src == "th" else EN_REV
    keys = []
    for ch in text:
        if ch in primary:
            keys.append(primary[ch])
        else:
            keys.append((ch, None))  # คงไว้ตามเดิม (เช่น ขึ้นบรรทัดใหม่)
    return keys, src


def convert_text(text):
    """แปลงข้อความทั้งก้อน ไทย<->อังกฤษ (ใช้กับข้อความที่เลือก)"""
    keys, src = text_to_keys(text)
    dst = "en" if src == "th" else "th"
    m = EN_MAP if dst == "en" else TH_MAP
    out = []
    for k, sh in keys:
        if sh is None:
            out.append(k)
        else:
            out.append(m.get((k, sh), k))
    return "".join(out), src, dst


# ---------------------------------------------------------------------------
# Dictionaries
# ---------------------------------------------------------------------------
def _base_dir():
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


class Lexicon:
    def __init__(self, data_dir=None):
        d = data_dir or os.path.join(_base_dir(), "data")
        self.en = {}
        with open(os.path.join(d, "en_words.txt"), encoding="utf-8") as f:
            for line in f:
                w, z = line.rstrip("\n").split("\t")
                self.en[w] = float(z)
        self.th = {}
        with open(os.path.join(d, "th_words.txt"), encoding="utf-8") as f:
            for line in f:
                w, n = line.rstrip("\n").split("\t")
                self.th[w] = int(n)
        self.th_maxlen = min(25, max(len(w) for w in self.th))
        self.user_en = set()
        self.user_th = set()
        self.en_prefix = set()
        for w, z in self.en.items():
            if z >= 2.5:
                for i in range(1, len(w) + 1):
                    self.en_prefix.add(w[:i])

    def add_user_words(self, words):
        for w in words:
            w = w.strip()
            if not w:
                continue
            if re.search(r"[฀-๿]", w):
                self.user_th.add(w)
                self.th.setdefault(w, 50)
            else:
                self.user_en.add(w.lower())
                self.en.setdefault(w.lower(), 4.0)


# ---------------------------------------------------------------------------
# English scoring
# ---------------------------------------------------------------------------
_EN_STRIP = "\"'([{<"  # leading
_EN_STRIP_END = ".,!?:;\"')]}>"


def en_score(lex, text):
    """คืน (valid: bool, score: float) score ~ zipf ของคำ (0-8)"""
    t = text.strip(_EN_STRIP).rstrip(_EN_STRIP_END)
    if not t:
        return False, 0.0
    if re.fullmatch(r"[+-]?\d+([.,:/-]\d+)*%?", t):
        return True, 4.0  # ตัวเลข/วันที่/เวลา
    if not re.fullmatch(r"[A-Za-z]+(?:'[A-Za-z]+)?", t):
        return False, 0.0
    low = t.lower()
    if low in lex.en:
        z = lex.en[low]
        # ตัวพิมพ์ใหญ่ปนแบบแปลก ๆ (เช่น hEllO) ลดคะแนน
        if not (t.islower() or t.isupper() or t.istitle()):
            z -= 2.5
        if low in lex.user_en:
            z = max(z, 4.0)
        return True, z
    return False, 0.0


# ---------------------------------------------------------------------------
# Thai scoring
# ---------------------------------------------------------------------------
TH_CONS = set(chr(c) for c in range(0x0E01, 0x0E2F)) | {"ฤ", "ฦ"}
TH_LEAD = set("เแโใไ")
TH_FOLLOW = set("ะาำๅ")
TH_COMB = set("ัิีึืฺุู็่้๊๋์ํ")
SINGLE_CHAR_WORDS = {"ณ", "ธ", "ฯ"}
TH_DIGIT = set("๐๑๒๓๔๕๖๗๘๙")


def th_orthography_ok(t):
    """กฎการสะกดไทยพื้นฐาน: สระบน/ล่าง/วรรณยุกต์ ต้องตามหลังพยัญชนะ ฯลฯ"""
    prev = None
    comb_run = 0
    for i, ch in enumerate(t):
        if ch in TH_COMB:
            if prev is None or prev in TH_LEAD or prev in TH_FOLLOW and ch not in "่้๊๋":
                return False
            if prev not in TH_CONS and prev not in TH_COMB:
                return False
            comb_run += 1
            if comb_run > 2:
                return False
        else:
            comb_run = 0
            if ch in TH_LEAD:
                if i + 1 >= len(t) or t[i + 1] not in TH_CONS:
                    return False
            elif ch in TH_FOLLOW:
                if prev is None or prev in TH_LEAD:
                    return False
            elif ch == "ๆ" or ch == "ฯ":
                if prev is None:
                    return False
        prev = ch
    return True


def th_segment(lex, t):
    """ตัดคำแบบ dynamic programming: ให้ตัวอักษรถูกครอบคลุมโดยคำในพจนานุกรมมากที่สุด
    และใช้จำนวนคำน้อยที่สุด คืน (coverage 0-1, n_words, words)"""
    n = len(t)
    INF = (10 ** 9, 10 ** 9)
    # best[i] = (unknown_chars, n_words) สำหรับ t[:i]
    best = [INF] * (n + 1)
    back = [None] * (n + 1)
    best[0] = (0, 0)
    th = lex.th
    for i in range(n):
        if best[i] == INF:
            continue
        u, w = best[i]
        # ตัวที่ไม่ใช่ตัวอักษรไทย (เลข/วรรคตอน) ผ่านไปได้ฟรี
        if t[i] in TH_DIGIT or t[i] in " .,!?()\"'-/%+0123456789ฯๆ":
            cand = (u, w)
            if cand < best[i + 1]:
                best[i + 1], back[i + 1] = cand, (i, None)
            continue
        cand = (u + 1, w + 1)
        if cand < best[i + 1]:
            best[i + 1], back[i + 1] = cand, (i, t[i])  # ตัวที่ไม่รู้จัก
        for j in range(i + 2, min(n, i + lex.th_maxlen) + 1):
            s = t[i:j]
            if s in th:
                cand = (u, w + 1)
                if cand < best[j]:
                    best[j], back[j] = cand, (i, s)
        # คำ 1 ตัวอักษร (ณ, ธ, ฯ)
        if t[i] in SINGLE_CHAR_WORDS:
            cand = (u, w + 1)
            if cand < best[i + 1]:
                best[i + 1], back[i + 1] = cand, (i, t[i])
    unknown, nw = best[n]
    words = []
    k = n
    while k > 0 and back[k]:
        i, s = back[k]
        if s:
            words.append(s)
        k = i
    words.reverse()
    thai_chars = sum(1 for ch in t if "ก" <= ch <= "๎")
    cov = 1.0 if thai_chars == 0 else max(0.0, 1 - unknown / thai_chars)
    return cov, nw, words


def th_score(lex, text):
    """คืน (valid, conf)
    valid = ตัดคำได้ครบ (ใช้ตัดสินว่า "ที่พิมพ์อยู่ถูกแล้ว" แบบใจกว้าง)
    conf  = ความมั่นใจสเกลใกล้ zipf (log10 ความถี่) ใช้ตัดสินว่า "ควรแปลงไปเป็นคำนี้" แบบเข้มงวด"""
    import math
    t = text.strip(" .,!?\"'()")
    if not t:
        return False, 0.0
    if not re.search(r"[\u0E01-\u0E4E]", t):
        if re.fullmatch(r"[๐-๙0-9.,:/-]+", t):
            return True, 3.0
        return False, 0.0
    if not th_orthography_ok(t):
        return False, 0.0
    # ตัวอักษรไทยปนตัวเลข/สัญลักษณ์ (เช่น ๕วาแล) ถือว่าไม่ใช่คำ
    if re.search(r"[^\u0E01-\u0E3A\u0E40-\u0E4E]", t):
        return False, 0.0
    cov, nw, words = th_segment(lex, t)
    if cov < 0.999 or not words:
        return False, 0.0
    eff = []
    weak = 0
    for w in words:
        v = math.log10(1 + lex.th.get(w, 0))
        if len(w) >= 4 or w in lex.user_th:
            v = max(v, 2.5)   # คำยาว/คำประสมในพจนานุกรม แม้ไม่ค่อยเจอในคลังคำ
        eff.append(v)
        if v < (3.5 if len(w) <= 2 else 3.0):
            weak += 1
    if len(words) == 1:
        conf = eff[0]
    else:
        # ประโยคยาวที่ไม่เว้นวรรค (แบบไทย) ไม่ถูกลงโทษตามจำนวนคำ แต่ลงโทษชิ้นที่ดูแปลก
        conf = sum(eff) / len(eff) - 0.8 * weak
    return True, conf


def score(lex, text, lang):
    return en_score(lex, text) if lang == "en" else th_score(lex, text)


# เกณฑ์ "มั่นใจพอจะเปลี่ยนเป็นภาษานี้"
def target_ok(text, lang, conf):
    if lang == "en":
        n = len(text.strip())
        return conf >= (4.0 if n <= 3 else 3.3)
    return conf >= 2.0


# ---------------------------------------------------------------------------
# Correction (เดาคำที่พิมพ์ไม่ครบ/ผิดปุ่ม) — ทำใน "key space"
# ---------------------------------------------------------------------------
def key_edits(keys, max_cands=4000):
    """สร้าง candidate ที่ห่าง 1 การแก้ไขบนคีย์บอร์ด
    เรียงตามความน่าจะเป็น: ลืม/เผลอกด shift > สลับปุ่ม > ปุ่มข้างเคียง > เกิน > ขาด"""
    n = len(keys)
    out = []
    # 1) toggle shift (ปัญหาที่พบบ่อยที่สุดของแป้นไทย)
    for i in range(n):
        k, sh = keys[i]
        out.append(("shift", keys[:i] + [(k, not sh)] + keys[i + 1:]))
    # 2) สลับตำแหน่ง
    for i in range(n - 1):
        out.append(("swap", keys[:i] + [keys[i + 1], keys[i]] + keys[i + 2:]))
    # 3) โดนปุ่มข้างเคียง
    for i in range(n):
        k, sh = keys[i]
        for nb in NEIGHBORS.get(k, []):
            for s2 in (sh, not sh):
                out.append(("near", keys[:i] + [(nb, s2)] + keys[i + 1:]))
    # 4) กดเกิน 1 ตัว
    for i in range(n):
        out.append(("extra", keys[:i] + keys[i + 1:]))
    # 5) ขาด 1 ตัว
    for i in range(n + 1):
        for k in US_KEYS:
            for s2 in (False, True):
                out.append(("missing", keys[:i] + [(k, s2)] + keys[i:]))
    return out[:max_cands]


EDIT_PENALTY = {"shift": 0.3, "swap": 1.0, "near": 1.3, "extra": 1.2, "missing": 1.5}


def _th_strong(lex, txt):
    """คำที่เดาให้: เป็นคำเดียวที่ใช้บ่อย หรือทุกชิ้นใช้บ่อยมาก"""
    import math
    _, _, words = th_segment(lex, txt.strip())
    if not words:
        return False
    logs = [math.log10(1 + lex.th.get(w, 0)) for w in words]
    if len(words) == 1:
        return logs[0] >= 2.8 or len(words[0]) >= 4
    return min(logs) >= 3.5


def best_correction(lex, keys, lang, min_len=3):
    if len(keys) < min_len:
        return None
    best = None
    seen = set()
    for kind, cand in key_edits(keys):
        txt = render(cand, lang)
        if txt in seen or not txt.strip():
            continue
        seen.add(txt)
        if lang == "th" and not th_orthography_ok(txt.strip()):
            continue
        ok, sc = score(lex, txt, lang)
        # การเดาคำต้องมั่นใจกว่าปกติ
        if ok and target_ok(txt, lang, sc - EDIT_PENALTY[kind] * 0.5) and (lang == "en" or _th_strong(lex, txt)):
            adj = sc - EDIT_PENALTY[kind]
            if best is None or adj > best[0]:
                best = (adj, txt, cand, kind)
    return best


# ---------------------------------------------------------------------------
# Analyzer
# ---------------------------------------------------------------------------
class Decision:
    NONE = "none"
    AUTO = "auto"        # แก้ให้อัตโนมัติ
    SUGGEST = "suggest"  # แสดงคำแนะนำ รอผู้ใช้กดยืนยัน

    def __init__(self, action, typed, target, target_lang, corrected=False, reason="", caps_fix=False):
        self.caps_fix = caps_fix  # ต้องปิด Caps Lock หลังแก้
        self.action = action
        self.typed = typed
        self.target = target
        self.target_lang = target_lang
        self.corrected = corrected
        self.reason = reason

    def __repr__(self):
        return (f"Decision({self.action}, {self.typed!r} -> {self.target!r} "
                f"[{self.target_lang}] corrected={self.corrected}{' caps' if self.caps_fix else ''} {self.reason})")


class Analyzer:
    def __init__(self, lex, settings=None):
        self.lex = lex
        s = settings or {}
        self.min_len_auto = s.get("min_word_length_auto", 3)
        self.min_len_suggest = s.get("min_word_length_suggest", 2)
        self.enable_correction = s.get("autocorrect_incomplete_words", True)
        self.ignore = set(w.lower() for w in s.get("never_convert", []))
        self.history = []  # ภาษาของคำก่อนหน้า (บริบท)

    def early_check(self, keys, capslock=False):
        """ตรวจระหว่างพิมพ์ (ยังไม่เว้นวรรค) เฉพาะ อังกฤษ->ไทย
        เพราะคนไทยพิมพ์ทั้งประโยคติดกัน รอเว้นวรรคแล้วจะพังทั้งประโยค
        คืนข้อความไทยถ้ามั่นใจมาก ไม่งั้น None"""
        if len(keys) < 4:
            return None
        en = render(keys, "en", capslock)
        low = en.lower()
        if low in self.ignore or re.search(r"(://|@|\\|www\.|_|=|\d{3})", en):
            return None
        letters = re.sub(r"[^a-z]", "", low)
        if letters == low and low in self.lex.en_prefix:
            return None  # ยังอาจเป็นคำอังกฤษที่พิมพ์ไม่จบ
        if re.fullmatch(r"[a-z]+", low) and low in self.lex.en_prefix:
            return None
        th = render(keys, "th", False)  # ถ้า Caps Lock ค้าง ก็ยังตั้งใจพิมพ์ไทยตัวล่าง
        if th in self.ignore or len(th) < 3:
            return None
        ok, conf = th_score(self.lex, th)
        if ok and conf >= 3.0:
            return th
        return None

    def note_lang(self, lang):
        self.history.append(lang)
        self.history = self.history[-4:]

    def reset_context(self):
        self.history = []

    def context_lang(self):
        """ภาษาที่ใช้ใน 2 คำล่าสุด (ถ้าตรงกัน)"""
        if len(self.history) >= 2 and self.history[-1] == self.history[-2]:
            return self.history[-1]
        return None

    def _caps_check(self, keys, cur_lang, other, typed):
        """Caps Lock ค้างโดยไม่รู้ตัว:
        - อังกฤษกลับตัว เช่น hELLO (กด Shift ตัวแรกตอน Caps เปิด) -> Hello แน่นอน
        - ไทยกลายเป็นตัวบน (ฤฆฏโ...) -> แก้เป็นตัวล่าง
        - ลืมเปลี่ยนภาษา + Caps ค้าง เช่น L;YLFU -> สวัสดี"""
        t = typed.strip()
        if t.lower() in self.ignore:
            return None
        inverted = cur_lang == "en" and re.fullmatch(r"[a-z][A-Z]+(?:'[A-Z]+)?[.,!?]?", t) is not None
        cur_ok, _ = score(self.lex, typed, cur_lang)
        if cur_ok and not inverted:
            return None  # เช่น HELLO ตัวใหญ่ทั้งคำ อาจตั้งใจ -> ไม่แก้เอง
        for lang in (cur_lang, other):
            cand = render(keys, lang, False)
            if cand.strip() == t:
                continue
            ok, sc = score(self.lex, cand, lang)
            if ok and (target_ok(cand, lang, sc) or (lang == cur_lang and inverted)):
                act = Decision.AUTO if len(keys) >= self.min_len_auto or inverted else Decision.SUGGEST
                return Decision(act, typed, cand, lang, reason="capslock", caps_fix=True)
        return None

    def analyze(self, keys, cur_lang, capslock=False):
        other = "th" if cur_lang == "en" else "en"
        typed = render(keys, cur_lang, capslock)
        if capslock and len(keys) >= self.min_len_suggest:
            d = self._caps_check(keys, cur_lang, other, typed)
            if d:
                return d
        conv = render(keys, other, capslock)
        stripped = typed.strip()
        if len(keys) < self.min_len_suggest or not stripped:
            return Decision(Decision.NONE, typed, None, None, reason="short")
        if typed.lower().strip() in self.ignore or conv.lower().strip() in self.ignore:
            return Decision(Decision.NONE, typed, None, None, reason="ignored")
        # URL / email / path / code — ไม่ยุ่ง
        if cur_lang == "en" and re.search(r"(://|@|\\|www\.|\.com|_|=)", typed):
            return Decision(Decision.NONE, typed, None, None, reason="looks like code/url")

        cur_ok, cur_sc = score(self.lex, typed, cur_lang)
        oth_ok, oth_sc = score(self.lex, conv, other)
        oth_target = oth_ok and target_ok(conv, other, oth_sc)

        # 1) ที่พิมพ์อยู่ไม่มีความหมาย + อีกภาษามีความหมายชัดเจน -> แก้
        if not cur_ok and oth_target:
            act = Decision.AUTO if len(keys) >= self.min_len_auto else Decision.SUGGEST
            return Decision(act, typed, conv, other, reason="wrong layout")

        # 2) มีความหมายทั้งสองภาษา -> ห้ามแก้อัตโนมัติ ใช้บริบท + ความถี่เพื่อ "แนะนำ" เท่านั้น
        if cur_ok and oth_target:
            ctx = self.context_lang()
            if (ctx == other and oth_sc > cur_sc + 1.0) or oth_sc > cur_sc + 2.5:
                return Decision(Decision.SUGGEST, typed, conv, other,
                                reason="both valid; context prefers other")
            self.note_lang(cur_lang)
            return Decision(Decision.NONE, typed, None, None, reason="both valid")

        if cur_ok:
            self.note_lang(cur_lang)
            return Decision(Decision.NONE, typed, None, None, reason="ok")

        # 3) ไม่มีความหมายทั้งคู่ -> ลองเดาคำที่ถูกต้อง (คำไม่สมบูรณ์/กดพลาด)
        if self.enable_correction and len(keys) >= self.min_len_auto:
            looks_foreign = True
            if cur_lang == "en":
                # อังกฤษที่เกิดจากการตั้งใจพิมพ์ไทย มักมี ; ' , . [ ] / ตัวเลขปน หรือไม่มีสระ
                looks_foreign = bool(re.search(r"[;'\[\],./\\]|\d", typed.strip())) or \
                    not re.search(r"[aeiouy]", typed.lower())
            else:
                # ไทยที่เกิดจากการตั้งใจพิมพ์อังกฤษ มักสะกดผิดกฎ
                looks_foreign = not th_orthography_ok(typed.strip()) or bool(re.search(r"[ๅ/\-ฃฅ]", typed))
            if not looks_foreign and cur_lang == "en":
                # ไม่มีร่องรอยชัดเจน: ถ้าแก้เป็นอังกฤษได้ แปลว่าแค่พิมพ์ผิด ไม่ใช่ลืมเปลี่ยนภาษา
                looks_foreign = best_correction(self.lex, keys, cur_lang) is None
            if looks_foreign:
                c_other = best_correction(self.lex, keys, other)
                if c_other:
                    trail = typed[len(typed.rstrip()):]
                    act = Decision.AUTO if (c_other[3] == "shift" and c_other[0] >= 3.0) else Decision.SUGGEST
                    return Decision(act, typed, c_other[1].strip() + trail, other,
                                    corrected=True, reason=f"corrected:{c_other[3]}")
        return Decision(Decision.NONE, typed, None, None, reason="unknown both")
