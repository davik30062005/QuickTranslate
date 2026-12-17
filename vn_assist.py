# -*- coding: utf-8 -*-
"""Ho tro dich tieng Viet chay cuc bo (khong goi API):
- decode_typing(): giai ma chu Telex/VNI con sot (dduowcj -> được, tie61ng -> tiếng).
- UserDict: tu dien rieng (user_dict.json), chi lay muc co trong cau.
- Learned: cau nguoi dung da sua (learned.json), lay cau gan giong de lam vi du.
"""
import json
import os
import re
import threading
import time
import unicodedata

# ---------------------------------------------------------------- chuan hoa
def strip_accents(s):
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn").lower()


_WORD_RE = re.compile(r"[^\W_]+", re.U)


def words(s):
    return _WORD_RE.findall(strip_accents(s))


def same_text(a, b):
    """Giong nhau neu bo qua hoa/thuong, khoang trang va dau cau cuoi."""
    def norm(s):
        return " ".join((s or "").lower().split()).strip(" .!?,")
    return norm(a) == norm(b)


# ---------------------------------------------------------------- Telex / VNI
_ONSETS = sorted(
    "b c ch d đ g gh gi h k kh l m n ng ngh nh p ph qu r s t th tr v x".split(),
    key=len, reverse=True,
)
_OPEN = set(
    "a e ê i o ô ơ u ư y ai ao au ay âu ây eo êu ia iu oa oe oi ôi ơi ua ui uy ưa ưi ưu "
    "iêu yêu ươi ươu uôi oai oay oao oeo uây uya uyu uê uơ".split()
)
_CLOSED_NUC = set("a ă â e ê i o ô ơ u ư iê yê uô ươ oa oă oe uâ uê uy uyê oo".split())
_FINALS = ("ng", "nh", "ch", "c", "m", "n", "p", "t")
_VOWELS = "aăâeêioôơuưy"
_TONES = {  # vowel -> (sac, huyen, hoi, nga, nang)
    "a": "áàảãạ", "ă": "ắằẳẵặ", "â": "ấầẩẫậ", "e": "éèẻẽẹ", "ê": "ếềểễệ", "i": "íìỉĩị",
    "o": "óòỏõọ", "ô": "ốồổỗộ", "ơ": "ớờởỡợ", "u": "úùủũụ", "ư": "ứừửữự", "y": "ýỳỷỹỵ",
}


def _split(base):
    """base (chua co dau thanh) -> (onset, nucleus, final) neu la am tiet hop le."""
    for on in _ONSETS + [""]:
        if not base.startswith(on):
            continue
        rest = base[len(on):]
        if not rest:
            if on == "gi":
                return "g", "i", ""
            continue
        fin = next((f for f in _FINALS if rest.endswith(f) and len(rest) > len(f)), "")
        nuc = rest[: len(rest) - len(fin)]
        if fin and nuc in _CLOSED_NUC:
            return on, nuc, fin
        if not fin and nuc in _OPEN:
            return on, nuc, fin
        if on == "gi" and not fin and ("i" + nuc) in _OPEN:
            return "g", "i" + nuc, fin
    return None


def _place_tone(onset, nuc, fin, tone):
    if tone is None:
        return onset + nuc + fin
    idx = None
    marked = [i for i, c in enumerate(nuc) if c in "ăâêôơư"]
    if marked:
        idx = marked[-1]  # ươ -> dau tren ơ
    elif fin or len(nuc) == 3:
        idx = len(nuc) - 1 if fin else 1
    elif len(nuc) == 2:
        idx = 0
    else:
        idx = 0
    c = nuc[idx]
    nuc = nuc[:idx] + _TONES[c][tone] + nuc[idx + 1:]
    return onset + nuc + fin


_TELEX_TONE = {"s": 0, "f": 1, "r": 2, "x": 3, "j": 4}


def _telex_word(w):
    """Tra ve (ket qua, so dau hieu Telex, co dd) hoac None."""
    marks, has_dd = 0, False
    s = w
    tone = None
    # dau thanh: chu cuoi s/f/r/x/j, hoac nam ngay sau nguyen am roi toi phu am cuoi (tiesng)
    for i in range(len(s) - 1, 0, -1):
        ch = s[i]
        if ch in _TELEX_TONE and (i == len(s) - 1 or s[i - 1] in "aeiouyw"):
            tone = _TELEX_TONE[ch]
            s = s[:i] + s[i + 1:]
            marks += 1
            if ch == "j":  # nang: tieng Anh / teencode gan nhu khong co -> chac chan
                has_dd = True
            break
    if s.startswith("dd"):
        s = "đ" + s[2:]
        marks += 1
        has_dd = True
    for a, b in (("uwow", "ươ"), ("uow", "ươ"), ("uwo", "ươ"), ("aa", "â"), ("ee", "ê"), ("oo", "ô"),
                 ("aw", "ă"), ("ow", "ơ"), ("uw", "ư")):
        if a in s:
            s = s.replace(a, b, 1)
            marks += 1
    if "w" in s:
        return None
    parts = _split(s)
    if not parts:
        return None
    return _place_tone(*parts, tone), marks, has_dd


_VNI_TONE = {"1": 0, "2": 1, "3": 2, "4": 3, "5": 4}


