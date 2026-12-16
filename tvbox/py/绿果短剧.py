# -*- coding: utf-8 -*-
"""
@header({
  searchable: 1,
  filterable: 1,
  quickSearch: 1,
  title: '绿果短剧',
  lang: 'hipy',
})
绿果短剧 · 影视壳通用 py 蜘蛛源 v2.0（2026-12-16）

通用化说明（相对原版「蝴蝶影视接口助手」私有写法）：
  1. 不再依赖 self.net.req / proxyUrl / style 这些私有扩展，统一用标准库 urllib 发请求
  2. 只保留标准接口：init / homeContent / homeVideoContent / categoryContent /
     searchContent / detailContent / playerContent / isVideoFormat / destroy
  3. 只输出通用字段，去掉私有 style / vod_bg 和品牌水印
  4. 入参全部做宽松兼容（ids 传字符串也能吃，extend 传 dict / JSON / a=b&c=d 都认）

extend（可留空，需要时填 JSON 或 k=v&k2=v2）：
  {"site":"https://www.lvguodj.com","proxy":"http://127.0.0.1:7890"}
  site   换域名（站点换域名时改这里，不用改代码）
  proxy  走本机代理（手机直连不到时用，比如 clash 的 http://127.0.0.1:7890）

本地自检：python3 绿果短剧.py --check
"""

import gzip
import json
import re
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.parse import parse_qsl, quote, urlencode
from urllib.request import ProxyHandler, Request, build_opener

try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


# ── 站点常量 ────────────────────────────────────────────────────────────────
SITE_URL = "https://www.lvguodj.com"
API_PATH = "/api/v1"
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 16_1_2 like Mac OS X) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.1 Mobile/15E148 Safari/604.1")

TIMEOUT = 10.0
PAGE_SIZE = 40
CATALOG_TTL = 600          # 全量目录缓存 10 分钟（搜索用）
CATALOG_LIMIT = 30         # 目录最多翻 30 页（3000 条）
CATALOG_WORKERS = 4        # 目录并发线程数
PROFILE_NAME = "绿果专线"

CLASSES = [
    {"type_id": "all", "type_name": "全部"},
    {"type_id": "魔创", "type_name": "魔创"},
    {"type_id": "魔改", "type_name": "魔改"},
    {"type_id": "午夜", "type_name": "午夜"},
    {"type_id": "漫剧", "type_name": "漫剧"},
]

SORT_OPTIONS = [
    ("", "默认"),
    ("new", "最新上架"),
    ("hot", "最高热度"),
    ("fav", "最高收藏"),
]

WITHIN_OPTIONS = [
    ("", "不限"),
    ("7", "7天内上新"),
    ("14", "14天内上新"),
    ("30", "30天内上新"),
    ("90", "90天内上新"),
]

THEME_TAGS = [
    "脑洞", "自拍偷拍", "成人短剧", "AI换脸", "霸总", "国产主播", "成人漫剧", "AI短片",
    "仙侠", "探花大全", "AI影视", "喜剧", "直播裸聊", "玄幻", "家庭乱伦", "虐恋",
    "激情野战", "青春", "偷情系列", "修仙", "颜射内射", "剧情", "熟女诱惑", "权谋",
    "角色扮演", "未世", "强奸乱伦", "科幻", "巨乳尤物", "犯罪", "口交肛交", "悬疑",
    "自慰高潮", "冒险", "SM重味", "种田", "母狗系列", "奇幻", "SM调教", "恐怖",
    "群P互换", "国产传媒", "灵异", "日本女优", "战神", "韩国精选", "修真", "欧美劲爆",
    "伦理影片", "吃瓜娱乐",
]


# ── 小工具 ──────────────────────────────────────────────────────────────────
def _as_dict(v):
    """extend 兼容：dict / JSON 串 / a=b&c=d / 空"""
    if isinstance(v, dict):
        return v
    if not v:
        return {}
    s = str(v).strip()
    if s.startswith("{"):
        try:
            d = json.loads(s)
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    out = {}
    for k, val in parse_qsl(s.lstrip("?")):
        out[k] = val
    return out


