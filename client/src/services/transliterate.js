// Serbian Latin -> Cyrillic transliteration (used by the frontend-only script switch).
const DIGRAPHS = {
  lj: "љ", nj: "њ", dž: "џ",
  Lj: "Љ", Nj: "Њ", Dž: "Џ",
  LJ: "Љ", NJ: "Њ", DŽ: "Џ",
};

const SINGLE = {
  a: "а", b: "б", c: "ц", č: "ч", ć: "ћ", d: "д", đ: "ђ", e: "е", f: "ф", g: "г", h: "х",
  i: "и", j: "ј", k: "к", l: "л", m: "м", n: "н", o: "о", p: "п", r: "р", s: "с", š: "ш",
  t: "т", u: "у", v: "в", z: "з", ž: "ж",
  A: "А", B: "Б", C: "Ц", Č: "Ч", Ć: "Ћ", D: "Д", Đ: "Ђ", E: "Е", F: "Ф", G: "Г", H: "Х",
  I: "И", J: "Ј", K: "К", L: "Л", M: "М", N: "Н", O: "О", P: "П", R: "Р", S: "С", Š: "Ш",
  T: "Т", U: "У", V: "В", Z: "З", Ž: "Ж",
};

/** Prebacuje latinicu u ćirilicu; slova koja nisu latinična ostaju kakva jesu. */
export function toCyrillic(text) {
  if (!text) return text;
  let out = "";
  for (let i = 0; i < text.length; i += 1) {
    const pair = text.slice(i, i + 2);
    if (DIGRAPHS[pair]) {
      out += DIGRAPHS[pair];
      i += 1;
      continue;
    }
    const ch = text[i];
    out += SINGLE[ch] ?? ch;
  }
  return out;
}
