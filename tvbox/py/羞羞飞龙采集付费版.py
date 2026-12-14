# -*- coding: utf-8 -*-
# TVBox Python 爬虫 - 8.5308xiu.cc:8888
# 结构: 分类(menu) -> 列表页(分页) -> 详情页(即播放页, 内含 m3u8)

import re
import json
import sys
import base64
import html as html_mod
import urllib.parse

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass

# ---------------------------------------------------------------- 站点配置
SITE = "https://8.5308xiu.cc:8888"

UA = ("Mozilla/5.0 (Linux; Android 12; Pixel 5) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/110.0.0.0 Mobile Safari/537.36")

HEADERS = {
    "User-Agent": UA,
    "Referer": SITE + "/",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

TIMEOUT = 12
RETRY = 2
# 调试: 首页抓不到时, 把错误作为分类名显示在应用里, 排查完改 False
DEBUG = True

# URL 模板, 已按站点真实路径核对
URL_HOME = "/"
URL_CATEGORY = "/category/{cid}"
URL_CATEGORY_PAGE = "/category/{cid}/{pg}/"
URL_DETAIL = "/view/{vid}"

# ---------------------------------------------------------------- 解析规则
# 站点把整页塞进 document.write(decodeURIComponent("...")), 必须先还原
RE_DOCWRITE = re.compile(
    r'document\.write\(\s*decodeURIComponent\(\s*(["\'])(.*?)\1\s*\)\s*\)', re.S)

RE_NAV = re.compile(r'<div class="menu-tabs-content">(.*?)</div>', re.S | re.I)
RE_CAT = re.compile(r'<a[^>]+href="/category/(\d+)"[^>]*>(.*?)</a>', re.S | re.I)

RE_ITEM_LINK = re.compile(
    r'<a href="(/view/[^"]+)" class="vod-title"[^>]*>(.*?)</a>', re.S | re.I)
RE_VIEW_ID = re.compile(r'/view/([0-9a-zA-Z]+)', re.I)
RE_IMG = re.compile(r'<img[^>]+(?:data-original|data-src|src)="([^"]+)"', re.I)
RE_DURATION = re.compile(r'secondsToHMS\((\d+)\)')
RE_PAGECOUNT = re.compile(r'var total = parseInt\((\d+)\)')
RE_TAG = re.compile(r'<[^>]+>')

RE_H1 = re.compile(r'<h1[^>]*>(.*?)</h1>', re.S | re.I)
RE_CONTENT = re.compile(r'<div class="vod-content">(.*?)</div>', re.S | re.I)
RE_VAR_URL = re.compile(r'var\s+url\s*=\s*"([^"]+)"')
RE_M3U8 = re.compile(r'(https?://[^"\'<>\s]+?\.m3u8[^"\'<>\s]*)', re.I)

# 封面图是 base64 文本的 WebP, 需要代理解码后交给播放器
RE_B64 = re.compile(rb'^[A-Za-z0-9+/=\s]+$')
MAGIC_IMAGE = {
    b"\xff\xd8\xff": "image/jpeg",
    b"\x89PNG\r\n\x1a\n": "image/png",
    b"GIF8": "image/gif",
    b"RIFF": "image/webp",
}


class Spider(BaseSpider):

    def getName(self):
        return "5308xiu"

    def init(self, extend=""):
        self.site = SITE.rstrip("/")
        self.headers = dict(HEADERS)
        self.headers["Referer"] = self.site + "/"
        self.last_error = ""
        # 详情页本身没有封面, 用列表页抓到的图回填
        self._pics = {}
        return

    # ------------------------------------------------------------ 基础工具
    def _fetch(self, url, headers):
        """不同客户端 fetch 签名不一致, 逐级降参数重试。"""
        variants = (
            {"timeout": TIMEOUT, "verify": False},
            {"timeout": TIMEOUT},
            {},
        )
        for i, kw in enumerate(variants):
            try:
                return self.fetch(url, headers=headers, **kw)
            except TypeError as e:
                if "argument" not in str(e) or i == len(variants) - 1:
                    raise
        raise TypeError("fetch unsupported")

    @staticmethod
    def _unwrap(text):
        """还原 document.write(decodeURIComponent("...")), 可能套多层。"""
        for _ in range(3):
            m = RE_DOCWRITE.search(text)
            if not m:
                break
            decoded = urllib.parse.unquote(m.group(2))
            if not decoded.strip():
                break
            text = decoded
        return text

    def _get(self, url, referer=None):
        if not url.startswith("http"):
            url = self.site + url
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer
        last = ""
        for _ in range(RETRY):
            try:
                resp = self._fetch(url, headers)
                text = resp.text if hasattr(resp, "text") else resp
                if text:
                    return self._unwrap(text)
                last = "empty body"
            except Exception as e:
                last = "%s: %s" % (type(e).__name__, e)
        self.last_error = "%s -> %s" % (url, last)
        print("[fetch] %s" % self.last_error)
        return ""

    def _abs(self, url):
        if not url:
            return ""
        url = url.strip()
        if url.startswith("//"):
            return "https:" + url
        return urllib.parse.urljoin(self.site + "/", url)

    @staticmethod
    def _text(s):
        return html_mod.unescape(RE_TAG.sub("", s or "")).strip()

    @staticmethod
    def _dur(sec):
        try:
            sec = int(sec)
        except (TypeError, ValueError):
            return ""
        h, rem = divmod(sec, 3600)
        m, s = divmod(rem, 60)
        return "%d:%02d:%02d" % (h, m, s) if h else "%02d:%02d" % (m, s)

    @staticmethod
    def _image_mime(data):
        for magic, mime in MAGIC_IMAGE.items():
            if data.startswith(magic):
                return mime
        return ""

    def _img_bytes(self, url):
        """取图片原始字节。站点把 WebP 存成 base64 文本(.dat), 需要解码。"""
        resp = self._fetch(url, dict(self.headers))
        if isinstance(resp, (bytes, bytearray)):
            raw = bytes(resp)
        else:
            raw = getattr(resp, "content", None)
            if raw is None:
                text = getattr(resp, "text", None)
                if text is None and isinstance(resp, str):
                    text = resp
                raw = text.encode("utf-8") if text else b""
        if not raw:
            return b"", ""
        mime = self._image_mime(raw)
        if mime:
            return raw, mime
        if len(raw) > 64 and RE_B64.match(raw[:4096]):
            try:
                data = base64.b64decode(raw, validate=False)
            except Exception:
                data = b""
            mime = self._image_mime(data) if data else ""
            if mime:
                return data, mime
        return raw, "application/octet-stream"

    def _proxy_pic(self, url):
        """图片地址转成 localProxy 地址, 否则播放器拿到的是 base64 文本。"""
        if not url:
            return ""
        if getattr(self, "siteKey", None):
            try:
                return self.getProxyUrl({"url": url})
            except Exception as e:
                print("[proxy-pic] getProxyUrl 失败: %s" % e)
        try:
            # 不带 siteKey 时走 do=py, 端口由应用实际监听值提供
            from com.github.catvod import Proxy
            base = str(Proxy.getUrl(True))
            return base + "?" + urllib.parse.urlencode({"do": "py", "url": url})
        except Exception as e:
            print("[proxy-pic] 代理地址生成失败: %s" % e)
            return url

    # ------------------------------------------------------------ 首页
    def homeContent(self, filter=False):
        result = {"class": [], "filters": {}, "list": []}
        text = self._get(URL_HOME)
        if not text:
            if DEBUG:
                result["class"].append({"type_id": "_err",
                                        "type_name": "!! " + self.last_error[-60:]})
            return result
        try:
            m = RE_NAV.search(text)
            nav = m.group(1) if m else text
            seen = set()
            for cid, name in RE_CAT.findall(nav):
                name = self._text(name)
                if not name or cid in seen:
                    continue
                seen.add(cid)
                result["class"].append({"type_id": cid, "type_name": name})
        except Exception as e:
            print("[homeContent] %s" % e)
        return result

    # ------------------------------------------------------------ 列表
    def categoryContent(self, tid, pg, filter=False, extend=None):
        out = {"list": [], "page": pg, "pagecount": 999, "limit": 20, "total": 0}
        try:
            cid = str(tid or "").split("_")[0]
            if not cid:
                return out
            page = int(pg or 1)
            url = URL_CATEGORY.format(cid=cid)
            if page > 1:
                url = URL_CATEGORY_PAGE.format(cid=cid, pg=page)
            text = self._get(url)
            items = self._parse_list(text)
            out["list"] = items
            out["total"] = len(items)
            out["pagecount"] = self._pagecount(text, page, len(items))
            return out
        except Exception as e:
            print("[categoryContent] %s %s: %s" % (tid, pg, e))
            return out

    def _parse_list(self, text):
        items, seen = [], set()
        if not text:
            return items
        for chunk in text.split('<div class="vod-item">')[1:]:
            lm = RE_ITEM_LINK.search(chunk)
            if not lm:
                continue
            href = lm.group(1)
            vm = RE_VIEW_ID.search(href)
            if not vm:
                continue
            vid = vm.group(1)
            if vid in seen:
                continue
            name = self._text(lm.group(2))
            if not name:
                continue
            im = RE_IMG.search(chunk)
            dm = RE_DURATION.search(chunk)
            pic = self._abs(im.group(1)) if im else ""
            seen.add(vid)
            if pic:
                self._pics[vid] = pic
            items.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": self._proxy_pic(pic),
                "vod_remarks": self._dur(dm.group(1)) if dm else "",
            })
        return items

    @staticmethod
    def _pagecount(text, page, got):
        m = RE_PAGECOUNT.search(text or "")
        if m:
            return max(int(m.group(1)), 1)
        m = re.search(r'<span[^>]*>/(\d+)</span>', text or "")
        if m:
            return max(int(m.group(1)), 1)
        if got and re.search(r'下一页', text or ""):
            return page + 1
        return max(page, 1)

    # ------------------------------------------------------------ 详情
    def detailContent(self, ids):
        vid = str(ids[0] if isinstance(ids, (list, tuple)) else ids)
        result = {"list": []}
        if not vid or vid == "_err":
            return result
        text = self._get(URL_DETAIL.format(vid=vid))
        if not text:
            return result
        try:
            result["list"].append(self._parse_detail(text, vid))
        except Exception as e:
            print("[detailContent] %s: %s" % (vid, e))
        return result

    def _parse_detail(self, text, vid):
        name = ""
        m = RE_H1.search(text)
        if m:
            name = self._text(m.group(1))
        if not name:
            m = re.search(r'<title>(.*?)</title>', text, re.S | re.I)
            if m:
                name = self._text(m.group(1))

        pic = self._proxy_pic(self._pics.get(vid, ""))

        content = ""
        m = RE_CONTENT.search(text)
        if m:
            content = self._text(m.group(1))

        # 每个视频只有一条 m3u8 线路, 播放时再回详情页取直链
        episodes = "正片$" + self._abs(URL_DETAIL.format(vid=vid))

        return {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "type_name": "",
            "vod_year": "",
            "vod_area": "",
            "vod_remarks": "",
            "vod_actor": "",
            "vod_director": "",
            "vod_content": content,
            "vod_play_from": "m3u8",
            "vod_play_url": episodes,
        }

    # ------------------------------------------------------------ 播放
    def playerContent(self, flag, id, vipFlags=None):
        out = {"parse": 0, "playUrl": "", "url": "", "header": ""}
        try:
            page_url = self._abs(id)
            header = {"User-Agent": UA, "Referer": self.site + "/"}
            text = self._get(page_url)
            if text:
                m = RE_VAR_URL.search(text)
                if m and ".m3u8" in m.group(1):
                    out["url"] = m.group(1)
                    out["header"] = header
                    return out
                m = RE_M3U8.search(text)
                if m:
                    out["url"] = m.group(1)
                    out["header"] = header
                    return out

            # 拿不到直链交给 TVBox 内置嗅探
            out["parse"] = 1
            out["url"] = page_url
            out["header"] = header
            return out
        except Exception as e:
            print("[playerContent] %s: %s" % (id, e))
            return out

    def isVideoFormat(self, url):
        return bool(re.search(r'\.(m3u8|mp4|flv)(\?|$)', url or "", re.I))

    def manualVideoCheck(self):
        return False

    def localProxy(self, param):
        try:
            params = json.loads(param) if isinstance(param, str) else dict(param or {})
            url = params.get("url") or params.get("u") or ""
            print("[localProxy] url=%s" % url[:120])
            if not url:
                return [404, "text/plain; charset=utf-8", "missing url"]
            data, mime = self._img_bytes(url)
            print("[localProxy] %d bytes, %s" % (len(data), mime))
            if not data:
                return [404, "text/plain; charset=utf-8", "empty body"]
            payload = base64.b64encode(data).decode("ascii")
            return [200, mime, payload, None, 1]
        except Exception as e:
            print("[localProxy] %s" % e)
            return [500, "text/plain; charset=utf-8", str(e)]