def _opener(proxy=""):
    # 没显式指定代理时跟随系统代理设置（壳/手机没代理就直连）
    if proxy:
        p = proxy if "://" in proxy else "http://" + proxy
        return build_opener(ProxyHandler({"http": p, "https": p}))
    return build_opener()


def _http(url, headers=None, body=None, timeout=TIMEOUT, retries=2, proxy=""):
    """纯标准库 GET/POST，返回 (code, bytes)"""
    h = {
        "User-Agent": UA,
        "Accept": "application/json,text/plain,*/*",
    }
    if headers:
        h.update(headers)
    data = body.encode("utf-8") if isinstance(body, str) else body
    last = None
    for attempt in range(retries + 1):
        try:
            req = Request(
                url,
                data=data,
                headers=h,
                method=("POST" if data is not None else "GET"),
            )
            resp = _opener(proxy).open(req, timeout=timeout)
            code = getattr(resp, "code", 200) or 200
            raw = resp.read()
            enc = (resp.headers.get("Content-Encoding") or "").lower()
            if "gzip" in enc and raw[:2] == b"\x1f\x8b":
                raw = gzip.decompress(raw)
            return code, raw
        except HTTPError as err:
            last = err
            try:
                raw = err.read() or b""
            except Exception:
                raw = b""
            if attempt >= retries:
                return err.code, raw
        except Exception as err:
            last = err
            if attempt >= retries:
                break
            time.sleep(0.4 * (attempt + 1))
    raise RuntimeError("网络请求失败：%s" % (last,))


def _clean_name(name):
    s = str(name or "")
    s = s.replace("$", "").replace("#", "").replace("\r", " ").replace("\n", " ").strip()
    return s


