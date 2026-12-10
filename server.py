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
    except Exception as e:
        return None
def _g2():
    try:
        r = requests.get('https://data-asg.goldprice.org/dbXRates/USD', timeout=3, headers={'User-Agent': 'Mozilla/5.0'})
        return float(r.json()['items'][0]['curr'])
    except:
        return None
def _g3():
    try:
        r = requests.get('https://query1.finance.yahoo.com/v8/finance/chart/XAUUSD=X', timeout=3, headers={'User-Agent': 'Mozilla/5.0'})
        return float(r.json()['chart']['result'][0]['meta']['regularMarketPrice'])
    except:
        return None
def _g4():
    try:
        r = requests.get('https://api.metals.live/v1/spot', timeout=3, headers={'User-Agent': 'Mozilla/5.0'})
        return float(r.json()[0]['gold'])
    except:
        return None
def _g5():
    try:
        r = requests.get('https://data-asg.goldprice.org/dbXRates/USD', timeout=3, headers={'User-Agent': 'Mozilla/5.0'})
        j = r.json()
        if j.get('items'):
            return float(j['items'][0]['curr'])
        return None
    except:
        return None
def _g6():
    try:
        r = requests.get('https://api.gold-api.com/price/XAU', timeout=3, headers={'User-Agent': 'Mozilla/5.0'})
        j = r.json()
        if j.get('price_gram_24k'):
            return float(j['price_gram_24k']) * 31.1035
        return None
    except:
        return None
def fetch_median_price():
    src = state.get('source', 'auto')
    if src == 'gold-api':
        return _g1()
    if src == 'goldprice':
        return _g2()
    if src == 'yahoo':
        return _g3()
    if src == 'metals':
        return _g4()
    with ThreadPoolExecutor(max_workers=6) as ex:
        vals = list(ex.map(lambda f: f(), [_g1, _g2, _g3, _g4, _g5, _g6]))
    state['debug'] = {'g1': vals[0], 'g2': vals[1], 'g3': vals[2], 'g4': vals[3], 'g5': vals[4], 'g6': vals[5]}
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
    target_price = 0
    last_fetch = 0
    fallback = 4380.0
    while True:
        try:
            now = time.time()
            if now - last_fetch >= 2:
                last_fetch = now
                np = fetch_median_price()
                if np:
                    target_price = np
                    fallback = np
                else:
                    if target_price == 0:
                        target_price = fallback
                if state['price'] == 0 and target_price:
                    state['price'] = target_price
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
                            if result > 0:
                                state['wins'] += 1
                            else:
                                state['losses'] += 1
                            state['closed'].insert(0, {'type': t['type'], 'entry': t['entry'], 'exit': p, 'net': result, 'spread': t['spread'], 'reason': reason})
                            state['closed'] = state['closed'][:50]
                            state['openTrade'] = None
                            place_orders()
        except Exception as e:
            print('bot error', e)
        time.sleep(0.1)
threading.Thread(target=bot_loop, daemon=True).start()
@app.route('/')
def home():
    return send_file('index.html')
@app.route('/api/status')
def status():
    return jsonify(state)
@app.route('/api/debug')
def debug():
    return jsonify({'price': state['price'], 'sources': state.get('debug', {}), 'source_setting': state.get('source')})
@app.route('/api/start', methods=['POST'])
def start():
    state['running'] = True
    if not state['openTrade'] and not state['orders']:
        place_orders()
    return jsonify({'ok': True})
@app.route('/api/stop', methods=['POST'])
def stop():
    state['running'] = False
    return jsonify({'ok': True})
@app.route('/api/settings', methods=['POST'])
def settings():
    d = request.json or {}
    for k in state['settings']:
        if k in d:
            state['settings'][k] = float(d[k])
    if 'source' in d:
        state['source'] = str(d['source'])
    if 'balance' in d:
        state['balance'] = float(d['balance'])
        state['start_balance'] = float(d['balance'])
        state['pnl'] = 0
        state['total'] = 0
        state['wins'] = 0
        state['losses'] = 0
        state['totalSpread'] = 0
        state['closed'] = []
        state['openTrade'] = None
        state['orders'] = []
        if state['running']:
            place_orders()
    return jsonify({'ok': True})
if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
