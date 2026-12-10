from flask import Flask, send_file, jsonify, request
import threading, time, requests, os, statistics, random
from concurrent.futures import ThreadPoolExecutor
app = Flask(__name__)
state = {'price': 0, 'running': False, 'balance': 1000, 'start_balance': 1000, 'pnl': 0, 'total': 0, 'wins': 0, 'losses': 0, 'totalSpread': 0, 'openTrade': None, 'orders': [], 'closed': [], 'priceHistory': [], 'source': 'auto', 'debug': {}, 'settings': {'lot': 0.01, 'spread': 0.30, 'sl': 0.50, 'trailStart': 0.60, 'trailLock': 0.20}}
def _g1():
    try:
        r = requests.get('https://api.gold-api.com/price/XAU', timeout=3, headers={'User-Agent': 'Mozilla/5.0'})
        v = r.json().get('price')
        return float(v) if v else None
    except:
        return None
def _g2():
    try:
        r = requests.get('https://data-asg.goldprice.org/dbXRates/USD', timeout=3, headers={'User-Agent': 'Mozilla/5.0'})
        return float(r.json()['items'][0]['curr'])
    except:
        return None
def _g3():
    try:
        r = requests.get('https://cdn.jsdelivr.net/gh/fawazahmed0/currency-api@1/latest/currencies/xau/usd.json', timeout=3, headers={'User-Agent': 'Mozilla/5.0'})
        j = r.json()
        if 'usd' in j:
            return float(j['usd'])
        return None
    except:
        return None
def fetch_median_price():
    src = state.get('source', 'auto')
    if src == 'gold-api':
        return _g1()
    if src == 'goldprice':
        return _g2()
    if src == 'currency':
        return _g3()
    with ThreadPoolExecutor(max_workers=3) as ex:
        vals = list(ex.map(lambda f: f(), [_g1, _g2, _g3]))
    state['debug'] = {'gold_api': vals[0], 'goldprice': vals[1], 'currency_api': vals[2]}
    vals = [v for v in vals if v and 2000 < v < 6000]
    if not vals:
        return None
    med = statistics.median(vals)
    filtered = [v for v in vals if abs(v - med) < 5]
    if filtered:
        vals = filtered
    return round(statistics.median(vals), 2)
def place_orders():
    if state['openTrade']:
        return
    p = state['price']
    state['orders'] = [{'type': 'BUY', 'price': p + 1}, {'type': 'SELL', 'price': p - 1}]
def bot_loop():
    target_price = 4380.0
    state['price'] = 4380.0
    last_fetch = 0
    print('BOT LOOP STARTED', flush=True)
    while True:
        try:
            now = time.time()
            if now - last_fetch >= 2:
                last_fetch = now
                np = fetch_median_price()
                print('FETCH:', np, state.get('debug'), flush=True)
                if np:
                    target_price = np
            if target_price and state['price']:
                step = (target_price - state['price']) / 10
                jitter = (random.random() - 0.5) * 0.02
                state['price'] = round(state['price'] + step + jitter, 2)
            p = state['price']
            if p:
                state['priceHistory'].append(p)
                if len(state['priceHistory']) > 1200:
                    state['priceHistory'].pop(0)
                if state['running']:
                    s = state['settings']
                    if not state['openTrade']:
                        for o in list(state['orders']):
                            hit = (o['type'] == 'BUY' and p >= o['price']) or (o['type'] == 'SELL' and p <= o['price'])
                            if hit:
                                state['openTrade'] = {'type': o['type'], 'entry': o['price'], 'lot': s['lot'], 'sl': s['sl'], 'spread': s['spread'], 'secured': False, 'lock': 0}
                                state['orders'] = []
                                break
                    t = state['openTrade']
                    if t:
                        profitOz = (p - t['entry']) if t['type'] == 'BUY' else (t['entry'] - p)
                        profitDollar = profitOz * t['lot'] * 100
                        profitNet = profitDollar - t['spread']
                        if profitNet >= s['trailStart']:
                            if not t['secured']:
                                t['secured'] = True
                                t['lock'] = s['trailLock']
                            steps = int((profitNet - s['trailStart']) // 0.40)
                            newLock = s['trailLock'] + steps * 0.40
                            if newLock > t['lock']:
                                t['lock'] = newLock
                        close = False
                        result = 0
                        reason = ''
                        if t['secured']:
                            if profitNet <= t['lock']:
                                close = True
                                result = t['lock']
                                reason = 'تامين'
                        else:
                            if profitNet <= -t['sl']:
                                close = True
                                result = -t['sl']
                                reason = 'ستوب 0.50$'
                        if close:
                            state['totalSpread'] += t['spread']
                            state['pnl'] += result
                            state['balance'] += result
                            state['total'] += 1
                            if result >
