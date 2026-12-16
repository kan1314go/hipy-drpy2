# -*- coding: utf-8 -*-
"""
糖心VLOG - SolisReel / TVBox Python 源
由海阔视界规则转换，支持：
- 零第三方依赖（内置纯 Python AES-128/256 CBC/ECB 兜底，有 pycryptodome/cryptography 时自动加速）
- 自动引导获取 token_txvlog 与 2002 过期自动刷新、线路自动探测
- 精选/分类/典藏/国产(navFilter 筛选与标签)/短剧(多集)/Vlog/专属/社区视频/UP主
- 内置本地 127.0.0.1 代理自动解密 .bnc (AES-128-ECB) 封面图片
"""

import base64
import collections
import gzip
import hashlib
import hmac
import json
import os
import re
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from base.spider import Spider

# =====================================================================
# 协议常量
# =====================================================================
UA = "Dart/3.12 (dart:io)"
SIGN_PREFIX = "2DCiXDoNmuQrJjxktdLPy5cXcVhoC5pw"
SESSION = "2bd557a935cc4f889d4a13c689d5051f"
FP = "45f96859303705101251d93fe9d3adc59bf7d6d768be80860e8695cc40cbb983"
SECRET = "45f6af497734161d"
DEVICE_ID = "4310ced81499c24b"
IMG_KEY = b"525202f9149e061d"
VERSION = "4.79.0"
SDK = "1.4.8"
FPV = "3.0.0"

HOSTS = [
    "api.0yhxyky2v099lb9.com",
    "w5r.ogrj4sml9o.com",
    "voi.w9xntvyv4y.com",
    "vtd.mjjvv8hckz.com",
    "2uo.37qq1vajex.com",
    "jnd.hkcch70le4.com",
    "k0f.55txli9922.com",
]

BOX_HOSTS = [
    "38.46.10.6",
    "38.46.10.2",
    "38.46.10.3",
    "38.46.10.4",
    "38.46.10.5",
    "168.76.70.26",
    "168.76.70.27",
    "168.76.70.28",
    "168.76.70.29",
    "168.76.70.30",
]
BOX_KEY = b"8992d27bceae2962"
BOX_IV = b"62233532ac9029c6"
BOX_SALT = "1f2b2cd0f9503f960c2ad3f0194b4175"


# =====================================================================
# AES-128 / AES-256 (CBC & ECB) —— 优先 C 扩展，缺失时自动回退纯 Python
# =====================================================================
_AES_BACKEND = None
try:
    from Crypto.Cipher import AES as _PyCryptoAES  # type: ignore

    _AES_BACKEND = "pycryptodome"
except Exception:
    try:
        from cryptography.hazmat.primitives.ciphers import (  # type: ignore
            Cipher as _CgCipher,
            algorithms as _CgAlgo,
            modes as _CgModes,
        )

        _AES_BACKEND = "cryptography"
    except Exception:
        _AES_BACKEND = "pure"

# 纯 Python AES 表（仅在无 C 扩展时使用）
_SBOX = (
    0x63, 0x7C, 0x77, 0x7B, 0xF2, 0x6B, 0x6F, 0xC5, 0x30, 0x01, 0x67, 0x2B, 0xFE, 0xD7, 0xAB, 0x76,
    0xCA, 0x82, 0xC9, 0x7D, 0xFA, 0x59, 0x47, 0xF0, 0xAD, 0xD4, 0xA2, 0xAF, 0x9C, 0xA4, 0x72, 0xC0,
    0xB7, 0xFD, 0x93, 0x26, 0x36, 0x3F, 0xF7, 0xCC, 0x34, 0xA5, 0xE5, 0xF1, 0x71, 0xD8, 0x31, 0x15,
    0x04, 0xC7, 0x23, 0xC3, 0x18, 0x96, 0x05, 0x9A, 0x07, 0x12, 0x80, 0xE2, 0xEB, 0x27, 0xB2, 0x75,
    0x09, 0x83, 0x2C, 0x1A, 0x1B, 0x6E, 0x5A, 0xA0, 0x52, 0x3B, 0xD6, 0xB3, 0x29, 0xE3, 0x2F, 0x84,
    0x53, 0xD1, 0x00, 0xED, 0x20, 0xFC, 0xB1, 0x5B, 0x6A, 0xCB, 0xBE, 0x39, 0x4A, 0x4C, 0x58, 0xCF,
    0xD0, 0xEF, 0xAA, 0xFB, 0x43, 0x4D, 0x33, 0x85, 0x45, 0xF9, 0x02, 0x7F, 0x50, 0x3C, 0x9F, 0xA8,
    0x51, 0xA3, 0x40, 0x8F, 0x92, 0x9D, 0x38, 0xF5, 0xBC, 0xB6, 0xDA, 0x21, 0x10, 0xFF, 0xF3, 0xD2,
    0xCD, 0x0C, 0x13, 0xEC, 0x5F, 0x97, 0x44, 0x17, 0xC4, 0xA7, 0x7E, 0x3D, 0x64, 0x5D, 0x19, 0x73,
    0x60, 0x81, 0x4F, 0xDC, 0x22, 0x2A, 0x90, 0x88, 0x46, 0xEE, 0xB8, 0x14, 0xDE, 0x5E, 0x0B, 0xDB,
    0xE0, 0x32, 0x3A, 0x0A, 0x49, 0x06, 0x24, 0x5C, 0xC2, 0xD3, 0xAC, 0x62, 0x91, 0x95, 0xE4, 0x79,
    0xE7, 0xC8, 0x37, 0x6D, 0x8D, 0xD5, 0x4E, 0xA9, 0x6C, 0x56, 0xF4, 0xEA, 0x65, 0x7A, 0xAE, 0x08,
    0xBA, 0x78, 0x25, 0x2E, 0x1C, 0xA6, 0xB4, 0xC6, 0xE8, 0xDD, 0x74, 0x1F, 0x4B, 0xBD, 0x8B, 0x8A,
    0x70, 0x3E, 0xB5, 0x66, 0x48, 0x03, 0xF6, 0x0E, 0x61, 0x35, 0x57, 0xB9, 0x86, 0xC1, 0x1D, 0x9E,
    0xE1, 0xF8, 0x98, 0x11, 0x69, 0xD9, 0x8E, 0x94, 0x9B, 0x1E, 0x87, 0xE9, 0xCE, 0x55, 0x28, 0xDF,
    0x8C, 0xA1, 0x89, 0x0D, 0xBF, 0xE6, 0x42, 0x68, 0x41, 0x99, 0x2D, 0x0F, 0xB0, 0x54, 0xBB, 0x16,
)
_INV_SBOX = tuple(_SBOX.index(i) for i in range(256))
_RCON = (0x00, 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)


