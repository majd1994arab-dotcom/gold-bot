from flask import Flask, send_file, jsonify, request
import threading, time, requests, os, random
app = Flask(__name__)
state = {'price': 0, 'running': False, 'balance': 1000, 'start_balance': 1000, 'pnl': 0, 'total': 0, 'wins': 0, 'losses': 0, 'totalSpread': 0, 'openTrade': None, 'orders': [], 'closed': [], 'priceHistory': [], 'source': 'auto', 'debug': {}, 'settings': {'lot': 0.01, 'spread': 0.30, 'sl': 0.50, 'trailStart': 0.60, 'trailLock': 0.20}}
def _g1():
    try:
        r = requests.get('https://api.gold-api.com/price/XAU', timeout=2)
        v = r.json().get('price')
        return float(v) if v else None
    except:
        return None
def _g2():
    try:
        r = requests.get('https://data-asg.goldprice.org/dbXRates/USD', timeout=2)
        return float(r.json()['items'][0]['curr'])
    except:
        return None
def _g3():
    try:
        r = requests.get('https://cdn.jsdelivr.net/gh/fawazahmed0/currency-api@1/latest/currencies/xau/usd.json', timeout=2)
        j = r.json()
        return float(j['usd']) if 'usd' in j else None
    except:
        return None
def get_direct_price():
    for f, n in [(_g1, 'gold_api'), (_g2, 'goldprice'), (_g3, 'currency_api')]:
        try:
            v = f()
            if v and 2000 < v < 6000:
                state['debug'] = {'gold_api': v if n == 'gold_api' else None, 'goldprice': v if n == 'goldprice' else None, 'currency_api': v if n == 'currency_api' else None, 'last_used': n + '-direct'}
                state['price'] = v
                return v
        except:
            pass
    return None
def place_orders():
    if state['openTrade']:
        return
    p = state['price']
    state['orders'] = [{'type': 'BUY', 'price': round(p + 1, 2)}, {'type': 'SELL', 'price': round(p - 1, 2)}]
def bot_loop():
    target = 0
    last_fetch = 0
    turn = 0
    funcs = [_g1, _g2, _g3]
    names = ['gold_api', 'goldprice', 'currency_api']
    last_vals = {'gold_api': None, 'goldprice': None, 'currency_api': None}
    print('BOT ROUND-ROBIN STARTED', flush=True)
    while True:
        try:
            now = time.time()
            if now - last_fetch >= 0.5:
                last_fetch = now
                idx = turn % 3
                turn += 1
                v = funcs[idx]()
                if v and 2000 < v < 6000:
                    last_vals[names[idx]] = v
                    target = v
                    if state['price'] == 0:
                        state['price'] = v
                state['debug'] = dict(last_vals)
                state['debug']['last_used'] = names[idx]
                print('FETCH', names[idx], v, 'target', target, flush=True)
            if target and state['price']:
                diff = target - state['price']
                if abs(diff) > 0.01:
                    state['price'] = round(state['price'] + diff / 3 + (random.random() - 0.5) * 0.02, 2)
                else:
                    state['price'] = round(target + (random.random() - 0.5) * 0.02, 2)
            p = state['price']
            if p:
                state['priceHistory'].append(p)
                if len(state['priceHistory']) > 1200:
                    state['priceHistory'].pop(0)
                if state['running']:
                    s = state['settings']
                    if not state['openTrade'] and not state['orders']:
                        place_orders()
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
                        profitNet = profitOz * t['lot'] * 100 - t['spread']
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
                                reason = 'ستوب'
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
            print('bot error', e, flush=True)
        time.sleep(0.1)
threading.Thread(target=bot_loop, daemon=True).start()
@app.route('/')
def home():
    return send_file('index.html')
@app.route('/api/status')
def status():
    if state['price'] == 0:
        get_direct_price()
    return jsonify(state)
@app.route('/api/debug')
def debug():
    if state['price'] == 0:
        get_direct_price()
    return jsonify({'price': state['price'], 'sources': state.get('debug', {}), 'source_setting': state.get('source')})
@app.route('/api/start', methods=['POST'])
def start():
    if state['price'] == 0:
        get_direct_price()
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
