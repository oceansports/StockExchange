import json, os, datetime as dt, urllib.request, urllib.parse
import yfinance as yf

def analyze(sym):
    t = yf.Ticker(sym)
    h = t.history(period="2y").dropna(subset=["Close"])
    if len(h) < 200:
        raise ValueError("không đủ dữ liệu 200 phiên")
    c, v = h["Close"], h["Volume"]
    price = c.iloc[-1]
    chg = (price / c.iloc[-2] - 1) * 100
    s50, s200 = c.rolling(50).mean().iloc[-1], c.rolling(200).mean().iloc[-1]
    d = c.diff()
    up = d.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rsi = (100 - 100 / (1 + up / down)).iloc[-1]
    macd = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    diff = macd - macd.ewm(span=9, adjust=False).mean()
    vol = v.iloc[-1] / v.iloc[-21:-1].mean()
    score, why = 0, []
    def add(p, text):
        nonlocal score
        score += p
        why.append(f"{'+' if p > 0 else '−'} {text}")
    if price > s50 > s200: add(1, "Xu hướng tăng (giá > TB50 > TB200)")
    if price < s50 < s200: add(-1, "Xu hướng giảm (giá < TB50 < TB200)")
    if rsi < 30: add(1, f"RSI {rsi:.0f}: quá bán")
    if rsi > 70: add(-1, f"RSI {rsi:.0f}: quá mua")
    if diff.iloc[-2] <= 0 < diff.iloc[-1]: add(1, "MACD vừa cắt lên")
    if diff.iloc[-2] >= 0 > diff.iloc[-1]: add(-1, "MACD vừa cắt xuống")
    if vol > 1.5 and chg: add(1 if chg > 0 else -1, f"Khối lượng gấp {vol:.1f} lần, giá {'tăng' if chg > 0 else 'giảm'}")
    news = []
    try:
        for n in t.news[:3]:
            x = n.get("content", n)
            url = (x.get("canonicalUrl") or {}).get("url") or x.get("link")
            if x.get("title") and url:
                news.append({"title": x["title"], "url": url})
    except Exception as e:
        print(sym, "lỗi tin tức:", e)
    return {"symbol": sym, "date": str(h.index[-1].date()), "price": round(float(price), 2),
            "change": round(float(chg), 2), "rsi": round(float(rsi)), "volume": round(float(vol), 1),
            "signal": "Xem xét mua" if score >= 2 else "Xem xét bán" if score <= -2 else "Chờ / giữ",
            "why": why, "news": news, "history": [round(float(x), 2) for x in c.iloc[-90:]]}

stocks, errors = [], []
for line in open("watchlist.txt"):
    sym = line.strip().upper()
    if not sym: continue
    try: stocks.append(analyze(sym))
    except Exception as e:
        print(sym, e); errors.append(sym)

if stocks:
    out = {"updated": dt.datetime.now(dt.timezone.utc).isoformat(), "stocks": stocks, "errors": errors}
    with open("site/data.json", "w") as f:
        json.dump(out, f, ensure_ascii=False)
    msg = "\n".join(f"{s['symbol']} ${s['price']} ({s['change']:+}%) | {s['signal']} | {s['date']}" for s in stocks)
else:
    msg = "Không lấy được dữ liệu cổ phiếu hôm nay."
if errors: msg += "\nLỗi: " + ", ".join(errors)

def call(name, url, data=None, headers={}):
    try:
        req = urllib.request.Request(url, data, headers)
        res = urllib.request.urlopen(req, timeout=30).read().decode()
        if name == "Zalo" and not json.loads(res).get("ok"):
            raise ValueError(res)
        print(name, "đã gọi xong")
    except Exception as e:
        print(name, "lỗi:", type(e).__name__, getattr(e, "code", ""))

def parts(size):
    return [msg[i:i + size] for i in range(0, len(msg), size)]

env = os.getenv
if env("ZALO_TOKEN") and env("ZALO_CHAT_ID"):
    for part in parts(2000):
        call("Zalo", f"https://bot-api.zaloplatforms.com/bot{env('ZALO_TOKEN')}/sendMessage",
             json.dumps({"chat_id": env("ZALO_CHAT_ID"), "text": part}).encode(),
             {"Content-Type": "application/json"})
if env("WHATSAPP_PHONE") and env("WHATSAPP_APIKEY"):
    for part in parts(1500):
        q = urllib.parse.urlencode({"phone": env("WHATSAPP_PHONE"), "apikey": env("WHATSAPP_APIKEY"), "text": part})
        call("WhatsApp", "https://api.callmebot.com/whatsapp.php?" + q)
if env("TELEGRAM_TOKEN") and env("TELEGRAM_CHAT_ID"):
    for part in parts(4000):
        body = urllib.parse.urlencode({"chat_id": env("TELEGRAM_CHAT_ID"), "text": part}).encode()
        call("Telegram", f"https://api.telegram.org/bot{env('TELEGRAM_TOKEN')}/sendMessage", body)
print(msg)
if not stocks: raise SystemExit(1)
