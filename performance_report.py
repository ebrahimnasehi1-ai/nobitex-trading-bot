#!/usr/bin/env python3
"""Evaluate paper-trading results from trades_test.csv. No exchange orders."""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path
from datetime import datetime
from typing import Any

DEFAULT_TRADES = Path("trades_test.csv")
DEFAULT_REPORT = Path("performance_report.json")

def norm(value: str) -> str:
    return "".join(ch for ch in value.lower().strip() if ch.isalnum())

def first(row: dict[str, Any], names: tuple[str, ...]) -> Any:
    indexed = {norm(str(k)): v for k, v in row.items()}
    for name in names:
        value = indexed.get(norm(name))
        if value is not None and str(value).strip():
            return value
    return None

def number(value: Any) -> float | None:
    try:
        n = float(str(value).replace(",", "").replace("%", "").strip())
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None

def read_trades(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        raise FileNotFoundError(f"فایل معاملات پیدا نشد: {path}")
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return [r for r in csv.DictReader(f) if r]

def evaluate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    pnl_names = ("pnl", "profit", "profit_loss", "net_pnl", "realized_pnl", "سود", "سودزیان")
    pct_names = ("pnl_percent", "profit_percent", "return_percent", "pnl_pct", "درصدسود")
    entry_names = ("buy_price", "entry_price", "open_price", "price_buy")
    exit_names = ("sell_price", "exit_price", "close_price", "price_sell")
    qty_names = ("quantity", "qty", "amount", "volume")
    fee_names = ("fee", "fees", "commission", "کارمزد")

    pnls, returns = [], []
    wins = losses = breakeven = derived = 0
    fee_sum = 0.0
    for row in rows:
        pnl = number(first(row, pnl_names))
        if pnl is None:
            entry, exit_price, qty = (
                number(first(row, entry_names)),
                number(first(row, exit_names)),
                number(first(row, qty_names)),
            )
            if entry is not None and exit_price is not None and qty is not None:
                pnl = (exit_price - entry) * qty
                derived += 1
        if pnl is not None:
            pnls.append(pnl)
            if pnl > 0: wins += 1
            elif pnl < 0: losses += 1
            else: breakeven += 1
        ret = number(first(row, pct_names))
        if ret is not None:
            returns.append(ret)
        fee = number(first(row, fee_names))
        if fee is not None:
            fee_sum += fee

    n = len(pnls)
    gp = sum(x for x in pnls if x > 0)
    gl = abs(sum(x for x in pnls if x < 0))
    pf = gp / gl if gl else (None if gp == 0 else "infinity")
    cumulative = peak = max_dd = 0.0
    for pnl in pnls:
        cumulative += pnl
        peak = max(peak, cumulative)
        if peak > 0:
            max_dd = max(max_dd, (peak - cumulative) / peak * 100)

    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "mode": "paper_only",
        "rows_in_csv": len(rows),
        "trades_with_pnl": n,
        "unmeasurable_rows": len(rows) - n,
        "derived_pnl_rows": derived,
        "wins": wins, "losses": losses, "breakeven": breakeven,
        "win_rate_percent": round(wins / n * 100, 2) if n else None,
        "net_pnl_sum": round(sum(pnls), 8) if n else None,
        "gross_profit": round(gp, 8),
        "gross_loss_abs": round(gl, 8),
        "profit_factor": round(pf, 4) if isinstance(pf, float) else pf,
        "max_drawdown_percent_of_running_pnl_peak": round(max_dd, 2),
        "average_pnl_per_trade": round(sum(pnls) / n, 8) if n else None,
        "average_return_percent_if_logged": round(sum(returns) / len(returns), 4) if returns else None,
        "fees_sum_if_logged": round(fee_sum, 8),
        "warning": "افت سرمایه بر مبنای سود تجمعی محاسبه شده، نه ارزش کامل حساب. کارمزد فقط در صورت ثبت در CSV لحاظ می‌شود."
    }

def main() -> int:
    trades_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_TRADES
    report_path = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_REPORT
    try:
        rows = read_trades(trades_path)
    except (OSError, csv.Error) as exc:
        print(f"خطا در خواندن فایل: {exc}")
        return 1
    if not rows:
        print("هنوز معامله‌ای ثبت نشده است؛ بعد از اجرای حالت آزمایشی دوباره گزارش بگیر.")
        return 0
    report = evaluate(rows)
    print("\n=== گزارش عملکرد ربات | فقط آزمایشی ===")
    labels = {
        "rows_in_csv": "ردیف‌های فایل",
        "trades_with_pnl": "معاملات قابل ارزیابی",
        "unmeasurable_rows": "ردیف‌های بدون سود/زیان قابل محاسبه",
        "wins": "معاملات سودده", "losses": "معاملات زیان‌ده",
        "breakeven": "سر به سر", "win_rate_percent": "درصد موفقیت",
        "net_pnl_sum": "سود/زیان خالص ثبت‌شده", "gross_profit": "مجموع سودها",
        "gross_loss_abs": "مجموع زیان‌ها (قدر مطلق)", "profit_factor": "ضریب سود",
        "max_drawdown_percent_of_running_pnl_peak": "افت سرمایه بر مبنای سود تجمعی",
        "average_pnl_per_trade": "میانگین سود/زیان هر معامله",
        "average_return_percent_if_logged": "میانگین درصد بازده ثبت‌شده",
        "fees_sum_if_logged": "مجموع کارمزد ثبت‌شده",
    }
    for key, label in labels.items():
        val = report.get(key)
        print(f"{label}: {val if val is not None else 'اطلاعات کافی نیست'}")
    print("\nتذکر: این گزارش تضمین سود یا آمادگی معامله واقعی نیست.")
    try:
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"گزارش JSON ذخیره شد: {report_path}")
    except OSError as exc:
        print(f"ذخیره گزارش ناموفق بود: {exc}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
