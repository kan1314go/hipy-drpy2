# -*- coding: utf-8 -*-

import re
import time
import base64
import html as html_mod
from urllib.parse import quote, unquote, urljoin, urlparse

from base.spider import Spider as BaseSpider


class Spider(BaseSpider):
    host = "https://www.forhertube.com"
    UA = ("Mozilla/5.0 (Linux; Android 14; 22127RK46C) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36")
    UAD = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
           "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

    SPECIAL = [("new", "最新"), ("popular", "最热"), ("rating", "高分")]

    FALLBACK_CATS = [
        ("perfect-body", "Perfect Body"), ("taboo-fantasy", "Taboo Fantasy"),
        ("big-ass", "Big Ass"), ("big-tits", "Big Tits"), ("hot-mom", "Hot Mom"),
        ("homemade", "Homemade"), ("pov-point-of-view", "Pov Point Of View"),
        ("beauty", "Beauty"), ("ebony", "Ebony"), ("threesome", "Threesome"),
        ("cum-inside", "Cum Inside"), ("teen", "Teen"), ("cheating", "Cheating"),
        ("latina", "Latina"), ("young", "Young"), ("asian", "Asian"),
        ("friend", "Friend"), ("massage", "Massage"), ("rough-sex", "Rough Sex"),
        ("mom", "Mom"), ("hot-milf", "Hot Milf"), ("audition", "Audition"),
        ("ai-generated", "Ai Generated"), ("anal", "Anal"),
    ]

    def init(self, extend=""):
        self._meta = {}
        self._play = {}
        self._cats = None       # 首页热门分类 [(slug, name)]
        self._cats_full = None  # sitemap 全量分类
        self._srcs = None       # [slug]
        self._home = None
        return

    def getName(self):
        return "ForHerTube"

    def getDependence(self):
        return []

    def isVideoFormat(self, url):
        u = (url or "").lower()
        return (".m3u8" in u) or (".mp4" in u)

    def manualVideoCheck(self):
        return False

    def destroy(self):
        return

    # ------------------------------------------------------------------ 基础
    def _f(self, url, ref=None, ua=None, retry=3, min_len=20000):
        """抓页；短响应/地域屏蔽页自动重试（站点对部分出口 IP 返回 Florida 屏蔽页）。"""
        h = {
            "User-Agent": ua or self.UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        if ref:
            h["Referer"] = ref
        t = ""
        for i in range(retry + 1):
            r = None
            try:
                r = self.fetch(url, headers=h)
            except TypeError:
                try:
                    r = self.fetch(url)
                except Exception:
                    r = None
            except Exception:
                r = None
            if isinstance(r, str):
                t = r
            elif r is not None:
                t = getattr(r, "text", None)
                if t is None:
                    c = getattr(r, "content", b"") or b""
                    try:
                        t = c.decode("utf-8", "ignore")
                    except Exception:
                        t = ""
                t = t or ""
            if t and len(t) >= min_len and "Blocked due to legislation" not in t:
                return t
            if i < retry:
                time.sleep(0.8)
        if t and "Blocked due to legislation" in t:
            return ""
        return t or ""

    def _origin(self, url):
        try:
            p = urlparse(url)
            return "%s://%s" % (p.scheme or "https", p.netloc)
        except Exception:
            return ""

    def _abs(self, u, base):
        try:
            u = u.strip()
            if u.startswith("//"):
                return "https:" + u
            if u.startswith("http"):
                return u
            return urljoin(base or self.host, u)
        except Exception:
            return u

    # ------------------------------------------------------- /out/ 载荷解码
    def _target(self, link):
        """从 /out/?l=xxx 里解出合作站真实 URL；失败则返回 out 链接本身（可 302 跟随）。"""
        raw = link or ""
        m = re.search(r'[?&]l=([^&]+)', raw)
        if m:
            s = unquote(m.group(1))
            for mm in re.finditer(r'[A-Za-z0-9+/]{24,}={0,2}', s):
                seg = mm.group(0)
                for pad in (0, 1, 2, 3):
                    try:
                        d = base64.b64decode(seg + "=" * pad)
                    except Exception:
                        continue
                    us = re.findall(rb'https?://[^\x00-\x1f\x7f"\\ ]{10,400}', d)
                    if us:
                        u = us[0].decode("utf-8", "ignore")
                        u = u.split("\\")[0].strip()
                        if u.startswith("http"):
                            return u
        return self._abs(raw, self.host)

    def _enc_id(self, pid, target):
        b = base64.b64encode((target or "").encode("utf-8")).decode("ascii").rstrip("=")
        return pid + "@@" + b

    def _dec_id(self, vid):
        vid = vid or ""
        if "@@" in vid:
            pid, b = vid.rsplit("@@", 1)
            try:
                pad = "=" * ((4 - len(b) % 4) % 4)
                return pid, base64.b64decode(b + pad).decode("utf-8", "ignore")
            except Exception:
                return pid, ""
        return vid, ""

    # ------------------------------------------------------------- 列表解析
    def _cards(self, html):
        out = []
        if not html:
            return out
        seen = set()
        parts = html.split('data-public-id="')
        for p in parts[1:]:
            i = p.find('"')
            if i <= 0:
                continue
            pid = p[:i].strip()
            if not pid or len(pid) > 24 or pid in seen:
                continue
            m = re.search(r'href="(/out/\?[^"]+)"[^>]*?title="([^"]*)"', p)
            if not m:
                continue
            link = m.group(1).replace("&amp;", "&")
            name = html_mod.unescape(m.group(2)).strip()
            if not name:
                continue
            seen.add(pid)

            pic = ""
            mp = re.search(r'src="(https?://[^"]+?\.(?:jpg|jpeg|png|webp)[^"]*)"', p)
            if mp:
                pic = mp.group(1)

            score = ""
            ms = re.search(r'>\s*(\d{1,3})%<', p)
            if ms:
                score = ms.group(1) + "%"

            qual = ""
            mq = re.search(r'font-bold italic">\s*([^<]{1,10})<', p)
            if mq:
                qual = mq.group(1).strip()

            dur = ""
            md = re.search(r'(\d{1,2}:\d{2})\s*<span[^>]*>\s*/\s*</span>\s*<span[^>]*>\s*([\d:]{3,8})', p)
            if md:
                dur = md.group(2).strip()
            else:
                md2 = re.search(r'(\d{1,2}:\d{2})\s*/\s*(\d{1,2}:\d{2})', p)
                if md2:
                    dur = md2.group(2)

            src_slug, src_name = "", ""
            msrc = re.search(r'href="/source/([^"]+)"[^>]*>(.*?)</a>', p, re.S)
            if msrc:
                src_slug = msrc.group(1)
                src_name = re.sub(r"<[^>]+>", "", msrc.group(2)).strip()

            ago = ""
            ma = re.search(r'(\d+\s+(?:minute|hour|day|week|month|year)s?\s+ago)', p)
            if ma:
                ago = ma.group(1)

            target = self._target(link)
            self._meta[pid] = {
                "name": name, "pic": pic, "dur": dur, "qual": qual,
                "score": score, "src": src_name, "src_slug": src_slug,
                "ago": ago, "target": target,
            }
            if len(self._meta) > 800:
                self._meta.clear()
                self._meta[pid] = {
                    "name": name, "pic": pic, "dur": dur, "qual": qual,
                    "score": score, "src": src_name, "src_slug": src_slug,
                    "ago": ago, "target": target,
                }

            remark = " ".join([x for x in (qual, dur) if x])
            out.append({
                "vod_id": self._enc_id(pid, target),
                "vod_name": name,
                "vod_pic": pic,
                "vod_remarks": remark,
            })
        return out

    # ------------------------------------------------------------ 分类元数据
    def _load_cats(self, full=False):
        if full:
            if self._cats_full:
                return self._cats_full
            slugs = []
            try:
                xml = self._f(self.host + "/sitemap/item-collection/list/newest/default.xml")
                slugs = re.findall(r"<loc>https?://[^/]+/c/([^<]+)</loc>", xml or "")
            except Exception:
                slugs = []
            cats = self._norm_cats(slugs)
            if len(cats) > 50:
                self._cats_full = cats
                return cats
            return self._load_cats(False)
        if self._cats:
            return self._cats
        slugs = []
        try:
            home = self._f(self.host + "/")
            slugs = re.findall(r'href="/c/([^"]+)"', home or "")
        except Exception:
            slugs = []
        cats = self._norm_cats(slugs)
        if not cats:
            cats = self._norm_cats([])
        self._cats = cats
        return cats

    def _norm_cats(self, slugs):
        seen = set()
        cats = []
        for s in slugs:
            s = (s or "").strip().strip("/")
            if not s or s in seen:
                continue
            seen.add(s)
            name = " ".join([w.capitalize() if len(w) > 2 else w.upper() for w in s.replace("_", "-").split("-")])
            cats.append((s, name))
        if not cats:
            for s, n in self.FALLBACK_CATS:
                if s not in seen:
                    seen.add(s)
                    cats.append((s, n))
        return cats

    def _load_srcs(self):
        if self._srcs:
            return self._srcs
        srcs = []
        try:
            xml = self._f(self.host + "/sitemap/sources.xml")
            srcs = re.findall(r"<loc>https?://[^/]+/source/([^<]+)</loc>", xml or "")
        except Exception:
            srcs = []
        seen = set()
        out = []
        for s in srcs:
            s = s.strip().strip("/")
            if s and s not in seen:
                seen.add(s)
                out.append(s)
        self._srcs = out
        return out

    # ---------------------------------------------------------------- 筛选
    def _filter(self, with_az=False):
        f = [{
            "key": "orientation",
            "name": "方向",
            "value": [
                {"n": "全部", "v": ""},
                {"n": "异性", "v": "straight"},
                {"n": "同志", "v": "gay"},
                {"n": "人妖", "v": "shemale"},
            ],
        }, {
            "key": "pricing",
            "name": "资源",
            "value": [
                {"n": "全部", "v": ""},
                {"n": "免费", "v": "free"},
                {"n": "会员", "v": "membership-and-payperview-and-payperclip-and-fansubscription"},
            ],
        }]
        return f

    # ------------------------------------------------------------------ 首页
    def homeContent(self, filter):
        cats = self._load_cats()
        classes = []
        for tid, name in self.SPECIAL:
            classes.append({"type_id": tid, "type_name": name})
        hot = cats[:120]
        for slug, name in hot:
            classes.append({"type_id": "c_" + slug, "type_name": name})
        classes.append({"type_id": "fld_cat", "type_name": "※ 全部分类"})
        srcs = self._load_srcs()
        for s in srcs[:24]:
            classes.append({"type_id": "s_" + s, "type_name": "· " + s.capitalize()})
        if len(srcs) > 24:
            classes.append({"type_id": "fld_src", "type_name": "※ 全部来源"})

        flt = {}
        for c in classes:
            tid = c["type_id"]
            if tid.startswith("fld_"):
                continue
            flt[tid] = self._filter()
        return {"class": classes, "filters": flt}

    def homeVideoContent(self):
        if self._home:
            return {"list": self._home}
        items = []
        for path in ("/popular", "/new", "/rating"):
            html = self._f(self.host + path)
            items = self._cards(html)[:60]
            if items:
                break
        self._home = items
        return {"list": items}

    # ------------------------------------------------------------- 分类/列表
    def _folder_list(self, items, prefix, remark=""):
        out = []
        for vid, name in items:
            out.append({
                "vod_id": vid,
                "vod_name": name,
                "vod_pic": "",
                "vod_remarks": remark,
                "vod_tag": "folder",
            })
        return out

    def categoryContent(self, tid, pg, filter, extend):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        extend = extend or {}
        tid = tid or "popular"

        # 全部分类 -> 字母文件夹
        if tid == "fld_cat":
            cats = self._load_cats(True)
            groups = {}
            for slug, name in cats:
                k = slug[0].lower() if slug else "#"
                if not k.isalpha():
                    k = "#"
                groups[k] = groups.get(k, 0) + 1
            items = [("az_" + k, "%s (%d)" % (k.upper(), n)) for k, n in sorted(groups.items())]
            return {"list": self._folder_list(items, "az_"), "page": 1, "pagecount": 1, "limit": 100, "total": len(items)}

        if tid.startswith("az_"):
            k = tid[3:].lower()
            cats = self._load_cats(True)
            items = []
            seen = set()
            for slug, name in cats:
                kk = slug[0].lower() if slug else "#"
                if not kk.isalpha():
                    kk = "#"
                if kk != k or slug in seen:
                    continue
                seen.add(slug)
                items.append(("c_" + slug, name))
            return {"list": self._folder_list(items, "c_"), "page": 1, "pagecount": 1, "limit": 100, "total": len(items)}

        if tid == "fld_src":
            srcs = self._load_srcs()
            groups = {}
            for s in srcs:
                k = s[0].lower() if s else "#"
                if not k.isalpha():
                    k = "#"
                groups[k] = groups.get(k, 0) + 1
            items = [("sz_" + k, "%s (%d)" % (k.upper(), n)) for k, n in sorted(groups.items())]
            return {"list": self._folder_list(items, "sz_"), "page": 1, "pagecount": 1, "limit": 100, "total": len(items)}

        if tid.startswith("sz_"):
            k = tid[3:].lower()
            srcs = self._load_srcs()
            items = []
            for s in srcs:
                kk = s[0].lower() if s else "#"
                if not kk.isalpha():
                    kk = "#"
                if kk == k:
                    items.append(("s_" + s, s.capitalize()))
            return {"list": self._folder_list(items, "s_"), "page": 1, "pagecount": 1, "limit": 100, "total": len(items)}

        # 真实列表
        if tid.startswith("c_"):
            url = self.host + "/c/" + tid[2:]
        elif tid.startswith("s_"):
            url = self.host + "/source/" + tid[2:]
        elif tid in ("new", "popular", "rating"):
            url = self.host + "/" + tid
        else:
            url = self.host + "/popular"

        qs = []
        if extend.get("orientation"):
            qs.append("orientation=" + quote(extend["orientation"]))
        if extend.get("pricing"):
            qs.append("pricing=" + quote(extend["pricing"]))
        if pg > 1:
            qs.append("page=%d" % pg)
        if qs:
            url += "?" + "&".join(qs)

        html = self._f(url)
        items = self._cards(html)
        pagecount = pg + 1 if 'rel="next"' in (html or "") else pg
        return {"list": items, "page": pg, "pagecount": pagecount, "limit": 120, "total": 999999}

    # ------------------------------------------------------------------ 详情
    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        vid = vid or ""
        pid, target = self._dec_id(vid)
        info = self._meta.get(pid, {})
        if not target:
            target = info.get("target", "")

        streams = self._streams(target) if target else []
        self._play[pid] = streams

        froms, urls = [], []
        if streams:
            for i, s in enumerate(streams[:6]):
                froms.append(s[0])
                urls.append(s[0] + "$" + vid + "@i" + str(i))
        else:
            froms.append("网页嗅探")
            urls.append("网页嗅探$" + vid + "@i-1")

        name = info.get("name") or pid
        pic = info.get("pic") or ""
        dur = info.get("dur") or ""
        qual = info.get("qual") or ""
        src = info.get("src") or ""
        score = info.get("score") or ""
        ago = info.get("ago") or ""

        content = []
        if src:
            content.append("来源：%s" % src)
        if dur:
            content.append("时长：%s" % dur)
        if qual:
            content.append("标记：%s" % qual)
        if score:
            content.append("好评：%s" % score)
        if ago:
            content.append("发布：%s" % ago)
        content.append("站内为聚合外链，播放走合作站直链抽取。")

        return {"list": [{
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": pic,
            "type_name": src or "欧美",
            "vod_year": "",
            "vod_area": "欧美",
            "vod_remarks": " ".join([x for x in (qual, dur) if x]),
            "vod_actor": src,
            "vod_director": "",
            "vod_content": "\n".join(content),
            "vod_play_from": "$$$".join(froms),
            "vod_play_url": "$$$".join(urls),
        }]}

    # ------------------------------------------------------------------ 播放
    def playerContent(self, flag, id, vipFlags):
        vid, idx = id or "", -1
        if "@i" in vid:
            vid, sidx = vid.rsplit("@i", 1)
            try:
                idx = int(sidx)
            except Exception:
                idx = -1
        pid, target = self._dec_id(vid)
        info = self._meta.get(pid, {})
        if not target:
            target = info.get("target", "")

        streams = self._play.get(pid) or []
        if not streams and target:
            streams = self._streams(target)
            self._play[pid] = streams

        if streams:
            s = streams[idx] if 0 <= idx < len(streams) else streams[0]
            return {
                "parse": 0,
                "playUrl": "",
                "url": s[1],
                "header": {"User-Agent": s[3] or self.UAD, "Referer": s[2] or ""},
            }
        return {
            "parse": 1,
            "playUrl": "",
            "url": target or self.host,
            "header": {"User-Agent": self.UAD},
        }

    # ------------------------------------------------------- 直链抽取（核心）
    def _streams(self, target):
        """抓目标页，抽 (标签, 直链, Referer, UA) 列表，最高分辨率在前。
        站点有 A/B 变体，抽不到时换 UA / 带 Referer 再试。"""
        if not target:
            return []
        got = []
        for ua, ref in ((self.UAD, None), (self.UA, None), (self.UAD, self.host + "/")):
            html = self._f(target, ref=ref, ua=ua, retry=2, min_len=800)
            if (not html) or len(html) < 400:
                continue
            got = self._extract(html, target)
            if got:
                return got
        return got

    def _extract(self, html, target):
        page = target if target.startswith("http") else self.host
        origin = self._origin(page) or self.host
        h = html.replace("\\/", "/").replace("&amp;", "&")

        raw = []   # (url, kind)
        for u in re.findall(r'''(?:https?:)?//[^\s"'<>\\)]+?\.m3u8[^\s"'<>\\)]*''', h, re.I):
            raw.append((self._abs(u, origin), "hls"))
        for m in re.finditer(r'''video(?:_alt)?_url\s*[:=]\s*['"]([^'"]+\.mp4[^'"]*)['"]''', h, re.I):
            raw.append((self._abs(m.group(1), origin), "mp4"))
        for m in re.finditer(r'''<source[^>]+src=['"]([^'"]+)['"]''', h, re.I):
            raw.append((self._abs(m.group(1), origin), "mp4"))
        for m in re.finditer(r'''(?:file|src|videoSrc|video_url)\s*[:=]\s*['"]([^'"]+\.(?:mp4|m3u8)[^'"]*)['"]''', h, re.I):
            raw.append((self._abs(m.group(1), origin), "mp4"))
        for u in re.findall(r'''(?:https?:)?//[^\s"'<>\\)]+?\.mp4[^\s"'<>\\)]*''', h, re.I):
            raw.append((self._abs(u, origin), "mp4"))

        full, trail = [], []
        seen = set()
        for u, kind in raw:
            if not u or u in seen:
                continue
            lu = u.lower()
            if ".mp4.jpg" in lu or "screenshot" in lu or "/thumb" in lu:
                continue
            if ("heat-preview" in lu) or ("heatmap" in lu) or ("/ads/" in lu) \
                    or ("advert" in lu) or ("vast" in lu) or ("preroll" in lu) or ("/blank." in lu):
                continue
            # xhamster 预览 CDN：IP 签名防盗链且非正片，直接丢弃（宁缺勿假）
            if "video-pr." in lu:
                continue
            # 图床 hover 预览（thumb-*.flixcdn.com /preview/big-720-*.mp4）是几秒小样，丢弃
            mhost = re.sub(r"^https?://([^/]+).*", r"\1", lu)
            if mhost.startswith("thumb") or "/preview/big-" in lu:
                continue
            seen.add(u)
            res = 0
            vals = re.findall(r'(2160|1080|720|480|360)p', lu)
            if vals:
                res = max(int(v) for v in vals)
            else:
                mr = re.search(r'[_\-/\.](2160|1080|720|480|360)[_\-/\.]', lu)
                if mr:
                    res = int(mr.group(1))
                elif "2160" in lu or "4k" in lu:
                    res = 2160
            is_trail = ("trailer" in lu) or ("preview" in lu) or ("_short" in lu)
            # 合作站预告只有 720/960/1440 档，低档路径 404，直接跳过
            if is_trail and res and res < 720:
                continue
            # HLS 一般就是正片，给一点权重；xhamster 正片 CDN(video-nss) 加权
            score = res * 10 + (5 if kind == "hls" else 0)
            if "video-nss" in lu:
                score += 60
            item = (score, res, kind, u, page, is_trail)
            (trail if is_trail else full).append(item)

        pick = full if full else trail
        pick.sort(key=lambda x: -x[0])

        out = []
        used = set()
        for score, res, kind, u, ref, is_trail in pick:
            if u in used:
                continue
            used.add(u)
            if is_trail:
                label = "预告%dP" % res if res else "预告"
            elif res:
                label = "%dP" % res
            elif kind == "hls":
                label = "HLS"
            else:
                label = "MP4-%d" % (len(out) + 1)
            ua = self.UAD if kind == "mp4" else self.UA
            out.append((label, u, ref, ua))
            if len(out) >= 5:
                break
        return out

    # ------------------------------------------------------------------ 搜索
    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        url = self.host + "/search/" + quote((key or "").strip())
        if pg > 1:
            url += "?page=%d" % pg
        html = self._f(url)
        if not html:
            return {"list": [], "page": pg}
        # 无结果时站点仍会渲染 120 张推荐卡，必须按结果数判定
        if "No results found" in html:
            return {"list": [], "page": pg}
        m = re.search(r'For Women\s*[\(\（](\d+)[\)\）]', html)
        if m and m.group(1) == "0":
            return {"list": [], "page": pg}
        return {"list": self._cards(html), "page": pg}

    # -------------------------------------------------------------- localProxy
    def localProxy(self, param):
        try:
            if (param or {}).get("type") != "img":
                return [404, "text/plain", "", {}]
            u = param.get("url") or ""
            if not u:
                return [404, "text/plain", "", {}]
            try:
                u = base64.b64decode(u.encode()).decode("utf-8")
            except Exception:
                pass
            r = self.fetch(u, headers={"User-Agent": self.UA, "Referer": self.host + "/"})
            data = r if isinstance(r, bytes) else (getattr(r, "content", b"") or b"")
            if not isinstance(data, bytes):
                data = str(data).encode("utf-8", "ignore")
            ct = "image/jpeg"
            if data[:4] == b"\x89PNG":
                ct = "image/png"
            elif data[:3] == b"GIF":
                ct = "image/gif"
            return [200, ct, data, {}]
        except Exception:
            return [404, "text/plain", "", {}]