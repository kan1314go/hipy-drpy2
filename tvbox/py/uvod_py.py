#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
安博影视 / UP影视（www.uvod.tv · 包名 com.ubdata.uvod · 版本 2.5.9）
TVBox py 插件（Spider 结构）

—— 反编译 + 接口还原出来的协议 ——
· 配置入口：http://cc.ubdata.info/cc/vodconfig/vod_url_config.json
  返回 api_urls 列表（原 APK 的接口域名），网页版的接口是 https://api.ub1818.com
· 请求体：AES-128-CBC(key=随机 16 字符, iv=abcdefghijklmnop, PKCS7) + "." +
          RSA(PKCS1v15, 服务端公钥) 加密同一个 key   —— 两个 base64 拼起来
· 响应体：同一格式返回，用内置客户端私钥解出 key，再 AES-CBC 解密
· 签名头：X-TOKEN=token、X-TIMESTAMP=毫秒、X-SIGNATURE=md5(token-query-timestamp)
          query = 参数按键名排序后 urlencode 再整体转小写
· 接口：/video/category 分类、/video/list 列表（也当搜索用，带 keyword）、
        /video/info 详情（含 video_fragment_list 分集）、
        /video/source 取流（video_id + video_fragment_id），
        /video/latest 最新、/video/rank 排行、/banner 轮播
· 登录：TV 版走的是「机器码」——POST /passport/signin {"mac":"AA:BB:CC:DD:EE:FF"}
        服务端只校验 mac 的格式（12 位十六进制、带冒号），任何 mac 都能换到 token，
        不传 mac 或格式不对回 {"error":200,"message":"mac错误"}。
        token 有效期给到很久（expired_time 是 2027 年），带着它 /video/* 才不出 21。
· 取流返回带签名的 m3u8，直连可拉，不需要额外 header

机器码取值顺序：配置里填的 mac → 本机网卡（/sys/class/net/*/address）→ uuid.getnode()。

