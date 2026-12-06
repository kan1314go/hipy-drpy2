#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ViralXXXPorn (viralxxxporn.com) TVBox 爬蟲

站：KVS 架構的成人影片站，語言目錄 /zh/。
- 影片頁：/zh/video/<id>/<slug>/，播放器 <source> 是 720p 直連，
  另有 video_alt_url2（1080p，帶 v-acctoken）。
- 短視頻頁：/zh/short/<id>/，seedClip JSON + <id>_short.mp4。
- 列表：/zh/latest-updates/、/zh/most-popular/、/zh/top-rated/、
  /zh/shorts/、/zh/categories/<slug>/；分頁是 /<頁數>/。
- 搜尋：/zh/search/<關鍵字>/。

get_file 地址是 302 轉址到 CDN（sextape./nude.viralxxxporn.com），
playerContent 直接回原地址，播放器跟轉址即可。
純標準庫，無第三方依賴。
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

BASE = 'https://viralxxxporn.com'
LANG = '/zh'
UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'}
TIMEOUT = 15
MAX_BYTES = 2 * 1024 * 1024

SECTIONS = [
    ('最新更新', 'latest-updates'),
    ('最受欢迎', 'most-popular'),
    ('评分最高', 'top-rated'),
    ('短视频', 'shorts'),
]


def _http(url):
    req = urllib.request.Request(url, headers=UA)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
            if resp.status != 200:
                return ''
            return resp.read(MAX_BYTES).decode('utf-8', 'ignore')
    except Exception:
        return ''


def _abs(path):
    if path.startswith('http'):
        return path
    return BASE + path


def _parse_cards(html, want=None):
    """解析列表頁的影片卡：回 [{'id','title','pic','remark'}]，保持頁面順序、去重。

    列表頁除了分頁主列表，還有一個每頁都一樣的精選區（most_recent，15 支），
    所以卡片按主列表容器分組：want 指定要哪個容器（例如 'latest'、'shorts'、
    'search'、'common'、'most_recent'），沒指定就取第一個非 most_recent 的容器；
    找不到容器才退回整頁解析。id 直接用影片完整網址——
    /zh/video/<id>/（無 slug）會回 404，詳情頁一定要有 slug 才能抓。
    封面優先 data-src / data-webp（短視頻的 src 是佔位 SVG）。"""
    from html.parser import HTMLParser

    class _Cards(HTMLParser):
        VOID = {'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
                'link', 'meta', 'param', 'source', 'track', 'wbr'}

        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.depth = 0
            self.list_depth = None
            self.list_id = None
            self.by_container = {}
            self.cur = None
            self.want_duration = False

        def handle_starttag(self, tag, attrs):
            # 空元素（img/br/input…）沒有結束標籤，不計深度，否則容器判斷會漂移
            if tag not in self.VOID:
                self.depth += 1
            a = dict(attrs)
            if tag == 'div' and self.list_depth is None:
                i = a.get('id', '')
                if i.startswith('list_videos') and i.endswith('_items'):
                    self.list_depth = self.depth
                    self.list_id = i
            if self.list_depth is None:
                return
            if tag == 'a':
                href = a.get('href', '')
                m = re.match(r'https?://viralxxxporn\.com/zh/(video|short)/(\d+)/', href)
                if m and self.cur is None:
                    self.cur = {'vod_id': href, 'vod_name': (a.get('title') or '').strip(),
                                'vod_pic': '', 'vod_remarks': '', '_c': self.list_id}
            elif tag == 'img' and self.cur is not None and not self.cur['vod_pic']:
                for k in ('data-src', 'data-webp', 'src'):
                    u = a.get(k, '')
                    if u and not u.startswith('data:'):
                        self.cur['vod_pic'] = u
                        break
            elif tag == 'div' and self.cur is not None and not self.cur['vod_remarks']:
                if 'vx-duration' in a.get('class', ''):
                    self.want_duration = True

        def handle_data(self, data):
            if self.want_duration and self.cur is not None:
                t = data.strip()
                if t:
                    self.cur['vod_remarks'] = t
                    self.want_duration = False

        def handle_endtag(self, tag):
            if tag in self.VOID:
                return
            if tag == 'div' and self.list_depth is not None and self.depth == self.list_depth:
                self.list_depth = None
                self.list_id = None
            if tag == 'a' and self.cur is not None:
                self.by_container.setdefault(self.cur['_c'], []).append(self.cur)
                self.cur = None
                self.want_duration = False
            self.depth -= 1

    p = _Cards()
    try:
        p.feed(html)
    except Exception:
        pass
    cards = []
    if p.by_container:
        containers = list(p.by_container)
        pick = None
        if want:
            for c in containers:
                if want in c:
                    pick = c
                    break
        if pick is None:
            for c in containers:
                if 'most_recent' not in c:
                    pick = c
                    break
        if pick is None:
            pick = containers[0]
        cards = p.by_container[pick]
    out, seen = [], set()
    for c in cards:
        if c['vod_id'] in seen:
            continue
        seen.add(c['vod_id'])
        c.pop('_c', None)
        out.append(c)
    if out:
        return out
    # 兜底：整頁找卡片連結
    for m in re.finditer(
            r'<a\b[^>]*href="([^"]*?/zh/(video|short)/(\d+)/[^"]*)"[^>]*>', html):
        if m.group(1) in seen:
            continue
        seen.add(m.group(1))
        tag = m.group(0)
        tm = re.search(r'title="([^"]*)"', tag)
        title = re.sub(r'\s+', ' ', tm.group(1)).strip() if tm else m.group(3)
        im = re.search(r'<img\b[^>]*src="([^"]+)"', html[m.end():m.end() + 3000])
        pic = im.group(1) if im and not im.group(1).startswith('data:') else ''
        out.append({'vod_id': m.group(1), 'vod_name': title,
                    'vod_pic': pic, 'vod_remarks': ''})
    return out


