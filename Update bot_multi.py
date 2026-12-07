
import json
import time
import csv
import os
import urllib.request
from datetime import datetime

API = "https://apiv2.nobitex.ir/v3/orderbook/all"

COINS = [
    "BTCIRT", "ETHIRT", "SOLIRT", "XRPIRT", "BNBIRT",
    "DOGEIRT", "ADAIRT", "LINKIRT", "TRXIRT", "LTCIRT"
]

CASH = 10_000_000
BUY_PERCENT = 10
BUY_THRESHOLD = -0.3
SELL_THRESHOLD = 0.3
INTERVAL = 60

history = {coin: [] for coin in COINS}
portfolio = {}
trades = []

def get_prices():
    req = urllib.request.Request(
        API,
        headers={"User-Agent": "NobitexPaperBot/1.0"}
    )
    with urllib.request.urlopen(req, timeout=20) as response:
        data = json.loads(response.read().decode())

    prices = {}
    for coin in COINS:
        item = data.get(coin, {})
        price = item.get("lastTradePrice")
        if price:
            prices[coin] = float(price)
    return prices

def save_trade(action, coin, price, amount):
    trades.append({
        "time": datetime.now().isoformat(),
        "action": action,
        "coin": coin,
        "price": price,
        "amount": amount
    })
    with open("trades_test.csv", "a", newline="") as f:
        writer = csv.DictWriter(
            f, fieldnames=trades[-1].keys()
        )
        if f.tell() == 0:
            writer.writeheader()
        writer.writerow(trades[-1])

def save_state():
    with open("bot_state.json", "w") as f:
        json.dump({
            "cash": CASH,
            "portfolio": portfolio,
            "history": history
        }, f, indent=2)

def run():
    global CASH
    print("ربات چندارزی نوبیتکس")
    print("حالت آزمایشی - بدون معامله واقعی")
    print("سرمایه مجازی:", CASH, "ریال")

    while True:
        try:
            prices = get_prices()
            print("\n", datetime.now().strftime("%H:%M:%S"))

            for coin, price in prices.items():
                history[coin].append(price)
                history[coin] = history[coin][-5:]

                print(coin, "قیمت:", price)

                if len(history[coin]) < 2:
                    continue

                old_price = history[coin][-2]
                change = (price - old_price) / old_price * 100

                if change <= BUY_THRESHOLD and coin not in portfolio:
                    amount = CASH * BUY_PERCENT / 100
                    if amount > 0:
                        portfolio[coin] = {
                            "amount": amount,
                            "buy_price": price
                        }
                        CASH -= amount
                        save_trade("BUY_TEST", coin, price, amount)
                        print("خرید آزمایشی:", coin)

                elif change >= SELL_THRESHOLD and coin in portfolio:
                    position = portfolio.pop(coin)
                    amount = position["amount"]
                    profit = amount * (price / position["buy_price"] - 1)
                    CASH += amount + profit
                    save_trade("SELL_TEST", coin, price, amount)
                    print("فروش آزمایشی:", coin, "سود:", round(profit))

            save_state()
            print("موجودی نقدی:", round(CASH))
            print("تعداد دارایی‌ها:", len(portfolio))
            time.sleep(INTERVAL)

        except KeyboardInterrupt:
            print("\nربات متوقف شد.")
            save_state()
            break
        except Exception as error:
            print("خطا:", error)
            time.sleep(INTERVAL)

if __name__ == "__main__":
    run()
