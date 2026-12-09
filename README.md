

import json
import csv
import os
import time
import urllib.request
import urllib.parse
from datetime import datetime

# ==================================================
# Nobitex Adaptive Multi-Market Bot
# PAPER TRADING ONLY - NO REAL ORDERS
# ==================================================

BASE_URL = "https://apiv2.nobitex.ir"
MARKETS = [
    "BTCIRT", "ETHIRT", "SOLIRT", "XRPIRT", "BNBIRT",
    "DOGEIRT", "ADAIRT", "LINKIRT", "TRXIRT", "LTCIRT"
]

INITIAL_CASH = 10_000_000
POLL_SECONDS = 60

MAX_OPEN_POSITIONS = 4
MAX_POSITION_PERCENT = 0.10
RISK_PER_TRADE = 0.01

STOP_LOSS_PERCENT = 0.025
TAKE_PROFIT_PERCENT = 0.05
TRAILING_STOP_PERCENT = 0.02

STATE_FILE = "bot_state.json"
TRADE_FILE = "trades_test.csv"
HISTORY_FILE = "market_history.csv"

TIMEFRAMES = {
    "5m": "5",
    "15m": "15",
    "1h": "60",
    "4h": "240",
    "1d": "D"
}

HEADERS = {
    "User-Agent": "NobitexAdaptivePaperBot/2.0",
    "Accept": "application/json"
}


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def request_json(url):
    req = urllib.request.Request(url, headers=HEADERS)

    with urllib.request.urlopen(req, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def get_orderbook(market):
    url = f"{BASE_URL}/v3/orderbook/{market}"
    data = request_json(url)

    bids = data.get("bids", [])
    asks = data.get("asks", [])

    if not bids or not asks:
        raise ValueError("Orderbook empty")

    bid = float(bids[0][0])
    ask = float(asks[0][0])

    return (bid + ask) / 2


def get_candles(market, resolution, count=100):
    params = urllib.parse.urlencode({
        "symbol": market,
        "resolution": resolution,
        "to": int(time.time()),
        "countback": count
    })

    url = f"{BASE_URL}/market/udf/history?{params}"
    data = request_json(url)

    if data.get("s") != "ok":
        raise ValueError(f"Candle API status: {data.get('s')}")

    closes = data.get("c", [])

    if not closes:
        raise ValueError("No candle close prices")

    return [float(x) for x in closes if x is not None]


def ema(values, period):
    if len(values) < period:
        return None

    multiplier = 2 / (period + 1)
    result = sum(values[:period]) / period

    for value in values[period:]:
        result = (value * multiplier) + (result * (1 - multiplier))

    return result


def rsi(values, period=14):
    if len(values) <= period:
        return None

    gains = []
    losses = []

    for i in range(1, len(values)):
        change = values[i] - values[i - 1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))

    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period

    if avg_loss == 0:
        return 100

    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))


def load_state():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as file:
                state = json.load(file)

            print("وضعیت قبلی ربات بازیابی شد.")
            return state

        except Exception as error:
            print("خطا در بازیابی وضعیت:", error)

    return {
        "cash": INITIAL_CASH,
        "positions": {},
        "history": {}
    }


def save_state():
    with open(STATE_FILE, "w", encoding="utf-8") as file:
        json.dump(state, file, indent=2)


