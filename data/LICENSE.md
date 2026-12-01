# Licenses for the word lists in this folder

These files are **not** covered by the PolyForm Shield license in the
repository root. They are derived from third-party data and keep the
licenses of their sources.

## en_words.txt — CC BY-SA 4.0
English words and frequencies derived from **wordfreq** by Robyn Speer
(https://github.com/rspeer/wordfreq). wordfreq's data is distributed under the
Creative Commons Attribution-ShareAlike 4.0 license
(https://creativecommons.org/licenses/by-sa/4.0/).
wordfreq includes SUBTLEX data by Marc Brysbaert et al.; SUBTLEX is freely
available data. See wordfreq's README for the full list of sources.

## th_words.txt — CC BY-SA 4.0
Thai words and frequencies combined from the following parts of **PyThaiNLP**
(https://github.com/PyThaiNLP/pythainlp):

- `words_th.txt`, `tnc_freq.txt` (Thai National Corpus frequencies),
  `ttc_freq.txt` (Thai Textbook Corpus frequencies): CC0 1.0
- `person_names_female_th.txt`, `person_names_male_th.txt`,
  `family_names_th.txt` from the Thai Male and Female Names Corpus by
  Korkeat Wannapat (https://github.com/korkeatw/thai-names-corpus):
  CC BY-SA 4.0

Because it contains CC BY-SA 4.0 material, the combined file is distributed
under **CC BY-SA 4.0** (https://creativecommons.org/licenses/by-sa/4.0/).

Changes: words were filtered and merged, and frequencies were summed, by
`tools/build_wordlists.py`.
