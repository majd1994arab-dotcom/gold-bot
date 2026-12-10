from flask import Flask, send_file, jsonify, request
import threading, time, requests, os

app = Flask(__name__)

state = {
    'price': 0, 'running': False, 'balance': 1000, 'start_balance': 1000,
    'pnl': 0, 'total': 0, 'wins': 0, 'losses': 0, 'totalSpread': 0,
    'openTrade': None, 'orders': [], 'closed': [], 'priceHistory': [],
    'settings': {'lot': 0.01, 'spread': 0.30, 'sl': 0.50, 'trailStart': 0.60, 'trailLock': 0.20}
}

def fetch_price():
    try:
        r = requests.get('https://api.gold-api.com/price/XAU', timeout=2)
        j = r.json()
        if j.get('price'): return float(j['price'])
    except: pass
    try:
        r = requests.get('https://data-asg.goldprice.org/dbXRates/USD', timeout=2)
        j = r.json()
        if j.get('items') and j['items'][0].get('curr'):
            return float(j['items'][0]['curr'])
    except: pass
    try:
        r = requests.get('https://query1.finance.yahoo.com/v8/finance/chart/XAUUSD=X', timeout=2, headers={'User-Agent':'Mozilla/5.0'})
        j = r.json()
        p = j['chart']['result'][0]['meta']['regularMarketPrice']
        if p: return float(p)
    except: pass
    try:
        r = requests.get('https://api.metals.live/v1/spot', timeout=2)
        j = r.json()
        if j and len(j)>0 and j[0].get('gold'):
            return float(j[0]['gold'])
    except: pass
    return None

def place_orders():
    if state['openTrade']: return
    p = state['price']
    state['orders'] = [{'type':'BUY','price':p+1},{'type':'SELL','price':p-1}]

def bot_loop():
    while True:
        try:
            np = fetch_price()
            if np: state['price'] = np
            elif state['price']==0: state['price']=3784
            p = state['price']
            state['priceHistory'].append(p)
            if len(state['priceHistory'])>120: state['priceHistory'].pop(0)
            if state['running']:
                s = state['settings']
                if not state['openTrade']:
                    for o in list(state['orders']):
                        hit = (o['type']=='BUY' and p>=o['price']) or (o['type']=='SELL' and p<=o['price'])
                        if hit:
                            state['openTrade']={'type':o['type'],'entry':o['price'],'lot':s['lot'],'sl':s['sl'],'spread':s['spread'],'secured':False,'lock':0}
                            state['orders']=[]
                            break
                t = state['openTrade']
                if t:
                    profitOz = (p - t['entry']) if t['type']=='BUY' else (t['entry'] - p)
                    profitDollar = profitOz * t['lot'] * 100
                    profitNet = profitDollar - t['spread']
                    if profitNet >= s['trailStart']:
                        if not t['secured']: t['secured']=True; t['lock']=s['trailLock']
                        steps = int((profitNet - s['trailStart']) // 0.40)
                        newLock = s['trailLock'] + steps*0.40
                        if newLock > t['lock']: t['lock']=newLock
                    close=False; result=0; reason=''
                    if t['secured']:
                        if profitNet <= t['lock']:
                            close=True; result=t['lock']; reason=f"تأمين @ {t['lock']:.2f}$"
                    else:
                        if profitNet <= -t['sl']:
                            close=True; result=-t['sl']; reason='ستوب 0.50$'
                    if close:
                        state['totalSpread']+=t['spread']; state['pnl']+=result; state['balance']+=result; state['total']+=1
                        if result>0: state['wins']+=1
                        else: state['losses']+=1
                        state['closed'].insert(0,{'type':t['type'],'entry':t['entry'],'exit':p,'net':result,'spread':t['spread'],'reason':reason})
                        state['closed']=state['closed'][:50]
                        state['openTrade']=None
                        place_orders()
        except Exception as e:
            print('bot error',e)
        time.sleep(1)

threading.Thread(target=bot_loop, daemon=True).start()

@app.route('/')
def home(): return send_file('index.html')
@app.route('/api/status')
def status(): return jsonify(state)
@app.route('/api/start', methods=['POST'])
def start():
    state['running']=True
    if not state['openTrade'] and not state['orders']: place_orders()
    return jsonify({'ok':True})
@app.route('/api/stop', methods=['POST'])
def stop():
    state['running']=False
    return jsonify({'ok':True})
@app.route('/api/settings', methods=['POST'])
def settings():
    d=request.json or {}
    for k in state['settings']:
        if k in d: state['settings'][k]=float(d[k])
    if 'balance' in d:
        state['balance']=float(d['balance']); state['start_balance']=float(d['balance']); state['pnl']=0; state['total']=0; state['wins']=0; state['losses']=0; state['totalSpread']=0; state['closed']=[]; state['openTrade']=None; state['orders']=[]
        if state['running']: place_orders()
    return jsonify({'ok':True})

if __name__=='__main__':
    port=int(os.environ.get('PORT',5000))
    app.run(host='0.0.0.0', port=port)
