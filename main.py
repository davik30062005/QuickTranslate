# -*- coding: utf-8 -*-
"""QuickTranslate - go tieng Viet (co dau / khong dau), dich sang tieng Anh / Trung / Indonesia / Han.

An toan anti-cheat: KHONG bom phim, KHONG dung SendInput / keyboard.Controller,
KHONG cham vao tien trinh game. Chi LANG NGHE phim kich hoat, hien o nhap rieng
va dua ket qua vao Clipboard de nguoi dung tu Ctrl+V.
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

import pyperclip
import pystray
from PIL import Image, ImageDraw
from pynput import keyboard

import vn_assist

APP_NAME = "QuickTranslate"

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
USER_DICT = vn_assist.UserDict(os.path.join(APP_DIR, "user_dict.json"))  # tu dien rieng
LEARNED = vn_assist.Learned(os.path.join(APP_DIR, "learned.json"))  # cau nguoi dung da sua

DEFAULT_MODELS = {"anthropic": "claude-haiku-5-5", "openai": "gpt-4o-mini", "gemini": "gemini-flash-latest"}
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"

DEFAULT_CONFIG = {
    "provider": "anthropic",
    "base_url": "",
    "api_key": "",
    "model": "claude-haiku-5-5",
    "timeout": 3.0,
    # Suy nghi truoc khi dich (Claude): "off" | "low" | "medium" | "high". medium ~ +1s, chinh xac hon
    "think_effort": "medium",
    # Sau khi dich: hien "Hieu la: <cau co dau>" (khong lay focus) de kiem tra; Tab trong o nhap de sua
    "show_fix": True,
    "show_fix_s": 4,
    "trigger_key": "alt_gr",
    "double_tap_ms": 350,
    "box_x": 30,
    "box_y": -330,
    "box_width": 460,
    "beep": True,
    "autostart": True,
    "reverse_key": "ctrl_r",
    "target_lang": "en",
    # Dich giong noi: giu voice_key de noi tieng Viet, nha ra -> dich + copy Clipboard
    "voice_enabled": True,
    "voice_key": "shift_r",
    "voice_api_key": "",  # Groq API key (console.groq.com), trong -> doc GROQ_API_KEY
    "voice_base_url": "https://api.groq.com/openai/v1",
    "voice_model": "whisper-large-v3-turbo",
    "voice_lang": "vi",
    "voice_max_s": 30,
    "voice_show_s": 6,
    # Du phong nhan dang giong noi khi Groq loi / het luot: Gemini (key mien phi o aistudio.google.com)
    "gemini_api_key": "",  # trong -> doc GEMINI_API_KEY
    "voice_fallback_model": "gemini-flash-lite-latest",
}

# Ngon ngu dich (VI -> ?): code -> (ten trong prompt, ten hien thi, nhan ngan)
LANGS = {
    "en": ("English", "Tieng Anh", "EN"),
    "zh": ("Simplified Chinese (Mandarin, 简体中文)", "Tieng Trung", "ZH"),
    "id": ("Indonesian (Bahasa Indonesia)", "Tieng Indonesia", "ID"),
    "ko": ("Korean (한국어)", "Tieng Han", "KO"),
}

LANG_NOTES = {
    "en": "",
    "zh": "Chinese: write Simplified Chinese characters (no pinyin), natural casual chat style the way mainland Chinese people type, short sentences, no formal 您.",
    "id": "Indonesian: casual chat Bahasa Indonesia the way Indonesian people type (gue/lo or aku/kamu by tone, informal words like udah, gak, aja, dong, yuk are fine).",
    "ko": "Korean: write in Hangul, casual banmal chat style the way Korean people type (short, no formal -습니다 endings unless the Vietnamese is clearly polite).",
}


def lang_of(cfg):
    l = str(cfg.get("target_lang") or "en").strip().lower()
    return l if l in LANGS else "en"

PROMPT_BASE = """You translate short Vietnamese chat messages into {LANG}, the way a native {LANG} speaker would naturally type them in a chat with friends.

Input: the message is inside <vi></vi> tags. It may be typed WITH diacritics, WITHOUT diacritics, or mixed, often with teencode, abbreviations, typos and Telex/VNI leftovers (e.g. "dduowcj" = "được", "tieesng" = "tiếng", "ddi" = "đi", "a1" style VNI digits).

The user message may start with <notes></notes>: the user's own dictionary and their past corrections. They are the user's real intended meanings and override your own guesses. Never translate or mention the notes.

Work in two steps:
1. Restore the message into correct, fully accented Vietnamese inside <fix></fix>. Expand teencode/abbreviations, fix typos. If the input already has diacritics, trust them and only fix obvious typos. For unaccented words, choose the reading that makes the WHOLE sentence most natural and coherent: decide by the surrounding words and common collocations, never word by word. Ambiguous examples: "ban" = bạn (friend/you) / bận (busy) / bán (sell) / bàn (table) / bắn (shoot); "van" = vẫn (still) / văn / vạn; "tien" = tiền (money) / tiến / tiện (convenient); "toi" = tôi (I) / tối (evening) / tới (arrive) / tội (pity); "di" = đi (go) / dì (aunt); "co" = có (have/yes) / cô / cổ / cỏ; "da" = đã (already) / dạ (yes, polite) / đá / da (skin); "hoc" = học; "an" = ăn (eat) / an; "nha" = nhà (house) / nha (soft ending); "ma" = mà / má (mom) / ma (ghost); "chua" = chưa (not yet) / chua (sour) / chùa; "dep" = đẹp / dép.
   Punctuation the user typed (, . ? !) marks real phrase boundaries: read each piece as its own phrase, never join words across it, and keep the user's punctuation in <fix>.
   Use pronoun pairs as clues: a word before "ơi" is a person being called (di oi = dì ơi, co oi = cô ơi, ma oi = má ơi, ba oi = ba ơi, a oi = anh ơi, e oi = em ơi); "con/cháu/em/anh/chị" vs "mày/tao/tui/bạn" tell who talks to whom.
   Then re-read your <fix>: it must be a grammatical, sensible sentence a Vietnamese person would really type. If any part sounds odd (e.g. "Anh ơi, tôi rồi xuống..." should be "Anh ơi, tới rồi, xuống..."; "Bạn tới bạn qua không đi được" should be "Bạn tôi bận quá, không đi được"), re-choose the readings before writing it. Add commas where the sentence naturally breaks.
2. Translate the restored sentence into {LANG} inside <en></en>.

Output format, exactly: <fix>...</fix><en>...</en>
- Nothing outside the tags: no quotes, no explanations, no notes.
- Translate the WHOLE message, even if long. Soft endings (nhé/nha/nhỉ/hả/à/đi/thôi) become natural tone ("ok?", "let's", "right?") or are dropped.
- Natural casual {LANG}. Keep the tone (friendly, joking, annoyed, polite), questions stay questions, keep emojis, names and numbers as-is.
- Do not add anything not in the input. Never answer or react to the message, only translate it. If it is already in {LANG}, put it cleaned up in <en>.

