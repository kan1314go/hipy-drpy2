# MissJav spider for TVBox (missjav.one / LTX library)
# Data source: Nuxt SSR pages, embedded __NUXT_DATA__ JSON.
# Playback: detail page playbackUrl (HLS, full length, needs Referer + Origin).
# Only videos flagged online (search?online=1, 30 titles) carry a playbackUrl;
# other titles are download-only (ed2k) and show no playable episode.

try:
    from base.spider import BaseSpider
except Exception:
    try:
        from spiders.base import BaseSpider
    except Exception:
        class BaseSpider(object):
            pass

import base64
import json
import random
import re
import time
import urllib.parse
import urllib.request

try:
    import requests
except Exception:
    requests = None


class Spider(BaseSpider):
    BASE = "https://missjav.one"
    UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
    HEADERS = {
        "User-Agent": UA,
        "Referer": "https://missjav.one/",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8,ja;q=0.7",
    }
    PLAY_HEADERS = {
        "User-Agent": UA,
        "Referer": "https://missjav.one/",
        "Origin": "https://missjav.one",
    }
    # v4: extra playable lines for magnet-only titles, probed the AVDB way
    # (KanAV / 123AV by code). GetAV segments 403 and MissAV surrit 403
    # from this VM (2026-12-05 probe), so they are NOT added.
    AV123_HOST = "https://123av.com"
    KANAV_HOSTS = ["https://kanav.ad", "https://kanav.info"]
    REQ_TIMEOUT = 8
    EXT_UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
    # category id is the search query string (one to one with site navigation)
    CATS = [
        ("online=1", "在线视频"),
        ("sort=featured", "精选视频"),
        ("sort=latest", "最新视频"),
        ("categories=actresses", "演员"),
    ]

    def getName(self):
        return "MissJav"

    def getDependence(self):
        return []

    def init(self, extend=""):
        pass

    def destroy(self):
        pass

    # ---------- http ----------

    def _sleep(self):
        time.sleep(random.uniform(1.0, 3.0))

    def _get(self, url):
        last = ""
        for _ in range(3):
            self._sleep()
            try:
                req = urllib.request.Request(url, headers=self.HEADERS)
                with urllib.request.urlopen(req, timeout=15) as r:
                    return r.read().decode("utf-8", "ignore")
            except Exception as e:
                last = str(e)
                if requests is not None:
                    try:
                        r = requests.get(url, headers=self.HEADERS, timeout=15)
                        if r.status_code == 200:
                            return r.text
                    except Exception as e2:
                        last = str(e2)
        return ""

    def _get_bytes(self, url, headers=None):
        h = headers or self.HEADERS
        for _ in range(3):
            self._sleep()
            try:
                req = urllib.request.Request(url, headers=h)
                with urllib.request.urlopen(req, timeout=15) as r:
                    return r.read(), r.headers.get_content_type()
            except Exception:
                if requests is not None:
                    try:
                        r = requests.get(url, headers=h, timeout=15)
                        if r.status_code == 200:
                            return r.content, r.headers.get("Content-Type", "")
                    except Exception:
                        pass
        return b"", ""

    # ---------- nuxt data ----------
    # __NUXT_DATA__ is a flat array. Every value inside a dict/list is an
    # integer reference to a slot. A slot holds the real value: a string, a
    # bare number, a bool, null, a dict or a list. A slot value that is a
    # primitive is final and must NOT be re-resolved as another reference.

    def _resolve(self, arr, v, depth=0, path=()):
        if depth > 25:
            return v
        if isinstance(v, int) and not isinstance(v, bool) and 0 <= v < len(arr):
            if v in path:
                return v
            target = arr[v]
            if isinstance(target, dict):
                return {k: self._resolve(arr, x, depth + 1, path + (v,)) for k, x in target.items()}
            if isinstance(target, list):
                return [self._resolve(arr, x, depth + 1, path + (v,)) for x in target]
            return target
        if isinstance(v, dict):
            return {k: self._resolve(arr, x, depth + 1, path) for k, x in v.items()}
        if isinstance(v, list):
            return [self._resolve(arr, x, depth + 1, path) for x in v]
        return v

    def _nuxt_arr(self, html):
        m = re.search(r'<script[^>]*id="__NUXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
        if not m:
            return None
        try:
            return json.loads(m.group(1))
        except Exception:
            return None

    def _data_dict(self, html):
        # root = [marker, {data, state, ...}]; data = [marker, {key: value}]
        arr = self._nuxt_arr(html)
        if not arr:
            return None
        try:
            root = self._resolve(arr, arr[0])
            data = root[1]["data"]
            if isinstance(data, list) and len(data) > 1 and isinstance(data[1], dict):
                return data[1]
            return None
        except Exception:
            return None

    def _search_result(self, html):
        # key: catalog-search:public:{...} -> {items, total, page, limit}
        d = self._data_dict(html)
        if not d:
            return [], 0, 1, 24
        for k, v in d.items():
            if k.startswith("catalog-search:") and isinstance(v, dict) and "items" in v:
                items = v.get("items") or []
                try:
                    total = int(v.get("total") or 0)
                except Exception:
                    total = 0
                try:
                    page = int(v.get("page") or 1)
                except Exception:
                    page = 1
                return items, total, page, 24
        return [], 0, 1, 24

    def _home_sections(self, html):
        # home-page-data -> {featured, categories, sections:[{key,title,items}]}
        d = self._data_dict(html)
        if not d:
            return []
        hp = d.get("home-page-data") or {}
        sections = hp.get("sections") or []
        return sections if isinstance(sections, list) else []

    def _detail_video(self, html, slug):
        # key: video-detail:<slug> -> video dict (playbackUrl, catalogMetadata)
        d = self._data_dict(html)
        if not d:
            return None
        for k, v in d.items():
            if k.startswith("video-detail:") and isinstance(v, dict):
                if v.get("slug") == slug or k == "video-detail:" + slug:
                    return v
        for k, v in d.items():
            if k.startswith("video-detail:") and isinstance(v, dict):
                return v
        return None

    # ---------- item builders ----------

    def _size(self, n):
        try:
            n = int(n)
        except Exception:
            return ""
        for u in ("B", "KB", "MB", "GB"):
            if n < 1024:
                return "%.1f%s" % (n, u)
            n /= 1024.0
        return "%.1fTB" % n

    def _cover(self, url):
        # cover host c0.jdbstatic.com is JavDB's CDN; javdb.com is
        # DNS-poisoned in China, so the official cover never loads there
        # (user sees letter placeholders). Route it through the neutral
        # public image proxy images.weserv.nl so the cover loads.
        u = url or ""
        if u.startswith("https://c0.jdbstatic.com/") or u.startswith("http://c0.jdbstatic.com/"):
            return "https://images.weserv.nl/?url=" + urllib.parse.quote(u, safe="")
        return u

    # ---------- extra lines (v4, AVDB way) ----------
    # For titles with no playbackUrl, probe KanAV / 123AV by code and add
    # them as extra playable groups. Resolved at play time (123AV links
    # expire in minutes). GetAV / MissAV are NOT added: GetAV segments
    # 403 and MissAV surrit playlist 403 from this VM (2026-12-05 probe).

    def _soft(self, fn):
        try:
            return fn()
        except Exception:
            return None

    def _site_get(self, url, headers=None, timeout=None, tries=1):
        # v5: tries>1 retries the fetch (play-time calls use tries=2,
        # timeout=15; probes keep the single fast attempt).
        hdrs = {"User-Agent": self.EXT_UA,
                "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8"}
        if headers:
            hdrs.update(headers)
        to = timeout or self.REQ_TIMEOUT
        last = {"status": 0, "text": "", "finalUrl": url}
        for _ in range(max(1, int(tries))):
            if requests is not None:
                try:
                    r = requests.get(url, headers=hdrs, timeout=to)
                    last = {"status": int(r.status_code), "text": r.text or "",
                            "finalUrl": r.url or url}
                    if last["status"] == 200 and last["text"]:
                        return last
                except Exception:
                    pass
            try:
                req = urllib.request.Request(url, headers=hdrs)
                with urllib.request.urlopen(req, timeout=to) as r:
                    last = {"status": int(r.status), "text": r.read().decode("utf-8", "ignore"),
                            "finalUrl": r.geturl() or url}
                    if last["status"] == 200 and last["text"]:
                        return last
            except Exception:
                pass
            time.sleep(1)
        return last

    def _probe_123(self, number):
        lower = str(number or "").lower()
        if not lower:
            return None
        r = self._site_get(self.AV123_HOST + "/cn/search?keyword=" + urllib.parse.quote(number, safe=""),
                           {"Referer": self.AV123_HOST + "/"})
        if r["status"] != 200 or not r["text"]:
            return None
        needle = "/cn/v/" + lower
        at = r["text"].find(needle)
        while at != -1:
            nxt = r["text"][at + len(needle):at + len(needle) + 1]
            if nxt in ('"', "'", "?", "#"):
                return {"slug": lower}
            at = r["text"].find(needle, at + 1)
        return None

    def _play_123(self, slug):
        page_url = self.AV123_HOST + "/cn/v/" + slug
        res = self._site_get(page_url, {"Referer": self.AV123_HOST + "/cn/"},
                             timeout=15, tries=2)
        html = res["text"] or ""
        if not html:
            raise ValueError("123AV 详情页拉取失败")
        play_url = ""
        pj = re.search(r"x-data=\"player\(JSON\.parse\('([\s\S]*?)'\)", html)
        if pj:
            try:
                clean = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), pj.group(1))
                clean = clean.replace("\\/", "/").replace("\\'", "'")
                eps = json.loads(clean)
                if isinstance(eps, list):
                    for ep in eps:
                        if not isinstance(ep, dict):
                            continue
                        u = str(ep.get("url") or "").strip().replace("\\/", "/").replace("\\", "")
                        if u:
                            play_url = u
                            break
            except Exception:
                pass
        if not play_url:
            found = re.findall(r"[\"'](https?:\\?/\\?/[^\"']*(?:javplayer|player|embed|\.m3u8)[^\"']*)[\"']", html) or []
            for raw in found:
                u = raw.replace("\\/", "/").replace("\\", "")
                if u:
                    play_url = u
                    break
        if not play_url:
            raise ValueError("123AV 未找到播放地址")
        if re.search(r"\.(m3u8|mp4|flv|mpd)(\?|$)", play_url, re.I) or "index.png" in play_url:
            return {"url": play_url,
                    "headers": {"User-Agent": self.EXT_UA, "Referer": self.AV123_HOST + "/cn/"},
                    "format": "hls" if ".m3u8" in play_url else "auto"}
        inner = self._soft(lambda: self._site_get(play_url, {"Referer": page_url}))
        if inner and inner.get("text"):
            m3 = re.search(r"[\"'](https?://[^\"']+\.m3u8[^\"']*)[\"']", inner["text"], re.I)
            if m3:
                return {"url": m3.group(1).replace("\\/", "/"),
                        "headers": {"User-Agent": self.EXT_UA, "Referer": play_url},
                        "format": "hls"}
            mp4s = re.findall(r"[\"'](https?://[^\"']+\.mp4[^\"']*)[\"']", inner["text"], re.I) or []
            for raw in mp4s:
                u2 = raw.replace("\\/", "/")
                if not re.search(r"sample|preview|trailer", u2, re.I):
                    return {"url": u2, "headers": {"User-Agent": self.EXT_UA, "Referer": play_url}, "format": "auto"}
        em = re.match(r"^(https?://[^/]+)/e/([a-zA-Z0-9_]+)", play_url, re.I)
        if em:
            q = ""
            if "?" in play_url:
                q = play_url[play_url.index("?"):] + "&"
            else:
                q = "?"
            api_res = self._soft(lambda: self._site_get(em.group(1) + "/stream" + q + "id=" + em.group(2), {"Referer": play_url}))
            data = None
            if api_res and api_res.get("text"):
                try:
                    data = json.loads(api_res["text"])
                except Exception:
                    data = None
            stream = ""
            if isinstance(data, dict) and isinstance(data.get("media"), dict):
                stream = data["media"].get("stream") or ""
            if stream:
                return {"url": str(stream).replace("\\/", "/"),
                        "headers": {"User-Agent": self.EXT_UA, "Referer": play_url},
                        "format": "hls"}
        raise ValueError("123AV 取链失败")

    def _kanav_find_hit(self, text, number):
        src = str(text or "")
        pattern = r"<a[^>]+href=[\"'](/index\.php/vod/play/[^\"']+)[\"'][^>]*>(?:\s*<[^>]+>)*\s*" + re.escape(number) + r"(?![A-Za-z0-9-])"
        found = re.search(pattern, src, re.I)
        if not found:
            return None
        return {"playPath": found.group(1)}

    def _kanav_search_on(self, host, number):
        r = self._site_get(host + "/index.php/vod/search.html?wd=" + urllib.parse.quote(number, safe=""),
                           {"Referer": host + "/"})
        if r["status"] != 200 or not r["text"] or "Just a moment" in r["text"]:
            return None
        hit = self._kanav_find_hit(r["text"], number)
        if not hit:
            return None
        return {"host": host, "playPath": hit["playPath"]}

    def _probe_kanav(self, number):
        if not number:
            return None
        for host in self.KANAV_HOSTS:
            hit = self._soft(lambda host=host: self._kanav_search_on(host, number))
            if hit:
                return hit
        return None

    def _play_kanav(self, ref):
        pref = []
        base_list = [str(ref.get("host") or "")] + list(self.KANAV_HOSTS)
        for h in base_list:
            if h and h not in pref:
                pref.append(h)
        html = ""
        for cur in pref:
            rr = self._soft(lambda cur=cur: self._site_get(cur + str(ref.get("playPath") or ""), {"Referer": cur + "/"}, timeout=15, tries=2))
            if rr and rr.get("status") == 200 and rr.get("text"):
                html = rr["text"]
                break
        found = re.search(r"player_aaaa=(\{[\s\S]*?\})\s*</script>", html) or re.search(r"player_aaaa=(\{[\s\S]*?\});", html)
        if not found:
            raise ValueError("KanAV 播放页解析失败")
        try:
            conf = json.loads(found.group(1))
        except Exception:
            conf = None
        if not isinstance(conf, dict):
            raise ValueError("KanAV 播放页解析失败")
        url = str(conf.get("url") or "")
        if not url:
            raise ValueError("KanAV 未找到播放地址")
        try:
            enc = int(conf.get("encrypt") or 0)
            if enc == 2:
                url = urllib.parse.unquote(str(url))
                clean = str(url).replace("-", "+").replace("_", "/").replace(" ", "")
                while len(clean) % 4:
                    clean = clean + "="
                raw = base64.b64decode(clean)
                url = urllib.parse.unquote(raw.decode("utf-8"))
            elif enc == 1:
                url = urllib.parse.unquote(url)
        except Exception:
            raise ValueError("KanAV 播放地址解码失败")
        if not re.match(r"^https?://", url, re.I):
            raise ValueError("KanAV 播放地址异常")
        return {"url": url,
                "headers": {"User-Agent": self.EXT_UA, "Referer": "https://kanav.ad/"},
                "format": "hls" if ".m3u8" in url else "auto"}

    def _extra_sources(self, code, slug):
        """AVDB way: probe KanAV + 123AV by code, return [(name, [episodes])]
        of hits only. Each episode is name$<compact JSON ref> with kind +
        id + the fields playerContent needs to resolve it at play time.
        (v5: refs are compact separators=(',', ':') like AVDB, and carry
        "code" so playerContent can fall back to the next line.)"""
        lower = str(code or "").lower()
        sources = []
        if not lower:
            return sources
        hit = self._soft(lambda: self._probe_kanav(lower))
        if hit:
            value = json.dumps({"kind": "kanav", "id": slug, "code": lower,
                                "host": hit.get("host", ""),
                                "playPath": hit.get("playPath", "")},
                               ensure_ascii=False, separators=(",", ":"))
            sources.append(("KanAV", ["正片$" + value]))
        hit = self._soft(lambda: self._probe_123(lower))
        if hit:
            value = json.dumps({"kind": "av123", "id": slug, "code": lower,
                                "slug": hit.get("slug", "")},
                               ensure_ascii=False, separators=(",", ":"))
            sources.append(("123AV", ["正片$" + value]))
        return sources

    def _ref_json(self, ref):
        return json.dumps(ref, ensure_ascii=False, separators=(",", ":"))

    def _item(self, v):
        code = v.get("code") or ""
        title = v.get("title") or ""
        name = (code + " " + title).strip()
        if len(name) > 80:
            name = name[:80]
        remarks = []
        rd = v.get("releaseDate") or ""
        if rd:
            remarks.append(str(rd)[:10])
        if v.get("hasSubtitle"):
            remarks.append("有字幕")
        if v.get("isOnline"):
            remarks.append("在线")
        fs = v.get("fileSizeBytes")
        sz = self._size(fs)
        if sz:
            remarks.append(sz)
        return {
            "vod_id": v.get("slug") or "",
            "vod_name": name,
            "vod_pic": self._cover(v.get("coverUrl") or ""),
            "vod_remarks": " ".join(remarks),
        }

    def _search_url(self, query, pg):
        return "%s/search?%s&page=%s" % (self.BASE, query, pg)

    # ---------- contract methods ----------

    def homeContent(self, filter=False):
        classes = [{"type_id": q, "type_name": n} for q, n in self.CATS]
        result = {"class": classes, "list": [], "filters": {}}
        try:
            html = self._get(self.BASE + "/")
            if html:
                items = []
                for s in self._home_sections(html):
                    items.extend(s.get("items") or [])
                result["list"] = [self._item(v) for v in items[:24]]
        except Exception:
            pass
        return result

    def homeVideoContent(self):
        result = {"list": []}
        try:
            html = self._get(self.BASE + "/")
            if html:
                items = []
                for s in self._home_sections(html):
                    items.extend(s.get("items") or [])
                result["list"] = [self._item(v) for v in items[:24]]
        except Exception:
            pass
        return result

    def categoryContent(self, tid, pg, filter=False, extend=None):
        pg = int(pg) if str(pg).isdigit() else 1
        result = {"page": pg, "pagecount": 9999, "limit": 24, "total": 9999, "list": []}
        try:
            html = self._get(self._search_url(tid, pg))
            if html:
                items, total, _page, _limit = self._search_result(html)
                result["list"] = [self._item(v) for v in items]
                if total > 0:
                    result["total"] = total
                    result["pagecount"] = (total + 23) // 24
                elif items:
                    result["total"] = len(items)
                    result["pagecount"] = pg
        except Exception:
            pass
        return result

    def detailContent(self, ids):
        slug = ids[0] if ids else ""
        result = {"list": []}
        try:
            html = self._get(self.BASE + "/video/" + urllib.parse.quote(slug))
            v = self._detail_video(html, slug) if html else None
            if not v:
                v = {"slug": slug, "title": slug}
            code = v.get("code") or ""
            title = v.get("title") or ""
            name = (code + " " + title).strip()
            cm = v.get("catalogMetadata") or {}
            actors = cm.get("actors") or []
            if isinstance(actors, str):
                actors = [actors]
            maker = cm.get("maker") or ""
            director = cm.get("director") or ""
            content = v.get("description") or ""
            if maker:
                content = (content + " 厂商:" + maker) if content else ("厂商:" + maker)
            if director:
                content = content + " 导演:" + director
            play_url = ""
            play_from = "在线播放"
            url = v.get("playbackUrl") or ""
            if url:
                play_url = "正片$" + url
            elif code:
                # magnet-only title: AVDB way, inject every probed line as
                # its own source group; a dead line is simply not listed.
                sources = self._extra_sources(code, v.get("slug") or slug)
                if sources:
                    play_from = "$$$".join([s[0] for s in sources])
                    play_url = "$$$".join(["#".join(s[1]) for s in sources])
                else:
                    value = self._ref_json({"kind": "info", "id": v.get("slug") or slug,
                                            "msg": "这部片暂时没有可用资源"})
                    play_from = "资源"
                    play_url = "暂无资源$" + value
            item = {
                "vod_id": v.get("slug") or slug,
                "vod_name": name,
                "vod_pic": self._cover(v.get("coverUrl") or ""),
                "type_name": "在线视频" if v.get("isOnline") else "资源",
                "vod_year": str(v.get("releaseDate") or "")[:10],
                "vod_area": maker,
                "vod_actor": ",".join(actors),
                "vod_director": director,
                "vod_content": content,
                "vod_play_from": play_from,
                "vod_play_url": play_url,
            }
            result["list"] = [item]
        except Exception:
            pass
        return result

    def searchContent(self, key, quick=False, pg="1"):
        pg = int(pg) if str(pg).isdigit() else 1
        result = {"list": [], "page": pg}
        try:
            q = urllib.parse.quote(key)
            html = self._get("%s/search?q=%s&page=%s" % (self.BASE, q, pg))
            if html:
                items, total, _page, _limit = self._search_result(html)
                result["list"] = [self._item(v) for v in items]
                if total > 0:
                    result["total"] = total
        except Exception:
            pass
        return result

    def playerContent(self, flag, id, vipFlags=None):
        # AVDB way: episode value is a compact JSON ref {"kind": ...},
        # dispatched by kind and resolved at play time (123AV links are
        # short-lived signatures). If the tapped line fails, switch to
        # the next line of the same title instead of returning null; only
        # when every line fails return an explicit error with url "".
        raw = str(id or "").strip()
        ref = None
        if raw.startswith("{"):
            try:
                ref = json.loads(raw)
            except Exception:
                ref = None
        elif '{"kind"' in raw:
            try:
                ref = json.loads(raw[raw.index("{"):])
            except Exception:
                ref = None
        if isinstance(ref, dict) and ref.get("kind") == "info":
            return {"parse": 0, "jx": 0, "url": "",
                    "msg": str(ref.get("msg") or "这部片暂时没有可用资源")}
        if isinstance(ref, dict) and ref.get("kind") in ("kanav", "av123"):
            code = str(ref.get("code") or ref.get("slug") or "")
            order = ["kanav", "av123"] if ref.get("kind") == "kanav" else ["av123", "kanav"]
            errs = []
            for kind in order:
                try:
                    if kind == "kanav":
                        if ref.get("kind") == "kanav" and ref.get("playPath"):
                            play = self._play_kanav(ref)
                        else:
                            hit = self._soft(lambda: self._probe_kanav(code.lower()))
                            if not hit:
                                raise ValueError("KanAV 未找到该片")
                            play = self._play_kanav(hit)
                    else:
                        slug = str(ref.get("slug") or code.lower())
                        if not slug:
                            raise ValueError("123AV 缺少番号")
                        play = self._play_123(slug)
                    return {"parse": 0, "jx": 0, "url": play["url"],
                            "header": play["headers"], "format": play.get("format", "hls")}
                except Exception as e:
                    errs.append("%s取链失败(%s)" % ("KanAV" if kind == "kanav" else "123AV", e))
                    continue
            return {"parse": 0, "jx": 0, "url": "",
                    "msg": "两条线都取不到地址：" + "；".join(errs) + "，请稍后再试"}
        result = {"parse": 0, "jx": 0, "url": id, "header": dict(self.PLAY_HEADERS)}
        return result

    def localProxy(self, param):
        try:
            u = ""
            if isinstance(param, dict):
                u = param.get("url") or param.get("u") or ""
            if not u:
                return [404, "text/plain", ""]
            data, ctype = self._get_bytes(u)
            if not data:
                return [404, "text/plain", ""]
            if not ctype:
                ctype = "image/jpeg"
            return [200, ctype, data]
        except Exception:
            return [404, "text/plain", ""]

    def isVideoFormat(self, url):
        if not url:
            return False
        u = url.lower()
        return ".m3u8" in u or ".mp4" in u or ".m4s" in u

    def manualVideoCheck(self):
        return False

    def action(self, action):
        return None