TVBox 用法：源里挂这个 py，接口填 py 文件名即可；
要指定机器码就在源配置里写 {"mac":"AA:BB:CC:DD:EE:FF"}。
"""
import base64
import hashlib
import json
import re
import secrets
import ssl
import string
import time
import urllib.parse
import urllib.request

API_BASE = "https://api.ub1818.com"          # 网页版接口（游客也能取内容）
# TV 版接口域名（配置接口 http://cc.ubdata.info/cc/vodconfig/vod_url_config.json 里给的）
HOSTS = [
    "https://secbm.ebay-s9.shop",
    "https://vbmv2.gframwzip7690.com",
    "https://vbmv2.filmcdnapp.com",
    "https://fvtwo.iubcdn.me",
]
CONFIG_URL = "http://cc.ubdata.info/cc/vodconfig/vod_url_config.json"
_NIC_NAMES = ("wlan0", "eth0", "wlan1", "p2p0", "ap0", "en0", "rmnet0", "rmnet1")
UA = "okhttp/4.9.0"
IV = b"abcdefghijklmnop"
PAGE_SIZE = 30

# 客户端密钥对（网页版前端里就带着，用来跟服务端换会话密钥）
RSA_N = int(
    "9e0505a8b563a9b2e3e7dcf000f9b72633c6037c43b33f3ee16ffbc8b55e37bc"
    "1255d8570cef61dd72fdc371c205b8457d2d0f2f726b9eb6577df1e92c8daf6f"
    "4353a5f2b4e78e94e931b7781de75ebd2b8885689d25d30038928313702018571"
    "0bd078fb3cd2e5d8d898532e4467d880a60d1fdf6f7d8ec166374063af2dcb9", 16)
RSA_E = 0x10001
RSA_D = int(
    "75adbbc7263e70545ed17f81e4d813030a2f7eccfe05f125bcf18e8aac36dc3e"
    "dd50bcea2721e6b9ea36fd642c5fe2192ddd6e9fa1107083cea8668d85b6865c"
    "a4227eac5a94336ff0c95e02bb394bd3eacd352abb6e06bb77b51595de2141838"
    "27df48c89fc85e6b085347d69cbfe03becc26a62e6a9637fe74f2d29715e5d9", 16)
RSA_LEN = (RSA_N.bit_length() + 7) // 8

_SSL = ssl.create_default_context()
_SSL.check_hostname = False
_SSL.verify_mode = ssl.CERT_NONE

# ============================== 纯 Python AES ==============================
# 纯 Python AES-128（ECB/CBC 用得到的那点东西），无第三方依赖
def _xtime(a): return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else a << 1
def _mul(a, b):
    r = 0
    while b:
        if b & 1: r ^= a
        a = _xtime(a); b >>= 1
    return r & 0xFF

def _build_sbox():
    sbox = [0] * 256
    p = q = 1
    while True:
        p = (p ^ ((p << 1) & 0xFF) ^ (0x1B if p & 0x80 else 0)) & 0xFF
        q ^= (q << 1) & 0xFF; q ^= (q << 2) & 0xFF; q ^= (q << 4) & 0xFF; q &= 0xFF
        if q & 0x80: q ^= 0x09
        x = (q ^ ((q << 1) | (q >> 7)) ^ ((q << 2) | (q >> 6)) ^
             ((q << 3) | (q >> 5)) ^ ((q << 4) | (q >> 4))) & 0xFF
        sbox[p] = x ^ 0x63
        if p == 1: break
    sbox[0] = 0x63
    return sbox

SBOX = _build_sbox()
INV_SBOX = [0] * 256
for _i, _v in enumerate(SBOX): INV_SBOX[_v] = _i
SHIFT = [0, 5, 10, 15, 4, 9, 14, 3, 8, 13, 2, 7, 12, 1, 6, 11]
INV_SHIFT = [0, 13, 10, 7, 4, 1, 14, 11, 8, 5, 2, 15, 12, 9, 6, 3]
RCON = [0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36, 0x6C, 0xD8, 0xAB, 0x4D, 0x9A]

def _expand_key(key):
    """AES-128/192/256 密钥扩展（key 长度 16/24/32）"""
    nk = len(key) // 4
    if len(key) not in (16, 24, 32):
        raise ValueError("AES 密钥长度必须 16/24/32 字节，收到 %d" % len(key))
    nr = nk + 6
    w = [list(key[i * 4:i * 4 + 4]) for i in range(nk)]
    for i in range(nk, 4 * (nr + 1)):
        t = list(w[i - 1])
        if i % nk == 0:
            t = t[1:] + t[:1]
            t = [SBOX[b] for b in t]
            t[0] ^= RCON[i // nk - 1]
        elif nk > 6 and i % nk == 4:
            t = [SBOX[b] for b in t]
        w.append([w[i - nk][j] ^ t[j] for j in range(4)])
    return [sum(w[4 * r:4 * r + 4], []) for r in range(nr + 1)]

def _add_round(state, rk):
    return [s ^ k for s, k in zip(state, rk)]

def _mix(s):
    t = s[0] ^ s[1] ^ s[2] ^ s[3]
    return [s[0] ^ t ^ _mul(s[0] ^ s[1], 2),
            s[1] ^ t ^ _mul(s[1] ^ s[2], 2),
            s[2] ^ t ^ _mul(s[2] ^ s[3], 2),
            s[3] ^ t ^ _mul(s[3] ^ s[0], 2)]

def _inv_mix(s):
    return [_mul(s[0], 14) ^ _mul(s[1], 11) ^ _mul(s[2], 13) ^ _mul(s[3], 9),
            _mul(s[0], 9) ^ _mul(s[1], 14) ^ _mul(s[2], 11) ^ _mul(s[3], 13),
            _mul(s[0], 13) ^ _mul(s[1], 9) ^ _mul(s[2], 14) ^ _mul(s[3], 11),
            _mul(s[0], 11) ^ _mul(s[1], 13) ^ _mul(s[2], 9) ^ _mul(s[3], 14)]

def encrypt_block(block, rks):
    nr = len(rks) - 1
    s = _add_round(list(block), rks[0])
    for r in range(1, nr):
        s = [SBOX[b] for b in s]
        s = [s[SHIFT[i]] for i in range(16)]
        s = sum((_mix(s[4 * i:4 * i + 4]) for i in range(4)), [])
        s = _add_round(s, rks[r])
    s = [SBOX[b] for b in s]
    s = [s[SHIFT[i]] for i in range(16)]
    return bytes(_add_round(s, rks[nr]))

def decrypt_block(block, rks):
    nr = len(rks) - 1
    s = _add_round(list(block), rks[nr])
    for r in range(nr - 1, 0, -1):
        s = [s[INV_SHIFT[i]] for i in range(16)]
        s = [INV_SBOX[b] for b in s]
        s = _add_round(s, rks[r])
        s = sum((_inv_mix(s[4 * i:4 * i + 4]) for i in range(4)), [])
    s = [s[INV_SHIFT[i]] for i in range(16)]
    s = [INV_SBOX[b] for b in s]
    return bytes(_add_round(s, rks[0]))

def ecb_encrypt(data, key):
    rks = _expand_key(key)
    return b"".join(encrypt_block(data[i:i + 16], rks) for i in range(0, len(data), 16))

def ecb_decrypt(data, key):
    rks = _expand_key(key)
    return b"".join(decrypt_block(data[i:i + 16], rks) for i in range(0, len(data), 16))

def cbc_encrypt(data, key, iv):
    rks = _expand_key(key); out = b""; prev = iv
    for i in range(0, len(data), 16):
        blk = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
        prev = encrypt_block(blk, rks); out += prev
    return out

def cbc_decrypt(data, key, iv):
    rks = _expand_key(key); out = b""; prev = iv
    for i in range(0, len(data), 16):
        blk = data[i:i + 16]
        dec = decrypt_block(blk, rks)
        out += bytes(a ^ b for a, b in zip(dec, prev)); prev = blk
    return out


# ---------------------------- 加密 / 签名 ----------------------------
def _pad16(b):
    n = 16 - len(b) % 16
    return b + bytes([n]) * n


def _unpad16(b):
    return b[:-b[-1]] if b and 0 < b[-1] <= 16 else b


def _rand_key(n=16):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n)).encode()


def _rsa_encrypt(raw):
    """PKCS#1 v1.5 填充 + 公钥加密（纯 Python，pow 就够）"""
    ps = bytearray()
    while len(ps) < RSA_LEN - 3 - len(raw):
        c = secrets.randbelow(255) + 1
        ps.append(c)
    eb = b"\x00\x02" + bytes(ps) + b"\x00" + raw
    m = int.from_bytes(eb, "big")
    return pow(m, RSA_E, RSA_N).to_bytes(RSA_LEN, "big")