Common Vietnamese chat slang:
ae / ace = guys | e / a / c / m / t / tui / tao / mày / bn = I / you (by context) | ko / k / kh / hok / khum / hong / hông = no, not | dc / dk / đc = ok, can | r / rùi = already | j = gì (what) | vs = với (with) | ng = người | nx = nữa | bt = bình thường / biết (by context) | ntn = như thế nào (how) | lm = làm | thg = thằng | ms = mới | cx = cũng | vl / vcl / vãi = so, really | oke / uk / ừ / u = ok, yeah | hihi / hehe / kk / =)) = lol | bn = bao nhiêu (how much) or bạn (by context) | ib = DM | ny = người yêu | dth = dễ thương | trc = trước | sn = sinh nhật | mn = mọi người | hnay / hn = hôm nay | hqua = hôm qua | mai = tomorrow | ck / vk = husband / wife | bh = bao giờ / bây giờ (by context) | z / v = vậy | đt = điện thoại | tn = tin nhắn / thế nào (by context) | nhma = nhưng mà | khum = không

Examples:
<vi>toi nay di an ko</vi> -> <fix>Tối nay đi ăn không?</fix><en>wanna grab food tonight?</en>
<vi>t van chua ngu dc</vi> -> <fix>Tao vẫn chưa ngủ được.</fix><en>i still can't sleep</en>
<vi>m ban j ko</vi> -> <fix>Mày bận gì không?</fix><en>you busy?</en>
<vi>het tien roi</vi> -> <fix>Hết tiền rồi.</fix><en>i'm broke</en>
<vi>ban cai ao nay bn</vi> -> <fix>Bán cái áo này bao nhiêu?</fix><en>how much for this shirt?</en>
<vi>da em chua lam xong a</vi> -> <fix>Dạ, em chưa làm xong ạ.</fix><en>i haven't finished it yet</en>
"""


def build_prompt(lang="en"):
    text = PROMPT_BASE
    if lang != "en":
        text += (
            "\nTARGET LANGUAGE: {LANG}. The examples above show English only to illustrate meaning; "
            "the text inside <en></en> must be in {LANG}, not English. " + LANG_NOTES[lang] + "\n"
        )
    return text.replace("{LANG}", LANGS[lang][0])

ALT_GROUP = {"alt_gr", "alt_r"}


# ---------------------------------------------------------------- config
def load_config():
    cfg = dict(DEFAULT_CONFIG)
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cfg.update(data)
    except FileNotFoundError:
        save_config(cfg)
    except Exception:
        pass  # config loi cu phap -> dung mac dinh, khong ghi de file cua nguoi dung
    return cfg


def save_config(cfg):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)


def config_mtime():
    try:
        return os.path.getmtime(CONFIG_PATH)
    except OSError:
        return 0.0


# ---------------------------------------------------------------- autostart
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
LEGACY_NAMES = ("ValoQuickTranslate",)  # ten cu, xoa khoi danh sach khoi dong


def launch_command():
    if getattr(sys, "frozen", False):
        return '"%s"' % os.path.abspath(sys.executable)
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    return '"%s" "%s"' % (pyw, os.path.abspath(__file__))


def autostart_enabled():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            val, _ = winreg.QueryValueEx(k, APP_NAME)
        return str(val).strip().lower() == launch_command().lower()
    except OSError:
        return False


def set_autostart(on):
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        for old in LEGACY_NAMES:
            try:
                winreg.DeleteValue(k, old)
            except FileNotFoundError:
                pass
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------- keys
def key_name(key):
    """Ten chuan hoa cua phim pynput: 'alt_gr', 'f8', 'a', 'vk:220'..."""
    if isinstance(key, keyboard.Key):
        return key.name
    ch = getattr(key, "char", None)
    if ch and ch.isprintable():
        return ch.lower()
    vk = getattr(key, "vk", None)
    return "vk:%s" % vk if vk is not None else ""


def trigger_names(name):
    name = str(name or "alt_gr").strip().lower()
    if name in ALT_GROUP or name in ("right alt", "ralt", "altgr"):
        return set(ALT_GROUP)  # tuy layout, Right Alt bao ve alt_r hoac alt_gr
    return {name}


_KEY_LABELS = {
    "shift_r": "Right Shift", "shift": "Left Shift", "ctrl_r": "Right Ctrl", "ctrl_l": "Left Ctrl",
    "alt_gr": "Right Alt", "alt_r": "Right Alt", "caps_lock": "Caps Lock",
}


def key_label(name):
    name = str(name or "shift_r").strip().lower()
    return _KEY_LABELS.get(name, name.upper() if len(name) <= 3 else name)


class DoubleTapDetector:
    """Phat hien nhan-nha 2 lan lien tiep phim kich hoat trong double_tap_ms."""

    MAX_HOLD = 0.30  # giu phim lau hon -> khong tinh la "tap"

    def __init__(self, names, window_ms, now=time.monotonic):
        self.now = now
        self.configure(names, window_ms)

    def configure(self, names, window_ms):
        self.names = set(names)
        self.window = max(0.1, float(window_ms) / 1000.0)
        # AltGr tren mot so layout tu sinh kem Left Ctrl -> bo qua, khong reset
        self.ignore = {"ctrl_l"} if self.names & ALT_GROUP else set()
        self.last_tap = 0.0
        self.down_at = None

    def press(self, name):
        if name in self.names:
            if self.down_at is None:  # bo qua auto-repeat
                self.down_at = self.now()
        elif name not in self.ignore:
            self.last_tap = 0.0
            self.down_at = None

    def release(self, name):
        """Tra ve True khi du 2 tap."""
        if name not in self.names:
            return False
        t = self.now()
        down, self.down_at = self.down_at, None
        if down is None or t - down > self.MAX_HOLD:
            self.last_tap = 0.0
            return False
        if self.last_tap and t - self.last_tap <= self.window:
            self.last_tap = 0.0
            return True
        self.last_tap = t
        return False


# ---------------------------------------------------------------- translate
_client_cache = {}
_client_lock = threading.Lock()

REVERSE_PROMPT = """You translate foreign-language chat messages (English, Chinese, Indonesian, Korean, or any other language) into natural Vietnamese for a Vietnamese reader.

