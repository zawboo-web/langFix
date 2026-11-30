"""python tests/test_core.py  — ทดสอบส่วนตรวจจับ (รันได้ทุกระบบ)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from core import Lexicon, Analyzer, Decision, text_to_keys, convert_text

lex = Lexicon()
CASES = [
    # (สิ่งที่ออกมาบนจอ, layout ที่เปิดอยู่, ผลที่ควรได้, คำเป้าหมาย)
    ("l;ylfu", "en", Decision.AUTO, "สวัสดี"),
    ("8iy[", "en", Decision.AUTO, "ครับ"),
    ("w,j", "en", Decision.AUTO, "ไม่"),
    ("vtwi", "en", Decision.AUTO, "อะไร"),
    ("้ำสสน", "th", Decision.AUTO, "hello"),
    ("ะ้ฟืาห", "th", Decision.AUTO, "thanks"),
    ("ะำหะ", "th", Decision.AUTO, "test"),
    ("8iy", "en", Decision.SUGGEST, "ครับ"),      # คำไม่สมบูรณ์ -> เดาให้
    ("hello", "en", Decision.NONE, None),
    ("github", "en", Decision.NONE, None),
    ("ok", "en", Decision.NONE, None),             # มีความหมายทั้งสองภาษา (ok / นา)
    ("ทำงาน", "th", Decision.NONE, None),
    ("teh", "en", Decision.NONE, None),            # พิมพ์ผิดภาษาเดียวกัน ไม่ยุ่ง
    ("dkdtlv", "en", Decision.NONE, None),         # มั่วทั้งสองภาษา
]
fail = 0
for typed, lang, act, target in CASES:
    keys, _ = text_to_keys(typed)
    d = Analyzer(lex).analyze(keys, lang)
    ok = d.action == act and (target is None or (d.target or "").strip() == target)
    fail += not ok
    print("PASS" if ok else "FAIL", d)
# Caps Lock ค้าง: (ปุ่มที่ตั้งใจ, layout, ผลที่ควรได้)
def caps_keys(text):
    return text_to_keys(text)[0]
for intended, layout, want in [("Hello", "en", "Hello"), ("สวัสดี", "th", "สวัสดี"),
                               ("สวัสดี", "en", "สวัสดี"), ("hello", "th", "hello")]:
    d = Analyzer(lex).analyze(caps_keys(intended), layout, capslock=True)
    ok = d.action == Decision.AUTO and d.caps_fix and d.target.strip() == want
    fail += not ok
    print("PASS" if ok else "FAIL", "[caps]", d)
d = Analyzer(lex).analyze(caps_keys("hello"), "en", capslock=True)   # HELLO ทั้งคำ อาจตั้งใจ
fail += d.action != Decision.NONE
print("PASS" if d.action == Decision.NONE else "FAIL", "[caps]", d)
assert convert_text("l;ylfu8iy[")[0] == "สวัสดีครับ"
assert convert_text("้ำสสน ไนพสก")[0] == "hello world"
print("\nall passed" if not fail else f"\n{fail} failed")
sys.exit(1 if fail else 0)