# ---------------------------------------------------------------- 本地自测
def _local_fetch(url, headers=None, timeout=10, verify=False):
    import ssl
    import gzip
    import urllib.request
    h = dict(headers or {})
    h["Accept-Encoding"] = "identity"
    req = urllib.request.Request(url, headers=h)
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as r:
        raw = r.read()
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    for enc in ("utf-8", "gbk"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "ignore")


def _probe(url, save=None):
    """抓一次真实请求, 打印结构命中情况, 用于校准正则。"""
    sp = Spider()
    sp.init()
    sp.fetch = _local_fetch
    text = sp._get(url)
    if not text:
        print("抓取失败: %s" % url)
        return 1
    if save:
        with open(save, "w", encoding="utf-8") as f:
            f.write(text)
        print("还原后 HTML 已保存: %s (%d 字节)" % (save, len(text)))

    cats = RE_CAT.findall(text)
    items = sp._parse_list(text)
    print("category 链接: %d" % len(cats))
    print("列表条目: %d" % len(items))
    print("m3u8: %d" % len(RE_M3U8.findall(text)))
    for cid, name in cats[:12]:
        print("  cat %-6s %s" % (cid, Spider._text(name)))
    for item in items[:5]:
        print("  item %s | %s | %s | %s" %
              (item["vod_id"], item["vod_name"][:24],
               item["vod_remarks"], item["vod_pic"]))
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        target = sys.argv[1]
        if not target.startswith("http"):
            target = SITE + target
        sys.exit(_probe(target, sys.argv[2] if len(sys.argv) > 2 else None))
    s = Spider()
    s.init()
    print(json.dumps(s.homeContent(False), ensure_ascii=False, indent=2))
