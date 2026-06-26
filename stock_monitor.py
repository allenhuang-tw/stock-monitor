#!/usr/bin/env python3
"""Stock MA60 (季線) monitor — run daily via cron / Task Scheduler."""
import os, smtplib
from datetime import date
from email.message import EmailMessage
import yfinance as yf

# ── Config ────────────────────────────────────────────────────────────────────
STOCKS = [
    "2330.TW", "2317.TW", "2454.TW", "0050.TW",   # 台股
    "AAPL", "NVDA", "MSFT", "SPY",                  # 美股
]
MA_PERIOD     = 60    # 季線（約60個交易日）
CONFIRM_DAYS  = 3     # 連續站穩N天才觸發確認通知
DEVIATION_PCT = 5.0   # 乖離率警戒閾值（%）

SMTP_FROM = os.environ["SMTP_FROM"]                        # e.g. you@gmail.com
SMTP_TO   = os.environ["SMTP_TO"]                          # 通知收件人
SMTP_PASS = os.environ["SMTP_PASS"]                        # Gmail App Password
SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
# ─────────────────────────────────────────────────────────────────────────────


def fetch(ticker: str):
    df = yf.Ticker(ticker).history(period="6mo")
    if len(df) < MA_PERIOD + CONFIRM_DAYS + 2:
        return None
    df["ma60"] = df["Close"].rolling(MA_PERIOD).mean()
    return df.dropna()


def check(ticker: str, df) -> list:
    events = []
    c, ma = df["Close"], df["ma60"]
    tc, tm = float(c.iloc[-1]), float(ma.iloc[-1])   # today
    yc, ym = float(c.iloc[-2]), float(ma.iloc[-2])   # yesterday

    if yc <= ym and tc > tm:
        events.append(f"[買進] {ticker} 收盤向上突破季線  收={tc:.2f}  MA60={tm:.2f}")

    if yc >= ym and tc < tm:
        events.append(f"[風險] {ticker} 收盤跌破季線    收={tc:.2f}  MA60={tm:.2f}")

    # ponytail: fire only on the exact Nth consecutive day, not every day after
    above = [float(c.iloc[-i]) > float(ma.iloc[-i]) for i in range(1, CONFIRM_DAYS + 2)]
    if all(above[:CONFIRM_DAYS]) and not above[CONFIRM_DAYS]:
        events.append(f"[確認] {ticker} 連續 {CONFIRM_DAYS} 天站穩季線  今收={tc:.2f}  MA60={tm:.2f}")

    dev = (tc - tm) / tm * 100
    if abs(dev) >= DEVIATION_PCT:
        tag = "偏高" if dev > 0 else "偏低"
        events.append(f"[乖離] {ticker} 乖離季線 {dev:+.1f}%（{tag}）  收={tc:.2f}  MA60={tm:.2f}")

    return events


def send_email(lines: list) -> None:
    msg = EmailMessage()
    msg["Subject"] = f"股票季線通知 {date.today()}"
    msg["From"]    = SMTP_FROM
    msg["To"]      = SMTP_TO
    msg.set_content("\n".join(lines))
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as s:
        s.starttls()
        s.login(SMTP_FROM, SMTP_PASS)
        s.send_message(msg)


def main() -> None:
    alerts = []
    for ticker in STOCKS:
        df = fetch(ticker)
        if df is None:
            print(f"[跳過] {ticker} 資料不足")
            continue
        evts = check(ticker, df)
        for e in evts:
            print(e)
        alerts.extend(evts)

    if alerts:
        send_email(alerts)
        print(f"\n-> 已寄出通知（{len(alerts)} 筆）")
    else:
        print("無事件觸發")


if __name__ == "__main__":
    main()