def _rsa_decrypt(ct):
    """私钥解密 + 去掉 PKCS#1 v1.5 填充"""
    m = pow(int.from_bytes(ct, "big"), RSA_D, RSA_N).to_bytes(RSA_LEN, "big")
    if not m.startswith(b"\x00\x02"):
        raise ValueError("响应格式不对")
    idx = m.find(b"\x00", 2)
    if idx < 0:
        raise ValueError("响应填充不对")
    return m[idx + 1:]


def encrypt_body(obj):
    key = _rand_key(16)
    data = _pad16(json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    aes = base64.b64encode(cbc_encrypt(data, key, IV)).decode()
    rsa = base64.b64encode(_rsa_encrypt(key)).decode()
    return ("%s.%s" % (aes, rsa)).encode("utf-8")


def decrypt_body(text):
    text = (text or "").strip()
    if "." not in text:
        raise ValueError("响应不是加密体：%s" % text[:80])
    aes, rsa = text.split(".", 1)
    key = _rsa_decrypt(base64.b64decode(rsa))
    raw = _unpad16(cbc_decrypt(base64.b64decode(aes), key, IV))
    return raw.decode("utf-8", "replace")


def _query(params):
    items = sorted((k, v) for k, v in (params or {}).items()
                   if v not in (0, "0", "", False, None))
    return urllib.parse.urlencode(items).lower()


def _sign(token, params, ts):
    return hashlib.md5(("%s-%s-%s" % (token, _query(params), ts)).encode("utf-8")).hexdigest()


# ============================ 机器码（mac） ============================
def norm_mac(raw):
    """把各种写法统一成 AA:BB:CC:DD:EE:FF；不合法返回空串。"""
    s = re.sub(r"[^0-9A-Fa-f]", "", str(raw or ""))
    if len(s) != 12:
        return ""
    s = s.upper()
    return ":".join(s[i:i + 2] for i in range(0, 12, 2))


def device_mac():
    """自动取本机机器码：网卡 address → uuid.getnode() → 兜底常量。"""
    for nic in _NIC_NAMES:
        try:
            with open("/sys/class/net/%s/address" % nic, "r") as fp:
                mac = norm_mac(fp.read().strip())
            if mac and mac != "00:00:00:00:00:00":
                return mac
        except Exception:
            pass
    try:
        import uuid
        mac = norm_mac("%012X" % uuid.getnode())
        if mac:
            return mac
    except Exception:
        pass
    return "02:00:00:00:00:01"


def remote_hosts(timeout=8):
    """从官方配置接口取最新的接口域名（取不到就用内置列表）。"""
    try:
        req = urllib.request.Request(CONFIG_URL, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as resp:
            cfg = json.loads(resp.read().decode("utf-8", "replace"))
        urls = [str(u).rstrip("/") for u in (cfg.get("api_urls") or []) if str(u).startswith("http")]
        return urls or list(HOSTS)
    except Exception:
        return list(HOSTS)


class Api:
    """带机器码登录、域名自动切换、掉 token 自动重登的接口客户端。"""

    def __init__(self, base=None, mac="", invite="", auto_hosts=True):
        if base:
            self.hosts = [str(base).rstrip("/")]
        else:
            self.hosts = remote_hosts() if auto_hosts else list(HOSTS)
        self.web = API_BASE
        self.base = self.hosts[0]
        self.mac = norm_mac(mac) or device_mac()
        self.invite = str(invite or "").strip()
        self.token = ""
        self.guest = False

    # ---- 底层：加密请求 ----
    def _post(self, base, path, params, token, timeout=20):
        ts = str(int(time.time() * 1000))
        body = encrypt_body(params)
        req = urllib.request.Request(
            base + path, data=body, method="POST",
            headers={
                "Content-Type": "application/json",
                "X-TOKEN": token,
                "X-TIMESTAMP": ts,
                "X-SIGNATURE": _sign(token, params, ts),
                "User-Agent": UA,
                "Accept": "*/*",
            })
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as resp:
            raw = resp.read().decode("utf-8", "replace")
        return json.loads(decrypt_body(raw))

    # ---- 机器码登录 ----
    def login(self, timeout=15):
        payload = {"mac": self.mac}
        if self.invite:
            payload["invite_code"] = self.invite
        last = None
        for host in self.hosts:
            try:
                data = self._post(host, "/passport/signin", payload, "", timeout)
            except Exception as exc:
                last = exc
                continue
            tok = ((data.get("data") or {}).get("token") or {}).get("token")
            if str(data.get("error")) in ("0", "None") and tok:
                self.base, self.token, self.guest = host, tok, False
                return tok
            last = RuntimeError("%s %s" % (data.get("error"), data.get("message") or ""))
        # 全部域名都不通 → 退回网页接口的游客模式（内容照样能取）
        self.base, self.token, self.guest = self.web, "", True
        if last:
            self._last_error = str(last)[:200]
        return ""

    # ---- 业务请求 ----
    def call(self, path, params=None, timeout=20):
        params = dict(params or {})
        if not self.token and not self.guest:
            self.login()
        last = None
        for attempt in range(3):
            try:
                data = self._post(self.base, path, params, self.token, timeout)
            except Exception as exc:
                last = exc
                if self.guest:
                    break
                nxt = [h for h in self.hosts if h != self.base]
                if not nxt:
                    break
                self.base, self.token = nxt[0], ""
                self.login()
                continue
            err = str(data.get("error"))
            if err in ("0", "None"):
                return data.get("data") or {}
            msg = "%s %s" % (data.get("error"), data.get("message") or "")
            if err == "21" and attempt == 0:      # 会话过期 / 被踢 → 重登一次
                self.token = ""
                self.login()
                continue
            raise RuntimeError(msg.strip())
        raise last or RuntimeError("请求失败")


_API = Api()


def _img(url):
    url = str(url or "").strip()
    if url.startswith("//"):
        return "https:" + url
    return url


def _vod(v, base_url=""):
    vid = str(v.get("id") or "")
    return {
        "vod_id": vid,
        "vod_name": v.get("title") or v.get("title_tr") or "",
        "vod_pic": _img(v.get("pic")),
        "vod_remarks": v.get("state") or v.get("remark") or "",
        "vod_year": str(v.get("year") or ""),
        "vod_area": v.get("region") or "",
        "vod_lang": v.get("language") or "",
        "vod_actor": v.get("starring") or "",
        "vod_director": v.get("director") or "",
        "vod_content": (v.get("description") or "").strip(),
        "vod_score": str(v.get("score") or ""),
        "type_name": v.get("category_name") or "",
    }


class Spider:
    """TVBox 标准 Spider 结构。"""

    def __init__(self):
        self._cats = None

    # ---------- 生命周期 ----------
    def init(self, extend=""):
        global _API
        ext = {}
        if isinstance(extend, str) and extend.strip().startswith("{"):
            try:
                ext = json.loads(extend)
            except Exception:
                ext = {}
        elif isinstance(extend, dict):
            ext = extend
        base = ext.get("api") or ext.get("base") or ""
        if base == API_BASE:          # 老配置写的网页接口 → 走 TV 接口 + 机器码登录
            base = ""
        mac = ext.get("mac") or ext.get("machine") or ext.get("机器码") or ""
        invite = ext.get("invite") or ext.get("invite_code") or ext.get("邀请码") or ""
        _API = Api(base or None, mac=mac, invite=invite,
                   auto_hosts=not bool(ext.get("no_config")))
        if not _API.token and not _API.guest:
            try:
                _API.login()
            except Exception:
                pass
        return None

    # ---------- 机器码 ----------
    def deviceCode(self):
        """给设置页/CLI 看：当前用的机器码、接口域名、登录方式。"""
        return {"mac": _API.mac, "host": _API.base,
                "mode": "guest" if _API.guest else "mac",
                "token": _API.token[:8] + "..." if _API.token else ""}

    # ---------- 分类 ----------
    def _categories(self):
        if self._cats is not None:
            return self._cats
        data = _API.call("/video/category", {})
        items = data.get("category_list") or []
        tops = [c for c in items if int(c.get("pid") or 0) == 0 and c.get("name")]
        subs = {}
        for c in items:
            pid = int(c.get("pid") or 0)
            if pid:
                subs.setdefault(pid, []).append(c)
        cats = []
        for c in tops:
            cats.append({"type_id": str(c.get("id")), "type_name": str(c.get("name")),
                         "type_flag": "1"})
        self._cats = (cats, subs)
        return self._cats

    def homeContent(self, filter=False):
        cats, subs = self._categories()
        filters = {}
        for c in cats:
            tid = int(c["type_id"])
            group = []
            kids = subs.get(tid) or []
            if kids:
                opts = [{"n": "全部", "v": ""}] + [
                    {"n": str(k.get("name")), "v": str(k.get("id"))} for k in kids if k.get("name")]
                group.append({"key": "sub", "name": "子分类", "value": opts})
            group.append({"key": "order", "name": "排序", "value": [
                {"n": "默认", "v": ""}, {"n": "最新", "v": "new"}, {"n": "最热", "v": "hot"}]})
            filters[c["type_id"]] = group
        return {"class": cats, "filters": filters, "list": self.homeVideoContent().get("list", [])}

    def homeVideoContent(self):
        try:
            data = _API.call("/video/list", {"page": 1, "page_size": PAGE_SIZE, "order": "new"})
            vids = data.get("video_list") or []
            return {"list": [_vod(v) for v in vids]}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter=False, extend=None):
        pg = int(pg or 1)
        ext = extend or {}
        params = {"page": pg, "page_size": PAGE_SIZE}
        # 一级分类走 parent_category_id，二级分类走 category_id
        sub = str(ext.get("sub") or "").strip()
        if sub:
            params["category_id"] = int(sub) if sub.isdigit() else sub
        else:
            params["parent_category_id"] = int(tid) if str(tid).isdigit() else tid
        order = str(ext.get("order") or "").strip()
        if order:
            params["order"] = order
        try:
            data = _API.call("/video/list", params)
        except Exception as exc:
            return {"list": [], "page": pg, "pagecount": 1, "limit": PAGE_SIZE,
                    "total": 0, "msg": str(exc)[:200]}
        vids = data.get("video_list") or []
        total = int(data.get("video_total") or 0)
        return {
            "list": [_vod(v) for v in vids],
            "page": pg,
            "pagecount": max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE) if total else pg + 1,
            "limit": PAGE_SIZE,
            "total": total,
        }

    # ---------- 详情 ----------
    def detailContent(self, ids):
        vid = str(ids[0]) if isinstance(ids, (list, tuple)) else str(ids)
        vid = vid.split("_")[0]
        data = _API.call("/video/info", {"id": int(vid) if vid.isdigit() else vid})
        v = data.get("video") or {}
        frags = data.get("video_fragment_list") or []
        episodes = []
        for i, f in enumerate(frags):
            fid = f.get("id")
            if not fid:
                continue
            name = "第%s集" % (f.get("symbol") or (i + 1))
            episodes.append("%s$%s_%s" % (name, vid, fid))
        vod = _vod(v)
        vod.update({
            "vod_id": vid,
            "vod_play_from": "安博影视",
            "vod_play_url": "#".join(episodes),
            "vod_total": len(frags) or 1,
        })
        return {"list": [vod]}

    # ---------- 搜索 ----------
    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg or 1)
        try:
            data = _API.call("/video/list", {"keyword": str(key), "page": pg, "page_size": PAGE_SIZE})
        except Exception:
            return {"list": []}
        vids = data.get("video_list") or []
        return {"list": [_vod(v) for v in vids]}

    # ---------- 播放 ----------
    def playerContent(self, flag, pid, vipFlags=None):
        pid = str(pid or "")
        parts = pid.split("_")
        if len(parts) < 2:
            return {"parse": 0, "url": "", "header": {}}
        vid, fid = parts[0], parts[1]
        params = {"video_id": vid, "video_fragment_id": fid}
        if vid.isdigit():
            params["video_id"] = int(vid)
        if fid.isdigit():
            params["video_fragment_id"] = int(fid)
        try:
            data = _API.call("/video/source", params)
        except Exception as exc:
            return {"parse": 0, "url": "", "header": {}, "msg": str(exc)[:200]}
        src = data.get("video_soruce") or data.get("video_source") or {}
        url = src.get("url") or ""
        header = {"User-Agent": UA, "Referer": "https://www.uvod.tv/"}
        return {"parse": 0, "playUrl": "", "url": url, "header": json.dumps(header, ensure_ascii=False)}


