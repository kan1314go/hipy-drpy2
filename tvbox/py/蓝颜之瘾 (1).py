# coding: utf-8
# 蓝颜之瘾 (lanyanzy.com) TVBox .py 站源
# 站型: WordPress 式 URL + haijiao 主题, 服务端渲染 HTML, 无可用 API (wp-json 404)。
# 播放链路 (2026-12-12 沙盒真实网络实测):
#   详情页 /archives/<id>/ 内嵌 Dean Edwards Packer 打包脚本 (每篇 0-5 个, 一个对应一个视频)
#   -> 解包得 /api/player/<token>/<t> (t = int(now/2000)) 脚本地址
#   -> 请求该脚本 (带 Referer) 再解包得 DPlayer 配置 JSON
#   -> video.url 为签名 m3u8 (jw-hls CDN, AES-128 标准 HLS, auth_key 约半小时过期)
#   m3u8 实测 200 #EXTM3U, key/分片 UA-only 可拉 -> parse:0, 播放时实时重取整条链。
# 无视频文章 (纯资讯, 如八卦类样本): 详情给一条 parse:1 兜底线路指详情页, 不假装直链。
# 排序 (/sort/hot/ /sort/today/) 为全站列表, 实测与分类不可组合 (?sort=hot 无效),
#   故排序做独立 class, filters 全部为空组 (无已验证可组合筛选)。
# 搜索 /search/<词> 实测单页 20 条, /page/<n>/ 与 ?page= 分页均无效/404, pagecount 如实给 1。
import base64
import html as html_lib
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except Exception:  # 本地 harness 桩
    class BaseSpider(object):
        pass


UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

# (type_id, type_name, 路径模板)  {pg} 为页码占位, 第 1 页用 base 路径
CLASSES = [
    ("latest", "最新更新", "/", "/page/{pg}/"),
    ("today", "今日更新", "/sort/today/", "/sort/today/page/{pg}/"),
    ("hot", "蓝颜热门", "/sort/hot/", "/sort/hot/page/{pg}/"),
    ("aidramas", "AI短剧", "/category/aidramas/", "/category/aidramas/page/{pg}/"),
    ("nianxia-langgou", "年下狼狗", "/category/nianxia-langgou/", "/category/nianxia-langgou/page/{pg}/"),
    ("jirou-mengnan", "肌肉猛男", "/category/jirou-mengnan/", "/category/jirou-mengnan/page/{pg}/"),
    ("chengshu-nianshang", "成熟年上", "/category/chengshu-nianshang/", "/category/chengshu-nianshang/page/{pg}/"),
    ("yangguangtiyusheng", "阳光体育生", "/category/yangguangtiyusheng/", "/category/yangguangtiyusheng/page/{pg}/"),
    ("actors", "男优/网黄博主", "/category/actors/", "/category/actors/page/{pg}/"),
    ("playlists", "精选片单", "/category/playlists/", "/category/playlists/page/{pg}/"),
    ("sound", "男喘音声", "/category/sound/", "/category/sound/page/{pg}/"),
    ("gossip", "八卦资讯", "/category/gossip/", "/category/gossip/page/{pg}/"),
]
CLASS_MAP = {c[0]: c for c in CLASSES}


def _pack(obj):
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unpack(s):
    try:
        pad = "=" * (-len(s) % 4)
        return json.loads(base64.urlsafe_b64decode(s + pad).decode("utf-8", "ignore"))
    except Exception:
        return {}


def _clean_text(s):
    if not s:
        return ""
    s = re.sub(r"<[^>]+>", " ", s)
    s = html_lib.unescape(s)
    return re.sub(r"\s+", " ", s).strip()


