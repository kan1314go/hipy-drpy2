#!/usr/bin/env python3
# Author: K仔
# -*- coding: utf-8 -*-

import base64
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
import http.cookiejar

try:
    import requests as _requests
    try:
        import urllib3 as _urllib3
        _urllib3.disable_warnings()
    except Exception:
        pass
except Exception:
    _requests = None

try:
    from base.spider import BaseSpider
except Exception:
    class BaseSpider(object):
        pass

BASE = "https://7mmtv.sx"
ZH = BASE + "/zh"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

TIMEOUT = 15
RETRIES = 2

CLASSES = [
    {"type_id": "reducing-mosaic", "type_name": "無碼破解"},
    {"type_id": "chinese", "type_name": "中字AV"},
    {"type_id": "censored", "type_name": "有碼AV"},
    {"type_id": "amateurjav", "type_name": "素人AV"},
    {"type_id": "uncensored", "type_name": "無碼AV"},
    {"type_id": "amateur", "type_name": "國產影片"},
    {"type_id": "klive", "type_name": "韓國直播"},
    {"type_id": "clive", "type_name": "中國直播"},
]

TAGS = {}
TAGS['censored'] = [
    ('1', '企畫'),
    ('2', '女同性戀'),
    ('3', '獵豔'),
    ('4', '野外・露出'),
    ('5', '偶像藝人'),
    ('6', '其他戀物癖'),
    ('7', '近親相姦'),
    ('8', '戀乳癖'),
    ('9', '情侶'),
    ('10', '男同性恋'),
    ('11', '花癡'),
    ('12', '偷窥'),
    ('13', '戀腿癖'),
    ('14', '其他'),
    ('15', '性騷擾'),
    ('16', '倒追'),
    ('17', '性奴'),
    ('18', '跳舞'),
    ('19', '雙性人'),
    ('20', '姐妹'),
    ('21', '通姦'),
    ('22', '粗暴'),
    ('23', '學校作品'),
    ('24', '惡作劇'),
    ('25', '妄想'),
    ('26', '殘忍畫面'),
    ('27', '爛醉如泥的'),
    ('28', '處女'),
    ('29', '美容院'),
    ('30', '性感的'),
    ('31', '女同接吻'),
    ('32', '運動'),
    ('33', '瘙癢'),
    ('34', '出軌'),
    ('35', '正太控'),
    ('36', '處男'),
    ('37', '蠻橫嬌羞'),
    ('38', '觸手'),
    ('39', '嘔吐'),
    ('40', '折磨'),
    ('42', '女優ベスト・総集編'),
    ('43', '温泉'),
    ('44', 'M男'),
    ('45', '原作コラボ'),
    ('46', '16時間以上作品'),
    ('47', 'デカチン・巨根'),
    ('48', 'ファン感謝・訪問'),
    ('50', '巨尻'),
    ('51', 'ハーレム'),
    ('52', '日焼け'),
    ('53', '早漏'),
    ('54', 'キス・接吻'),
    ('55', '汗だく'),
    ('56', '服務生'),
    ('57', '高中女生'),
    ('58', '女主播'),
    ('59', '女生'),
    ('60', '黑人演員'),
    ('61', '蕩婦'),
    ('62', '護士'),
    ('63', '家教'),
    ('64', '母親'),
    ('65', '女教師'),
    ('66', '展場女孩'),
    ('67', '女大學生'),
    ('68', '賽車女郎'),
    ('69', '妓女'),
    ('70', '各種職業'),
    ('71', '女醫生'),
    ('72', '已婚婦女'),
    ('73', '白人'),
    ('74', '千金小姐'),
    ('75', '寡婦'),
    ('76', '車掌小姐'),
    ('77', '格鬥家'),
    ('78', '姐姐'),
    ('79', '新娘、嫩妻'),
    ('80', '美少女'),
    ('81', '秘書'),
    ('82', '模特兒'),
    ('83', '女主人、女老板'),
    ('84', '明星臉'),
    ('85', '女檢察官'),
    ('86', '格鬥家'),
    ('87', '義母'),
    ('88', '講師'),
    ('89', '伴侶'),
    ('90', '亞洲女演員'),
    ('91', '公主'),
    ('92', '童年朋友'),
    ('93', '黑幫成員'),
    ('94', '角色扮演'),
    ('95', '眼鏡'),
    ('96', '泳裝'),
    ('97', '校服'),
    ('98', '迷你裙'),
    ('99', '女樸'),
    ('100', '旗袍'),
    ('101', '學校泳裝'),
    ('102', '水手服'),
    ('103', '內衣'),
    ('104', '體育服'),
    ('105', '和服・喪服'),
    ('106', 'OL'),
    ('107', '身體意識'),
    ('108', '連褲襪'),
    ('109', '空中小姐'),
    ('110', '迷你裙警察'),
    ('111', '裸體圍裙'),
    ('112', '緊身衣'),
    ('113', '制服'),
    ('114', '泡泡襪'),
    ('115', '女祭司'),
    ('116', '貓耳女'),
    ('117', '兔女郎'),
    ('118', '猥褻穿著'),
    ('119', '內衣'),
    ('120', '女裝人妖'),
    ('121', '女忍者'),
    ('122', '娃娃'),
    ('123', '及膝襪'),
    ('124', '女戰士'),
    ('126', '角色扮演'),
    ('127', '巨乳'),
    ('128', '貧乳・微乳'),
    ('249', '蘿莉'),
    ('130', '熟女'),
    ('131', '孕婦'),
    ('132', '苗條'),
    ('133', '胖女人'),
    ('134', '無毛'),
    ('135', '變性者'),
    ('136', '高'),
    ('137', '屁股'),
    ('250', '嬌小的'),
    ('139', '乳房'),
    ('140', '肌肉'),
    ('141', '超乳'),
    ('142', '中出'),
    ('143', '顏射'),
    ('144', '自慰'),
    ('145', '顏射'),
    ('146', '肛交'),
    ('147', '吞精'),
    ('148', '打手槍'),
    ('149', '放尿'),
    ('150', '亂交'),
    ('151', '口交'),
    ('152', '飲尿'),
    ('153', '排便'),
    ('154', '乳交'),
    ('155', '潮吹'),
    ('156', '淫語'),
    ('157', '69'),
    ('158', '深喉'),
    ('159', '拳交'),
    ('160', '舔陰'),
    ('161', '騎乗位'),
    ('162', '按摩'),
    ('163', '手指插入'),
    ('164', '母乳'),
    ('165', '足交'),
    ('166', '食糞'),
    ('167', '顏面騎乘'),
    ('168', '肛内中出'),
    ('169', '多P'),
    ('170', '按摩棒'),
    ('171', '緊縛'),
    ('172', '跳蛋'),
    ('173', '玩具'),
    ('174', '糞便'),
    ('175', 'SM'),
    ('176', '車震'),
    ('177', '藥物'),
    ('179', '緊縛'),
    ('180', '監禁'),
    ('181', '灌腸'),
    ('182', '鴨嘴'),
    ('183', '插入異物'),
    ('184', '輪姦'),
    ('185', '拘束'),
    ('186', '凌辱'),
    ('187', '羞恥'),
    ('188', '乳液'),
    ('189', '催眠'),
    ('190', '子宮頸'),
    ('191', '女優按摩棒'),
    ('192', '立即口交'),
    ('193', '合集'),
    ('194', '單體作品'),
    ('195', 'DMM獨家'),
    ('197', '局部特寫'),
    ('198', '素人'),
    ('199', '第一人稱攝影'),
    ('200', '國外進口'),
    ('201', '纪录片'),
    ('202', '投稿'),
    ('203', '數位馬賽克'),
    ('204', '首次亮相'),
    ('206', '薄馬賽克'),
    ('207', '4小時以上作品'),
    ('208', '介紹影片'),
    ('209', '主觀視角'),
    ('210', '高畫質'),
    ('211', '戀愛'),
    ('212', '戲劇'),
    ('213', '複刻版'),
    ('214', '限時降價'),
    ('215', '故事集'),
    ('216', '特效'),
    ('217', '3D'),
    ('218', '戲劇'),
    ('222', '教學'),
    ('223', '給女性觀眾'),
    ('224', '恐怖'),
    ('225', '合作作品'),
]
TAGS['amateurjav'] = [
    ('3', '花癡'),
    ('4', '獵豔、搭訕'),
    ('19', '美容按摩'),
    ('21', '情侶'),
    ('55', '風俗'),
    ('24', '企畫'),
    ('27', '偷窥'),
    ('32', '通姦'),
    ('36', '女同性戀'),
    ('43', '處男'),
    ('48', '近親相姦'),
    ('58', '汗だく'),
    ('80', '奴隷'),
    ('81', 'デカチン・巨根'),
    ('86', '野外・露出'),
    ('102', '鬼畜'),
    ('115', '巨尻'),
    ('121', '倒追'),
    ('127', '運動'),
    ('128', '温泉'),
    ('130', '姐妹'),
    ('133', '處女'),
    ('143', '爛醉如泥的'),
    ('160', '偶像藝人'),
    ('169', '出軌'),
    ('187', '日焼け'),
    ('73', '金髪・ブロンド'),
    ('147', '淫亂'),
    ('5', '人妻'),
    ('6', '女生'),
    ('13', '高中女生'),
    ('23', '痴女'),
    ('29', '女大學生'),
    ('31', '新娘、嫩妻'),
    ('35', '姐姐'),
    ('39', '各種職業'),
    ('46', '妓女'),
    ('53', '美少女'),
    ('59', '女教師'),
    ('75', '護士'),
    ('76', '千金小姐'),
    ('175', '模特兒'),
    ('183', '女主播'),
    ('186', '教練'),
    ('195', '伴侶'),
    ('93', '空姐・CA'),
    ('9', '角色扮演'),
    ('68', '和服・浴衣'),
    ('26', 'OL'),
    ('60', '制服'),
    ('65', '迷你裙'),
    ('69', '女僕'),
    ('70', '內衣'),
    ('101', '泳裝'),
    ('113', '及膝襪'),
    ('120', '眼鏡'),
    ('126', '學校泳裝'),
    ('8', '乳房'),
    ('11', '苗條'),
    ('17', '熟女'),
    ('33', '巨乳'),
    ('85', '爆乳'),
    ('54', '屁股'),
    ('89', '無毛'),
    ('90', '貧乳・微乳'),
    ('119', '高'),
    ('129', '胖女人'),
    ('49', '童顔'),
    ('231', 'D杯'),
    ('226', 'E杯'),
    ('229', 'F杯'),
    ('230', 'G杯'),
    ('222', 'H杯'),
    ('125', '口内発射'),
    ('15', '中出'),
    ('16', '自慰'),
    ('18', '打手槍'),
    ('25', '顏射'),
    ('34', '潮吹'),
    ('40', '乳交'),
    ('57', '亂交'),
    ('62', '深喉'),
    ('79', '肛交'),
    ('88', '顏射'),
    ('95', '顏面騎乘'),
    ('104', '足交'),
    ('161', '母乳'),
    ('181', '吞精'),
    ('37', '放尿・失禁'),
    ('42', '羞恥・辱め'),
    ('7', '女優按摩棒'),
    ('14', '拘束'),
    ('38', '按摩棒'),
    ('50', 'SM'),
    ('51', '車震'),
    ('64', '立即口交'),
    ('108', '多P'),
    ('123', '輪姦'),
    ('56', '乳液・油'),
    ('72', '藥物・壯陽藥'),
    ('1', '素人'),
    ('106', '配信専用素人'),
    ('228', '短髮'),
    ('145', '清楚'),
    ('66', '美腳'),
    ('67', '美尻'),
    ('103', '手マン'),
    ('78', '初撮り'),
    ('2', '纪录片'),
    ('61', '高清(HD)'),
    ('10', '第一人稱攝影'),
    ('44', '單體作品'),
    ('52', '主觀視角'),
    ('74', '國外進口'),
    ('132', '投稿'),
    ('216', '獨家'),
    ('246', '新登場メーカー'),
]

