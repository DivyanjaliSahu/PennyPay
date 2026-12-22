import pandas as pd
import yfinance as yf


def get_usd_to_inr_rate():
    """Fetches the live USD to INR exchange rate (falls back to 84.0 if unavailable)."""
    try:
        fx = yf.Ticker("USDINR=X")
        hist = fx.history(period="1d")
        if not hist.empty:
            return float(hist["Close"].iloc[-1])
    except Exception:
        pass
    return 84.0


def analyze_portfolio(df: pd.DataFrame):
    """Calculates live portfolio value, profit/loss, and allocation in INR."""
    usd_to_inr = get_usd_to_inr_rate()
    rows = []

    for _, row in df.iterrows():
        ticker = str(row["Ticker"]).strip().upper()
        shares = float(row["Shares"])
        buy_price = float(row["Buy_Price"])

        # Assume non-.NS / non-.BO tickers are USD (e.g., AAPL, NVDA)
        is_indian = ticker.endswith(".NS") or ticker.endswith(".BO")

        try:
            stock = yf.Ticker(ticker)
            hist = stock.history(period="1d")
            if hist.empty:
                continue  # Skip invalid/misspelled tickers instead of crashing
            live_price = float(hist["Close"].iloc[-1])
        except Exception:
            continue

        # Convert USD stocks to INR so everything adds up in one currency
        if not is_indian:
            live_price_inr = live_price * usd_to_inr
            buy_price_inr = buy_price * usd_to_inr
        else:
            live_price_inr = live_price
            buy_price_inr = buy_price

        current_val = shares * live_price_inr
        invested_val = shares * buy_price_inr
        pl = current_val - invested_val

        rows.append({
            "Ticker": ticker,
            "Shares": shares,
            "Buy Price (₹)": round(buy_price_inr, 2),
            "Live Price (₹)": round(live_price_inr, 2),
            "Current Value (₹)": round(current_val, 2),
            "P/L (₹)": round(pl, 2),
        })

    if not rows:
        return pd.DataFrame(), 0.0, 0.0

    result_df = pd.DataFrame(rows)
    total_val = result_df["Current Value (₹)"].sum()
    total_pl = result_df["P/L (₹)"].sum()

    result_df["Allocation %"] = (result_df["Current Value (₹)"] / total_val * 100).round(2)

    return result_df, total_val, total_pl