# ── 主类 ────────────────────────────────────────────────────────────────────
class Spider(BaseSpider):

    def __init__(self):
        try:
            super(Spider, self).__init__()
        except Exception:
            pass
        self.site = SITE_URL
        self.api = SITE_URL + API_PATH
        self._proxy = ""
        self._token = ""
        self._token_until = 0.0
        self._cat_items = []
        self._cat_at = 0.0
        self._lock = threading.Lock()

    # ── 生命周期 ──
    def init(self, extend=""):
        ext = _as_dict(extend)
        site = str(ext.get("site") or ext.get("host") or "").strip()
        if site:
            site = site.rstrip("/")
            if not site.startswith("http"):
                site = "https://" + site
            self.site = site
            self.api = site + API_PATH
        proxy = str(ext.get("proxy") or "").strip()
        if proxy:
            self._proxy = proxy
        return None

    def getName(self):
        return "绿果短剧"

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        low = str(url or "").lower()
        return ".m3u8" in low or ".mp4" in low or ".flv" in low

    def manualVideoCheck(self):
        return False

    def destroy(self):
        pass

    # ── HTTP 层 ──
    def _api(self, path, params=None, method="GET", token=False):
        url = self.api + path
        if params:
            q = urlencode({k: v for k, v in params.items() if v not in (None, "")})
            if q:
                url += ("&" if "?" in url else "?") + q
        headers = {"Accept": "application/json"}
        body = None
        if method == "POST":
            headers["Content-Type"] = "application/json"
            body = "{}"
        if token:
            headers["X-Age-Token"] = self._age_token()
        code, raw = _http(
            url,
            headers=headers,
            body=body,
            timeout=TIMEOUT,
            proxy=self._proxy,
        )
        text = raw.decode("utf-8", "replace")
        try:
            parsed = json.loads(text)
        except Exception:
            parsed = {}
        if not isinstance(parsed, dict):
            parsed = {}
        return code, parsed

    def _age_token(self, force=False):
        now = time.time()
        if not force and self._token and now < self._token_until:
            return self._token
        code, body = self._api("/age/confirm", method="POST")
        data = body.get("data") or {}
        value = str(data.get("token") or "")
        if not value:
            raise RuntimeError("年龄确认失败（HTTP %s）" % code)
        try:
            secs = int(data.get("expires_in") or 2592000)
        except Exception:
            secs = 2592000
        self._token = value
        self._token_until = now + max(600, secs - 300)
        return value

    # ── 数据映射 ──
    def _pic(self, cover):
        c = str(cover or "").strip()
        if c.startswith("//"):
            c = "https:" + c
        return c

    def _card(self, item):
        total = item.get("episode_count") or item.get("total_episodes") or 0
        remarks = ("全%s集" % total) if total else ""
        return {
            "vod_id": str(item.get("id")),
            "vod_name": str(item.get("title") or ""),
            "vod_pic": self._pic(item.get("cover_url")),
            "vod_remarks": remarks,
        }

    def _filters_for(self):
        groups = [
            {
                "key": "sort",
                "name": "排序",
                "value": [{"n": n, "v": v} for v, n in SORT_OPTIONS],
            },
            {
                "key": "within",
                "name": "上新",
                "value": [{"n": n, "v": v} for v, n in WITHIN_OPTIONS],
            },
            {
                "key": "tag",
                "name": "主题",
                "value": [{"n": "全部", "v": ""}] + [{"n": t, "v": t} for t in THEME_TAGS],
            },
        ]
        return groups

    def _list_params(self, tid, page, filt):
        params = {"page": page, "limit": PAGE_SIZE}
        if tid and tid != "all":
            params["category"] = tid
        allowed = {
            "sort": set(v for v, _ in SORT_OPTIONS),
            "within": set(v for v, _ in WITHIN_OPTIONS),
            "tag": set(THEME_TAGS),
        }
        for key, value in (filt or {}).items():
            sval = str(value or "")
            if sval and key in allowed and sval in allowed[key]:
                params[key] = sval
        return params

    # ── 首页 ──
    def homeContent(self, filter=None):
        classes = [{"type_id": c["type_id"], "type_name": c["type_name"]} for c in CLASSES]
        result = {"class": classes}
        if filter:
            result["filters"] = dict((c["type_id"], self._filters_for()) for c in CLASSES)
        return result

    def homeVideoContent(self, *args, **kwargs):
        try:
            _, body = self._api("/dramas", {"page": 1, "limit": PAGE_SIZE, "sort": "hot"})
            items = [self._card(x) for x in (body.get("data") or [])]
            return {"list": items[:36]}
        except Exception as err:
            return {"list": [], "msg": "首页加载失败：%s" % err}

    # ── 分类 ──
    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        slug = str(tid or "all")
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        ext = _as_dict(extend)
        try:
            _, body = self._api("/dramas", self._list_params(slug, page, ext))
            items = [self._card(x) for x in (body.get("data") or [])]
            try:
                total = int(body.get("total") or 0)
            except Exception:
                total = 0
            pagecount = (total + PAGE_SIZE - 1) // PAGE_SIZE if total else 1
            if pagecount < 1:
                pagecount = 1
            if not items:
                pagecount = 1
            return {
                "list": items,
                "page": page,
                "pagecount": pagecount,
                "limit": len(items) if items else PAGE_SIZE,
                "total": total,
            }
        except Exception as err:
            return {
                "list": [],
                "page": page,
                "pagecount": 1,
                "limit": PAGE_SIZE,
                "total": 0,
                "msg": "分类加载失败：%s" % err,
            }

    # ── 全量目录（搜索用，带缓存 + 并发） ──
    def _fetch_dir_page(self, page, bucket):
        try:
            _, body = self._api("/dramas", {"page": page, "limit": 100})
            bucket[page] = body.get("data") or []
        except Exception:
            bucket[page] = []

    def _catalog(self):
        now = time.time()
        with self._lock:
            if self._cat_items and (now - self._cat_at) < CATALOG_TTL:
                return list(self._cat_items)
        _, body = self._api("/dramas", {"page": 1, "limit": 100})
        first = list(body.get("data") or [])
        try:
            total = int(body.get("total") or 0)
        except Exception:
            total = 0
        pages = (total + 99) // 100 if total else 1
        if pages > CATALOG_LIMIT:
            pages = CATALOG_LIMIT
        bucket = {1: first}
        if pages > 1:
            pending = list(range(2, pages + 1))
            idx = [0]
            lock = threading.Lock()

            def worker():
                while True:
                    with lock:
                        if idx[0] >= len(pending):
                            return
                        p = pending[idx[0]]
                        idx[0] += 1
                    self._fetch_dir_page(p, bucket)

            threads = []
            for _ in range(min(CATALOG_WORKERS, len(pending))):
                t = threading.Thread(target=worker)
                t.daemon = True
                t.start()
                threads.append(t)
            for t in threads:
                t.join()
        items = []
        for p in sorted(bucket):
            items.extend(bucket[p] or [])
        if items:
            with self._lock:
                self._cat_items = items
                self._cat_at = time.time()
        return items

    # ── 搜索 ──
    def searchContent(self, key, quick=False, pg="1"):
        keyword = str(key or "").strip().lower()
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        empty = {"list": [], "page": page, "pagecount": 1, "limit": PAGE_SIZE, "total": 0}
        if not keyword:
            return empty
        try:
            catalog = self._catalog()
        except Exception as err:
            out = dict(empty)
            out["msg"] = "搜索失败：%s" % err
            return out
        matched = []
        for x in catalog:
            title = str(x.get("title") or "").lower()
            tags = str(x.get("tags") or "").lower()
            if keyword in title or keyword in tags:
                matched.append(x)
        total = len(matched)
        pagecount = (total + PAGE_SIZE - 1) // PAGE_SIZE if total else 1
        if pagecount < 1:
            pagecount = 1
        start = (page - 1) * PAGE_SIZE
        items = [self._card(x) for x in matched[start:start + PAGE_SIZE]]
        if not items:
            pagecount = 1
        return {
            "list": items,
            "page": page,
            "pagecount": pagecount,
            "limit": len(items) if items else PAGE_SIZE,
            "total": total,
        }

    # ── 详情 ──
    def _detail(self, video_id):
        cid = str(video_id or "").strip()
        if not cid:
            raise RuntimeError("内容标识无效")
        _, body = self._api("/dramas/" + quote(cid, safe=""))
        data = body.get("data") or {}
        if not data:
            raise RuntimeError("详情不存在")
        episodes = [e for e in (data.get("episodes") or []) if e.get("id")]
        episodes.sort(key=lambda e: e.get("episode_number") or 0)
        parts = []
        for e in episodes:
            num = e.get("episode_number") or 0
            name = _clean_name(e.get("title") or ("第%s集" % num))
            parts.append("%s$%s@@%s" % (name, cid, e.get("id")))
        title = str(data.get("title") or "")
        intro = str(data.get("description") or "")
        content_lines = []
        if data.get("category"):
            content_lines.append("分类：%s" % data.get("category"))
        if data.get("tags"):
            content_lines.append("标签：%s" % data.get("tags"))
        if data.get("creator_nickname"):
            content_lines.append("作者：%s" % data.get("creator_nickname"))
        if intro:
            content_lines.append("")
            content_lines.append(intro)
        cover = self._pic(data.get("cover_url"))
        vod = {
            "vod_id": cid,
            "vod_name": title,
            "vod_pic": cover,
            "type_name": str(data.get("category") or ""),
            "vod_remarks": ("全%s集" % len(parts)) if parts else "",
            "vod_actor": str(data.get("creator_nickname") or ""),
            "vod_director": "",
            "vod_content": "\n".join(content_lines),
            "vod_play_from": PROFILE_NAME,
            "vod_play_url": "#".join(parts),
        }
        return {"list": [vod]}

    def detailContent(self, ids):
        if not ids:
            return {"list": []}
        if isinstance(ids, str):
            id_list = [s for s in re.split(r"[,\s]+", ids.strip()) if s]
        else:
            try:
                id_list = list(ids)
            except Exception:
                id_list = [ids]
        try:
            vods = []
            for vid in id_list:
                vods.extend(self._detail(vid)["list"])
            return {"list": vods}
        except Exception as err:
            return {"list": [], "msg": "详情加载失败：%s" % err}

    # ── 播放 ──
    def playerContent(self, flag, ids, vipFlags=None):
        pid = str(ids or "").strip()
        m = re.match(r"^(\d+)@@(\d+)$", pid)
        if not m:
            return {"parse": 0, "playUrl": "", "url": "", "msg": "播放标识无效"}
        path = "/dramas/%s/episodes/%s/play-url" % (m.group(1), m.group(2))
        try:
            code, body = self._api(path, token=True)
            if (body.get("error") or "") == "age_required":
                self._age_token(force=True)
                code, body = self._api(path, token=True)
        except Exception as err:
            return {"parse": 0, "playUrl": "", "url": "", "msg": "播放地址获取失败：%s" % err}
        url = str((body.get("data") or {}).get("url") or "")
        if url.startswith("http"):
            out = {
                "parse": 0,
                "playUrl": "",
                "url": url,
                "header": {
                    "User-Agent": UA,
                    "Referer": self.site + "/",
                },
            }
            if self.isVideoFormat(url):
                out["format"] = "hls" if ".m3u8" in url.lower() else ""
            return out
        err = str(body.get("error") or "")
        notes = {
            "vip_required": "该集需开通会员后观看",
            "ad_required": "该集需在网页看广告解锁",
            "episode locked": "该集需解锁后观看",
            "age_required": "年龄确认失败，请重试",
        }
        msg = notes.get(err) or ("播放地址获取失败：%s" % (err or code))
        return {"parse": 0, "playUrl": "", "url": "", "msg": msg}

    def liveContent(self, url=None):
        return {"list": []}

    def action(self, action=None):
        # 影视+ 的「源信息 / 调试」里能看到这些，排查用
        if action in ("diag", "info", "debug", "", None):
            with self._lock:
                cached = len(self._cat_items)
            return {
                "site": self.site,
                "api": self.api,
                "proxy": self._proxy or "跟随系统",
                "token_cached": bool(self._token and time.time() < self._token_until),
                "catalog_cached": cached,
                "play_from": PROFILE_NAME,
            }
        return ""