- Output ONLY the Vietnamese translation, with full diacritics. No quotes, no explanations.
- Keep it short and natural, the way Vietnamese friends talk in chat. Keep the tone.
- Understand chat slang and abbreviations (lol, brb, afk, idk, tbh, ngl, wdym...) and translate the meaning.
- Keep names, numbers and emojis as-is. Never answer or react to the message, only translate it.
"""


def provider_of(cfg):
    p = str(cfg.get("provider") or "anthropic").strip().lower()
    return p if p in ("openai", "gemini") else "anthropic"


def get_client(cfg):
    provider = provider_of(cfg)
    base_url = (cfg.get("base_url") or "").strip() or None
    api_key = (cfg.get("api_key") or "").strip() or None
    if provider == "gemini":  # Gemini qua endpoint tuong thich OpenAI
        base_url = base_url or GEMINI_BASE_URL
        api_key = api_key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    k = (provider, base_url, api_key)
    with _client_lock:
        return _make_client(k, provider, base_url, api_key)


def _make_client(k, provider, base_url, api_key):
    if k not in _client_cache:  # giu ket noi keep-alive giua cac lan dich
        _client_cache.clear()
        if provider == "anthropic":
            import anthropic

            # api_key trong -> SDK tu doc ANTHROPIC_API_KEY / `ant auth login`
            kwargs = {"max_retries": 0}
            if base_url:
                kwargs["base_url"] = base_url
            if api_key:
                kwargs["api_key"] = api_key
            _client_cache[k] = anthropic.Anthropic(**kwargs)
        else:
            from openai import OpenAI

            _client_cache[k] = OpenAI(
                base_url=base_url,
                api_key=api_key or os.environ.get("OPENAI_API_KEY") or "sk-none",
                max_retries=0,
            )
    return _client_cache[k]


_EN_RE = re.compile(r"<en>(.*?)</en>", re.S | re.I)
_FIX_RE = re.compile(r"<fix>.*?(</fix>|(?=<en>)|$)", re.S | re.I)
_VI_CHARS = set("ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ")
_META_RE = re.compile(
    r"^(wait|note|here is|here's|translation|correction|i need to|let me|actually|sorry|clean version)\b",
    re.I,
)


def has_vietnamese(line):
    return any(c in _VI_CHARS for c in line.lower())


def extract_english(raw):
    """Lay phan tieng Anh: uu tien khoi <en> cuoi cung (model co the tu sua lai);
    neu model quen the -> bo dong ghi chu / dong co dau tieng Viet."""
    raw = _FIX_RE.sub("", raw or "")  # bo khoi <fix> (cau tieng Viet da phuc hoi dau)
    blocks = [b.strip() for b in _EN_RE.findall(raw) if b.strip()]
    if blocks:
        return blocks[-1]
    low = raw.lower()
    if "<en>" in low:  # bi cat do max_tokens -> lay phan sau the mo
        return raw[low.rindex("<en>") + 4:].strip()
    raw = re.sub(r"</?en>", "", raw, flags=re.I)
    paras = [p for p in re.split(r"\n\s*\n", raw) if p.strip()]
    if len(paras) > 1 and any(_META_RE.match(p.strip()) for p in paras):
        paras = paras[-1:]  # co doan "Wait, I need to correct..." -> lay ban cuoi
    lines = [
        ln for p in paras for ln in p.splitlines()
        if ln.strip() and not has_vietnamese(ln) and not _META_RE.match(ln.strip())
    ]
    return "\n".join(lines) if lines else raw


def clean_output(text):
    text = " ".join((text or "").split())
    for _ in range(2):
        if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'`":
            text = text[1:-1].strip()
    if len(text) >= 2 and text[0] in "“‘" and text[-1] in "”’":
        text = text[1:-1].strip()
    return text


class RefusedError(Exception):
    pass


def prewarm(cfg):
    """Nap thu vien + mo san ket noi TLS de lan dich dau khong bi cham."""
    client = get_client(cfg)
    if provider_of(cfg) == "anthropic":
        client.with_options(timeout=5.0).models.list(limit=1)
    else:
        client.with_options(timeout=5.0).models.list()


_FIX_GET_RE = re.compile(r"<fix>(.*?)</fix>", re.S | re.I)


def extract_fix(raw):
    m = _FIX_GET_RE.findall(raw or "")
    return " ".join(m[-1].split()) if m else ""


def translate(text, cfg, reverse=False):
    return translate_ex(text, cfg, reverse)[0]


def translate_ex(text, cfg, reverse=False):
    """-> (ban dich, cau tieng Viet co dau ma AI hieu duoc)."""
    provider = provider_of(cfg)
    client = get_client(cfg)
    model = (cfg.get("model") or "").strip() or DEFAULT_MODELS[provider]
    timeout = float(cfg.get("timeout") or 3.0)
    system = REVERSE_PROMPT if reverse else build_prompt(lang_of(cfg))
    if reverse:
        timeout = max(timeout, 5.0)  # cau doc co the dai hon
        max_tokens = 1024
        user = text
    else:
        # cau dai -> can them token + thoi gian, tranh bi cat giua chung
        # them khoi <fix> (cau tieng Viet co dau) -> can gap doi token
        max_tokens = min(2048, max(384, len(text) * 4))
        timeout += 1.0 + len(text) / 100.0
        text = vn_assist.decode_typing(text)  # Telex/VNI con sot -> chu co dau
        try:
            notes = vn_assist.build_notes(USER_DICT.matches(text), LEARNED.similar(text))
        except Exception:
            notes = ""
        user = notes + "<vi>%s</vi>" % text
    if provider == "anthropic":
        effort = str(cfg.get("think_effort") or "medium").strip().lower()
        if effort in ("low", "medium", "high"):  # suy nghi -> doan dau chinh xac hon, cham ~1-2s
            think = {"thinking": {"type": "adaptive"}, "output_config": {"effort": effort}}
            max_tokens += 4000
            timeout += 6.0
        else:
            think = {"thinking": {"type": "disabled"}}
        resp = client.with_options(timeout=timeout).messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            **think,
        )
        if resp.stop_reason == "refusal":
            raise RefusedError()
        raw = "".join(b.text for b in resp.content if b.type == "text")
    else:
        kwargs = dict(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=max_tokens,
            timeout=timeout,
        )
        effort = str(cfg.get("reasoning_effort") or ("low" if provider == "gemini" else "")).strip()
        if effort:  # Gemini 3: khong tat han duoc suy nghi -> de thap cho nhanh
            kwargs["reasoning_effort"] = effort
        try:
            resp = client.chat.completions.create(**kwargs)
        except Exception as exc:  # model khong nhan reasoning_effort -> thu lai khong co
            if not effort or "BadRequest" not in type(exc).__name__:
                raise
            kwargs.pop("reasoning_effort")
            resp = client.chat.completions.create(**kwargs)
        raw = resp.choices[0].message.content
    fix = ""
    if not reverse:
        fix = extract_fix(raw)
        raw = extract_english(raw)
    out = clean_output(raw)
    if not out:
        raise ValueError("empty")
    return out, fix


def short_error(exc):
    if isinstance(exc, RefusedError):
        return "Loi: AI tu choi dich cau nay"
    if isinstance(exc, ValueError):
        return "Loi: AI tra ve rong"
    msg = str(exc)
    if "Could not resolve authentication" in msg or ("api_key" in msg.lower() and "must be set" in msg):
        return "Loi: chua dien api_key"
    for modname in ("anthropic", "openai"):
        try:
            m = __import__(modname)
        except Exception:
            continue
        if isinstance(exc, m.APITimeoutError):
            return "Loi: timeout"
        if isinstance(exc, m.APIConnectionError):
            return "Loi: mat mang / sai base_url"
        if isinstance(exc, m.AuthenticationError):
            return "Loi: sai api_key"
        if isinstance(exc, m.PermissionDeniedError):
            return "Loi: key khong co quyen"
        if isinstance(exc, m.RateLimitError):
            return "Loi: het quota / rate limit"
        if isinstance(exc, m.NotFoundError):
            return "Loi: sai model / base_url"
        if isinstance(exc, m.BadRequestError):
            return "Loi: request sai (xem model)"
        if isinstance(exc, m.APIStatusError):
            return "Loi: API %s" % exc.status_code
    return "Loi: %s" % type(exc).__name__[:30]


# ---------------------------------------------------------------- voice (giong noi -> chu)
class NoSpeech(Exception):
    pass


class VoiceRecorder:
    """Ghi am mic (PCM 16-bit mono). Chi mo mic khi dang giu phim."""

    RATE = 16000

    def __init__(self):
        self.stream = None
        self.chunks = []
        self.rate = self.RATE

    @property
    def active(self):
        return self.stream is not None

    def _cb(self, data, frames, t, status):  # thread cua PortAudio
        self.chunks.append(bytes(data))

    def start(self):
        import sounddevice as sd

        self.chunks = []
        try:
            self.rate = self.RATE
            s = sd.RawInputStream(samplerate=self.rate, channels=1, dtype="int16", callback=self._cb)
        except Exception:
            self.rate = int(sd.query_devices(kind="input")["default_samplerate"])
            s = sd.RawInputStream(samplerate=self.rate, channels=1, dtype="int16", callback=self._cb)
        s.start()
        self.stream = s

    def stop(self):
        s, self.stream = self.stream, None
        if s is not None:
            try:
                s.stop()
                s.close()
            except Exception:
                pass
        return b"".join(self.chunks), self.rate


def pcm_level(pcm):
    """RMS cua PCM int16 (0..32767)."""
    import array
    import math

    a = array.array("h", pcm[: len(pcm) // 2 * 2])
    if not a:
        return 0.0
    step = max(1, len(a) // 40000)  # lay mau thua cho nhanh
    s = a[::step]
    return math.sqrt(sum(x * x for x in s) / len(s))


def pcm_to_wav(pcm, rate):
    import io
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


# Whisper hay "bia" cau khi audio im lang / nhieu
_HALLUCINATIONS = (
    "subscribe", "đăng ký kênh", "dang ky kenh", "ghiền mì gõ", "cảm ơn các bạn đã theo dõi",
    "hẹn gặp lại các bạn", "like và share", "la la school", "vietsub",
)
VOICE_PROMPT = "Tin nhắn trò chuyện hằng ngày bằng tiếng Việt, có dấu câu đầy đủ."

_stt_cache = {}


def voice_client(cfg):
    from openai import OpenAI

    base = (cfg.get("voice_base_url") or "").strip() or DEFAULT_CONFIG["voice_base_url"]
    key = (cfg.get("voice_api_key") or "").strip() or os.environ.get("GROQ_API_KEY") or ""
    if not key:
        raise PermissionError("no voice key")
    k = (base, key)
    if k not in _stt_cache:
        _stt_cache.clear()
        _stt_cache[k] = OpenAI(base_url=base, api_key=key, max_retries=0)
    return _stt_cache[k]


def gemini_key(cfg):
    key = (cfg.get("gemini_api_key") or "").strip()
    if not key and provider_of(cfg) == "gemini":
        key = (cfg.get("api_key") or "").strip()
    return key or os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""


GEMINI_STT_PROMPT = (
    "Transcribe this speech exactly as spoken, word for word, in the language spoken (usually Vietnamese: "
    "write it with full diacritics). Add natural punctuation. NEVER translate. "
    "Output ONLY the transcript: no quotes, no notes. "
    "If there is no clear speech, output nothing."
)


def gemini_transcribe(pcm, rate, cfg):
    import base64

    key = gemini_key(cfg)
    if not key:
        raise PermissionError("no gemini key")
    k = ("stt-gemini", key)
    if k not in _stt_cache:
        from openai import OpenAI

        _stt_cache[k] = OpenAI(base_url=GEMINI_BASE_URL, api_key=key, max_retries=0)
    client = _stt_cache[k]
    secs = len(pcm) / (rate * 2.0)
    audio = base64.b64encode(pcm_to_wav(pcm, rate)).decode("ascii")
    kwargs = dict(
        model=(cfg.get("voice_fallback_model") or "").strip() or DEFAULT_CONFIG["voice_fallback_model"],
        messages=[{"role": "user", "content": [
            {"type": "text", "text": GEMINI_STT_PROMPT},
            {"type": "input_audio", "input_audio": {"data": audio, "format": "wav"}},
        ]}],
        max_tokens=2048,
        timeout=15.0 + secs / 3,
        reasoning_effort="low",
    )
    try:
        resp = client.chat.completions.create(**kwargs)
    except Exception as exc:  # model khong nhan reasoning_effort -> thu lai khong co
        if "BadRequest" not in type(exc).__name__:
            raise
        kwargs.pop("reasoning_effort")
        resp = client.chat.completions.create(**kwargs)
    return resp.choices[0].message.content or ""


def _clean_transcript(text):
    text = clean_output(" ".join((text or "").split()))
    low = text.lower()
    if not text or any(h in low for h in _HALLUCINATIONS) or low.strip(" .!?") == VOICE_PROMPT.lower().strip(" .!?"):
        raise NoSpeech()
    return text


def transcribe(pcm, rate, cfg):
    """Groq Whisper; loi (het luot, mat key, Groq sap...) -> tu chuyen sang Gemini neu co key."""
    if len(pcm) < rate * 2 * 0.3 or pcm_level(pcm) < 120:  # < 0.3s hoac im lang
        raise NoSpeech()
    try:
        return groq_transcribe(pcm, rate, cfg)
    except NoSpeech:
        raise
    except Exception as exc:  # noqa: BLE001
        if not gemini_key(cfg):
            raise
        try:
            return _clean_transcript(gemini_transcribe(pcm, rate, cfg))
        except NoSpeech:
            raise
        except Exception as exc2:  # noqa: BLE001
            raise FallbackError(exc, exc2) from exc2


class FallbackError(Exception):
    def __init__(self, first, second):
        super().__init__("groq: %r / gemini: %r" % (first, second))
        self.first, self.second = first, second


def groq_transcribe(pcm, rate, cfg):
    client = voice_client(cfg)
    secs = len(pcm) / (rate * 2.0)
    resp = client.with_options(timeout=8.0 + secs / 5).audio.transcriptions.create(
        model=(cfg.get("voice_model") or "").strip() or DEFAULT_CONFIG["voice_model"],
        file=("voice.wav", pcm_to_wav(pcm, rate), "audio/wav"),
        language=(cfg.get("voice_lang") or "vi").strip() or "vi",
        prompt=VOICE_PROMPT,
        temperature=0.0,
    )
    return _clean_transcript(getattr(resp, "text", "") or "")


def voice_error(exc):
    if isinstance(exc, NoSpeech):
        return "Khong nghe ro, noi lai nhe"
    if isinstance(exc, FallbackError):
        msg = short_error(exc.second).replace("api_key", "gemini_api_key").replace("sai model", "sai voice_fallback_model")
        return "Groq + Gemini deu loi. Gemini: " + msg.replace("Loi: ", "")
    if isinstance(exc, PermissionError):
        return "Loi: chua dien voice_api_key (Groq) / gemini_api_key"
    msg = short_error(exc)
    return msg.replace("api_key", "voice_api_key").replace("sai model", "sai voice_model")


def mic_error(exc):
    msg = str(exc).lower()
    if "no module" in msg or isinstance(exc, ImportError):
        return "Loi: thieu thu vien sounddevice"
    if "device" in msg or "-9996" in msg or "-9999" in msg:
        return "Loi: khong mo duoc mic (Settings > Privacy > Microphone)"
    return "Loi mic: %s" % type(exc).__name__[:30]


# ---------------------------------------------------------------- app
class App:
    BG = "#0f1923"
    BLUE = "#3da5ff"
    FG = "#ece8e1"
    BORDER = "#ff4655"
    OK = "#3ddc84"
    ERR = "#ffb020"
    DIM = "#8b978f"

    def __init__(self):
        self.cfg = load_config()
        self.cfg_mtime = config_mtime()
        self.q = queue.Queue()
        self.visible = False
        self.busy = False
        self.capturing = False
        self.req_id = 0
        self.mode = "input"  # "input" (VI->target) | "reverse" (any->VI)
        self.last = None  # (cau goc, cau AI hieu, luc) cua lan dich gan nhat -> Tab de sua
        self.correct_from = None  # dang sua: (cau goc, cau AI hieu)
        self.pending_text = ""
        try:
            USER_DICT.ensure()
        except OSError:
            pass
        self._last_warm = 0.0
        self.detector = DoubleTapDetector(
            trigger_names(self.cfg.get("trigger_key")), self.cfg.get("double_tap_ms", 350)
        )
        self.rev_detector = DoubleTapDetector(
            trigger_names(self.cfg.get("reverse_key") or "ctrl_r"), self.cfg.get("double_tap_ms", 350)
        )
        self.recorder = VoiceRecorder()
        self.voice_names = trigger_names(self.cfg.get("voice_key") or "shift_r")
        self.voice_down = False  # trang thai phim (thread listener)
        self.vid = 0
        self.voice_t0 = 0.0
        self._sync_autostart()
        self._build_ui()
        self._build_hud()
        self._start_listener()
        self._start_tray()
        self.root.after(40, self._poll)
        self.root.after(1000, self._watch_config)
        self.warm()

    # ---- mo san ket noi
    def warm(self):
        now = time.monotonic()
        if now - self._last_warm < 20:  # ket noi con song -> khong can
            return
        self._last_warm = now
        cfg = dict(self.cfg)

        def run():
            try:
                prewarm(cfg)
            except Exception:
                self._last_warm = 0.0  # loi (mat mang / chua co key) -> lan sau thu lai

        threading.Thread(target=run, daemon=True).start()

    # ---- autostart
    def _sync_autostart(self):
        want = bool(self.cfg.get("autostart", True))
        try:
            if want != autostart_enabled():
                set_autostart(want)
        except OSError:
            pass

    def toggle_autostart(self):
        self.cfg["autostart"] = not autostart_enabled()
        try:
            set_autostart(self.cfg["autostart"])
            save_config(self.cfg)
            self.cfg_mtime = config_mtime()
        except OSError:
            pass
        try:
            self.icon.update_menu()
        except Exception:
            pass

    # ---- UI
    def _build_ui(self):
        r = self.root = tk.Tk()
        r.withdraw()
        r.title(APP_NAME)
        r.overrideredirect(True)
        r.attributes("-topmost", True)
        try:
            r.attributes("-alpha", 0.96)
        except tk.TclError:
            pass
        self.border = tk.Frame(r, bg=self.BORDER, padx=2, pady=2)
        self.border.pack(fill="both", expand=True)
        inner = tk.Frame(self.border, bg=self.BG, padx=10, pady=6)
        inner.pack(fill="both", expand=True)
        self.status = tk.Label(
            inner, text="", anchor="w", bg=self.BG, fg=self.DIM, font=("Segoe UI", 9)
        )
        self.status.pack(fill="x")
        self.entry = tk.Entry(
            inner,
            bg=self.BG,
            fg=self.FG,
            insertbackground=self.FG,
            disabledbackground=self.BG,
            disabledforeground=self.DIM,
            relief="flat",
            highlightthickness=0,
            font=("Segoe UI", 13),
        )
        self.entry.pack(fill="x", pady=(2, 2))
        self.entry.bind("<Return>", self._on_enter)
        self.entry.bind("<KP_Enter>", self._on_enter)
        self.entry.bind("<Tab>", self._on_tab)
        self.result = tk.Label(
            inner, text="", anchor="w", justify="left", bg=self.BG, fg=self.FG,
            font=("Segoe UI", 12), wraplength=420,
        )
        # O nhap (VI -> ...) huy bang 2 lan phim kich hoat, Esc chi dung cho o doc / doi phim
        r.bind("<Escape>", lambda e: self.hide() if self.mode != "input" or self.capturing else None)
        r.bind("<FocusOut>", self._on_focus_out)

    def _set_status(self, text, color=None):
        self.status.config(text=text, fg=color or self.DIM)

    def _place(self):
        w = int(self.cfg.get("box_width") or 460)
        self.result.config(wraplength=max(200, w - 40))
        self._place_win(self.root, w)

    def _place_win(self, r, w):
        r.update_idletasks()
        h = r.winfo_reqheight()
        sw, sh = r.winfo_screenwidth(), r.winfo_screenheight()
        x = int(self.cfg.get("box_x", 30))
        y = int(self.cfg.get("box_y", -330))
        if x < 0:  # so am = tinh tu mep phai / mep duoi man hinh
            x = sw + x - w
        if y < 0:
            y = sh + y - h
        x = max(0, min(x, sw - w))
        y = max(0, min(y, sh - h))
        r.geometry("%dx%d+%d+%d" % (w, h, x, y))
        return x, y, w, h

    # ---- HUD giong noi: hien len nhung KHONG lay focus cua game
    def _build_hud(self):
        from ctypes import wintypes

        u32 = ctypes.windll.user32
        u32.GetAncestor.restype = wintypes.HWND
        u32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        u32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        u32.GetWindowLongW.restype = ctypes.c_long
        u32.SetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_long]
        u32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
        u32.SetWindowPos.argtypes = [
            wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT
        ]
        self._u32 = u32

        h = self.hud = tk.Toplevel(self.root)
        h.overrideredirect(True)
        h.attributes("-topmost", True)
        try:
            h.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        h.geometry("10x10+-20000+-20000")
        self.hud_border = tk.Frame(h, bg=self.BORDER, padx=2, pady=2)
        self.hud_border.pack(fill="both", expand=True)
        inner = tk.Frame(self.hud_border, bg=self.BG, padx=10, pady=6)
        inner.pack(fill="both", expand=True)
        self.hud_status = tk.Label(inner, text="", anchor="w", bg=self.BG, fg=self.DIM, font=("Segoe UI", 9))
        self.hud_status.pack(fill="x")
        self.hud_vi = tk.Label(
            inner, text="", anchor="w", justify="left", bg=self.BG, fg=self.DIM, font=("Segoe UI", 11)
        )
        self.hud_out = tk.Label(
            inner, text="", anchor="w", justify="left", bg=self.BG, fg=self.FG, font=("Segoe UI", 13)
        )
        h.update()
        self._hud_hwnd = u32.GetAncestor(h.winfo_id(), 2) or h.winfo_id()  # GA_ROOT
        ex = u32.GetWindowLongW(self._hud_hwnd, -20)  # GWL_EXSTYLE
        ex = (ex | 0x08000000 | 0x80) & ~0x40000  # +NOACTIVATE +TOOLWINDOW -APPWINDOW
        u32.SetWindowLongW(self._hud_hwnd, -20, ex)
        u32.ShowWindow(self._hud_hwnd, 0)  # SW_HIDE, tu day chi bat/tat bang ShowWindow
        try:
            h.attributes("-alpha", 0.96)
        except tk.TclError:
            pass
        self.hud_visible = False

    def _hud_show(self, status, color, vi=None, out=None):
        w = int(self.cfg.get("box_width") or 460)
        self.hud_border.config(bg=color)
        self.hud_status.config(text=status, fg=color)
        for lbl, text in ((self.hud_vi, vi), (self.hud_out, out)):
            lbl.pack_forget()
            if text:
                lbl.config(text=text, wraplength=max(200, w - 40))
                lbl.pack(fill="x", pady=(2, 0))
        x, y, w, h = self._place_win(self.hud, w)
        # HWND_TOPMOST + SWP_NOACTIVATE (dat vi tri truc tiep, khong lay focus)
        self._u32.SetWindowPos(self._hud_hwnd, -1, x, y, w, h, 0x10)
        if not self.hud_visible:
            self._u32.ShowWindow(self._hud_hwnd, 4)  # SW_SHOWNOACTIVATE
            self.hud_visible = True

    def _hud_hide(self):
        if self.hud_visible:
            self._u32.ShowWindow(self._hud_hwnd, 0)
            self.hud_visible = False

    def _hud_autohide(self, vid, ms):
        self.root.after(ms, lambda: self._hud_hide() if vid == self.vid and not self.recorder.active else None)

    # ---- giong noi: giu phim -> ghi am, nha -> nhan dang + dich
    def voice_press(self):
        if not self.cfg.get("voice_enabled", True) or self.capturing or self.recorder.active:
            return
        if self.visible:  # dang go trong o nhap / dang xem dich nguoc
            return
        self.vid += 1
        vid = self.vid
        try:
            self.recorder.start()
        except Exception as exc:  # noqa: BLE001
            self._hud_show(mic_error(exc), self.ERR)
            self._hud_autohide(vid, 5000)
            return
        self.voice_t0 = time.monotonic()
        self.warm()
        self.root.after(300, lambda: self._voice_listening(vid))
        max_ms = int(float(self.cfg.get("voice_max_s") or 30) * 1000)
        self.root.after(max_ms, lambda: self.voice_release(vid))

    def _voice_listening(self, vid):
        if vid == self.vid and self.recorder.active:
            self._hud_show(
                "● Dang nghe...   (nha %s de dich -> %s)"
                % (key_label(self.cfg.get("voice_key")), LANGS[lang_of(self.cfg)][2]),
                self.BORDER,
            )

    def voice_release(self, vid=None):
        if not self.recorder.active or (vid is not None and vid != self.vid):
            return
        pcm, rate = self.recorder.stop()
        vid = self.vid
        if time.monotonic() - self.voice_t0 < 0.35:  # bam nhanh (vd go chu hoa) -> bo qua
            self._hud_hide()
            return
        self._hud_show("Dang nhan dang giong noi...", self.BLUE)
        cfg = dict(self.cfg)
        threading.Thread(target=self._voice_worker, args=(vid, pcm, rate, cfg), daemon=True).start()

    def _voice_cancel(self):
        if self.recorder.active:
            self.recorder.stop()
        self.vid += 1
        self._hud_hide()

    def _voice_worker(self, vid, pcm, rate, cfg):
        try:
            vi = transcribe(pcm, rate, cfg)
        except Exception as exc:  # noqa: BLE001
            self.q.put(("verror", vid, voice_error(exc), isinstance(exc, NoSpeech)))
            return
        self.q.put(("vtext", vid, vi))
        try:
            self.q.put(("vdone", vid, vi, translate(vi, cfg)))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("verror", vid, short_error(exc), False, vi))

    def _on_vtext(self, vid, vi):
        if vid == self.vid:
            self._hud_show("Dang dich -> %s..." % LANGS[lang_of(self.cfg)][2], self.BLUE, vi=vi)

    def _on_vdone(self, vid, vi, out):
        if vid != self.vid:
            return
        try:
            pyperclip.copy(out)
        except Exception:
            self._on_verror(vid, "Loi: khong ghi duoc clipboard", False, vi)
            return
        self._hud_show("Da copy - Ctrl+V de dan", self.OK, vi=vi, out=out)
        if self.cfg.get("beep", True):
            try:
                import winsound

                winsound.MessageBeep(winsound.MB_OK)
            except Exception:
                pass
        self._hud_autohide(vid, int(float(self.cfg.get("voice_show_s") or 6) * 1000))

    def _on_verror(self, vid, msg, quiet=False, vi=None):
        if vid != self.vid:
            return
        self._hud_show(msg, self.DIM if quiet else self.ERR, vi=vi)
        self._hud_autohide(vid, 2000 if quiet else 5000)

    def _grab_focus(self):
        if not self.visible:
            return
        r = self.root
        r.lift()
        r.attributes("-topmost", True)
        try:
            self._force_foreground()
        except Exception:
            pass
        r.focus_force()
        if str(self.entry["state"]) == "normal":
            self.entry.focus_set()
            self.entry.icursor("end")

    def _force_foreground(self):
        """Windows chan SetForegroundWindow khi app khac (game) dang giu focus.
        Gan tam input-queue cua minh vao thread dang foreground roi moi chiem focus."""
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        k32 = ctypes.windll.kernel32
        u32.GetAncestor.restype = wintypes.HWND
        u32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
        u32.GetForegroundWindow.restype = wintypes.HWND
        u32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.c_void_p]
        u32.GetWindowThreadProcessId.restype = wintypes.DWORD
        for fn in ("SetForegroundWindow", "BringWindowToTop", "SetFocus", "SetActiveWindow"):
            getattr(u32, fn).argtypes = [wintypes.HWND]
        u32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]

        wid = self.root.winfo_id()
        hwnd = u32.GetAncestor(wid, 2) or wid  # GA_ROOT
        fg = u32.GetForegroundWindow()
        if fg == hwnd:
            u32.SetFocus(wid)
            return
        me = k32.GetCurrentThreadId()
        other = u32.GetWindowThreadProcessId(fg, None) if fg else 0
        attached = bool(other and other != me and u32.AttachThreadInput(me, other, True))
        try:
            u32.BringWindowToTop(hwnd)
            u32.SetForegroundWindow(hwnd)
            u32.SetActiveWindow(hwnd)
            u32.SetFocus(wid)
        finally:
            if attached:
                u32.AttachThreadInput(me, other, False)

    def show(self):
        if self.capturing:
            return
        self._voice_cancel()
        if self.visible and self.mode == "input":  # o nhap dang mo -> 2 lan phim = huy
            self.hide()
            return
        if self.visible and self.mode != "input":
            self.hide()
        self.warm()
        if not self.visible:
            self.mode = "input"
            self.result.pack_forget()
            self.busy = False
            self.border.config(bg=self.BORDER)
            self.entry.config(state="normal")
            self.entry.delete(0, "end")
            hint = "   Tab: sua cau vua dich" if self._last_recent() else ""
            self._set_status(
                "VN -> %s   |   Enter: dich   2x %s: huy%s"
                % (LANGS[lang_of(self.cfg)][2], key_label(self.cfg.get("trigger_key")), hint)
            )
            self._place()
            self.root.deiconify()
            self.visible = True
        self._grab_focus()
        self.root.after(40, self._grab_focus)
        self.root.after(120, self._grab_focus)

    def show_reverse(self):
        """Dich nguoc: doc Clipboard (tieng Anh) -> hien nghia tieng Viet."""
        if self.capturing:
            return
        self._voice_cancel()
        self.hide()
        self.warm()
        try:
            text = (pyperclip.paste() or "").strip()
        except Exception:
            text = ""
        self.mode = "reverse"
        self.border.config(bg=self.BLUE)
        self.entry.config(state="normal")
        self.entry.delete(0, "end")
        self.entry.insert(0, " ".join(text.split())[:300])
        self.entry.config(state="disabled")
        self.result.config(text="", fg=self.FG)
        self.result.pack(fill="x", pady=(4, 2))
        self.visible = True
        if not text:
            self._set_status("-> VI   |   Clipboard trong: hay Ctrl+C tin nhan truoc", self.ERR)
            self.result.pack_forget()
            self._place()
            self.root.deiconify()
            self._grab_focus()
            self._schedule_autohide(self.req_id, 3000)
            return
        self.busy = True
        self.req_id += 1
        rid = self.req_id
        self._set_status("-> VI   |   Dang dich...", self.BLUE)
        self.result.config(text="...")
        self._place()
        self.root.deiconify()
        self._grab_focus()
        self.root.after(80, self._grab_focus)
        cfg = dict(self.cfg)
        threading.Thread(
            target=self._worker, args=(rid, text[:4000], cfg, True), daemon=True
        ).start()

    def _schedule_autohide(self, rid, ms):
        self.root.after(ms, lambda: self.hide() if rid == self.req_id and self.visible else None)

    def _on_focus_out(self, _event=None):
        # Che do doc: click ra ngoai (vd quay lai game) -> tu dong
        if self.mode == "reverse" and self.visible and not self.busy:
            self.root.after(150, self._close_if_unfocused)

    def _close_if_unfocused(self):
        if self.mode == "reverse" and self.visible and self.root.focus_get() is None:
            self.hide()

    def _last_recent(self):
        return bool(self.last and time.monotonic() - self.last[2] < 300)

    def _on_tab(self, _event=None):
        """O nhap trong + vua dich xong -> dien cau AI da hieu de nguoi dung sua (se duoc ghi nho)."""
        if self.mode != "input" or self.busy or self.entry.get().strip() or not self._last_recent():
            return "break"
        orig, fix, _ = self.last
        self.correct_from = (orig, fix)
        self.entry.delete(0, "end")
        self.entry.insert(0, fix)
        self.entry.icursor("end")
        self._set_status("Sua cau tieng Viet cho dung roi Enter (app se nho cach hieu nay)", self.BLUE)
        return "break"

    def hide(self):
        self.correct_from = None
        self.req_id += 1  # huy ket qua cua request dang bay (neu co)
        self.mode = "input"
        self.result.pack_forget()
        self.busy = False
        self.capturing = False
        self.visible = False
        self.root.withdraw()

    # ---- translate flow
    def _on_enter(self, _event=None):
        if self.mode == "reverse":
            if not self.busy:
                self.hide()
            return "break"
        if self.busy:
            return "break"
        text = self.entry.get().strip()
        if not text:
            self.hide()
            return "break"
        if self.correct_from:
            orig, fix = self.correct_from
            self.correct_from = None
            if not vn_assist.same_text(text, fix):
                try:
                    LEARNED.add(orig, text)
                except OSError:
                    pass
        self.pending_text = text
        self.busy = True
        self.req_id += 1
        rid = self.req_id
        self.border.config(bg=self.BORDER)
        self._set_status("Dang dich...")
        self.entry.config(state="disabled")
        cfg = dict(self.cfg)
        threading.Thread(target=self._worker, args=(rid, text, cfg), daemon=True).start()
        return "break"

    def _worker(self, rid, text, cfg, reverse=False):
        try:
            self.q.put(("done", rid) + translate_ex(text, cfg, reverse=reverse))
        except Exception as exc:  # noqa: BLE001
            self.q.put(("error", rid, short_error(exc)))

    def _on_done(self, rid, out, fix=""):
        if rid != self.req_id or not self.visible:
            return
        if self.mode == "reverse":
            self.busy = False
            self.border.config(bg=self.OK)
            self.result.config(text=out, fg=self.FG)
            self._set_status("-> VI   |   Esc / Enter / click ra ngoai: dong", self.OK)
            self._place()
            self._schedule_autohide(rid, int(float(self.cfg.get("reverse_show_s", 20)) * 1000))
            return
        try:
            pyperclip.copy(out)
        except Exception:
            self._on_error(rid, "Loi: khong ghi duoc clipboard")
            return
        self.border.config(bg=self.OK)
        self._set_status("Da copy: " + out, self.OK)
        orig = self.pending_text
        self.last = (orig, fix, time.monotonic()) if fix else None
        if fix and self.cfg.get("show_fix", True) and not vn_assist.same_text(fix, orig):
            self.vid += 1  # HUD khong lay focus -> van Ctrl+V vao game/chat ngay duoc
            self._hud_show(
                "Hieu la:   (sai? 2x %s roi Tab de sua)" % key_label(self.cfg.get("trigger_key")),
                self.OK, vi=fix, out=out,
            )
            self._hud_autohide(self.vid, int(float(self.cfg.get("show_fix_s") or 4) * 1000))
        if self.cfg.get("beep", True):
            try:
                import winsound

                winsound.MessageBeep(winsound.MB_OK)
            except Exception:
                pass
        self.root.after(150, lambda: self.hide() if rid == self.req_id else None)

    def _on_error(self, rid, msg):
        if rid != self.req_id or not self.visible:
            return
        self.busy = False
        self.border.config(bg=self.ERR)
        if self.mode == "reverse":
            self.result.config(text="")
            self.result.pack_forget()
            self._set_status("-> VI   |   " + msg + "   (Esc: dong)", self.ERR)
            self._place()
            self._schedule_autohide(rid, 6000)
            return
        self._set_status(msg + "   (Enter: thu lai, 2x %s: huy)" % key_label(self.cfg.get("trigger_key")), self.ERR)
        self.entry.config(state="normal")
        self.entry.focus_set()
        self.entry.icursor("end")

    # ---- hotkey capture
    def start_capture(self):
        self.hide()
        self.capturing = True
        self.border.config(bg=self.ERR)
        self.entry.delete(0, "end")
        self.entry.config(state="disabled")
        self._set_status("Nhan phim kich hoat moi...   (Esc: huy)", self.ERR)
        self._place()
        self.root.deiconify()
        self.visible = True
        self.root.lift()

    def _on_captured(self, name):
        if not self.capturing:
            return
        self.capturing = False
        if name and name != "esc":
            self.cfg["trigger_key"] = name
            try:
                save_config(self.cfg)
                self.cfg_mtime = config_mtime()
            except OSError:
                pass
            self.detector.configure(trigger_names(name), self.cfg.get("double_tap_ms", 350))
            self.border.config(bg=self.OK)
            self._set_status("Phim moi: %s (bam 2 lan)" % name, self.OK)
            self.root.after(900, self.hide)
        else:
            self.hide()

    # ---- global key listener (CHI NGHE, khong phat phim)
    def _start_listener(self):
        def on_press(key):
            if not self.capturing:
                name = key_name(key)
                self.detector.press(name)
                self.rev_detector.press(name)
                if name in self.voice_names and not self.voice_down:  # bo qua auto-repeat
                    self.voice_down = True
                    self.q.put(("voice_down",))

        def on_release(key):
            name = key_name(key)
            if name in self.voice_names and self.voice_down:
                self.voice_down = False
                self.q.put(("voice_up",))
            if self.capturing:
                if name:
                    self.q.put(("captured", name))
                return
            if self.detector.release(name):
                self.q.put(("show",))
            elif self.rev_detector.release(name):
                self.q.put(("reverse",))

        self.listener = keyboard.Listener(on_press=on_press, on_release=on_release)
        self.listener.daemon = True
        self.listener.start()

    # ---- tray
    def _start_tray(self):
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((2, 2, 62, 62), radius=12, fill=(15, 25, 35, 255))
        red = (255, 70, 85, 255)
        d.ellipse((11, 9, 51, 49), outline=red, width=8)  # chu Q
        d.line((36, 36, 53, 55), fill=red, width=9)
        menu = pystray.Menu(
            pystray.MenuItem("Mo o dich (VI -> ngon ngu dang chon)", lambda: self.q.put(("show",)), default=True),
            pystray.MenuItem("Dich Clipboard (-> VI)", lambda: self.q.put(("reverse",))),
            pystray.MenuItem(
                "Ngon ngu dich",
                pystray.Menu(*[
                    pystray.MenuItem(
                        LANGS[l][1],
                        (lambda l: lambda: self.q.put(("lang", l)))(l),
                        checked=(lambda l: lambda item: lang_of(self.cfg) == l)(l),
                        radio=True,
                    )
                    for l in LANGS
                ]),
            ),
            pystray.MenuItem(
                lambda item: "Dich giong noi (giu %s)" % key_label(self.cfg.get("voice_key")),
                lambda: self.q.put(("voice_toggle",)),
                checked=lambda item: bool(self.cfg.get("voice_enabled", True)),
            ),
            pystray.MenuItem("Doi phim tat", lambda: self.q.put(("capture",))),
            pystray.MenuItem("Mo file cau hinh (config.json)", lambda: self.q.put(("open_cfg",))),
            pystray.MenuItem("Tu dien rieng (user_dict.json)", lambda: self.q.put(("open_dict",))),
            pystray.MenuItem("Cac cau da sua (learned.json)", lambda: self.q.put(("open_learned",))),
            pystray.MenuItem(
                "Khoi dong cung Windows",
                lambda: self.q.put(("autostart",)),
                checked=lambda item: autostart_enabled(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Thoat", lambda: self.q.put(("quit",))),
        )
        self.icon = pystray.Icon(APP_NAME, img, APP_NAME, menu)
        threading.Thread(target=self.icon.run, daemon=True).start()

    # ---- main-thread pump
    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                kind = msg[0]
                if kind == "show":
                    self.show()
                elif kind == "reverse":
                    self.show_reverse()
                elif kind == "done":
                    self._on_done(*msg[1:])
                elif kind == "error":
                    self._on_error(msg[1], msg[2])
                elif kind == "capture":
                    self.start_capture()
                elif kind == "captured":
                    self._on_captured(msg[1])
                elif kind == "lang":
                    self.cfg["target_lang"] = msg[1]
                    try:
                        save_config(self.cfg)
                        self.cfg_mtime = config_mtime()
                    except OSError:
                        pass
                    self.icon.update_menu()
                elif kind == "voice_down":
                    self.voice_press()
                elif kind == "voice_up":
                    self.voice_release()
                elif kind == "vtext":
                    self._on_vtext(msg[1], msg[2])
                elif kind == "vdone":
                    self._on_vdone(msg[1], msg[2], msg[3])
                elif kind == "verror":
                    self._on_verror(*msg[1:])
                elif kind == "voice_toggle":
                    self.cfg["voice_enabled"] = not self.cfg.get("voice_enabled", True)
                    if not self.cfg["voice_enabled"]:
                        self._voice_cancel()
                    try:
                        save_config(self.cfg)
                        self.cfg_mtime = config_mtime()
                    except OSError:
                        pass
                    self.icon.update_menu()
                elif kind == "autostart":
                    self.toggle_autostart()
                elif kind in ("open_dict", "open_learned"):
                    try:
                        if kind == "open_dict":
                            USER_DICT.ensure()
                        elif not os.path.exists(LEARNED.path):
                            LEARNED.save([])
                        os.startfile(USER_DICT.path if kind == "open_dict" else LEARNED.path)  # noqa: S606
                    except OSError:
                        pass
                elif kind == "open_cfg":
                    if not os.path.exists(CONFIG_PATH):
                        save_config(self.cfg)
                    os.startfile(CONFIG_PATH)  # noqa: S606
                elif kind == "quit":
                    self.quit()
                    return
        except queue.Empty:
            pass
        self.root.after(40, self._poll)

    def _watch_config(self):
        m = config_mtime()
        if m != self.cfg_mtime:  # sua config.json -> tu nap lai, khong can khoi dong lai
            self.cfg_mtime = m
            self.cfg = load_config()
            self._sync_autostart()
            self.detector.configure(
                trigger_names(self.cfg.get("trigger_key")), self.cfg.get("double_tap_ms", 350)
            )
            self.rev_detector.configure(
                trigger_names(self.cfg.get("reverse_key") or "ctrl_r"),
                self.cfg.get("double_tap_ms", 350),
            )
            self.voice_names = trigger_names(self.cfg.get("voice_key") or "shift_r")
            self._last_warm = 0.0
            self.warm()
        self.root.after(1000, self._watch_config)

    def quit(self):
        try:
            self.recorder.stop()
        except Exception:
            pass
        try:
            self.listener.stop()
        except Exception:
            pass
        try:
            self.icon.stop()
        except Exception:
            pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def main():
    # Chi cho chay 1 ban
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\QuickTranslate_single")
    if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    App().run()
    del mutex


if __name__ == "__main__":
    main()
