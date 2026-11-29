import re, os
from wordfreq import top_n_list, zipf_frequency
from pythainlp.corpus import thai_words
import pythainlp
out = "/home/claude/LangFix/data"
# English
en = []
for w in top_n_list("en", 80000):
    if re.fullmatch(r"[a-z]+(?:'[a-z]+)?", w):
        z = zipf_frequency(w, "en")
        if z >= 1.8:
            en.append((w, z))
with open(f"{out}/en_words.txt", "w", encoding="utf-8") as f:
    for w, z in en: f.write(f"{w}\t{z:.2f}\n")
# Thai
cdir = os.path.join(os.path.dirname(pythainlp.__file__), "corpus")
freq = {}
for fn in ("tnc_freq.txt", "ttc_freq.txt"):
    for line in open(os.path.join(cdir, fn), encoding="utf-8"):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 2 and re.fullmatch(r"[ก-๛]+", p[0]):
            try: freq[p[0]] = freq.get(p[0], 0) + int(p[1])
            except ValueError: pass
dic = set(thai_words())
th = {}
for w in dic:
    f_ = freq.get(w, 0)
    if f_ >= 1 or len(w) >= 4:
        th[w] = f_
for w, f_ in freq.items():
    if f_ >= 30 and w not in th:
        th[w] = f_
# person/place names
for fn in ("person_names_female_th.txt","person_names_male_th.txt","family_names_th.txt"):
    for line in open(os.path.join(cdir, fn), encoding="utf-8"):
        w=line.strip()
        if re.fullmatch(r"[ก-๛]+", w) and w not in th: th[w]=0
with open(f"{out}/th_words.txt", "w", encoding="utf-8") as f:
    for w, f_ in sorted(th.items(), key=lambda x: -x[1]): f.write(f"{w}\t{f_}\n")
print(len(en), len(th))