# ── 本地自检 ────────────────────────────────────────────────────────────────
def _cli():
    if "--check" not in sys.argv:
        print("用法：python3 绿果短剧.py --check")
        return 0
    sp = Spider()
    sp.init("")
    print("== homeContent ==")
    home = sp.homeContent(True)
    print("分类：", [c["type_name"] for c in home.get("class") or []])
    print("筛选组：", len((home.get("filters") or {}).get("all") or []))

    print("== homeVideoContent ==")
    hv = sp.homeVideoContent()
    print("首页条数：", len(hv.get("list") or []), hv.get("msg") or "")
    if hv.get("list"):
        print("首条：", hv["list"][0].get("vod_name"), hv["list"][0].get("vod_remarks"))

    print("== categoryContent 魔创 p1 ==")
    cg = sp.categoryContent("魔创", 1, None, {"sort": "new"})
    print("条数：", len(cg.get("list") or []), "总数：", cg.get("total"),
          "页数：", cg.get("pagecount"), cg.get("msg") or "")

    print("== searchContent ==")
    t0 = time.time()
    sc = sp.searchContent("超能", False, "1")
    print("命中：", sc.get("total"), "耗时：%.1fs" % (time.time() - t0))
    if sc.get("list"):
        print("首条：", sc["list"][0].get("vod_name"), sc["list"][0].get("vod_id"))

    vid = (sc.get("list") or hv.get("list") or [{}])[0].get("vod_id") or ""
    if vid:
        print("== detailContent ==", vid)
        dl = sp.detailContent([vid])
        vod = (dl.get("list") or [{}])[0]
        print("名称：", vod.get("vod_name"), "线路：", vod.get("vod_play_from"))
        play_url = vod.get("vod_play_url") or ""
        parts = [p for p in play_url.split("#") if p]
        print("集数：", len(parts), "首集：", parts[0] if parts else "")
        if parts:
            pid = parts[0].split("$")[-1]
            print("== playerContent ==", pid)
            pl = sp.playerContent(vod.get("vod_play_from") or "", pid, [])
            print("地址：", pl.get("url"), pl.get("msg") or "")
            if pl.get("url"):
                code, raw = _http(pl["url"], headers=pl.get("header"), timeout=15)
                print("拉流：HTTP", code, "字节", len(raw), raw[:7])
    print("== done ==")
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
