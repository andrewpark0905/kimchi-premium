import requests
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

UPBIT_BTC_URL = "https://api.upbit.com/v1/candles/minutes/60?market=KRW-BTC&count=200"
UPBIT_USDT_URL = "https://api.upbit.com/v1/candles/minutes/60?market=KRW-USDT&count=200"
BINANCE_BTC_URL = "https://data-api.binance.vision/api/v3/klines?symbol=BTCUSDT&interval=1h&limit=200"

KST = "Asia/Seoul"
def fetch_json(url: str):
    r = requests.get(url, timeout=20)
    r.raise_for_status()
    return r.json()

def upbit_candles_to_df(data, price_col_name: str):
    """
    Upbit 60m candles:
    - candle_date_time_kst: 'YYYY-MM-DDTHH:MM:SS'
    - trade_price: close price
    """
    df = pd.DataFrame(data)

    # KST 시간 파싱 (tz-aware)
    # 예: 2026-01-25T10:00:00
    df["time_kst"] = pd.to_datetime(df["candle_date_time_kst"]).dt.tz_localize(KST)

    df = df.rename(columns={"trade_price": price_col_name})
    df = df[["time_kst", price_col_name]].copy()

    # Upbit는 최신이 먼저인 경우가 많아서 정렬
    df = df.sort_values("time_kst").reset_index(drop=True)

    # 혹시 분/초가 들어오면 1시간 기준으로 맞춤
    df["time_kst"] = df["time_kst"].dt.floor("h")
    df = df.drop_duplicates(subset=["time_kst"], keep="last")

    return df

def binance_klines_to_df(data):
    """
    Binance klines:
    [
      [
        0 open time (ms),
        1 open,
        2 high,
        3 low,
        4 close,
        ...
      ],
      ...
    ]
    """
    cols = ["open_time_ms", "open", "high", "low", "close"]
    rows = []
    for k in data:
        rows.append([k[0], k[1], k[2], k[3], k[4]])
    df = pd.DataFrame(rows, columns=cols)

    df["time_utc"] = pd.to_datetime(df["open_time_ms"], unit="ms", utc=True)
    df["time_kst"] = df["time_utc"].dt.tz_convert(KST).dt.floor("h")
    df["binance_btc_usdt"] = df["close"].astype(float)

    df = df[["time_kst", "binance_btc_usdt"]].copy()
    df = df.sort_values("time_kst").reset_index(drop=True)
    df = df.drop_duplicates(subset=["time_kst"], keep="last")
    return df

def main():
    # 1) fetch
    upbit_btc_raw = fetch_json(UPBIT_BTC_URL)
    upbit_usdt_raw = fetch_json(UPBIT_USDT_URL)
    binance_raw = fetch_json(BINANCE_BTC_URL)

    # 2) to df
    upbit_btc = upbit_candles_to_df(upbit_btc_raw, "upbit_btc_krw")
    upbit_usdt = upbit_candles_to_df(upbit_usdt_raw, "upbit_usdt_krw")
    binance_btc = binance_klines_to_df(binance_raw)

    # 3) merge on time
    df = upbit_btc.merge(upbit_usdt, on="time_kst", how="inner").merge(binance_btc, on="time_kst", how="inner")

    # 4) compute kimchi premium
    df["binance_btc_krw"] = df["binance_btc_usdt"] * df["upbit_usdt_krw"]
    df["kimchi_premium_pct"] = (df["upbit_btc_krw"] / df["binance_btc_krw"] - 1.0) * 100.0

    # 5) last 1 week (168 hours) – 데이터가 200개라도 168개만 사용
    df = df.sort_values("time_kst").reset_index(drop=True)
    df_last_week = df.tail(168).copy()

    # 6) save csv
    df_last_week.to_csv("kimchi_premium_last_week.csv", index=False)

    # 7) plot
    plt.figure(figsize=(12, 5))
    plt.plot(df_last_week["time_kst"], df_last_week["kimchi_premium_pct"])
    plt.xlabel("Time (KST)")
    plt.ylabel("Kimchi Premium (%)")
    plt.title("BTC Kimchi Premium (Upbit vs Binance) — Last 1 Week")
    plt.xticks(rotation=45)
    plt.tight_layout()
    plt.savefig("kimchi_premium_last_week.png", dpi=150)
    plt.show()

    print("Saved:")
    print("- kimchi_premium_last_week.csv")
    print("- kimchi_premium_last_week.png")

if __name__ == "__main__":
    main()