def _xtime(a):
    return ((a << 1) ^ 0x1B) & 0xFF if (a & 0x80) else (a << 1)


def _gmul(a, b):
    p = 0
    for _ in range(8):
        if b & 1:
            p ^= a
        a = _xtime(a)
        b >>= 1
    return p


class _PureAES:
    def __init__(self, key):
        nk = len(key) // 4
        nr = {4: 10, 6: 12, 8: 14}[nk]
        self.nr = nr
        w = [list(key[i : i + 4]) for i in range(0, len(key), 4)]
        for i in range(nk, 4 * (nr + 1)):
            temp = list(w[i - 1])
            if i % nk == 0:
                temp = [_SBOX[temp[1]] ^ _RCON[i // nk], _SBOX[temp[2]], _SBOX[temp[3]], _SBOX[temp[0]]]
            elif nk > 6 and i % nk == 4:
                temp = [_SBOX[b] for b in temp]
            w.append([w[i - nk][j] ^ temp[j] for j in range(4)])
        self.rkeys = [w[4 * r : 4 * (r + 1)] for r in range(nr + 1)]

    def encrypt_block(self, block):
        s = [[block[r + 4 * c] for c in range(4)] for r in range(4)]
        rk = self.rkeys
        for c in range(4):
            for r in range(4):
                s[r][c] ^= rk[0][c][r]
        for rnd in range(1, self.nr):
            for r in range(4):
                s[r] = [_SBOX[b] for b in s[r]]
            s[1] = s[1][1:] + s[1][:1]
            s[2] = s[2][2:] + s[2][:2]
            s[3] = s[3][3:] + s[3][:3]
            for c in range(4):
                a0, a1, a2, a3 = s[0][c], s[1][c], s[2][c], s[3][c]
                t = a0 ^ a1 ^ a2 ^ a3
                s[0][c] ^= t ^ _xtime(a0 ^ a1)
                s[1][c] ^= t ^ _xtime(a1 ^ a2)
                s[2][c] ^= t ^ _xtime(a2 ^ a3)
                s[3][c] ^= t ^ _xtime(a3 ^ a0)
            for c in range(4):
                for r in range(4):
                    s[r][c] ^= rk[rnd][c][r]
        for r in range(4):
            s[r] = [_SBOX[b] for b in s[r]]
        s[1] = s[1][1:] + s[1][:1]
        s[2] = s[2][2:] + s[2][:2]
        s[3] = s[3][3:] + s[3][:3]
        for c in range(4):
            for r in range(4):
                s[r][c] ^= rk[self.nr][c][r]
        return bytes(s[r][c] for c in range(4) for r in range(4))

    def decrypt_block(self, block):
        s = [[block[r + 4 * c] for c in range(4)] for r in range(4)]
        rk = self.rkeys
        for c in range(4):
            for r in range(4):
                s[r][c] ^= rk[self.nr][c][r]
        for rnd in range(self.nr - 1, 0, -1):
            s[1] = s[1][3:] + s[1][:3]
            s[2] = s[2][2:] + s[2][:2]
            s[3] = s[3][1:] + s[3][:1]
            for r in range(4):
                s[r] = [_INV_SBOX[b] for b in s[r]]
            for c in range(4):
                for r in range(4):
                    s[r][c] ^= rk[rnd][c][r]
            for c in range(4):
                a0, a1, a2, a3 = s[0][c], s[1][c], s[2][c], s[3][c]
                s[0][c] = _gmul(a0, 14) ^ _gmul(a1, 11) ^ _gmul(a2, 13) ^ _gmul(a3, 9)
                s[1][c] = _gmul(a0, 9) ^ _gmul(a1, 14) ^ _gmul(a2, 11) ^ _gmul(a3, 13)
                s[2][c] = _gmul(a0, 13) ^ _gmul(a1, 9) ^ _gmul(a2, 14) ^ _gmul(a3, 11)
                s[3][c] = _gmul(a0, 11) ^ _gmul(a1, 13) ^ _gmul(a2, 9) ^ _gmul(a3, 14)
        s[1] = s[1][3:] + s[1][:3]
        s[2] = s[2][2:] + s[2][:2]
        s[3] = s[3][1:] + s[3][:1]
        for r in range(4):
            s[r] = [_INV_SBOX[b] for b in s[r]]
        for c in range(4):
            for r in range(4):
                s[r][c] ^= rk[0][c][r]
        return bytes(s[r][c] for c in range(4) for r in range(4))


def _pkcs7_pad(data):
    pad_len = 16 - (len(data) % 16)
    return data + bytes([pad_len]) * pad_len


def _pkcs7_unpad(data, strict=True):
    if not data or len(data) % 16 != 0:
        if strict:
            raise ValueError("invalid padded length")
        return data
    pad_len = data[-1]
    if 1 <= pad_len <= 16 and data[-pad_len:] == bytes([pad_len]) * pad_len:
        return data[:-pad_len]
    if strict:
        raise ValueError("invalid PKCS7 padding")
    return data


def aes_cbc_encrypt(data, key, iv):
    padded = _pkcs7_pad(data)
    if _AES_BACKEND == "pycryptodome":
        return _PyCryptoAES.new(key, _PyCryptoAES.MODE_CBC, iv).encrypt(padded)
    if _AES_BACKEND == "cryptography":
        enc = _CgCipher(_CgAlgo.AES(key), _CgModes.CBC(iv)).encryptor()
        return enc.update(padded) + enc.finalize()
    aes = _PureAES(key)
    out = bytearray()
    prev = iv
    for i in range(0, len(padded), 16):
        blk = bytes(padded[i + j] ^ prev[j] for j in range(16))
        prev = aes.encrypt_block(blk)
        out.extend(prev)
    return bytes(out)


def aes_cbc_decrypt(data, key, iv):
    if _AES_BACKEND == "pycryptodome":
        raw = _PyCryptoAES.new(key, _PyCryptoAES.MODE_CBC, iv).decrypt(data)
    elif _AES_BACKEND == "cryptography":
        dec = _CgCipher(_CgAlgo.AES(key), _CgModes.CBC(iv)).decryptor()
        raw = dec.update(data) + dec.finalize()
    else:
        aes = _PureAES(key)
        out = bytearray()
        prev = iv
        for i in range(0, len(data), 16):
            blk = data[i : i + 16]
            pt = aes.decrypt_block(blk)
            out.extend(bytes(pt[j] ^ prev[j] for j in range(16)))
            prev = blk
        raw = bytes(out)
    return _pkcs7_unpad(raw, strict=True)


def aes_ecb_decrypt(data, key):
    # 对齐 16 字节块（兼容 NoPadding / PKCS7）
    n = (len(data) // 16) * 16
    if n <= 0:
        return data
    chunk = data[:n]
    if _AES_BACKEND == "pycryptodome":
        raw = _PyCryptoAES.new(key, _PyCryptoAES.MODE_ECB).decrypt(chunk)
    elif _AES_BACKEND == "cryptography":
        dec = _CgCipher(_CgAlgo.AES(key), _CgModes.ECB()).decryptor()
        raw = dec.update(chunk) + dec.finalize()
    else:
        aes = _PureAES(key)
        out = bytearray()
        for i in range(0, n, 16):
            out.extend(aes.decrypt_block(chunk[i : i + 16]))
        raw = bytes(out)
    return _pkcs7_unpad(raw, strict=False)


# =====================================================================
# 网络底层（原生二进制 POST/GET + SSL 容错）
# =====================================================================
def _unverified_ssl():
    ctx = ssl._create_unverified_context()
    ctx.options |= getattr(ssl, "OP_IGNORE_UNEXPECTED_EOF", 0x4)
    return ctx


def _http_bytes(url, headers=None, body=None, method="POST", timeout=15):
    req = urllib.request.Request(
        url,
        data=body if method.upper() not in ("GET", "HEAD") else None,
        headers=headers or {},
        method=method.upper(),
    )
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=_unverified_ssl())
    )
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.getcode(), resp.read(), dict(resp.info().items())
    except urllib.error.HTTPError as he:
        return he.code, he.read(), dict(he.headers.items()) if he.headers else {}


def _detect_image_mime(data):
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


# =====================================================================
# 本地 .bnc 图片解密代理（127.0.0.1 临时端口，供 SolisReel 直接加载封面）
# =====================================================================
_IMG_CACHE = collections.OrderedDict()
_IMG_CACHE_LOCK = threading.Lock()
_IMG_CACHE_MAX = 160
_PROXY_PORT = None
_PROXY_LOCK = threading.Lock()


def _fetch_and_decrypt_image(url):
    with _IMG_CACHE_LOCK:
        cached = _IMG_CACHE.get(url)
        if cached is not None:
            _IMG_CACHE.move_to_end(url)
            return cached
    code, raw, _ = _http_bytes(url, headers={"User-Agent": UA}, method="GET", timeout=15)
    if code != 200 or not raw:
        return None, "image/jpeg"
    bare = url.split("?", 1)[0].lower()
    data = aes_ecb_decrypt(raw, IMG_KEY) if bare.endswith(".bnc") else raw
    mime = _detect_image_mime(data)
    with _IMG_CACHE_LOCK:
        _IMG_CACHE[url] = (data, mime)
        if len(_IMG_CACHE) > _IMG_CACHE_MAX:
            _IMG_CACHE.popitem(last=False)
    return data, mime


class _ImgProxyHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        return

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path != "/img":
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        qs = urllib.parse.parse_qs(parsed.query)
        u_b64 = (qs.get("u") or [""])[0]
        if not u_b64:
            self.send_response(400)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        try:
            pad = "=" * (-len(u_b64) % 4)
            target_url = base64.urlsafe_b64decode(u_b64 + pad).decode("utf-8")
            data, mime = _fetch_and_decrypt_image(target_url)
            if not data:
                self.send_response(502)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(data)
        except Exception:
            self.send_response(500)
            self.send_header("Content-Length", "0")
            self.end_headers()


def _ensure_img_proxy():
    global _PROXY_PORT
    if _PROXY_PORT is not None:
        return _PROXY_PORT
    with _PROXY_LOCK:
        if _PROXY_PORT is not None:
            return _PROXY_PORT
        server = ThreadingHTTPServer(("127.0.0.1", 0), _ImgProxyHandler)
        _PROXY_PORT = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        return _PROXY_PORT


# =====================================================================
# Spider 主体
# =====================================================================
class Spider(Spider):
    def getName(self):
        return "糖心VLOG"

    def init(self, extend=""):
        self._lock = threading.Lock()
        self._host = HOSTS[0]
        self._token = ""
        self._info_cache = None
        self._ups_cache = None
        self._nf_cache = {}
        self._initialized = False

        # 支持通过 extend 传入自定义 host 或 token（JSON 或域名字符串）
        if extend:
            ext_str = str(extend).strip()
            if ext_str.startswith("{"):
                try:
                    cfg = json.loads(ext_str)
                    if cfg.get("host"):
                        self._host = str(cfg["host"]).strip()
                    if cfg.get("token"):
                        self._token = str(cfg["token"]).strip()
                except Exception:
                    pass
            elif "." in ext_str and " " not in ext_str:
                self._host = ext_str.replace("https://", "").replace("http://", "").strip("/")

    def isVideoFormat(self, url):
        return False

    def manualVideoCheck(self):
        return False

    # ---------- 引导与接口 ----------
    def _md5(self, text):
        return hashlib.md5(text.encode("utf-8")).hexdigest()

    def _fetch_box_token(self):
        for bh in BOX_HOSTS:
            try:
                ms = str(int(time.time() * 1000))
                sig = self._md5(f"/box/api/splash{ms}{BOX_SALT}")
                code, raw, hdrs = _http_bytes(
                    f"http://{bh}:6868/box/api/splash",
                    headers={
                        "user-agent": UA,
                        "time": ms,
                        "accept-encoding": "gzip",
                        "uuid": sig,
                    },
                    method="GET",
                    timeout=8,
                )
                if code != 200 or len(raw) < 40:
                    continue
                if hdrs.get("Content-Encoding", "").lower() == "gzip" or raw[:2] == b"\x1f\x8b":
                    try:
                        raw = gzip.decompress(raw)
                    except Exception:
                        pass
                txt = raw.decode("utf-8", errors="ignore").strip()
                if txt.startswith('"'):
                    try:
                        txt = json.loads(txt)
                    except Exception:
                        pass
                b64_clean = re.sub(r"[^A-Za-z0-9+/=]", "", str(txt))
                enc = base64.b64decode(b64_clean)
                if len(enc) < 64:
                    continue
                pt = aes_cbc_decrypt(enc, BOX_KEY, BOX_IV)
                if len(pt) > 2 and pt[:2] == b"\x1f\x8b":
                    pt = gzip.decompress(pt)
                obj = json.loads(pt.decode("utf-8"))
                tokens = (obj.get("data") or {}).get("token") or []
                for item in tokens:
                    if item.get("name") == "token_txvlog" and item.get("token"):
                        return str(item["token"])
            except Exception:
                continue
        return ""

    def _ensure_token(self, force=False):
        if self._token and not force:
            return self._token
        tok = self._fetch_box_token()
        if tok:
            self._token = tok
        return self._token

    def _ensure_init(self):
        if self._initialized and self._info_cache:
            return
        with self._lock:
            if self._initialized and self._info_cache:
                return
            self._ensure_token()
            candidates = [self._host] + [h for h in HOSTS if h != self._host]
            for h in candidates:
                self._host = h
                d = self._api("txapi/system/info", None, retry=0)
                if isinstance(d, dict) and d.get("version"):
                    self._info_cache = d
                    self._initialized = True
                    return
            self._host = candidates[0]
            self._initialized = True

    def _headers(self, uid, ms, sign):
        return {
            "user-agent": UA,
            "accept-encoding": "gzip",
            "Accept": "*/*",
            "Connection": "keep-alive",
            "time": ms,
            "systemname": "Android",
            "devicebrand": "nubia",
            "systemversion": "9",
            "devicetype": "android",
            "devicemodel": "NX729J",
            "devicefingerprint": FP,
            "fpversion": FPV,
            "sdkversion": SDK,
            "version": VERSION,
            "sessionid": SESSION,
            "requestid": uid,
            "content-type": "application/json",
            "sign": sign,
        }

    def _api_raw(self, path, data):
        host = self._host
        uid = str(uuid.uuid4())
        ms = str(int(time.time() * 1000))
        sign = f"{self._md5(f'{SIGN_PREFIX}|{SESSION}|{uid}|{ms}|{host}/{path}')}_{ms}"
        key = hmac.new(
            SECRET.encode("utf-8"),
            bytes.fromhex(uid.replace("-", "")),
            hashlib.sha256,
        ).digest()
        iv = os.urandom(16)
        payload = {
            "token": self._token,
            "deviceId": DEVICE_ID,
            "data": data,
        }
        plain = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        gz = gzip.compress(plain)
        body = iv + aes_cbc_encrypt(gz, key, iv)
        url = f"https://{host}/{path}"
        code, resp_bytes, _ = _http_bytes(
            url, headers=self._headers(uid, ms, sign), body=body, method="POST", timeout=18
        )
        if code != 200 or len(resp_bytes) < 32:
            return None
        pt = aes_cbc_decrypt(resp_bytes[16:], key, resp_bytes[:16])
        if len(pt) > 2 and pt[:2] == b"\x1f\x8b":
            pt = gzip.decompress(pt)
        return json.loads(pt.decode("utf-8"))

    def _api(self, path, data=None, retry=1):
        for i in range((retry or 0) + 1):
            try:
                obj = self._api_raw(path, data)
            except Exception:
                obj = None
            if not isinstance(obj, dict):
                return None
            if obj.get("status") == "y":
                return obj.get("data")
            if obj.get("errorCode") == 2002 and i == 0:
                self._token = ""
                self._info_cache = None
                if self._ensure_token(force=True):
                    continue
            return None
        return None

    def _info(self):
        if self._info_cache:
            return self._info_cache
        d = self._api("txapi/system/info", None, retry=1)
        if isinstance(d, dict):
            self._info_cache = d
        return self._info_cache or {}

    def _ups(self):
        if self._ups_cache is not None:
            return self._ups_cache
        out = []
        try:
            blocks = self._api("txapi/movie/navBlock", {"id": "4", "page": 1}) or []
            for b in blocks:
                if str(b.get("id")) == "-1":
                    continue
                hid = (b.get("filter") or {}).get("home_id")
                if hid:
                    out.append({"id": str(hid), "name": b.get("name") or str(hid)})
                if len(out) >= 12:
                    break
        except Exception:
            pass
        self._ups_cache = out
        return out

    def _nav_filter(self, kind, nav_id):
        key = f"{kind}_{nav_id}"
        if key in self._nf_cache:
            return self._nf_cache[key]
        d = self._api(f"txapi/{kind}/navFilter", {"id": str(nav_id)})
        if isinstance(d, dict):
            self._nf_cache[key] = d
            return d
        return {}

    # ---------- URL 与卡片格式化 ----------
    def _abs(self, u):
        if not u:
            return ""
        s = str(u).strip()
        if s.startswith("http://") or s.startswith("https://"):
            return s
        return f"https://{self._host}{'' if s.startswith('/') else '/'}{s}"

    def _pic(self, u):
        if not u:
            return ""
        s = self._abs(u)
        bare = s.split("?", 1)[0].lower()
        if not bare.endswith(".bnc"):
            return s
        port = _ensure_img_proxy()
        enc = base64.urlsafe_b64encode(s.encode("utf-8")).decode("ascii").rstrip("=")
        return f"http://127.0.0.1:{port}/img?u={enc}"

    def _vod_card(self, it):
        vid = str(it.get("id") or "")
        parts = []
        if it.get("duration"):
            parts.append(str(it["duration"]))
        click = str(it.get("click") or "")
        if click:
            parts.append(click if click.endswith("播放") else f"{click}播放")
        if it.get("pay_type") == "vip":
            parts.append("VIP")
        return {
            "vod_id": f"v#{vid}",
            "vod_name": str(it.get("name") or ""),
            "vod_pic": self._pic(it.get("img") or ""),
            "vod_remarks": " · ".join(parts),
        }

    def _up_card(self, uid, name, head):
        return {
            "vod_id": f"u#{uid}",
            "vod_name": f"UP·{name or uid}",
            "vod_pic": self._pic(head or ""),
            "vod_remarks": "UP主页",
        }

    def _post_card(self, it):
        title = str(it.get("title") or "").strip()
        if not title:
            raw_content = re.sub(r"<[^>]+>", "", str(it.get("content") or ""))
            title = re.sub(r"\s+", " ", raw_content).strip()[:40]
        pic = ""
        imgs = it.get("images") or []
        vids = it.get("videos") or []
        actor = it.get("actor") or {}
        if vids and isinstance(vids[0], dict):
            pic = vids[0].get("img") or ""
        if not pic and imgs and isinstance(imgs[0], dict):
            pic = imgs[0].get("url") or imgs[0].get("img") or ""
        if not pic and isinstance(actor, dict):
            pic = actor.get("headico") or ""
        parts = []
        if actor.get("nickname"):
            parts.append(f"@{actor['nickname']}")
        if vids:
            parts.append(f"{len(vids)}视频")
        if it.get("love"):
            parts.append(f"{it['love']}赞")
        return {
            "vod_id": f"pa#{it.get('id') or ''}",
            "vod_name": title or "社区视频",
            "vod_pic": self._pic(pic),
            "vod_remarks": " · ".join(parts),
        }

    def _std_order_filter(self):
        return [
            {
                "key": "order",
                "name": "排序",
                "value": [
                    {"n": "最新", "v": "new"},
                    {"n": "最热", "v": "hot"},
                    {"n": "最多播放", "v": "click"},
                    {"n": "最多收藏", "v": "favorite"},
                ],
            }
        ]

    # ---------- TVBox / SolisReel 标准接口 ----------
    def homeContent(self, filter=False):
        self._ensure_init()
        info = self._info()
        classes = []
        filters = {}

        # 1. 主视频导航 (movie_nav)
        for item in info.get("movie_nav") or []:
            nid = str(item.get("id") or "")
            if not nid or nid == "-1":
                continue
            is_nf = str(item.get("style") or "") == "video_3"
            tid = f"{'nf#' if is_nf else 'mv#'}{nid}"
            classes.append({"type_id": tid, "type_name": str(item.get("name") or nid)})
            if filter:
                if is_nf:
                    nf = self._nav_filter("movie", nid)
                    f_list = []
                    nf_filters = nf.get("filters") or []
                    if isinstance(nf_filters, list) and nf_filters:
                        f_list.append(
                            {
                                "key": "fl_idx",
                                "name": "排序",
                                "value": [
                                    {"n": str(x.get("name") or f"选项{idx + 1}"), "v": str(idx)}
                                    for idx, x in enumerate(nf_filters)
                                    if isinstance(x, dict)
                                ],
                            }
                        )
                    nf_tags = nf.get("tags") or []
                    if isinstance(nf_tags, list) and nf_tags:
                        tag_vals = [{"n": "全部", "v": ""}] + [
                            {"n": str(t.get("name") or t.get("id")), "v": str(t.get("id"))}
                            for t in nf_tags[:20]
                            if isinstance(t, dict) and t.get("id") is not None
                        ]
                        f_list.append({"key": "tag_id", "name": "标签", "value": tag_vals})
                    if f_list:
                        filters[tid] = f_list
                else:
                    filters[tid] = self._std_order_filter()

        # 2. 短剧导航 (short_nav)
        for item in info.get("short_nav") or []:
            f0 = ((item.get("filter") or [{}])[0] or {})
            cat_id = (f0.get("filter") or {}).get("cat_id") or item.get("id")
            if cat_id is None:
                continue
            tid = f"sh#{cat_id}"
            classes.append({"type_id": tid, "type_name": f"短剧·{item.get('name') or cat_id}"})
            if filter:
                filters[tid] = self._std_order_filter()

        # 3. Vlog
        classes.append({"type_id": "vl#0", "type_name": "Vlog"})
        if filter:
            filters["vl#0"] = self._std_order_filter()

        # 4. 专属导航 (dark_nav)
        for item in info.get("dark_nav") or []:
            nid = str(item.get("id") or "")
            if not nid or nid == "-1":
                continue
            tid = f"mv#{nid}"
            classes.append({"type_id": tid, "type_name": f"专属·{item.get('name') or nid}"})
            if filter:
                filters[tid] = self._std_order_filter()

        # 5. 社区导航 (post_nav，仅展示含视频的帖子或可进入查看)
        for item in info.get("post_nav") or []:
            nid = str(item.get("id") or "")
            if not nid:
                continue
            tid = f"pa#{nid}"
            classes.append({"type_id": tid, "type_name": f"社区·{item.get('name') or nid}"})

        # 6. 热门 UP 主
        for up in self._ups():
            tid = f"u#{up['id']}"
            classes.append({"type_id": tid, "type_name": f"UP·{up['name']}"})
            if filter:
                filters[tid] = self._std_order_filter()

        # 首页推荐列表
        home_list = self.homeVideoContent().get("list", [])
        return {"class": classes, "filters": filters, "list": home_list}

    def homeVideoContent(self):
        self._ensure_init()
        blocks = self._api("txapi/movie/navBlock", {"id": "1", "page": 1}) or []
        vods = []
        seen = set()
        for b in blocks:
            if str(b.get("id")) == "-1":
                continue
            for it in b.get("items") or []:
                if it.get("type") == "video" and it.get("id"):
                    vid = str(it["id"])
                    if vid not in seen:
                        seen.add(vid)
                        vods.append(self._vod_card(it))
        return {"list": vods}

    def categoryContent(self, tid, pg, filter, extend):
        self._ensure_init()
        try:
            page = int(pg)
        except Exception:
            page = 1
        ext = extend if isinstance(extend, dict) else {}
        order = str(ext.get("order") or "new")

        parts = str(tid or "mv#1").split("#", 1)
        mode = parts[0]
        arg = parts[1] if len(parts) > 1 else ""

        vods = []
        pagecount = page

        if mode == "mv":
            blocks = self._api("txapi/movie/navBlock", {"id": arg, "page": page}) or []
            seen = set()
            for b in blocks:
                if str(b.get("id")) == "-1":
                    continue
                fl = b.get("filter") or {}
                its = b.get("items") or []
                has_v = False
                for it in its:
                    if it.get("type") == "video" and it.get("id"):
                        has_v = True
                        vid = str(it["id"])
                        if vid not in seen:
                            seen.add(vid)
                            vods.append(self._vod_card(it))
                if not has_v and fl.get("home_id"):
                    hid = str(fl["home_id"])
                    if f"u:{hid}" not in seen:
                        seen.add(f"u:{hid}")
                        vods.append(self._up_card(hid, b.get("name") or hid, ""))
                elif not has_v:
                    for it in its:
                        if it.get("type") == "user" and it.get("id"):
                            uid = str(it["id"])
                            if f"u:{uid}" not in seen:
                                seen.add(f"u:{uid}")
                                vods.append(self._up_card(uid, it.get("nickname") or uid, it.get("headico") or ""))
            pagecount = page + 1 if blocks else page

        elif mode == "nf":
            nf = self._nav_filter("movie", arg)
            nf_filters = nf.get("filters") or []
            req = {}
            if isinstance(nf_filters, list) and nf_filters:
                try:
                    fl_idx = int(ext.get("fl_idx") or 0)
                except Exception:
                    fl_idx = 0
                if fl_idx < 0 or fl_idx >= len(nf_filters):
                    fl_idx = 0
                base_fl = (nf_filters[fl_idx] or {}).get("filter") or {}
                if isinstance(base_fl, dict):
                    req.update(base_fl)
            tag_id = str(ext.get("tag_id") or "").strip()
            if tag_id:
                req["tag_id"] = tag_id
            req["page"] = page
            req.setdefault("canvas", "long")
            res = self._api("txapi/search/movie", req) or {}
            for it in res.get("data") or []:
                if it.get("type") == "ad" or not it.get("duration"):
                    continue
                vods.append(self._vod_card(it))
            pagecount = int(res.get("last_page") or page)

        elif mode == "sh":
            res = self._api(
                "txapi/search/movie",
                {"page": page, "position": "short", "cat_id": arg, "order": order},
            ) or {}
            for it in res.get("data") or []:
                if it.get("type") == "ad":
                    continue
                vods.append(self._vod_card(it))
            pagecount = int(res.get("last_page") or page)

        elif mode == "vl":
            res = self._api(
                "txapi/search/movie",
                {"page": page, "short": "y", "order": order, "rand": "y"},
            ) or {}
            for it in res.get("data") or []:
                if it.get("type") == "ad":
                    continue
                vods.append(self._vod_card(it))
            pagecount = int(res.get("last_page") or page)

        elif mode == "u":
            res = self._api(
                "txapi/search/movie",
                {"page": page, "home_id": arg, "order": order, "page_size": "20"},
            ) or {}
            for it in res.get("data") or []:
                if it.get("type") == "ad" or not it.get("duration"):
                    continue
                vods.append(self._vod_card(it))
            pagecount = int(res.get("last_page") or page)

        elif mode == "pa":
            nf = self._nav_filter("post", arg)
            req = {}
            fls = nf.get("filters")
            if isinstance(fls, dict):
                req.update(fls)
            req["page"] = page
            req.setdefault("position", "normal")
            res = self._api("txapi/search/post", req) or {}
            for it in res.get("data") or []:
                if it.get("type") in ("ad", "app") or it.get("ad_items"):
                    continue
                if not it.get("videos"):
                    continue
                vods.append(self._post_card(it))
            pagecount = int(res.get("last_page") or page)

        return {
            "list": vods,
            "page": page,
            "pagecount": max(pagecount, page),
            "limit": 20,
            "total": max(pagecount, page) * 20,
        }

    def detailContent(self, ids):
        self._ensure_init()
        if not ids:
            return {"list": []}
        raw_id = str(ids[0])

        # UP 主主页详情：列出其最新作品作为播放列表
        if raw_id.startswith("u#"):
            return self._detail_up(raw_id[2:])

        # 社区帖子详情
        if raw_id.startswith("pa#"):
            return self._detail_post(raw_id[3:])

        vid = raw_id[2:] if raw_id.startswith("v#") else raw_id
        d = self._api("txapi/movie/detail", {"id": vid})
        if not isinstance(d, dict):
            return {"list": []}

        actors = [
            str(a.get("nickname") or a.get("username") or "")
            for a in (d.get("actors") or [])[:5]
            if isinstance(a, dict)
        ]
        actors = [a for a in actors if a]

        meta = []
        meta.append("VIP" if d.get("pay_type") == "vip" else "免费")
        if d.get("duration"):
            meta.append(str(d["duration"]))
        click = str(d.get("click") or "")
        if click:
            meta.append(click if click.endswith("播放") else f"{click}播放")

        vid0 = str(d.get("id") or vid)
        eps = []
        for grp in d.get("links") or []:
            for item in grp.get("items") or []:
                eps.append(item)

        if len(eps) > 1:
            play_from = "糖心短剧"
            ep_strs = []
            for idx, ep in enumerate(eps):
                ep_name = str(ep.get("name") or f"第{idx + 1}集")
                if str(ep.get("status") or "") == "locked":
                    ep_name += " 🔒"
                ep_id = str(ep.get("id") or "")
                ep_strs.append(f"{ep_name}$ep|{vid0}|{ep_id}")
            play_url = "#".join(ep_strs)
        else:
            links = d.get("play_links") or []
            from_list = []
            url_list = []
            if links:
                for idx, ln in enumerate(links):
                    lname = str(ln.get("name") or f"线路{idx + 1}")
                    from_list.append(lname)
                    url_list.append(f"正片$mv|{vid0}|{idx}")
            else:
                from_list.append("糖心")
                url_list.append(f"正片$mv|{vid0}|0")
            play_from = "$$$".join(from_list)
            play_url = "$$$".join(url_list)

        intro = str(d.get("description") or "")
        if len(eps) > 1:
            tips = str(d.get("links_tips") or f"共 {len(eps)} 集")
            intro = f"{intro}\n{tips}".strip()

        vod = {
            "vod_id": f"v#{vid0}",
            "vod_name": str(d.get("name") or ""),
            "vod_pic": self._pic(d.get("img") or ""),
            "type_name": str(d.get("cat_name") or ""),
            "vod_actor": "、".join(actors),
            "vod_remarks": " · ".join(meta),
            "vod_content": intro,
            "vod_play_from": play_from,
            "vod_play_url": play_url,
        }
        return {"list": [vod]}

    def _detail_up(self, hid):
        res = self._api(
            "txapi/search/movie",
            {"page": 1, "home_id": hid, "order": "new", "page_size": "30"},
        ) or {}
        items = res.get("data") or []
        nick, head = "", ""
        if items:
            u0 = ((items[0].get("user_id") or [{}])[0] or {})
            if isinstance(u0, dict):
                nick = str(u0.get("nickname") or "")
                head = str(u0.get("headico") or "")
        ep_strs = []
        for it in items:
            if not it.get("id") or it.get("type") == "ad" or not it.get("duration"):
                continue
            name = str(it.get("name") or it["id"]).replace("$", " ").replace("#", " ")[:40]
            ep_strs.append(f"{name}$mv|{it['id']}|0")
        total = res.get("total") or len(ep_strs)
        vod = {
            "vod_id": f"u#{hid}",
            "vod_name": f"UP·{nick or hid}",
            "vod_pic": self._pic(head),
            "type_name": "UP主页",
            "vod_actor": nick or hid,
            "vod_remarks": f"共 {total} 部作品",
            "vod_content": f"UP主：{nick or hid}\n作品总数：{total}（当前展示最新 {len(ep_strs)} 部）",
            "vod_play_from": "UP作品",
            "vod_play_url": "#".join(ep_strs) if ep_strs else f"暂无作品$mv|{hid}|0",
        }
        return {"list": [vod]}

    def _detail_post(self, pid):
        d = self._api("txapi/post/detail", {"id": pid}) or {}
        actor = d.get("actor") or {}
        title = str(d.get("title") or "").strip()
        txt = re.sub(r"<br\s*/?>|</p>", "\n", str(d.get("content") or ""), flags=re.I)
        txt = re.sub(r"<[^>]+>", "", txt).replace("&nbsp;", " ").strip()
        if not title:
            title = txt[:40] or f"社区视频 {pid}"
        vids = d.get("videos") or []
        imgs = d.get("images") or []
        cover = ""
        if vids and isinstance(vids[0], dict):
            cover = vids[0].get("img") or ""
        elif imgs and isinstance(imgs[0], dict):
            cover = imgs[0].get("url") or imgs[0].get("img") or ""
        else:
            cover = actor.get("headico") or ""
        ep_strs = [
            f"视频{idx + 1}$post|{pid}|{idx}" for idx in range(len(vids))
        ]
        vod = {
            "vod_id": f"pa#{pid}",
            "vod_name": title,
            "vod_pic": self._pic(cover),
            "type_name": "社区视频",
            "vod_actor": str(actor.get("nickname") or ""),
            "vod_remarks": str(d.get("created_at") or ""),
            "vod_content": txt[:2000],
            "vod_play_from": "社区视频",
            "vod_play_url": "#".join(ep_strs),
        }
        return {"list": [vod]}

    def searchContent(self, key, quick=False, pg="1"):
        self._ensure_init()
        try:
            page = int(pg)
        except Exception:
            page = 1
        vods = []
        if page <= 1 and key:
            try:
                du = self._api("txapi/search/up", {"page": 1, "keywords": key}) or {}
                for u in (du.get("data") or [])[:6]:
                    if isinstance(u, dict) and u.get("id"):
                        vods.append(
                            self._up_card(
                                str(u["id"]),
                                u.get("nickname") or u.get("username") or "",
                                u.get("headico") or "",
                            )
                        )
            except Exception:
                pass
        res = self._api(
            "txapi/search/movie",
            {"page": page, "keywords": key, "order": "new"},
        ) or {}
        for it in res.get("data") or []:
            if it.get("type") == "ad":
                continue
            vods.append(self._vod_card(it))
        return {"list": vods, "page": page}

    def playerContent(self, flag, id, vipFlags=None):
        self._ensure_init()
        raw = str(id or "")
        play_url = ""

        if raw.startswith("ep|"):
            _, vid, lid = (raw.split("|", 2) + ["", ""])[:3]
            d = self._api("txapi/movie/detail", {"id": vid, "lid": lid}) or {}
            for ln in d.get("play_links") or []:
                u = self._abs(ln.get("m3u8_url") or ln.get("hevc_url") or "")
                if u.startswith("http"):
                    play_url = u
                    break

        elif raw.startswith("post|"):
            _, pid, idx_s = (raw.split("|", 2) + ["", "0"])[:3]
            d = self._api("txapi/post/detail", {"id": pid}) or {}
            vids = d.get("videos") or []
            try:
                idx = int(idx_s)
            except Exception:
                idx = 0
            if vids:
                idx = idx if 0 <= idx < len(vids) else 0
                u = self._abs((vids[idx] or {}).get("url") or "")
                if u.startswith("http"):
                    play_url = u

        else:
            if raw.startswith("mv|"):
                _, vid, idx_s = (raw.split("|", 2) + ["", "0"])[:3]
                try:
                    idx = int(idx_s)
                except Exception:
                    idx = 0
            else:
                vid = raw[2:] if raw.startswith("v#") else raw
                idx = 0
            d = self._api("txapi/movie/detail", {"id": vid}) or {}
            links = d.get("play_links") or []
            if links:
                chosen = links[idx] if 0 <= idx < len(links) else links[0]
                u = self._abs(chosen.get("m3u8_url") or chosen.get("hevc_url") or "")
                if not u.startswith("http"):
                    for ln in links:
                        cand = self._abs(ln.get("m3u8_url") or ln.get("hevc_url") or "")
                        if cand.startswith("http"):
                            u = cand
                            break
                if u.startswith("http"):
                    play_url = u

        return {
            "parse": 0,
            "playUrl": "",
            "url": play_url,
            "header": {"User-Agent": UA},
        }

    def localProxy(self, param):
        u_b64 = (param or {}).get("u") or ""
        url = (param or {}).get("url") or ""
        if u_b64 and not url:
            pad = "=" * (-len(u_b64) % 4)
            url = base64.urlsafe_b64decode(u_b64 + pad).decode("utf-8")
        if not url:
            return [400, "text/plain", b"", {}]
        data, mime = _fetch_and_decrypt_image(url)
        if not data:
            return [502, "text/plain", b"", {}]
        return [200, mime, data, {"Cache-Control": "public, max-age=86400"}]