TAG_NAMES = {tid: {i: n for i, n in lst} for tid, lst in TAGS.items()}


def _build_filters():
    out = {}
    for tid, lst in TAGS.items():
        vals = [{"n": "全部", "v": ""}]
        vals.extend({"n": n, "v": i} for i, n in lst)
        out[tid] = [{"key": "tag", "name": "標籤", "value": vals}]
    return out


FILTERS = _build_filters()

CAT_URL = ZH + "/{tid}_category/{tag}/{slug}/{pg}.html"
LIST_URL = ZH + "/{tid}_list/all/{pg}.html"
SEARCH_URL = ZH + "/searchform_search/all/{pg}.html"


def _ssl_context():
    try:
        return ssl._create_unverified_context()
    except Exception:
        return None


class Http(object):
    def __init__(self):
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.jar),
            urllib.request.HTTPSHandler(context=_ssl_context()),
        )
        self.session = None
        if _requests is not None:
            try:
                self.session = _requests.Session()
                self.session.headers.update({"User-Agent": UA})
            except Exception:
                self.session = None

    def _req_headers(self, headers=None):
        h = {
            "User-Agent": UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": BASE + "/",
        }
        if headers:
            h.update(headers)
        return h

    def _open(self, url, data=None, headers=None, timeout=TIMEOUT):
        if self.session is not None:
            try:
                if data is not None:
                    r = self.session.post(url, data=data, headers=headers,
                                          timeout=timeout, verify=False)
                else:
                    r = self.session.get(url, headers=headers,
                                         timeout=timeout, verify=False)
                return r.status_code, r.text
            except Exception:
                self.session = None
        h = self._req_headers(headers)
        req = urllib.request.Request(url, data=data, headers=h)
        resp = self.opener.open(req, timeout=timeout)
        raw = resp.read()
        charset = None
        try:
            charset = resp.headers.get_content_charset()
        except Exception:
            charset = None
        return resp.getcode(), raw.decode(charset or "utf-8", "ignore")

    def get_text(self, url, headers=None, timeout=TIMEOUT):
        last = ""
        for _ in range(RETRIES):
            try:
                return self._open(url, None, headers, timeout)[1]
            except urllib.error.HTTPError as e:
                try:
                    last = e.read().decode("utf-8", "ignore")
                except Exception:
                    last = ""
                return last
            except Exception:
                last = ""
                time.sleep(0.5)
        return last

    def post_text(self, url, fields, headers=None, timeout=TIMEOUT):
        data = urllib.parse.urlencode(fields).encode("utf-8")
        h = {"Content-Type": "application/x-www-form-urlencoded"}
        if headers:
            h.update(headers)
        if self.session is not None:
            for _ in range(RETRIES):
                try:
                    r = self.session.post(url, data=data, headers=h,
                                          timeout=timeout, verify=False)
                    return r.text
                except Exception:
                    time.sleep(0.5)
        for _ in range(RETRIES):
            try:
                return self._open(url, data, h, timeout)[1]
            except urllib.error.HTTPError as e:
                try:
                    return e.read().decode("utf-8", "ignore")
                except Exception:
                    return ""
            except Exception:
                time.sleep(0.5)
        return ""

    def head_ok(self, url, headers=None, timeout=TIMEOUT):
        if self.session is not None:
            try:
                r = self.session.head(url, headers=headers,
                                      timeout=timeout, verify=False,
                                      allow_redirects=True)
                return r.status_code < 400
            except Exception:
                pass
        try:
            h = {"User-Agent": UA}
            if headers:
                h.update(headers)
            req = urllib.request.Request(url, headers=h, method="HEAD")
            resp = self.opener.open(req, timeout=timeout)
            return resp.getcode() < 400
        except urllib.error.HTTPError as e:
            return e.code < 400
        except Exception:
            return False


