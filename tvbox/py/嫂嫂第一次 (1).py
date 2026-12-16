# -*- coding: utf-8 -*-
# 嫂嫂第一次 四壳 Spider
# 站点: https://saosaobb59.lol/
# 数据源: /js/data.js  (pageData 内嵌 m3u8)
# 仅供个人学习研究

import ast
import re
import time
from urllib.parse import quote, unquote, urljoin

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        def getName(self):
            return ""

        def init(self, extend=""):
            pass


HOSTS = ["https://saosaobb59.lol"]
UA = (
    "Mozilla/5.0 (Linux; Android 13; Mobile) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Mobile Safari/537.36"
)
MINOR_KW = (
    "幼女", "幼幼", "萝莉", "蘿莉", "正太", "underage", "loli", "shota",
    "小学生", "初中生", "儿童", "幼童", "炼铜", "練銅",
)


class Spider(BaseSpider):
    def __init__(self):
        self.host = HOSTS[0]
        self.timeout = 18
        self.headers = {
            "User-Agent": UA,
            "Accept": "*/*",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "Referer": self.host + "/",
        }
        self._page_data = None
        self._cache_ts = 0

    def getName(self, *args):
        return "嫂嫂第一次"

    def getDependence(self, *args):
        return []

    def init(self, extend="", *args):
        if isinstance(extend, str) and extend.strip().startswith("http"):
            self.host = extend.strip().rstrip("/")
        elif isinstance(extend, dict) and extend.get("host"):
            self.host = str(extend["host"]).rstrip("/")
        self.headers["Referer"] = self.host + "/"
        self._page_data = None

    def homeContent(self, filter=False, *args):
        data = self._load_data()
        classes = []
        for i, cat in enumerate(data):
            name = (cat.get("name") or "").strip() or ("分类%s" % (i + 1))
            if self._is_minor(name):
                continue
            classes.append({"type_id": str(i), "type_name": name})
        return {"class": classes, "filters": {}}

    def homeVideoContent(self, *args):
        data = self._load_data()
        videos = []
        for i, cat in enumerate(data):
            cname = (cat.get("name") or "").strip()
            for it in cat.get("list") or []:
                v = self._item(it, i, cname)
                if v:
                    videos.append(v)
                if len(videos) >= 36:
                    return {"list": videos}
        return {"list": videos}

    def categoryContent(self, tid, pg, filter, extend, *args):
        data = self._load_data()
        try:
            idx = int(str(tid))
        except Exception:
            idx = -1
        if idx < 0 or idx >= len(data):
            return {"list": [], "page": 1, "pagecount": 1, "limit": 60, "total": 0}
        cat = data[idx]
        cname = (cat.get("name") or "").strip()
        items = []
        for it in cat.get("list") or []:
            v = self._item(it, idx, cname)
            if v:
                items.append(v)
        pg = str(pg or "1")
        return {
            "list": items,
            "page": int(pg) if pg.isdigit() else 1,
            "pagecount": 1,
            "limit": len(items) or 60,
            "total": len(items),
        }

    def detailContent(self, ids, *args):
        vid = ids[0] if isinstance(ids, list) and ids else str(ids or "")
        it = self._find(vid)
        if not it:
            return {"list": []}
        title = it.get("title") or vid
        if self._is_minor(title):
            return {"list": []}
        play = it.get("video") or ""
        return {
            "list": [
                {
                    "vod_id": vid,
                    "vod_name": title,
                    "vod_pic": it.get("img") or "",
                    "type_name": it.get("_cat") or "",
                    "vod_remarks": it.get("time") or "",
                    "vod_content": title,
                    "vod_play_from": "直连",
                    "vod_play_url": "正片$%s" % play if play else "",
                }
            ]
        }

    def searchContent(self, key, quick, pg="1", *args):
        if not key or self._is_minor(str(key)):
            return {"list": [], "page": 1, "pagecount": 1, "limit": 20, "total": 0}
        key = str(key).strip().lower()
        data = self._load_data()
        videos = []
        for i, cat in enumerate(data):
            cname = (cat.get("name") or "").strip()
            for it in cat.get("list") or []:
                title = (it.get("title") or "")
                if key in title.lower() or key in cname.lower():
                    v = self._item(it, i, cname)
                    if v:
                        videos.append(v)
        return {
            "list": videos,
            "page": 1,
            "pagecount": 1,
            "limit": len(videos) or 20,
            "total": len(videos),
        }

    def playerContent(self, flag, id, vipFlags, *args):
        url = str(id or "")
        headers = {
            "User-Agent": UA,
            "Referer": self.host + "/",
            "Origin": self.host,
            "Accept": "*/*",
        }
        if not url.startswith("http"):
            it = self._find(url)
            if it:
                url = it.get("video") or ""
        if url and ".m3u8" in url:
            try:
                p = self.getProxyUrl(True) or self.getProxyUrl() or ""
            except Exception:
                p = ""
            if p:
                url = p + "&do=ssbb_m3u8&url=" + quote(url, safe="")
        return {"parse": 0, "jx": 0, "url": url or "", "header": headers}

    def isVideoFormat(self, url, *args):
        if not url:
            return False
        u = url.lower()
        return any(x in u for x in (".m3u8", ".mp4", ".flv"))

    def manualVideoCheck(self, *args):
        return False

    def localProxy(self, param, *args):
        try:
            if not isinstance(param, dict):
                return [400, "text/plain", b"bad param"]
            url = param.get("url") or ""
            if isinstance(url, bytes):
                url = url.decode("utf-8", "ignore")
            url = unquote(str(url))
            import urllib.request
            import ssl

            ctx = ssl._create_unverified_context()
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": UA,
                    "Referer": self.host + "/",
                    "Origin": self.host,
                },
            )
            r = urllib.request.urlopen(req, context=ctx, timeout=15)
            text = r.read().decode("utf-8", "ignore")
            text = self._clean_m3u8(text, url)
            return [200, "application/vnd.apple.mpegurl", text.encode("utf-8")]
        except Exception as e:
            return [500, "text/plain", str(e).encode()]

    def destroy(self, *args):
        return None

    # ---------- internal ----------
    @staticmethod
    def _is_minor(text):
        t = (text or "").lower()
        return any(k.lower() in t for k in MINOR_KW)

    def _item(self, it, cat_idx, cname):
        title = (it.get("title") or "").strip()
        if not title or self._is_minor(title):
            return None
        video = it.get("video") or ""
        # vod_id: 用 m3u8 路径末段或 hash，保证可回查
        vid = self._vid_of(it, cat_idx)
        return {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": it.get("img") or "",
            "vod_remarks": it.get("time") or cname or "",
        }

    def _vid_of(self, it, cat_idx):
        video = it.get("video") or ""
        m = re.search(r"/([A-Za-z0-9_-]+)/index\.m3u8", video)
        if m:
            return m.group(1)
        # fallback
        return "c%s_%s" % (cat_idx, abs(hash(it.get("title") or video)) % 100000000)

    def _find(self, vid):
        data = self._load_data()
        for i, cat in enumerate(data):
            cname = (cat.get("name") or "").strip()
            for it in cat.get("list") or []:
                if self._vid_of(it, i) == str(vid) or (it.get("video") or "") == str(vid):
                    x = dict(it)
                    x["_cat"] = cname
                    return x
        return None

    def _load_data(self):
        # 短缓存，避免壳多次 home 重复拉
        if self._page_data is not None and time.time() - self._cache_ts < 300:
            return self._page_data
        text = self._get("/js/data.js")
        m = re.search(r"(?:const|var|let)\s+pageData\s*=\s*(\[[\s\S]*\])\s*;?\s*(?:const|var|let|$)", text)
        if not m:
            m = re.search(r"pageData\s*=\s*(\[[\s\S]*)", text)
        if not m:
            self._page_data = []
            self._cache_ts = time.time()
            return self._page_data
        raw = m.group(1).strip().rstrip(";")
        try:
            data = ast.literal_eval(raw)
        except Exception:
            # 粗修尾部
            end = raw.rfind("]")
            data = ast.literal_eval(raw[: end + 1]) if end > 0 else []
        if not isinstance(data, list):
            data = []
        self._page_data = data
        self._cache_ts = time.time()
        return data

    def _get(self, path, retry=3):
        import urllib.request
        import ssl

        ctx = ssl._create_unverified_context()
        last = None
        for i in range(retry):
            try:
                url = path if str(path).startswith("http") else (self.host + path)
                req = urllib.request.Request(url, headers=self.headers)
                r = urllib.request.urlopen(req, context=ctx, timeout=self.timeout)
                return r.read().decode("utf-8", "ignore")
            except Exception as e:
                last = e
                time.sleep(0.3 * (i + 1))
                try:
                    idx = HOSTS.index(self.host)
                except ValueError:
                    idx = 0
                self.host = HOSTS[(idx + 1) % len(HOSTS)]
                self.headers["Referer"] = self.host + "/"
        raise RuntimeError(str(last))

    def _clean_m3u8(self, text, base_url):
        lines = (text or "").splitlines()
        out = []
        skip_next = False
        base = base_url.rsplit("/", 1)[0] + "/"
        for line in lines:
            s = line.strip()
            if skip_next:
                skip_next = False
                if not s.startswith("#"):
                    continue
            low = s.lower()
            if s.startswith("#") and any(k in low for k in ("preroll", "ggtrack", "banner-ad")):
                skip_next = True
                continue
            if s and not s.startswith("#"):
                if "://" not in s:
                    s = urljoin(base, s)
                if re.search(r"/ad[s]?/", s, re.I):
                    continue
            out.append(s)
        return "\n".join(out) + "\n"


if __name__ == "__main__":
    sp = Spider()
    sp.init("")
    print("name", sp.getName())
    h = sp.homeContent()
    print("class", [c["type_name"] for c in h.get("class") or []])
    hv = sp.homeVideoContent()
    print("home", len(hv.get("list") or []), (hv.get("list") or [{}])[0])
    c = sp.categoryContent("0", "1", False, {})
    print("cat0", len(c.get("list") or []), (c.get("list") or [{}])[0].get("vod_name", "")[:40])
    if hv.get("list"):
        vid = hv["list"][0]["vod_id"]
        d = sp.detailContent([vid])
        item = (d.get("list") or [{}])[0]
        print("detail", item.get("vod_name", "")[:40])
        first = (item.get("vod_play_url") or "").split("$")[-1]
        p = sp.playerContent("", first, [])
        print("player", (p.get("url") or "")[:100])
    s = sp.searchContent("吴梦梦", False, "1")
    print("search", len(s.get("list") or []))