def _pagecount(html, path):
    """從分頁連結取最大頁數；取不到就當 1 頁。"""
    nums = re.findall(re.escape(path) + r'(\d+)/', html)
    if nums:
        try:
            return max(int(n) for n in nums)
        except ValueError:
            pass
    return 1


class Spider:
    def getName(self):
        return 'ViralXXXPorn'

    def init(self, extend=''):
        pass

    def isVideoFormat(self, url):
        return url.endswith('.mp4') or url.endswith('.m3u8')

    def manualVideoCheck(self):
        return False

    def homeContent(self, filter=False):
        classes = [{'type_id': 'sec:' + slug, 'type_name': name}
                   for name, slug in SECTIONS]
        # 抓分類頁拿完整分類：分類卡是
        # <a href=".../categories/<slug>/" title="<名>" class="vx-name">，
        # 另有側欄列表 <span>名</span><span>數</span>；兩邊取聯集、按 slug 去重。
        html = _http(BASE + LANG + '/categories/')
        cats = {}
        for slug, name in re.findall(
                r'href="https?://viralxxxporn\.com/zh/categories/([a-z0-9-]+)/"'
                r' title="([^"]*)" class="vx-name"', html):
            cats[slug] = name.strip()
        for slug, name, _c in re.findall(
                r'href="https?://viralxxxporn\.com/zh/categories/([a-z0-9-]+)/">'
                r'<span>([^<]*)</span><span>(\d+)</span>', html):
            cats.setdefault(slug, name.strip())
        for slug, name in cats.items():
            classes.append({'type_id': 'cat:' + slug, 'type_name': name})
        return {'class': classes, 'filters': {}}

    def homeVideoContent(self):
        html = _http(BASE + LANG + '/')
        return {'list': _parse_cards(html, want='most_recent')}

    def categoryContent(self, tid, pg, filter, extend):
        # App 傳進來的 pg 是字串（'1'），不轉 int 的話 `pg > 1` 會報
        # TypeError: '>' not supported between instances of 'str' and 'int'
        pg = int(pg or 1)
        if tid.startswith('sec:'):
            slug = tid[4:]
            path = LANG + '/' + slug + '/'
            want = {'latest-updates': 'latest', 'shorts': 'shorts'}.get(slug, 'common')
        elif tid.startswith('cat:'):
            path = LANG + '/categories/' + tid[4:] + '/'
            want = 'common'
        else:
            return {'list': [], 'page': pg, 'pagecount': 0, 'total': 0}
        url = BASE + path + (('%d/' % pg) if pg > 1 else '')
        html = _http(url)
        lst = _parse_cards(html, want=want)
        return {'list': lst, 'page': pg,
                'pagecount': _pagecount(html, path), 'total': len(lst)}

    def detailContent(self, ids):
        # 列表回的 id 就是影片完整網址（/zh/video/<id>/ 無 slug 會 404，
        # 詳情一定要帶 slug 的網址才能抓）
        vid = ids[0]
        if '/short/' in vid:
            return self._detail_short(vid)
        if '/video/' in vid:
            return self._detail_video(vid)
        if vid.startswith('s:'):
            return self._detail_short(BASE + LANG + '/short/%s/' % vid[2:])
        return {'list': []}

    def _detail_video(self, url):
        vid = re.search(r'/video/(\d+)/', url).group(1)
        html = _http(url)
        if not html:
            return {'list': []}
        title = ''
        m = re.search(r'<meta property="og:title" content="([^"]*)"', html)
        if m:
            title = m.group(1).strip()
        if not title:
            m = re.search(r'<title>([^<]*)</title>', html)
            title = m.group(1).strip() if m else vid
        pic = ''
        m = re.search(r'<meta property="og:image" content="([^"]*)"', html)
        if m:
            pic = m.group(1)
        remark = ''
        m = re.search(r'<meta property="video:duration" content="(\d+)"', html)
        if m:
            sec = int(m.group(1))
            remark = '%d:%02d' % (sec // 60, sec % 60)
        desc = ''
        m = re.search(r'<meta name="description" content="([^"]*)"', html)
        if m:
            desc = m.group(1).strip()
        # 播放線：<source> 是 720p；video_alt_url2 是 1080p
        lines = []
        m = re.search(r'<source src="([^"]+\.mp4[^"]*)"[^>]*type="video/mp4"', html)
        if m:
            lines.append(('720p', m.group(1)))
        m = re.search(r"video_alt_url2:\s*'([^']+\.mp4[^']*)'", html)
        if m:
            lines.append(('1080p', m.group(1)))
        if not lines:
            # 兜底：頁面裡同 id 的 get_file mp4（排除預覽）
            for u in re.findall(r'https?://[^\s"\'<>]+/get_file/3/[a-f0-9]+/%s000/%s/[^"\'<>]*\.mp4/?[^\s"\'<>]*' % (vid[:3], vid), html):
                if '_preview' in u:
                    continue
                label = '1080p' if '_1080p' in u else ('720p' if '_720p' in u else '原画')
                if all(label != lb for lb, _ in lines):
                    lines.append((label, u))
        play_url = '#'.join('%s$%s' % (lb, u) for lb, u in lines)
        return {'list': [{
            'vod_id': url,
            'vod_name': title,
            'vod_pic': pic,
            'vod_year': '',
            'vod_area': '',
            'vod_remarks': remark,
            'vod_actor': '',
            'vod_director': '',
            'vod_content': desc,
            'vod_play_from': 'ViralXXXPorn',
            'vod_play_url': play_url,
        }]}

    def _detail_short(self, url):
        sid = re.search(r'/short/(\d+)/', url).group(1)
        html = _http(url)
        if not html:
            return {'list': []}
        title = sid
        pic = ''
        remark = ''
        desc = ''
        m = re.search(r'window\.pageContext\.seedClip\s*=\s*(\{.*?\})\s*;', html, re.S)
        if m:
            try:
                d = json.loads(m.group(1))
                title = d.get('video_name') or title
                pic = d.get('images_preview') or pic
                remark = d.get('duration') or ''
                views = d.get('video_viewed')
                if views:
                    desc = '播放 %s' % views
            except Exception:
                pass
        if not title or title == sid:
            m = re.search(r'<title>([^<]*)</title>', html)
            if m:
                title = m.group(1).split(' - ')[0].strip()
        if not pic:
            m = re.search(r'<meta property="og:image" content="([^"]*)"', html)
            if m:
                pic = m.group(1)
        play = ''
        m = re.search(r'https?://[^\s"\'<>]+/get_file/3/[a-f0-9]+/%s000/%s/%s_short\.mp4/?[^\s"\'<>]*' % (sid[:3], sid, sid), html)
        if m:
            play = '短视频$' + m.group(0)
        return {'list': [{
            'vod_id': url,
            'vod_name': title,
            'vod_pic': pic,
            'vod_year': '',
            'vod_area': '',
            'vod_remarks': remark,
            'vod_actor': '',
            'vod_director': '',
            'vod_content': desc,
            'vod_play_from': 'ViralXXXPorn',
            'vod_play_url': play,
        }]}

    def searchContent(self, key, quick, pg=1):
        pg = int(pg or 1)
        q = urllib.parse.quote(key)
        url = BASE + LANG + '/search/%s/' % q
        if pg > 1:
            url += '%d/' % pg
        html = _http(url)
        return {'list': _parse_cards(html, want='search')}

    def playerContent(self, flag, id, vipFlags):
        if id.startswith('http'):
            return {'parse': 0, 'url': id, 'header': UA}
        return {'parse': 1, 'url': id}

    def localProxy(self, param):
        return [200, 'video/mp4', b'', {}]