http = Http()



# ---- pure-Python AES-128 (CBC decrypt), no third-party deps ----
_AES_SBOX = [
0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16]
_AES_INV_SBOX = [
0x52,0x09,0x6a,0xd5,0x30,0x36,0xa5,0x38,0xbf,0x40,0xa3,0x9e,0x81,0xf3,0xd7,0xfb,
0x7c,0xe3,0x39,0x82,0x9b,0x2f,0xff,0x87,0x34,0x8e,0x43,0x44,0xc4,0xde,0xe9,0xcb,
0x54,0x7b,0x94,0x32,0xa6,0xc2,0x23,0x3d,0xee,0x4c,0x95,0x0b,0x42,0xfa,0xc3,0x4e,
0x08,0x2e,0xa1,0x66,0x28,0xd9,0x24,0xb2,0x76,0x5b,0xa2,0x49,0x6d,0x8b,0xd1,0x25,
0x72,0xf8,0xf6,0x64,0x86,0x68,0x98,0x16,0xd4,0xa4,0x5c,0xcc,0x5d,0x65,0xb6,0x92,
0x6c,0x70,0x48,0x50,0xfd,0xed,0xb9,0xda,0x5e,0x15,0x46,0x57,0xa7,0x8d,0x9d,0x84,
0x90,0xd8,0xab,0x00,0x8c,0xbc,0xd3,0x0a,0xf7,0xe4,0x58,0x05,0xb8,0xb3,0x45,0x06,
0xd0,0x2c,0x1e,0x8f,0xca,0x3f,0x0f,0x02,0xc1,0xaf,0xbd,0x03,0x01,0x13,0x8a,0x6b,
0x3a,0x91,0x11,0x41,0x4f,0x67,0xdc,0xea,0x97,0xf2,0xcf,0xce,0xf0,0xb4,0xe6,0x73,
0x96,0xac,0x74,0x22,0xe7,0xad,0x35,0x85,0xe2,0xf9,0x37,0xe8,0x1c,0x75,0xdf,0x6e,
0x47,0xf1,0x1a,0x71,0x1d,0x29,0xc5,0x89,0x6f,0xb7,0x62,0x0e,0xaa,0x18,0xbe,0x1b,
0xfc,0x56,0x3e,0x4b,0xc6,0xd2,0x79,0x20,0x9a,0xdb,0xc0,0xfe,0x78,0xcd,0x5a,0xf4,
0x1f,0xdd,0xa8,0x33,0x88,0x07,0xc7,0x31,0xb1,0x12,0x10,0x59,0x27,0x80,0xec,0x5f,
0x60,0x51,0x7f,0xa9,0x19,0xb5,0x4a,0x0d,0x2d,0xe5,0x7a,0x9f,0x93,0xc9,0x9c,0xef,
0xa0,0xe0,0x3b,0x4d,0xae,0x2a,0xf5,0xb0,0xc8,0xeb,0xbb,0x3c,0x83,0x53,0x99,0x61,
0x17,0x2b,0x04,0x7e,0xba,0x77,0xd6,0x26,0xe1,0x69,0x14,0x63,0x55,0x21,0x0c,0x7d]
_AES_RCON = [0x01,0x02,0x04,0x08,0x10,0x20,0x40,0x80,0x1b,0x36]