def log_trade(action, market, price, amount, reason):
    exists = os.path.exists(TRADE_FILE)

    with open(TRADE_FILE, "a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        if not exists:
            writer.writerow([
                "time", "action", "market",
                "price", "amount", "reason"
            ])

        writer.writerow([
            now(), action, market,
            price, amount, reason
        ])


def log_market(market, price, signal, regime):
    exists = os.path.exists(HISTORY_FILE)

    with open(HISTORY_FILE, "a", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)

        if not exists:
            writer.writerow([
                "time", "market", "price", "signal", "regime"
            ])

        writer.writerow([
            now(), market, price, signal, regime
        ])


def market_analysis(market):
    candles = {}

    for name, resolution in TIMEFRAMES.items():
        candles[name] = get_candles(market, resolution)

    close5 = candles["5m"]
    close15 = candles["15m"]
    close1h = candles["1h"]
    close4h = candles["4h"]
    close1d = candles["1d"]

    price = get_orderbook(market)

    trend_votes = 0

    for series in (close1h, close4h, close1d):
        fast = ema(series, 12)
        slow = ema(series, 26)

        if fast is not None and slow is not None:
            if fast > slow:
                trend_votes += 1
            elif fast < slow:
                trend_votes -= 1

    rsi5 = rsi(close5)
    rsi15 = rsi(close15)

    momentum5 = (
        close5[-1] / close5[-5] - 1
        if len(close5) >= 5 else 0
    )

    momentum15 = (
        close15[-1] / close15[-4] - 1
        if len(close15) >= 4 else 0
    )

    if trend_votes >= 2:
        regime = "صعودی"
    elif trend_votes <= -2:
        regime = "نزولی"
    else:
        regime = "خنثی"

    signal = "صبر"

    if (
        trend_votes >= 2
        and rsi5 is not None
        and rsi15 is not None
        and 35 <= rsi5 <= 65
        and rsi15 < 70
        and momentum5 > 0
        and momentum15 > 0
    ):
        signal = "خرید"

    elif (
        trend_votes <= -2
        or (rsi5 is not None and rsi5 >= 75)
        or (momentum5 < -0.015 and momentum15 < 0)
    ):
        signal = "فروش"

    return {
        "price": price,
        "signal": signal,
        "regime": regime,
        "rsi5": rsi5,
        "rsi15": rsi15,
        "trend": trend_votes
    }


def total_equity(prices):
    equity = state["cash"]

    for market, position in state["positions"].items():
        price = prices.get(market, position["entry"])
        equity += position["amount"] * price

    return equity


def buy(market, price, equity, reason):
    if market in state["positions"]:
        return

    if len(state["positions"]) >= MAX_OPEN_POSITIONS:
        return

    max_position_value = equity * MAX_POSITION_PERCENT
    risk_amount = equity * RISK_PER_TRADE

    stop_distance = price * STOP_LOSS_PERCENT

    if stop_distance <= 0:
        return

    risk_based_value = risk_amount / STOP_LOSS_PERCENT

    amount_value = min(
        max_position_value,
        risk_based_value,
        state["cash"] * 0.10
    )

    if amount_value <= 0:
        return

    amount = amount_value / price

    state["cash"] -= amount_value

    state["positions"][market] = {
        "entry": price,
        "amount": amount,
        "highest": price,
        "stop": price * (1 - STOP_LOSS_PERCENT),
        "target": price * (1 + TAKE_PROFIT_PERCENT)
    }

    log_trade("BUY", market, price, amount, reason)

    print(
        f"🟢 خرید آزمایشی {market} | "
        f"قیمت: {price:.2f} | "
        f"ارزش: {amount_value:.0f} تومان"
    )


def sell(market, price, reason):
    position = state["positions"].get(market)

    if not position:
        return

    amount = position["amount"]
    value = amount * price

    profit = value - (amount * position["entry"])

    state["cash"] += value

    del state["positions"][market]

    log_trade("SELL", market, price, amount, reason)

    print(
        f"🔴 فروش آزمایشی {market} | "
        f"سود/زیان: {profit:.0f} تومان | "
        f"دلیل: {reason}"
    )


def manage_positions(prices, signals):
    for market in list(state["positions"].keys()):
        position = state["positions"][market]
        price = prices.get(market)

        if price is None:
            continue

        position["highest"] = max(
            position["highest"], price
        )

        trailing_stop = (
            position["highest"]
            * (1 - TRAILING_STOP_PERCENT)
        )

        effective_stop = max(
            position["stop"],
            trailing_stop
        )

        if price <= effective_stop:
            sell(market, price, "حد ضرر یا توقف متحرک")

        elif price >= position["target"]:
            sell(market, price, "حد سود")

        elif signals.get(market) == "فروش":
            sell(market, price, "سیگنال خروج")


def run_cycle():
    prices = {}
    signals = {}

    print("\n" + "=" * 50)
    print("بررسی بازار:", now())
    print("=" * 50)

    for market in MARKETS:
        try:
            result = market_analysis(market)

            price = result["price"]
            signal = result["signal"]
            regime = result["regime"]

            prices[market] = price
            signals[market] = signal

            print(
                f"{market} | "
                f"قیمت: {price:.2f} | "
                f"وضعیت: {regime} | "
                f"سیگنال: {signal} | "
                f"RSI5: {result['rsi5']}"
            )

            log_market(market, price, signal, regime)

        except Exception as error:
            print(f"خطا در بررسی {market}: {error}")

    manage_positions(prices, signals)

    equity = total_equity(prices)

    for market in MARKETS:
        if signals.get(market) == "خرید":
            buy(
                market,
                prices[market],
                equity,
                "استراتژی تطبیقی چندبازه‌ای"
            )

    save_state()

    print("-" * 50)
    print(f"موجودی نقدی: {state['cash']:.0f} تومان")
    print(f"ارزش کل تقریبی: {equity:.0f} تومان")
    print(f"تعداد موقعیت باز: {len(state['positions'])}")
    print("حالت ربات: آزمایشی، بدون معامله واقعی")


state = load_state()

print("=" * 50)
print("ربات تطبیقی چندارزی نوبیتکس")
print("نسخه ارتقایافته - PAPER TRADING ONLY")
print("هیچ سفارش واقعی ثبت نمی‌شود.")
print("=" * 50)

while True:
    try:
        run_cycle()
        time.sleep(POLL_SECONDS)

    except KeyboardInterrupt:
        save_state()
        print("\nربات متوقف شد. وضعیت ذخیره شد.")
        break

    except Exception as error:
        print("خطای عمومی:", error)
        save_state()
        time.sleep(POLL_SECONDS)