def _js_unescape(s):
    out = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\" and i + 1 < n:
            nxt = s[i + 1]
            if nxt == "n":
                out.append("\n")
            elif nxt == "t":
                out.append("\t")
            elif nxt == "r":
                out.append("\r")
            elif nxt == "x" and i + 3 < n:
                try:
                    out.append(chr(int(s[i + 2:i + 4], 16)))
                    i += 4
                    continue
                except ValueError:
                    out.append(nxt)
            elif nxt == "u" and i + 5 < n:
                try:
                    out.append(chr(int(s[i + 2:i + 6], 16)))
                    i += 6
                    continue
                except ValueError:
                    out.append(nxt)
            else:
                out.append(nxt)
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


_PACKER_RE = re.compile(
    r"eval\(function\(p,a,c,k,e,d\).*?\}\('(.*?)',(\d+),(\d+),'([^']*)'\.split\('\|'\),\d+,\{\}\)",
    re.S)


def _unpack_packer(text):
    """Dean Edwards Packer 解包, 返回还原后的 JS 代码或 None。"""
    m = _PACKER_RE.search(text or "")
    if not m:
        return None
    try:
        p = _js_unescape(m.group(1))
        a, c = int(m.group(2)), int(m.group(3))
        k = [_js_unescape(w) for w in m.group(4).split("|")]

        def enc(c):
            if c < a:
                head = ""
            else:
                head = enc(c // a)
            r = c % a
            return head + (chr(r + 29) if r > 35 else "0123456789abcdefghijklmnopqrstuvwxyz"[r])

        d = {}
        cc = c
        while cc:
            cc -= 1
            d[enc(cc)] = k[cc] if cc < len(k) and k[cc] else enc(cc)
        return re.sub(r"\b\w+\b", lambda mm: d.get(mm.group(0), mm.group(0)), p)
    except Exception:
        return None


class Spider(BaseSpider):
    def getName(self):
        return "蓝颜之瘾"

    def getDependence(self):
        return []

    def setExtendInfo(self, extend):
        return None

    def init(self, extend=""):
        self.hosts = ["https://lanyanzy.com", "https://www.lanyanzy.com"]
        self.host = self.hosts[0]
        self._ok_host = None

    # ---------- 网络层 (内置 urllib, 唯一取数入口) ----------
    def _fetch(self, url, referer=None, timeout=20):
        last_err = None
        for attempt in range(2):
            try:
                headers = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
                if referer:
                    headers["Referer"] = referer
                req = urllib.request.Request(url, headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=timeout) as resp:
                        return resp.read().decode("utf-8", "ignore")
                except ssl.SSLError:
                    ctx = ssl._create_unverified_context()
                    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                        return resp.read().decode("utf-8", "ignore")
            except Exception as e:  # noqa: BLE001 - 方法内兜底
                last_err = e
                if attempt == 0:
                    time.sleep(0.6)
        raise last_err if last_err else RuntimeError("fetch failed")

    def _get(self, path, referer=None):
        """按 host 候选表取页面, 命中记住; 被拦/失败换 host 重试一轮。"""
        hosts = []
        if getattr(self, "_ok_host", None):
            hosts.append(self._ok_host)
        for h in self.hosts:
            if h not in hosts:
                hosts.append(h)
        last_err = None
        for host in hosts:
            try:
                text = self._fetch(host + path, referer=referer)
                if text and ("Just a moment" in text or "cf-chl" in text):
                    last_err = RuntimeError("blocked")
                    continue
                if text:
                    self._ok_host = host
                    self.host = host
                    return text
            except Exception as e:  # noqa: BLE001
                last_err = e
        if last_err:
            raise last_err
        return ""

    # ---------- 列表解析 ----------
    def _parse_cards(self, page_html):
        vods = []
        seen = set()
        blocks = re.findall(r'<li class="post-list-item">(.*?)</li>', page_html or "", re.S)
        for block in blocks:
            m = re.search(r'/archives/(\d+)/', block)
            if not m:
                continue
            aid = m.group(1)
            if aid in seen:
                continue
            tm = re.search(r'<h3[^>]*class="[^"]*dx-title[^"]*"[^>]*>(.*?)</h3>', block, re.S)
            title = _clean_text(tm.group(1)) if tm else ""
            if not title:
                am = re.search(r'<img[^>]*\balt="([^"]+)"', block)
                title = _clean_text(am.group(1)) if am else ""
            if not title:
                continue
            seen.add(aid)
            pic = ""
            for im in re.finditer(r'data-src="([^"]+)"', block):
                u = html_lib.unescape(im.group(1))
                if "loading.png" in u or "logo.png" in u:
                    continue
                pic = urllib.parse.urljoin(self.host, u)
                break
            remarks = ""
            dm = re.search(r'datetime="(\d{4}-\d{2}-\d{2})"', block)
            if dm:
                remarks = dm.group(1)[5:]
            vm = re.search(r'data-views-count>(\d+)<', block)
            if vm and int(vm.group(1)) > 0:
                remarks = (remarks + " " if remarks else "") + vm.group(1) + "观看"
            type_name = ""
            gm = re.search(r'class="dx-tag[^"]*"[^>]*>([^<]+)<', block)
            if gm:
                type_name = _clean_text(gm.group(1))
            vod = {
                "vod_id": _pack({"id": aid, "name": title, "pic": pic, "remarks": remarks}),
                "vod_name": title,
                "vod_pic": pic,
                "vod_remarks": remarks,
            }
            if type_name:
                vod["type_name"] = type_name
            vods.append(vod)
        return vods

    def _pagecount(self, page_html, pg, count):
        m = re.search(r"第\s*\d+\s*/\s*(\d+)\s*页", page_html or "")
        if m:
            return max(int(m.group(1)), pg)
        if count >= 15:
            return pg + 1
        return pg

    def _list_page(self, path, pg):
        page_html = self._get(path)
        vods = self._parse_cards(page_html)
        return {
            "list": vods,
            "page": pg,
            "pagecount": self._pagecount(page_html, pg, len(vods)),
            "limit": len(vods) if vods else 20,
            "total": len(vods),
        }

    # ---------- 六方法 ----------
    def homeContent(self, filter):
        result = {
            "class": [{"type_id": c[0], "type_name": c[1]} for c in CLASSES],
            "filters": {c[0]: [] for c in CLASSES},
        }
        try:
            result["list"] = self._parse_cards(self._get("/"))
        except Exception:
            result["list"] = []
        return result

    def homeVideoContent(self):
        try:
            return {"list": self._parse_cards(self._get("/"))}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = max(int(pg), 1)
        except Exception:
            pg = 1
        entry = CLASS_MAP.get(str(tid))
        if not entry:
            return {"list": [], "page": pg, "pagecount": pg, "limit": 20, "total": 0}
        path = entry[2] if pg == 1 else entry[3].format(pg=pg)
        try:
            return self._list_page(path, pg)
        except Exception:
            return {"list": [], "page": pg, "pagecount": pg, "limit": 20, "total": 0}

    def searchContent(self, key, quick, pg="1"):
        try:
            pg = max(int(pg), 1)
        except Exception:
            pg = 1
        if pg > 1:
            # 实测搜索无分页 (单页 20 条), 不伪造后续页
            return {"list": [], "page": pg, "pagecount": 1, "limit": 20, "total": 0}
        try:
            path = "/search/" + urllib.parse.quote(str(key), safe="")
            page_html = self._get(path)
            vods = self._parse_cards(page_html)
            return {"list": vods, "page": 1, "pagecount": 1,
                    "limit": len(vods) if vods else 20, "total": len(vods)}
        except Exception:
            return {"list": [], "page": pg, "pagecount": 1, "limit": 20, "total": 0}

    def _player_paths(self, detail_html):
        """详情页全部 Packer 播放器脚本 -> /api/player/<token>/ 路径 (按出现顺序)。"""
        paths = []
        for m in _PACKER_RE.finditer(detail_html or ""):
            code = _unpack_packer(m.group(0))
            if not code:
                continue
            pm = re.search(r"script\.src='(/api/player/[^']+)'", code)
            if pm:
                paths.append(pm.group(1))
        return paths

    def detailContent(self, ids):
        packed = _unpack(str(ids[0])) if ids else {}
        aid = str(packed.get("id") or "")
        if not aid and ids:
            m = re.search(r"(\d+)", str(ids[0]))
            aid = m.group(1) if m else ""
        name = packed.get("name") or ""
        pic = packed.get("pic") or ""
        remarks = packed.get("remarks") or ""
        content = ""
        episodes = []
        if aid:
            try:
                detail_html = self._get("/archives/%s/" % aid)
                hm = re.search(r"<h1[^>]*>(.*?)</h1>", detail_html, re.S)
                if hm and _clean_text(hm.group(1)):
                    name = _clean_text(hm.group(1))
                dm = re.search(r'name="description" content="([^"]+)"', detail_html)
                if dm:
                    content = _clean_text(dm.group(1))
                paths = self._player_paths(detail_html)
                for idx in range(len(paths)):
                    episodes.append("第%d集$%s" % (idx + 1, _pack({"id": aid, "idx": idx})))
                if not pic:
                    pm = re.search(r'data-poster[^,]*?(https?://[^"\']+\.(?:jpg|jpeg|png|webp)[^"\']*)',
                                   detail_html)
                    if pm:
                        pic = html_lib.unescape(pm.group(1))
            except Exception:
                episodes = []
        if not name:
            name = "蓝颜之瘾 " + aid if aid else "蓝颜之瘾"
        if not episodes:
            # 无视频文章或详情抓取失败: parse:1 兜底指详情页, 永不空
            episodes = ["第1集$%s" % _pack({"id": aid, "idx": -1})]
            if not remarks:
                remarks = "资讯"
        vod = {
            "vod_id": _pack({"id": aid, "name": name, "pic": pic, "remarks": remarks}),
            "vod_name": name,
            "vod_pic": pic,
            "vod_remarks": remarks,
            "vod_content": content,
            "vod_play_from": "蓝颜之瘾",
            "vod_play_url": "#".join(episodes),
        }
        return {"list": [vod]}

    def playerContent(self, flag, id, vipFlags):
        play_id = str(id).rsplit("$", 1)[-1] if id else ""
        packed = _unpack(play_id)
        aid = str(packed.get("id") or "")
        idx = packed.get("idx", 0)
        detail_url = "%s/archives/%s/" % (self.host, aid) if aid else self.host
        fallback = {"parse": 1, "url": detail_url, "header": {"User-Agent": UA}}
        if not aid or not isinstance(idx, int) or idx < 0:
            return fallback
        try:
            detail_html = self._get("/archives/%s/" % aid)
            paths = self._player_paths(detail_html)
            if idx >= len(paths):
                return fallback
            t = int(time.time() // 2000)
            script = self._get(paths[idx] + str(t), referer=detail_url)
            code = _unpack_packer(script)
            if not code:
                return fallback
            url = ""
            jm = re.search(r"JSON\.parse\('(.*?)'\);var poster", code, re.S)
            if jm:
                try:
                    cfg = json.loads(_js_unescape(jm.group(1)))
                    url = (cfg.get("video") or {}).get("url") or ""
                except Exception:
                    url = ""
            if not url:
                um = re.search(r'https?://[^\s"\'<>]+?\.(?:m3u8|mp4)[^\s"\'<>]*',
                               code.replace("\\/", "/"))
                url = um.group(0) if um else ""
            if url.startswith("http") and (".m3u8" in url or ".mp4" in url):
                return {"parse": 0, "url": url, "header": {"User-Agent": UA}}
            return fallback
        except Exception:
            return fallback