def _aes_xtime(a):
    return ((a << 1) ^ 0x1b) & 0xff if a & 0x80 else (a << 1) & 0xff


def _aes_mul(a, b):
    r = 0
    while b:
        if b & 1:
            r ^= a
        a = _aes_xtime(a)
        b >>= 1
    return r


def _aes_key_expand(key):
    w = [list(key[i*4:(i+1)*4]) for i in range(4)]
    for i in range(4, 44):
        t = list(w[i-1])
        if i % 4 == 0:
            t = t[1:] + t[:1]
            t = [_AES_SBOX[b] for b in t]
            t[0] ^= _AES_RCON[i//4 - 1]
        w.append([w[i-4][j] ^ t[j] for j in range(4)])
    rks = []
    for r in range(11):
        rk = []
        for c in range(4):
            rk.extend(w[r*4 + c])
        rks.append(rk)
    return rks


def _aes_decrypt_block(ct, rks):
    s = [a ^ b for a, b in zip(ct, rks[10])]
    for rnd in range(9, 0, -1):
        out = [0]*16
        for r in range(4):
            for c in range(4):
                out[r + 4*c] = s[r + 4*((c - r) % 4)]
        s = [_AES_INV_SBOX[b] for b in out]
        s = [a ^ b for a, b in zip(s, rks[rnd])]
        out = [0]*16
        for c in range(4):
            a = s[4*c:4*c+4]
            out[4*c+0] = _aes_mul(a[0],14) ^ _aes_mul(a[1],11) ^ _aes_mul(a[2],13) ^ _aes_mul(a[3],9)
            out[4*c+1] = _aes_mul(a[0],9) ^ _aes_mul(a[1],14) ^ _aes_mul(a[2],11) ^ _aes_mul(a[3],13)
            out[4*c+2] = _aes_mul(a[0],13) ^ _aes_mul(a[1],9) ^ _aes_mul(a[2],14) ^ _aes_mul(a[3],11)
            out[4*c+3] = _aes_mul(a[0],11) ^ _aes_mul(a[1],13) ^ _aes_mul(a[2],9) ^ _aes_mul(a[3],14)
        s = out
    out = [0]*16
    for r in range(4):
        for c in range(4):
            out[r + 4*c] = s[r + 4*((c - r) % 4)]
    s = [_AES_INV_SBOX[b] for b in out]
    s = [a ^ b for a, b in zip(s, rks[0])]
    return bytes(s)


def _aes_cbc_decrypt(ct, key, iv):
    rks = _aes_key_expand(key)
    out = b""
    prev = iv
    for i in range(0, len(ct), 16):
        blk = _aes_decrypt_block(ct[i:i+16], rks)
        out += bytes(a ^ b for a, b in zip(blk, prev))
        prev = ct[i:i+16]
    if out:
        pad = out[-1]
        if 1 <= pad <= 16 and out[-pad:] == bytes([pad])*pad:
            out = out[:-pad]
    return out


def _mvarr_decode(enc, radix, xorv, key_s, iv_s):
    # split by chr(radix+97), parse each token base-radix, xor, chars
    sep = chr(radix + 97)
    try:
        dec = "".join(chr(int(t, radix) ^ xorv) for t in enc.split(sep))
        ct = base64.b64decode(dec)
    except Exception:
        return ""
    try:
        pt = _aes_cbc_decrypt(
            ct, key_s.encode("utf-8"), iv_s.encode("utf-8"))
        return pt.decode("utf-8", "ignore")
    except Exception:
        return ""


def _mvarr_entries(html):
    # returns (consts dict, [(base, video_id)]) decoded from this page
    def grab(name):
        mm = re.search(re.escape(name) + r"\s*=\s*('[^']*'|\d+)", html)
        return mm.group(1).strip("'") if mm else None
    try:
        radix = int(grab("hcdeedg252"))
        xorv = int(grab("hadeedg252"))
    except Exception:
        return None, []
    key_s = grab("argdeqweqweqwe")
    iv_s = grab("hdddedg252")
    if not key_s or not iv_s:
        return None, []
    out = []
    for mm in re.finditer(
            r"mvarr\['(\d+_\d+)'\]=\[\['([^']*)','([^']*)','[^']*','([^']*)'",
            html):
        enc = mm.group(3)
        base = mm.group(4)
        vid = _mvarr_decode(enc, radix, xorv, key_s, iv_s)
        if vid:
            out.append((base, vid))
    return {"radix": radix, "xor": xorv}, out

def _clean(text):
    if not text:
        return ""
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&quot;", '"').replace("&#39;", "'")
    text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    text = text.replace("&nbsp;", " ").replace("&quotm", '"')
    return re.sub(r"\s+", " ", text).strip()


def _parse_list(html):
    items = []
    if not html:
        return items
    blocks = re.findall(
        r"<div class='col-6 col-md-4 col-lg-3 col-item'>(.*?)"
        r"<div class='video-info'>",
        html, re.S)
    for b in blocks:
        m = re.search(
            r"<a[^>]+href=\"(https://7mmtv\.sx/zh/[^\"]+_content/[^\"]+)\"",
            b)
        if not m:
            continue
        url = m.group(1)
        pic = ""
        pm = re.search(r"<img[^>]+data-src='([^']+)'", b)
        if pm:
            pic = pm.group(1)
        title = ""
        tm = re.search(r"<h3 class='video-title'>\s*<a[^>]*>(.*?)</a>", b, re.S)
        if tm:
            title = _clean(tm.group(1))
        if not title:
            am = re.search(r"<img[^>]+alt='([^']*)'", b)
            if am:
                title = _clean(am.group(1))
        if not title:
            continue
        items.append({
            "vod_id": url,
            "vod_name": title,
            "vod_pic": pic,
            "vod_remarks": "",
        })
        # date + uploader live inside the info block which follows the item;
        # attach them from the surrounding html by order below
    # fill remarks (date) by scanning info blocks in order
    infos = re.findall(
        r"<div class='video-info'>(.*?)</div>\s*</div>",
        html, re.S)
    for i, info in enumerate(infos):
        if i >= len(items):
            break
        dm = re.search(r"(\d{4}-\d{2}-\d{2})", info)
        if dm:
            items[i]["vod_remarks"] = dm.group(1)
    return items


def _depack(packed):
    m = re.search(
        r"eval\(function\(p,a,c,k,e,d\)\{.*?\}\('(.*?)',(\d+),(\d+),'(.*?)'\.split\('\|'\)\)\)",
        packed, re.S)
    if not m:
        return ""
    payload, a, c, k = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4)

    def base_n(n, b):
        digits = "0123456789abcdefghijklmnopqrstuvwxyz"
        if n == 0:
            return "0"
        r = ""
        while n > 0:
            r = digits[n % b] + r
            n //= b
        return r

    ks = k.split("|")
    p = payload
    cc = c
    while cc > 0:
        cc -= 1
        if cc < len(ks) and ks[cc]:
            p = re.sub(r"\b" + base_n(cc, a) + r"\b", ks[cc], p)
    return p