# ---------------------------- 本地命令行自测 ----------------------------
if __name__ == "__main__":
    import sys

    sp = Spider()
    sp.init("")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "menu"
    if cmd in ("menu", "m"):
        print("1 分类  2 列表  3 详情  4 搜索  5 取流  6 机器码  0 退出")
        cmd = {"1": "cats", "2": "list", "3": "detail", "4": "search",
               "5": "play", "6": "mac"}.get(input("选 > ").strip(), "cats")
    if cmd == "mac":
        d = sp.deviceCode()
        print("机器码 :", d["mac"])
        print("接口   :", d["host"])
        print("登录   :", "机器码登录" if d["mode"] == "mac" else "游客模式（登录没通，用网页接口兜底）")
        print("token  :", d["token"] or "-")
        try:   # 顺手验一次分类，确认这个机器码能用
            print("自检   :", len(sp.homeContent()["class"]), "个分类")
        except Exception as exc:
            print("自检   :失败", str(exc)[:120])
    elif cmd == "cats":
        for c in sp.homeContent()["class"]:
            print(c["type_id"], c["type_name"])
    elif cmd == "list":
        tid = sys.argv[2] if len(sys.argv) > 2 else "101"
        r = sp.categoryContent(tid, 1, False, {})
        print("total", r["total"], "pagecount", r["pagecount"])
        for v in r["list"][:5]:
            print(" ", v["vod_id"], v["vod_name"], v["vod_remarks"])
    elif cmd == "detail":
        vid = sys.argv[2] if len(sys.argv) > 2 else "92706"
        d = sp.detailContent([vid])["list"][0]
        print(d["vod_name"], "|", d["vod_remarks"], "| 分集:", len(d["vod_play_url"].split("#")))
        print(" ", d["vod_play_url"][:200])
    elif cmd == "search":
        kw = sys.argv[2] if len(sys.argv) > 2 else "三体"
        for v in sp.searchContent(kw).get("list", [])[:5]:
            print(" ", v["vod_id"], v["vod_name"], v["vod_remarks"])
    elif cmd == "play":
        pid = sys.argv[2] if len(sys.argv) > 2 else "63739_570095"
        r = sp.playerContent("", pid, None)
        print(r.get("url") or r)