def _vni_word(w):
    if not re.search(r"[a-z][1-9]", w) or not re.fullmatch(r"[a-z1-9]+", w):
        return None
    marks, has_dd, tone = 0, False, None
    s = ""
    for ch in w:
        if ch.isalpha():
            s += ch
            continue
        marks += 1
        if ch in _VNI_TONE:
            tone = _VNI_TONE[ch]
        elif ch == "9" and s.endswith("d"):
            s = s[:-1] + "đ"
            has_dd = True
        elif ch == "6":
            i = max(s.rfind("a"), s.rfind("e"), s.rfind("o"))
            if i < 0:
                return None
            s = s[:i] + {"a": "â", "e": "ê", "o": "ô"}[s[i]] + s[i + 1:]
        elif ch == "7":
            if "uo" in s:
                s = s.replace("uo", "ươ", 1)
            else:
                i = max(s.rfind("o"), s.rfind("u"))
                if i < 0:
                    return None
                s = s[:i] + {"o": "ơ", "u": "ư"}[s[i]] + s[i + 1:]
        elif ch == "8":
            i = s.rfind("a")
            if i < 0:
                return None
            s = s[:i] + "ă" + s[i + 1:]
        else:
            return None
    parts = _split(s)
    if not parts:
        return None
    return _place_tone(*parts, tone), marks, has_dd


def _decode_word(w):
    """-> (tu da giai ma, muc chac chan: 2 chac, 1 co the, 0 khong doi)."""
    low = w.lower()
    if not low.isascii() or len(low) < 2:
        return w, 0
    res = _vni_word(low) if any(c.isdigit() for c in low) else _telex_word(low)
    if not res:
        return w, 0
    out, marks, strong = res
    if w[0].isupper():
        out = out[0].upper() + out[1:]
    return out, 2 if (strong or marks >= 2) else 1


def decode_typing(text):
    """Giai ma tu Telex/VNI. Tu chac chan (dd, j, >= 2 dau hieu) luon doi; tu chi co 1 dau hieu
    (vd "quas", "cuar") chi doi khi cau da co tu chac chan -> tranh lam hong tieng Anh (see, how, car)."""
    parts = re.split(r"([A-Za-z0-9]+)", text or "")
    dec = [_decode_word(p) if i % 2 else (p, 0) for i, p in enumerate(parts)]
    level = 1 if any(c == 2 for _, c in dec) else 2
    return "".join(out if c >= level else p for p, (out, c) in zip(parts, dec))


# ---------------------------------------------------------------- file JSON nho
class _JsonFile:
    def __init__(self, path, default):
        self.path = path
        self.default = default
        self.mtime = None
        self.data = default() if callable(default) else default
        self.lock = threading.Lock()

    def load(self):
        try:
            m = os.path.getmtime(self.path)
        except OSError:
            return self.data
        if m != self.mtime:
            try:
                with open(self.path, "r", encoding="utf-8-sig") as f:
                    self.data = json.load(f)
            except Exception:
                pass  # file loi cu phap -> giu ban cu
            self.mtime = m
        return self.data

    def save(self, data):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        os.replace(tmp, self.path)
        self.data = data
        try:
            self.mtime = os.path.getmtime(self.path)
        except OSError:
            pass


DICT_TEMPLATE = {
    "_huong_dan": "Them tu cua rieng ban: \"tu go\": \"nghia / cach hieu\". Khoa bat dau bang _ bi bo qua. Sua xong luu file la dung ngay.",
    "_vi_du_ck": "chồng (viết tắt)",
    "_vi_du_Tun": "Tũn - tên bạn tôi, giữ nguyên",
}


class UserDict(_JsonFile):
    def __init__(self, path):
        super().__init__(path, dict)

    def ensure(self):
        if not os.path.exists(self.path):
            self.save(dict(DICT_TEMPLATE))

    def matches(self, text):
        data = self.load()
        if not isinstance(data, dict):
            return []
        norm = " %s " % " ".join(words(text))
        out = []
        for k, v in data.items():
            k = str(k).strip()
            if not k or k.startswith("_"):
                continue
            nk = " ".join(words(k))
            if nk and (" %s " % nk) in norm:
                out.append((k, str(v)))
        return out[:30]


class Learned(_JsonFile):
    MAX = 500

    def __init__(self, path):
        super().__init__(path, list)

    def add(self, orig, fixed):
        with self.lock:
            data = [e for e in (self.load() or []) if isinstance(e, dict)]
            key = " ".join(words(orig))
            data = [e for e in data if " ".join(words(e.get("in", ""))) != key]
            data.append({"in": orig, "fix": fixed, "t": int(time.time())})
            self.save(data[-self.MAX:])

    def similar(self, text, k=4):
        data = self.load()
        if not isinstance(data, list) or not data:
            return []
        q = words(text)
        qs, qb = set(q), set(zip(q, q[1:]))
        scored = []
        for i, e in enumerate(data):
            if not isinstance(e, dict) or not e.get("in") or not e.get("fix"):
                continue
            w = words(e["in"])
            shared = qs & set(w)
            if not shared:
                continue
            bi = len(qb & set(zip(w, w[1:])))
            # tu dai (>= 3 ky tu) co gia tri hon tu dem ngan
            score = sum(1.0 if len(t) >= 3 else 0.5 for t in shared) + 1.5 * bi
            if score >= 1.5:
                scored.append((score, i, e))
        scored.sort(key=lambda x: (-x[0], -x[1]))
        return [(e["in"], e["fix"]) for _, _, e in scored[:k]]


def build_notes(dict_items, examples):
    if not dict_items and not examples:
        return ""
    lines = ["<notes>"]
    if dict_items:
        lines.append("User's own dictionary (always use these meanings):")
        lines += ["- %s = %s" % kv for kv in dict_items]
    if examples:
        lines.append("Past corrections by this user (their real intended reading; reuse the same readings for the same words):")
        lines += ["- %s -> %s" % ex for ex in examples]
    lines.append("</notes>")
    return "\n".join(lines) + "\n"