def _resolve_vh(embed_url):
    return list(_resolve_vh_tiers(embed_url).values())


def _tier_of(u):
    if "/hls3/" in u:
        return "hls3"
    if "/hls2/" in u:
        return "hls2"
    if "/stream/" in u:
        return "hls4"
    return ""


def _resolve_vh_tiers(embed_url):
    html = http.get_text(embed_url, headers={"Referer": BASE + "/"})
    if not html:
        return {}
    unpacked = _depack(html)
    if not unpacked:
        return {}
    out = {}
    # relative stream URLs resolve against the embed host itself
    # (mmvh02 for VH, mmsi02 for amateur); never hardcode one host
    _p = urllib.parse.urlparse(embed_url)
    _origin = _p.scheme + "://" + _p.netloc if _p.netloc else "https://mmvh02.com"
    for key in ("hls2", "hls4", "hls3"):
        m = re.search(r'"' + key + r'":"([^"]+)"', unpacked)
        if not m:
            continue
        u = m.group(1)
        if u.startswith("/"):
            u = _origin + u
        out[key] = u
    return out


def _vh_lines(embed_url):
    # three switchable lines, one per HLS tier; the ref carries the tier
    # and playerContent resolves it fresh at play time (signed URLs
    # expire, so never resolve here and cache the address)
    frm = []
    urls = []
    for t in ("hls2", "hls4", "hls3"):
        ref = json.dumps(
            {"k": "vh", "u": embed_url, "t": t}, ensure_ascii=False)
        frm.append(t)
        urls.append("Full$" + ref)
    return "$$$".join(frm), "$$$".join(urls)


