#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
V4精选 云端筛选 + Server酱微信推送 (GitHub Actions 用, 仅标准库)

规则与电脑端程序 / 推送V4精选.ps1 一致:
  剔除 ST/退 股; 量能Δ>0 (当日成交量为 3/5/7 日最低) + 涨幅 2.0%~2.5%
  + 流通市值 <=30亿 + 60日涨幅 <=0; 已排除涨停(主板 9.8%)
数据源: 腾讯行情(批量) + 腾讯K线(算量能Δ); 代码表 universe.csv

用法:
  python v4_push.py                     # 正常运行(等到 WAIT_UNTIL 再扫描)
  python v4_push.py --dry-run --ignore-window   # 本地测试: 只打印不推送
"""
import argparse
import json
import os
import re
import statistics
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone

BJ_TZ = timezone(timedelta(hours=8))
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'
TX_QUOTE = 'https://qt.gtimg.cn/q='
TX_KLINE = 'https://proxy.finance.qq.com/ifzqgtimg/appstock/app/newfqkline/get'
SINA_LIST = ('https://vip.stock.finance.sina.com.cn/quotes_service/api/json_v2.php/'
             'Market_Center.getHQNodeData')
MAIN_RE = re.compile(r'^(600|601|603|605|000|001|002|003)\d{3}$')
ST_RE = re.compile(r'ST|退')


def log(msg):
    print('[{}] {}'.format(datetime.now(BJ_TZ).strftime('%H:%M:%S'), msg), flush=True)


def prefix(code):
    if code[0] in '69':
        return 'sh' + code
    if code[0] in '023':
        return 'sz' + code
    return 'bj' + code


def http_get(url, headers=None, timeout=20, retries=2, encoding='utf-8'):
    last = None
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode(encoding, 'ignore')
        except Exception as e:  # noqa: BLE001
            last = e
            if i < retries:
                time.sleep(0.5 + i * 0.8)
    raise last


def load_universe(path):
    """优先读同目录 universe.csv(本地快照生成, 3053只主板); 否则去新浪拉全市场列表。"""
    if path and os.path.exists(path):
        with open(path, 'r', encoding='utf-8-sig') as fh:
            codes = [ln.strip() for ln in fh if ln.strip()]
        codes = [c for c in codes if MAIN_RE.match(c)]
        if len(codes) >= 1000:
            return sorted(set(codes)), 'universe.csv'
    codes = []
    for pn in range(1, 70):
        u = ('{}?page={}&num=100&sort=symbol&asc=1&node=hs_a&symbol=&_s_r_a=page'
             .format(SINA_LIST, pn))
        try:
            txt = http_get(u, headers={'Referer': 'https://finance.sina.com.cn/'},
                           timeout=20, retries=1)
        except Exception as e:  # noqa: BLE001
            log('新浪代码表失败 page={}: {}'.format(pn, e))
            break
        t = (txt or '').strip()
        if not t or t in ('null', '[]', '{}'):
            break
        try:
            rows = json.loads(t)
        except Exception:  # noqa: BLE001
            break
        if not rows:
            break
        for r in rows:
            c = str(r.get('code', ''))
            if MAIN_RE.match(c):
                codes.append(c)
        if len(rows) < 100:
            break
    return sorted(set(codes)), 'sina'


def fetch_quotes(codes, workers=6, chunk=60):
    """腾讯批量行情: 每批60只, 多线程。字段口径与电脑端 Get-TencentQuoteBatch 一致。"""
    chunks = [codes[i:i + chunk] for i in range(0, len(codes), chunk)]
    out = []

    def one(ch):
        url = TX_QUOTE + ','.join(prefix(c) for c in ch)
        txt = http_get(url, headers={'Referer': 'https://gu.qq.com/'},
                       timeout=25, retries=3, encoding='gbk')
        rows = []
        for line in txt.splitlines():
            if '="' not in line:
                continue
            body = line.split('="', 1)[1].strip().rstrip(';').strip('"')
            f = body.split('~')
            if len(f) < 72:
                continue
            code = f[2].strip()
            if not MAIN_RE.match(code):
                continue

            def fl(i):
                try:
                    return float(f[i])
                except Exception:  # noqa: BLE001
                    return 0.0

            price = fl(3)
            if price <= 0:
                continue
            rows.append({
                'code': code,
                'name': f[1],
                'price': round(price, 2),
                'pct': round(fl(32), 2),
                'turn': round(fl(38), 2),
                'vr': round(fl(49), 2),
                'amt': round(fl(37) / 10000.0, 2),
                'circ': round(fl(44), 1),
                'r60': round(fl(71), 1),
                'r5': round(fl(63), 1),
            })
        return rows

    failed = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(one, ch) for ch in chunks]
        for fut in as_completed(futs):
            try:
                out.extend(fut.result())
            except Exception as e:  # noqa: BLE001
                failed += 1
                log('行情批次失败: {}'.format(e))
    if failed:
        log('行情批次失败数: {}/{}'.format(failed, len(chunks)))
    return out


def kline_rows(nc, count=20):
    url = '{}?param={},day,,,{},qfq'.format(TX_KLINE, nc, count)
    txt = http_get(url, timeout=25, retries=2)
    j = json.loads(txt)
    nd = (j.get('data') or {}).get(nc) or {}
    arr = nd.get('qfqday') or nd.get('day')
    return arr or []


def get_index_last_date():
    try:
        arr = kline_rows('sh000001', 5)
        return arr[-1][0] if arr else ''
    except Exception as e:  # noqa: BLE001
        log('指数K线获取失败: {}'.format(e))
        return ''


def volume_delta(vols):
    """与电脑端 Get-VolumeScoreDelta 完全同规则: 窗口含量, 7日>5日>3日, 地量正/天量负。"""
    v = [float(x) for x in vols]
    n = len(v)
    if n < 3:
        return 0
    today = v[-1]
    if today <= 0:
        return 0
    if n >= 7:
        w7 = v[-7:]
        mn, mx = min(w7), max(w7)
        if mx > mn:
            if today <= mn:
                return 10
            if today >= mx:
                return -10
    if n >= 5:
        w5 = v[-5:]
        mn, mx = min(w5), max(w5)
        if mx > mn:
            if today <= mn:
                return 5
            if today >= mx:
                return -5
    w3 = v[-3:]
    mn, mx = min(w3), max(w3)
    if mx > mn:
        if today <= mn:
            return 3
        if today >= mx:
            return -3
    return 0


def enrich(row):
    try:
        arr = kline_rows(prefix(row['code']), 20)
        vols = []
        for r in arr:
            if len(r) >= 6:
                try:
                    vols.append(float(r[5]))
                except Exception:  # noqa: BLE001
                    pass
        row['dv'] = volume_delta(vols)
        row['last_bar'] = arr[-1][0] if arr else ''
    except Exception as e:  # noqa: BLE001
        row['dv'] = None
        row['last_bar'] = ''
        row['err'] = str(e)
    return row


def build_message(picks, now, market_med, test_tag):
    date_disp = now.strftime('%m-%d')
    title = 'V4精选 {} {}只'.format(date_disp, len(picks))
    if test_tag:
        title = '[测试]' + title
    lines = []
    if test_tag:
        lines.append('【测试发送·云端】')
    lines.append('### V4精选 {} ({}只)'.format(date_disp, len(picks)))
    lines.append('云端扫描时间: {} (北京时间)'.format(now.strftime('%Y-%m-%d %H:%M:%S')))
    lines.append('')
    lines.append('|代码|名称|现价|涨幅|量能Δ|流通市值(亿)|60日涨幅|评分|')
    lines.append('|---|---|---|---|---|---|---|---|')
    for p in picks:
        lines.append('|{}|{}|{:.2f}|+{:.2f}%|{}|{:.1f}|{:.1f}%|--|'.format(
            p['code'], p['name'], p['price'], p['pct'], p['dv'], p['circ'], p['r60']))
    lines.append('')
    lines.append('条件: 量能Δ>0(缩量收红) + 涨幅2~2.5% + 流通市值<=30亿 + 60日涨幅<=0; 已剔除ST/退')
    if market_med is not None:
        lines.append('市场中位涨幅: {:.2f}%'.format(market_med))
    lines.append('评分 -- = 云端只跑筛选, 不计算电脑端程序评分(★增强组请以电脑程序为准)')
    lines.append('')
    lines.append('注意: 这是云端盘中扫描(约14:25), 量能Δ与涨幅是盘中值, 收盘前请复核条件仍满足; 尾盘买入参考。')
    lines.append('推送时间: ' + now.strftime('%m-%d %H:%M'))
    lines.append('历史参考: 15个整日快照/127条, 按"次日开盘买、尾盘卖"口径均值+1.60%(胜率70.9%); 尾盘买入口径未单独验证, 样本少、非必然, 不构成投资建议。')
    return title, '\n'.join(lines)


def send_serverchan(key, title, desp):
    key = key.strip()
    if key.startswith('sctp'):
        m = re.match(r'^sctp(\d+)t', key)
        if not m:
            raise ValueError('SendKey 格式无法识别')
        url = 'https://{}.push.ft07.com/send/{}.send'.format(m.group(1), key)
    else:
        url = 'https://sctapi.ftqq.com/{}.send'.format(key)
    body = urllib.parse.urlencode({'title': title, 'desp': desp}).encode('utf-8')
    last = None
    for i in range(3):
        try:
            req = urllib.request.Request(url, data=body, headers={
                'User-Agent': UA,
                'Content-Type': 'application/x-www-form-urlencoded; charset=utf-8',
            })
            with urllib.request.urlopen(req, timeout=25) as r:
                resp = json.loads(r.read().decode('utf-8', 'ignore'))
            if resp.get('code') == 0:
                return resp
            last = resp
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(2)
    raise RuntimeError('Server酱推送失败: {}'.format(last))


def parse_hhmm(s):
    h, m = s.strip().split(':')
    return int(h) * 60 + int(m)


def env_flag(name):
    return os.environ.get(name, '').strip().lower() in ('1', 'true', 'yes', 'on')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--universe', default=os.path.join(
        os.path.dirname(os.path.abspath(__file__)), 'universe.csv'))
    ap.add_argument('--wait-until', default=os.environ.get('WAIT_UNTIL', '14:25'))
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--ignore-window', action='store_true')
    ap.add_argument('--test-tag', action='store_true')
    ap.add_argument('--notify-empty', action='store_true')
    ap.add_argument('--key', default='')
    a = ap.parse_args()
    dry = a.dry_run or env_flag('DRY_RUN')
    ignore = a.ignore_window or env_flag('IGNORE_WINDOW')
    test_tag = a.test_tag or env_flag('TEST_TAG')

    now = datetime.now(BJ_TZ)
    if not ignore:
        if now.weekday() >= 5:
            log('周末, 跳过')
            return 0
        cur = now.hour * 60 + now.minute
        target = parse_hhmm(a.wait_until)
        if cur < target:
            wait_sec = (target - cur) * 60 - now.second
            if wait_sec > 3600 and not env_flag('FORCE_WAIT'):
                log('距离 {} 超过1小时, 跳过'.format(a.wait_until))
                return 0
            if wait_sec > 5.5 * 3600:
                log('等待时间超过5.5小时, 跳过')
                return 0
            log('等待到 {} 再扫描 (约{}分钟)'.format(a.wait_until, wait_sec // 60))
            time.sleep(max(0, wait_sec))
        elif cur > 14 * 60 + 55:
            log('已过 14:55, 跳过(避免收盘后才推送)')
            return 0
        now = datetime.now(BJ_TZ)

    today = now.strftime('%Y-%m-%d')
    last_date = get_index_last_date()
    if last_date != today and not ignore:
        log('今天不是交易日或指数K线未更新 (last={}), 跳过'.format(last_date))
        return 0

    codes, src = load_universe(a.universe)
    log('股票池: {} 只 (来源: {})'.format(len(codes), src))
    if len(codes) < 1000:
        log('股票池过小, 终止')
        return 1

    quotes = fetch_quotes(codes)
    log('行情返回: {} 只'.format(len(quotes)))
    if len(quotes) < 1000:
        log('行情获取异常(不足1000只), 终止')
        return 1

    pcts = [q['pct'] for q in quotes]
    market_med = round(statistics.median(pcts), 2) if pcts else None

    pre = []
    for q in quotes:
        if ST_RE.search(q['name']):
            continue
        if q['pct'] < 2.0 or q['pct'] > 2.5:
            continue
        if q['circ'] > 30:
            continue
        if q['r60'] > 0:
            continue
        if q['pct'] >= 9.6:
            continue
        pre.append(q)
    log('初步候选(涨幅2~2.5%+流通<=30亿+60日<=0): {} 只'.format(len(pre)))

    enriched = []
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(enrich, q) for q in pre]
        for fut in as_completed(futs):
            enriched.append(fut.result())
    picks = [q for q in enriched if q.get('dv') is not None and q['dv'] > 0]
    errs = [q for q in enriched if q.get('dv') is None]
    if errs:
        log('K线获取失败: {} 只 (已按不符条件跳过)'.format(len(errs)))
    picks.sort(key=lambda q: (-q['pct'], q['code']))
    log('最终 V4精选: {} 只'.format(len(picks)))
    for p in picks:
        log('  {} {} {:.2f} +{:.2f}% 量能Δ={} 流通={}亿 60日={}%'.format(
            p['code'], p['name'], p['price'], p['pct'], p['dv'], p['circ'], p['r60']))

    title, desp = build_message(picks, now, market_med, test_tag)

    if dry:
        print('--- TITLE ---')
        print(title)
        print('--- DESP ---')
        print(desp)
        log('DRYRUN 未发送')
        return 0

    if not picks:
        if a.notify_empty or env_flag('NOTIFY_EMPTY'):
            ok = send_serverchan(a.key or os.environ.get('SERVERCHAN_SENDKEY', ''),
                                 'V4精选 {} 0只'.format(now.strftime('%m-%d')),
                                 '今日云端扫描无符合条件的票。\n条件: 量能Δ>0 + 涨幅2~2.5% + 流通市值<=30亿 + 60日涨幅<=0\n扫描时间: ' + now.strftime('%Y-%m-%d %H:%M:%S'))
            log('已推送0候选通知 pushid={}'.format((ok.get('data') or {}).get('pushid', '')))
        else:
            log('无候选, 不推送')
        return 0

    key = a.key or os.environ.get('SERVERCHAN_SENDKEY', '')
    if not key:
        log('未配置 SERVERCHAN_SENDKEY (GitHub Secrets 或环境变量), 跳过推送')
        return 3
    resp = send_serverchan(key, title, desp)
    log('推送成功: {} 候选={} pushid={}'.format(
        title, len(picks), (resp.get('data') or {}).get('pushid', '')))
    if not test_tag:
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                   'pushed.flag'), 'w', encoding='utf-8') as fh:
                fh.write(today + '\n')
        except Exception as e:  # noqa: BLE001
            log('写 pushed.flag 失败: {}'.format(e))
    return 0


if __name__ == '__main__':
    sys.exit(main())
