# -*- coding: utf-8 -*-
# 套路影视

import gzip
import json
import re
import urllib.error
import urllib.parse
import urllib.request

try:
    from base.spider import Spider as BaseSpider
except ImportError:
    try:
        from base.spider import BaseSpider
    except ImportError:
        try:
            from spider import Spider as BaseSpider
        except ImportError:
            try:
                from spider import BaseSpider
            except ImportError:
                class BaseSpider:
                    pass


class Spider(BaseSpider):
    HOST = 'https://www.taoluyingshi.vip'
    UA = ('Mozilla/5.0 (Linux; Android 14; Redmi K70) AppleWebKit/537.36 '
          '(KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36')
    # type 2 == type 13, type 4 == type 24 (identical content on site)
    CATS_LOGIN = [
        ('0', '推荐'),
        ('1', '福利片'),
        ('2', '直播回放'),
        ('3', '異趣直播'),
        ('4', '艾踩視頻'),
        ('20', '调教视频'),
        ('new', '今日更新'),
    ]
    CATS_GUEST = [
        ('0', '推荐'),
        ('2', '直播回放'),
        ('20', '调教视频'),
        ('4', '艾踩视频'),
        ('new', '今日更新'),
    ]
    # guest mode: homepage sections (13 -> 2, 24 -> 4)
    SEC_MAP = {'2': '13', '20': '20', '4': '24'}

    def init(self, extend=""):
        self.extend = extend or ''
        self._cookie = ''
        # extend config holds the login cookie (paste the Cookie header
        # value after logging in via a browser); detected by its keys.
        if 'user_check=' in self.extend or 'PHPSESSID=' in self.extend:
            self._cookie = self.extend.strip()

    def __init__(self):
        self._cache = {}
        self.extend = ''
        self._cookie = ''

    def _gunzip(self, raw):
        if not raw:
            return b''
        if raw[:2] != b'\x1f\x8b':
            return raw
        try:
            return gzip.decompress(raw)
        except Exception:
            pass
        # truncated gzip: salvage what the stream yields
        import zlib
        try:
            d = zlib.decompressobj(31)
            out = d.decompress(raw)
            out += d.flush()
            return out
        except Exception:
            return b''

    def _http(self, url, timeout=20):
        for _ in range(3):
            try:
                headers = {'User-Agent': self.UA, 'Accept-Encoding': 'gzip',
                           'Referer': self.HOST + '/'}
                if self._cookie:
                    headers['Cookie'] = self._cookie
                req = urllib.request.Request(url, headers=headers)
                try:
                    with urllib.request.urlopen(req, timeout=timeout) as r:
                        raw = r.read()
                except Exception as e:
                    raw = getattr(e, 'partial', None) or b''
                if raw:
                    txt = self._gunzip(raw).decode('utf-8', 'ignore')
                    if txt:
                        return txt
            except Exception:
                continue
        return ''

    def _parse_list(self, html):
        # Merge by vid: a video may appear twice (poster anchor with
        # cover, title anchor with <strong> name). Take title from
        # title="..." or <strong>...</strong>, cover from data-original.
        items = {}
        order = []
        anchors = list(re.finditer(
            r'<a href="/index\.php/vod/play/id/(\d+)/sid/1/nid/1\.html"',
            html))
        for idx, m in enumerate(anchors):
            vid = m.group(1)
            end = anchors[idx + 1].start() if idx + 1 < len(anchors) else len(html)
            seg = html[m.start():end]
            if vid not in items:
                items[vid] = {'vod_id': vid, 'vod_name': '', 'vod_pic': '',
                              'vod_remarks': '', 'vod_actor': '',
                              'vod_content': ''}
                order.append(vid)
            it = items[vid]
            if not it['vod_name']:
                tm = re.search(r'title="([^"]+)"', seg[:400])
                if tm:
                    it['vod_name'] = tm.group(1).strip()
                else:
                    sm = re.search(r'<strong>([^<]+)</strong>', seg)
                    if sm:
                        it['vod_name'] = sm.group(1).strip()
            if not it['vod_pic']:
                cm = re.search(r'data-original="([^"]+)"', seg)
                if cm:
                    it['vod_pic'] = cm.group(1)
        return [items[v] for v in order if items[v]['vod_name']]

    def _parse_home_sections(self, html):
        more = [(m.start(), m.group(1)) for m in
                re.finditer(r'vod/type/id/(\d+)\.html"[^>]*>更多', html)]
        secs = {}
        parts = re.split(r'<a href="/index\.php/vod/play/id/', html)
        # rebuild positions: find each play anchor position in order
        anchors = [(m.start(), m.group(1)) for m in
                   re.finditer(r'<a href="/index\.php/vod/play/id/(\d+)/sid/1/nid/1\.html" title="([^"]+)"', html)]
        covers = [c for c in re.findall(r'data-original="([^"]+)"', html)]
        for idx, (pos, vid) in enumerate(anchors):
            sec = None
            for mpos, tid in more:
                if mpos < pos:
                    sec = tid
                else:
                    break
            if sec is None:
                continue
            title = anchors[idx][1] if False else None
            # title from the anchor match
            tm = re.search(r'title="([^"]+)"', html[pos:pos + 300])
            name = tm.group(1) if tm else ''
            cover = covers[idx] if idx < len(covers) else ''
            # covers list order matches anchors order on this page
            secs.setdefault(sec, []).append(
                {'vod_id': vid, 'vod_name': name.strip(),
                 'vod_pic': cover, 'vod_remarks': '',
                 'vod_actor': '', 'vod_content': ''})
        # dedupe within each section
        for tid in secs:
            seen = set()
            uniq = []
            for v in secs[tid]:
                if v['vod_id'] not in seen:
                    seen.add(v['vod_id'])
                    uniq.append(v)
            secs[tid] = uniq
        return secs

    def _player(self, vid, nid):
        url = '{}/index.php/vod/player/id/{}/sid/1/nid/{}.html'.format(
            self.HOST, vid, nid)
        html = self._http(url)
        if not html:
            return None
        m = re.search(r'player_aaaa\s*=\s*(\{.*?\})\s*;?\s*</script>', html, re.S)
        if not m:
            return None
        try:
            return json.loads(m.group(1))
        except Exception:
            return None

    def homeContent(self, filter):
        cats = self.CATS_LOGIN if self._cookie else self.CATS_GUEST
        return {'class': [{'type_id': i, 'type_name': n} for i, n in cats],
                'filters': {}}

    def homeVideoContent(self):
        html = self._http(self.HOST + '/')
        return {'list': self._parse_list(html)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg) if str(pg).isdigit() else 1
        tid = str(tid)
        if tid == 'new':
            html = self._http(self.HOST + '/index.php/label/new.html')
            return {'list': self._parse_list(html), 'page': pg,
                    'pagecount': 1, 'limit': 48, 'total': 48}
        if tid == '0':
            html = self._http(self.HOST + '/')
            return {'list': self._parse_list(html), 'page': pg,
                    'pagecount': 1, 'limit': 48, 'total': 48}
        # logged in: fetch the real type page (all types open)
        if self._cookie and tid in ('1', '2', '3', '4', '20'):
            if pg <= 1:
                url = '{}/index.php/vod/type/id/{}.html'.format(self.HOST, tid)
            else:
                url = '{}/index.php/vod/type/id/{}/page/{}.html'.format(
                    self.HOST, tid, pg)
            html = self._http(url)
            if '没有权限' in html:
                # cookie expired: fall back to guest sections
                self._cookie = ''
                return self.categoryContent(tid, pg, filter, extend)
            return {'list': self._parse_list(html), 'page': pg,
                    'pagecount': 9999, 'limit': 32, 'total': 999999}
        # guest: homepage sections (13 -> 2, 24 -> 4)
        html = self._http(self.HOST + '/')
        secs = self._parse_home_sections(html)
        sec = self.SEC_MAP.get(tid, tid)
        return {'list': secs.get(sec, []), 'page': pg,
                'pagecount': 1, 'limit': 16,
                'total': len(secs.get(sec, [])) or 16}

    def detailContent(self, ids):
        vid = str(ids[0])
        plays = []
        name = ''
        actor = ''
        cover = ''
        nid = 1
        for _ in range(12):
            d = self._player(vid, nid)
            if not d or not d.get('url'):
                break
            vd = d.get('vod_data') or {}
            if not name:
                name = vd.get('vod_name') or ''
                actor = vd.get('vod_actor') or ''
            plays.append('第{}集${}'.format(nid, d['url']))
            nxt = d.get('link_next') or ''
            nm = re.search(r'/nid/(\d+)\.html', nxt)
            if not nm:
                break
            nid = int(nm.group(1))
            if nid <= len(plays):
                break
        if not plays:
            return {'list': []}
        cached = self._cache.get(vid) or {}
        return {'list': [{
            'vod_id': vid,
            'vod_name': name or cached.get('vod_name', ''),
            'vod_pic': cached.get('vod_pic', ''),
            'vod_actor': (actor or '').strip(),
            'vod_remarks': '',
            'vod_content': '',
            'vod_play_from': '套路影视',
            'vod_play_url': '#'.join(plays),
        }]}

    def searchContent(self, key, quick, pg):
        pg = int(pg) if str(pg).isdigit() else 1
        q = urllib.parse.quote(key, safe='')
        if pg <= 1:
            url = '{}/index.php/vod/search/wd/{}.html'.format(self.HOST, q)
        else:
            url = '{}/index.php/vod/search/wd/{}/page/{}.html'.format(
                self.HOST, q, pg)
        html = self._http(url)
        items = self._parse_list(html)
        return {'list': items, 'page': pg,
                'pagecount': 9999, 'limit': 32, 'total': 999999}

    def playerContent(self, flag, id, vipFlags):
        url = id or ''
        return {'parse': 0, 'url': url,
                'header': {'User-Agent': self.UA,
                           'Referer': self.HOST + '/'}}