def _resolve_sp(play_url):
    html = http.get_text(play_url, headers={"Referer": BASE + "/"})
    if not html:
        return []
    urls = re.findall(r"https?://[^\s\"'<>]+\.m3u8(?:\?[^\s\"'<>]*)?", html)
    seen = []
    for u in urls:
        if u not in seen:
            seen.append(u)
    return seen


def _fresh_ok(url, referer):
    # Confirm a FRESH connection can fetch this master, the way the
    # player will: the shared Http session reuses a keep-alive connection
    # to the embed host, and mmsi02 masters verified through it often
    # 403 on a new connection (fresh requests: 403, session: 200).
    # A URL the spider can fetch but the player cannot is a false
    # positive; only treat it as playable if a fresh connection agrees.
    # Single attempt, short timeout: this is a confirmation, not a retry.
    try:
        if _requests is not None:
            s = _requests.Session()
            try:
                r = s.get(url, headers={"User-Agent": UA, "Referer": referer},
                          timeout=6, verify=False)
                return r.status_code == 200 and "#EXTM3U" in r.text
            finally:
                s.close()
        else:
            import urllib.request as _urlreq
            opener = _urlreq.build_opener(
                _urlreq.HTTPSHandler(context=_ssl_context()))
            req = _urlreq.Request(
                url, headers={"User-Agent": UA, "Referer": referer})
            resp = opener.open(req, timeout=6)
            raw = resp.read()
            return b"#EXTM3U" in raw
    except Exception:
        return False


class Spider(BaseSpider):
    def getName(self):
        return "7MMTV"

    def getDependence(self):
        return []

    def init(self, extend=""):
        return True

    def destroy(self):
        return True

    def homeContent(self, filter):
        return {"class": CLASSES, "filters": FILTERS}

    def homeVideoContent(self):
        return self.categoryContent("censored", "1", False, {})

    def categoryContent(self, tid, pg, filter, extend):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        tag = ""
        ext = extend
        if isinstance(ext, str):
            try:
                ext = json.loads(ext)
            except Exception:
                ext = {}
        if isinstance(ext, dict):
            tag = str(ext.get("tag", "") or "")
        if tag and tid in TAG_NAMES and tag in TAG_NAMES[tid]:
            slug = urllib.parse.quote(TAG_NAMES[tid][tag], safe="")
            url = CAT_URL.format(tid=tid, tag=tag, slug=slug, pg=page)
        else:
            url = LIST_URL.format(tid=tid, pg=page)
        html = http.get_text(url)
        items = _parse_list(html)
        return {
            "list": items,
            "page": page,
            "pagecount": 9999,
            "limit": 20,
            "total": 999999,
        }

    def detailContent(self, ids):
        url = ids[0] if isinstance(ids, list) else ids
        html = http.get_text(url)
        if not html:
            return {"list": []}
        name = ""
        pic = ""
        content_url = ""
        desc = ""
        actor = ""
        director = ""
        year = ""
        m = re.search(
            r'<script type="application/ld\+json">(.*?)</script>',
            html, re.S)
        if m:
            try:
                d = json.loads(m.group(1))
                name = _clean(d.get("name", ""))
                pic = d.get("image", "") or d.get("thumbnailUrl", "") or ""
                content_url = d.get("contentUrl", "") or d.get("embedUrl", "") or ""
                desc = _clean(d.get("description", ""))
                actors = d.get("actor", [])
                if isinstance(actors, list):
                    actor = ",".join(
                        _clean(a.get("name", "")) for a in actors
                        if isinstance(a, dict) and a.get("name"))
                elif isinstance(actors, dict):
                    actor = _clean(actors.get("name", ""))
                dr = d.get("director", {})
                if isinstance(dr, dict):
                    director = _clean(dr.get("name", ""))
                ud = d.get("uploadDate", "")
                if ud:
                    year = ud[:4]
            except Exception:
                pass
        if not name:
            tm = re.search(r"<title>([^<]+)</title>", html)
            if tm:
                name = _clean(tm.group(1)).split(" - 7mmtv")[0]
        if not pic:
            pm = re.search(
                r"<img[^>]+src=\"(https://[^\"']+\.(?:jpg|jpeg|png|webp))\"",
                html)
            if pm:
                pic = pm.group(1)
        if not content_url:
            _c, entries = _mvarr_entries(html)
            for base, vid in entries:
                if "play.php" in base:
                    full = base + vid
                    kind = "sp"
                elif base == "https://emturbovid.com/t/":
                    full = vid
                    kind = "vh"
                else:
                    full = base + vid
                    kind = "vh"
                if not full.startswith("http"):
                    full = "https:" + full if full.startswith("//") else full
                if kind == "vh":
                    frm, urls = _vh_lines(full)
                    play_from, play_url = frm, urls
                else:
                    ref = json.dumps(
                        {"k": kind, "u": full}, ensure_ascii=False)
                    play_from, play_url = "SP", "Full$" + ref
                return {"list": [{
                    "vod_id": url,
                    "vod_name": name or url,
                    "vod_pic": pic,
                    "vod_year": year,
                    "vod_actor": actor,
                    "vod_director": director,
                    "vod_content": desc,
                    "vod_play_from": play_from,
                    "vod_play_url": play_url,
                }]}
            return {"list": [{
                "vod_id": url,
                "vod_name": name or url,
                "vod_pic": pic,
                "vod_year": year,
                "vod_actor": actor,
                "vod_director": director,
                "vod_content": desc,
                "vod_play_from": "Info",
                "vod_play_url": "No stream found on this page$info",
            }]}
        if content_url.startswith("//"):
            content_url = "https:" + content_url
        if "mmvh02.com/v/" in content_url or "mmsi02.com/" in content_url:
            frm, urls = _vh_lines(content_url)
            return {"list": [{
                "vod_id": url,
                "vod_name": name,
                "vod_pic": pic,
                "vod_year": year,
                "vod_actor": actor,
                "vod_director": director,
                "vod_content": desc,
                "vod_play_from": frm,
                "vod_play_url": urls,
            }]}
        if "play.php" in content_url:
            ref = json.dumps(
                {"k": "sp", "u": content_url}, ensure_ascii=False)
            return {"list": [{
                "vod_id": url,
                "vod_name": name,
                "vod_pic": pic,
                "vod_year": year,
                "vod_actor": actor,
                "vod_director": director,
                "vod_content": desc,
                "vod_play_from": "SP",
                "vod_play_url": "Full$" + ref,
            }]}
        return {"list": [{
            "vod_id": url,
            "vod_name": name or url,
            "vod_pic": pic,
            "vod_year": year,
            "vod_actor": actor,
            "vod_director": director,
            "vod_content": desc,
            "vod_play_from": "Info",
            "vod_play_url": "No stream found on this page$info",
        }]}

    def searchContent(self, key, quick, pg="1"):
        try:
            page = int(pg)
        except Exception:
            page = 1
        if page < 1:
            page = 1
        url = SEARCH_URL.format(pg=page)
        html = http.post_text(
            url,
            {"search_keyword": key, "search_type": "searchall"})
        items = _parse_list(html)
        return {
            "list": items,
            "page": page,
            "pagecount": 9999,
            "limit": 20,
            "total": 999999,
        }

    def playerContent(self, flag, id, vipFlags):
        headers = {
            "User-Agent": UA,
            "Referer": BASE + "/",
        }
        try:
            ref = json.loads(id)
        except Exception:
            ref = None
        if not isinstance(ref, dict) or "u" not in ref:
            return {"parse": 0, "url": "",
                    "msg": "bad play ref",
                    "header": json.dumps(headers)}
        kind = ref.get("k", "")
        target = ref.get("u", "")
        want = ref.get("t", "")
        cands = []
        if kind == "vh":
            tiers = _resolve_vh_tiers(target)
            if want and want in tiers:
                order = [want] + [t for t in ("hls2", "hls4", "hls3")
                                  if t != want and t in tiers]
            else:
                order = [t for t in ("hls2", "hls4", "hls3") if t in tiers]
            cands = [tiers[t] for t in order]
        elif kind == "sp":
            cands = _resolve_sp(target)
        else:
            cands = [target]
        fallback = None
        for u in cands:
            ok = False
            for _ in range(3):
                try:
                    txt = http.get_text(
                        u, headers={"Referer": target}, timeout=TIMEOUT)
                    if txt and "#EXTM3U" in txt:
                        ok = True
                        break
                except Exception:
                    pass
                time.sleep(0.5)
            if not ok:
                continue
            # session-verified; confirm a fresh connection (like the
            # player) can fetch it too before handing it out. If not,
            # keep it only as a fallback and try the next tier: a URL
            # only the shared session can fetch fails in the player.
            if _fresh_ok(u, target):
                return {"parse": 0, "playUrl": u, "url": u,
                        "header": json.dumps(
                            {"User-Agent": UA, "Referer": target})}
            if fallback is None:
                fallback = u
        if fallback is not None:
            return {"parse": 0, "playUrl": fallback, "url": fallback,
                    "header": json.dumps(
                        {"User-Agent": UA, "Referer": target})}
        return {"parse": 0, "url": "",
                "msg": "no playable url (tried %d)" % len(cands),
                "header": json.dumps(headers)}

    def localProxy(self, param):
        return None

    def isVideoFormat(self, url):
        if not url:
            return False
        u = url.lower()
        return (".m3u8" in u or ".mp4" in u or ".m3u" in u
                or u.endswith(".txt") or ".ts" in u)

    def manualVideoCheck(self):
        return True

    def action(self, action):
        return None
