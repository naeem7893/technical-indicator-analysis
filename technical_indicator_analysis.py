# Technical Indicator Analysis
#
# Reads daily open, high, low and close prices of any number of stocks, calculates technical indicators from the
# price history, draws one chart for every indicator, and states for every stock whether the indicators point to
# a buy, a sell or no clear signal.
#
# Pipeline:
#   Prices -> Indicator values -> Indicator states -> Buy / sell events -> Charts -> Summary table
#
# Indicators: SMA, EMA, MACD, RSI, Bollinger Bands, Stochastic Oscillator, ATR.
# A new indicator can be added without changing the rest of the code (see Step 6).


# %%
# Step 1: Required Libraries

import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# pandas and numpy hold the data and do the arithmetic. matplotlib draws the charts; the Agg backend writes the
# charts to image files without opening a window, which is what is needed when many charts are produced.


# %%
# Step 2: Settings

DATA_FILE = None            # None = ask for the file when the code runs, or give a path such as r"C:\data\prices.xlsx"
STOCKS = None               # None = ask when the code runs, "all", or a list such as ["OGDC", "HBL"]
CHART_DAYS = 250            # number of most recent trading days shown in every chart
DAY_FIRST = False           # True if the dates in your file are written day first (dd/mm/yyyy)
VERDICT_POINTS = 3          # the overall verdict is BUY at +3 points or more, SELL at -3 points or less

ENABLED_INDICATORS = ["SMA", "EMA", "MACD", "RSI", "BOLLINGER", "STOCHASTIC", "ATR"]

PARAMS = {
    "SMA":        {"fast": 20, "slow": 50},
    "EMA":        {"fast": 20, "slow": 50},
    "MACD":       {"fast": 12, "slow": 26, "signal": 9},
    "RSI":        {"period": 14, "low": 30, "high": 70},
    "BOLLINGER":  {"period": 20, "width": 2},
    "STOCHASTIC": {"period": 14, "smooth": 3, "low": 20, "high": 80},
    "ATR":        {"period": 14, "stop_multiple": 2},
}

try:
    HERE = Path(__file__).resolve().parent
except NameError:                   # when the cells are run in an interactive window
    HERE = Path.cwd()
OUTPUT_DIR = HERE / "outputs"

# Every value that may be changed is collected here. ENABLED_INDICATORS decides which indicators are calculated and
# drawn. The periods of each indicator are kept in PARAMS, so a different setting, for example a 14-day RSI replaced
# by a 21-day RSI, needs only one number to be changed. The verdict adds one point for every indicator that points to a
# buy and subtracts one point for every indicator that points to a sell.


# %%
# Step 3: Choose and Read the Data File

DATE_NAMES = ["date", "datetime", "timestamp", "trading date"]
STOCK_NAMES = ["ticker", "symbol", "company", "name", "stock", "code", "scrip"]
SECTOR_NAMES = ["sector", "industry", "group"]
PRICE_NAMES = {
    "open": ["open", "open price", "opening price"],
    "high": ["high", "high price", "day high"],
    "low": ["low", "low price", "day low"],
    "close": ["close", "close price", "closing price", "adj close", "last"],
}


def ask_for_file():
    """Open a file window; if that is not possible, ask for the path in the terminal."""
    path = ""
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askopenfilename(title="Select your stock price file (CSV or Excel)",
                                          filetypes=[("Price files", "*.csv *.xlsx *.xls")])
        root.destroy()
    except Exception:
        pass
    if not path:
        path = input("Paste the full path of your price file (.csv or .xlsx): ")
    return Path(path.strip().strip('"').strip("'"))


def find_column(table, names):
    """Return the table column that matches the first of names (capital letters are ignored)."""
    real_names = {str(column).lower(): column for column in table.columns}
    for name in names:
        if name in real_names:
            return real_names[name]
    return None


def tidy_table(table, label):
    """Turn one table into the columns date, stock, open, high, low, close (and sector when it exists).

    Two layouts are understood:
      1. long table: one row per stock per date, with a stock column
      2. one stock only: no stock column (the stock is named after the sheet or the file)
    """
    table = table.copy()
    table.columns = table.columns.astype(str).str.strip()

    date_col = find_column(table, DATE_NAMES)
    if date_col is None:
        raise ValueError(f"no date column found (columns: {list(table.columns)})")
    price_cols = {key: find_column(table, names) for key, names in PRICE_NAMES.items()}
    missing = [key for key, column in price_cols.items() if column is None]
    if missing:
        raise ValueError(f"missing price column(s): {missing}")

    tidy = pd.DataFrame({"date": table[date_col]})
    stock_col = find_column(table, STOCK_NAMES)
    tidy["stock"] = table[stock_col] if stock_col is not None else label
    for key, column in price_cols.items():
        tidy[key] = table[column]
    sector_col = find_column(table, SECTOR_NAMES)
    if sector_col is not None:
        tidy["sector"] = table[sector_col]
    return tidy


def read_prices(path):
    """Read a CSV or Excel file (every sheet of an Excel file) into one tidy price table."""
    if not path.exists():
        raise FileNotFoundError(f"File not found: {path}")

    if path.suffix.lower() in (".xlsx", ".xls"):
        tables = pd.read_excel(path, sheet_name=None)
    else:
        tables = {path.stem: pd.read_csv(path)}

    parts = []
    for name, table in tables.items():
        try:
            parts.append(tidy_table(table, name))
        except ValueError as error:
            print(f"Skipped '{name}': {error}")
    if not parts:
        raise ValueError("No usable data found. Expected the columns date, ticker, open, high, low and close.")

    prices = pd.concat(parts, ignore_index=True)
    prices["date"] = pd.to_datetime(prices["date"], errors="coerce", dayfirst=DAY_FIRST)
    for key in PRICE_NAMES:
        prices[key] = pd.to_numeric(prices[key].astype(str).str.replace(",", ""), errors="coerce")
    prices["stock"] = prices["stock"].astype(str).str.strip()
    return prices


data_path = Path(DATA_FILE) if DATA_FILE else ask_for_file()
prices = read_prices(data_path)
print(f"File: {data_path.name} | {len(prices):,} rows read")

# The code asks for the price file when it runs, so the same code works for any dataset without editing. CSV and Excel
# files are read, and every sheet of an Excel file is used. The open, high, low and close prices are required, because
# the stochastic oscillator and the average true range use the daily high and low and the candles use all four prices.
# Volume is not needed. If the file has a sector column, the sector is added to the summary table.


# %%
# Step 4: Check the Data

def swap_day_month(dates):
    """Read each date again with day and month exchanged (possible only when the day is 12 or less)."""
    swapped = pd.to_datetime({"year": dates.dt.year, "month": dates.dt.day, "day": dates.dt.month}, errors="coerce")
    return swapped.where(dates.dt.day <= 12, dates)


def fix_swapped_years(prices):
    """Repair years whose dates were stored month-first.

    A year is repaired only when swapping day and month removes almost all of its weekend dates.
    """
    dates = prices["date"].drop_duplicates()
    swapped = swap_day_month(dates)

    fixed_years = []
    for year in sorted(dates.dt.year.unique()):
        this_year = dates.dt.year == year
        weekends_now = int((dates[this_year].dt.dayofweek >= 5).sum())
        weekends_swapped = int((swapped[this_year].dt.dayofweek >= 5).sum())
        if weekends_now >= 3 and weekends_swapped <= 0.2 * weekends_now:
            fixed_years.append(int(year))

    rows = prices["date"].dt.year.isin(fixed_years)
    prices.loc[rows, "date"] = swap_day_month(prices.loc[rows, "date"]).to_numpy()
    return prices, fixed_years


prices = prices.dropna(subset=["date", "open", "high", "low", "close"])
prices = prices[(prices[["open", "high", "low", "close"]] > 0).all(axis=1)]
prices, fixed_years = fix_swapped_years(prices)

rows_before = len(prices)
prices = prices.drop_duplicates(["date", "stock"], keep="last").sort_values(["stock", "date"])

min_days = max(PARAMS["SMA"]["slow"], PARAMS["EMA"]["slow"], PARAMS["MACD"]["slow"] + PARAMS["MACD"]["signal"]) + 10
days_per_stock = prices.groupby("stock")["date"].count()
too_short = days_per_stock[days_per_stock < min_days].index.tolist()
prices = prices[~prices["stock"].isin(too_short)]
if prices.empty:
    raise ValueError(f"No stock has at least {min_days} trading days of data.")

print(f"Stocks: {prices['stock'].nunique()} | dates: {prices['date'].nunique()} "
      f"({prices['date'].min():%d %b %Y} to {prices['date'].max():%d %b %Y})")
print(f"Duplicate rows removed: {rows_before - len(prices)}")
print(f"Stocks skipped (fewer than {min_days} days): {too_short if too_short else 'none'}")
print(f"Years with month-first dates repaired: {fixed_years if fixed_years else 'none'}")

# Before any calculation the data is cleaned. Rows with an unreadable date or price are dropped, prices that are zero
# or negative are removed, and duplicate rows are removed, because one wrong price disturbs every moving average that
# contains it. Dates are checked as well: if a file mixes day-first and month-first dates, prices end up on the wrong
# days. The sign is dates falling on Saturdays and Sundays, so a year is repaired only when swapping day and month
# removes almost all of them. A stock with too few days is skipped, since the slowest indicator needs a minimum history.


# %%
# Step 5: Mathematical Building Blocks

# Simple moving average of the last n values:      SMA(t) = (x(t) + x(t-1) + ... + x(t-n+1)) / n
# Exponential moving average with a = 2 / (n + 1): EMA(t) = a x(t) + (1 - a) EMA(t-1),  started with the SMA of the first n values
# Wilder average with a = 1 / n:                   W(t)   = a x(t) + (1 - a) W(t-1),    started with the SMA of the first n values

def sma(values, n):
    return values.rolling(n).mean()


def recursive_average(values, n, alpha):
    """Average that starts with the mean of the first n values and then updates as new = alpha x + (1 - alpha) old."""
    data = values.to_numpy(dtype=float)
    result = np.full(len(data), np.nan)
    valid = np.flatnonzero(~np.isnan(data))
    if len(valid) >= n:
        start = valid[0] + n - 1
        result[start] = data[valid[0]:start + 1].mean()
        for t in range(start + 1, len(data)):
            result[t] = alpha * data[t] + (1 - alpha) * result[t - 1]
    return pd.Series(result, index=values.index)


def ema(values, n):
    return recursive_average(values, n, 2 / (n + 1))


def wilder(values, n):
    return recursive_average(values, n, 1 / n)


# These three functions are the only arithmetic that all indicators share. Every indicator below is built from them,
# from the rolling minimum and maximum, or from the rolling standard deviation, so the mathematics stays simple and
# can be checked by hand.


# %%
# Step 6: Indicator Definitions

# Every indicator is described by four things:
#   calculate : adds the indicator columns to the price table
#   state     : +1 where the indicator points to a buy, -1 for a sell, 0 for no signal, NaN while there is no value yet
#   plot      : draws the indicator on the chart
#   value     : short text with the latest reading, used in the summary table
#
# To add a new indicator, write these four functions, add one entry to INDICATORS and one entry to PARAMS, and put the
# name in ENABLED_INDICATORS. Nothing else in the code has to change.


def sign_state(index, up, down, valid):
    """Build a state series: +1 where up is true, -1 where down is true, 0 otherwise, NaN where valid is false."""
    state = pd.Series(0.0, index=index)
    state[up] = 1.0
    state[down] = -1.0
    state[~valid] = np.nan
    return state


# ----- Simple moving average -----

def calc_sma(d, p):
    return pd.DataFrame({f"SMA_{p['fast']}": sma(d["close"], p["fast"]),
                         f"SMA_{p['slow']}": sma(d["close"], p["slow"])})


def state_sma(d, p):
    fast, slow = d[f"SMA_{p['fast']}"], d[f"SMA_{p['slow']}"]
    return sign_state(d.index, fast > slow, fast < slow, fast.notna() & slow.notna())


def plot_sma(ax_price, ax_ind, d, x, p):
    ax_price.plot(x, d[f"SMA_{p['fast']}"], color="#1f77b4", lw=1.4, label=f"SMA {p['fast']}")
    ax_price.plot(x, d[f"SMA_{p['slow']}"], color="#ff7f0e", lw=1.4, label=f"SMA {p['slow']}")


def value_sma(row, p):
    return "{:.2f} / {:.2f}".format(row["SMA_%d" % p["fast"]], row["SMA_%d" % p["slow"]])


# ----- Exponential moving average -----

def calc_ema(d, p):
    return pd.DataFrame({f"EMA_{p['fast']}": ema(d["close"], p["fast"]),
                         f"EMA_{p['slow']}": ema(d["close"], p["slow"])})


def state_ema(d, p):
    fast, slow = d[f"EMA_{p['fast']}"], d[f"EMA_{p['slow']}"]
    return sign_state(d.index, fast > slow, fast < slow, fast.notna() & slow.notna())


def plot_ema(ax_price, ax_ind, d, x, p):
    ax_price.plot(x, d[f"EMA_{p['fast']}"], color="#1f77b4", lw=1.4, label=f"EMA {p['fast']}")
    ax_price.plot(x, d[f"EMA_{p['slow']}"], color="#ff7f0e", lw=1.4, label=f"EMA {p['slow']}")


def value_ema(row, p):
    return "{:.2f} / {:.2f}".format(row["EMA_%d" % p["fast"]], row["EMA_%d" % p["slow"]])


# ----- MACD: moving average convergence divergence -----
# MACD = EMA(fast) - EMA(slow),  Signal = EMA(MACD, signal period),  Histogram = MACD - Signal

def calc_macd(d, p):
    macd = ema(d["close"], p["fast"]) - ema(d["close"], p["slow"])
    signal = ema(macd, p["signal"])
    return pd.DataFrame({"MACD": macd, "MACD_signal": signal, "MACD_hist": macd - signal})


def state_macd(d, p):
    hist = d["MACD_hist"]
    return sign_state(d.index, hist > 0, hist < 0, hist.notna())


def plot_macd(ax_price, ax_ind, d, x, p):
    colors = np.where(d["MACD_hist"] >= 0, "#2ca02c", "#d62728")
    ax_ind.bar(x, d["MACD_hist"], color=colors, width=0.8, label="Histogram")
    ax_ind.plot(x, d["MACD"], color="#1f77b4", lw=1.3, label="MACD line")
    ax_ind.plot(x, d["MACD_signal"], color="#ff7f0e", lw=1.3, label="Signal line")
    ax_ind.axhline(0, color="grey", lw=0.8)
    ax_ind.set_ylabel("MACD")


def value_macd(row, p):
    return f"{row['MACD']:+.3f} (hist {row['MACD_hist']:+.3f})"


# ----- RSI: relative strength index -----
# RS = average gain / average loss over the period,  RSI = 100 - 100 / (1 + RS)

def calc_rsi(d, p):
    change = d["close"].diff()
    average_gain = wilder(change.clip(lower=0), p["period"])
    average_loss = wilder((-change).clip(lower=0), p["period"])
    return pd.DataFrame({"RSI": 100 - 100 / (1 + average_gain / average_loss)})


def state_rsi(d, p):
    rsi = d["RSI"]
    return sign_state(d.index, rsi < p["low"], rsi > p["high"], rsi.notna())


def plot_rsi(ax_price, ax_ind, d, x, p):
    ax_ind.plot(x, d["RSI"], color="#7f3fbf", lw=1.4, label="RSI")
    ax_ind.axhline(p["high"], color="#d62728", ls="--", lw=1, label=f"Overbought ({p['high']})")
    ax_ind.axhline(p["low"], color="#2ca02c", ls="--", lw=1, label=f"Oversold ({p['low']})")
    ax_ind.fill_between(x, p["high"], 100, color="#d62728", alpha=0.08)
    ax_ind.fill_between(x, 0, p["low"], color="#2ca02c", alpha=0.08)
    ax_ind.set_ylim(0, 100)
    ax_ind.set_ylabel("RSI")


def value_rsi(row, p):
    return f"{row['RSI']:.1f}"


# ----- Bollinger Bands -----
# Middle = SMA(n),  Upper = Middle + k s,  Lower = Middle - k s,  where s is the standard deviation of the last n closes

def calc_bollinger(d, p):
    middle = sma(d["close"], p["period"])
    spread = d["close"].rolling(p["period"]).std(ddof=0)
    return pd.DataFrame({"BB_middle": middle, "BB_upper": middle + p["width"] * spread,
                         "BB_lower": middle - p["width"] * spread})


def state_bollinger(d, p):
    return sign_state(d.index, d["close"] < d["BB_lower"], d["close"] > d["BB_upper"], d["BB_middle"].notna())


def plot_bollinger(ax_price, ax_ind, d, x, p):
    ax_price.plot(x, d["BB_middle"], color="#ff7f0e", lw=1.2, label=f"Middle band (SMA {p['period']})")
    ax_price.plot(x, d["BB_upper"], color="#1f77b4", lw=1, label="Upper band")
    ax_price.plot(x, d["BB_lower"], color="#1f77b4", lw=1, label="Lower band")
    ax_price.fill_between(x, d["BB_lower"], d["BB_upper"], color="#1f77b4", alpha=0.08)


def value_bollinger(row, p):
    position = (row["close"] - row["BB_lower"]) / (row["BB_upper"] - row["BB_lower"])
    return f"{position * 100:.0f}% of band"


# ----- Stochastic oscillator -----
# %K = (Close - lowest low) / (highest high - lowest low) x 100 over the period,  %D = SMA of %K

def calc_stochastic(d, p):
    lowest = d["low"].rolling(p["period"]).min()
    highest = d["high"].rolling(p["period"]).max()
    k = (d["close"] - lowest) / (highest - lowest) * 100
    return pd.DataFrame({"STOCH_K": k, "STOCH_D": sma(k, p["smooth"])})


def state_stochastic(d, p):
    k = d["STOCH_K"]
    return sign_state(d.index, k < p["low"], k > p["high"], k.notna())


def plot_stochastic(ax_price, ax_ind, d, x, p):
    ax_ind.plot(x, d["STOCH_K"], color="#1f77b4", lw=1.3, label="%K")
    ax_ind.plot(x, d["STOCH_D"], color="#ff7f0e", lw=1.3, label="%D")
    ax_ind.axhline(p["high"], color="#d62728", ls="--", lw=1, label=f"Overbought ({p['high']})")
    ax_ind.axhline(p["low"], color="#2ca02c", ls="--", lw=1, label=f"Oversold ({p['low']})")
    ax_ind.fill_between(x, p["high"], 100, color="#d62728", alpha=0.08)
    ax_ind.fill_between(x, 0, p["low"], color="#2ca02c", alpha=0.08)
    ax_ind.set_ylim(0, 100)
    ax_ind.set_ylabel("Stochastic")


def value_stochastic(row, p):
    return f"K {row['STOCH_K']:.0f} / D {row['STOCH_D']:.0f}"


# ----- ATR: average true range -----
# True range = max(High - Low, |High - previous Close|, |Low - previous Close|),  ATR = Wilder average of the true range
# ATR does not give a direction. It measures the usual daily movement and is used to place a stop-loss level.

def calc_atr(d, p):
    previous_close = d["close"].shift(1)
    true_range = pd.concat([d["high"] - d["low"], (d["high"] - previous_close).abs(),
                            (d["low"] - previous_close).abs()], axis=1).max(axis=1)
    atr = wilder(true_range, p["period"])
    return pd.DataFrame({"ATR": atr, "ATR_stop": d["close"] - p["stop_multiple"] * atr})


def plot_atr(ax_price, ax_ind, d, x, p):
    ax_price.plot(x, d["ATR_stop"], color="#d62728", lw=1.2, ls="--",
                  label=f"Stop-loss level (Close - {p['stop_multiple']} x ATR)")
    ax_ind.plot(x, d["ATR"], color="#8c564b", lw=1.4, label="ATR")
    ax_ind.set_ylabel("ATR")


def value_atr(row, p):
    return f"{row['ATR']:.2f} ({row['ATR'] / row['close'] * 100:.1f}% of price)"


INDICATORS = {
    "SMA":        {"title": lambda p: f"Simple Moving Averages ({p['fast']}, {p['slow']})",
                   "calculate": calc_sma, "state": state_sma, "plot": plot_sma, "value": value_sma, "panels": 1},
    "EMA":        {"title": lambda p: f"Exponential Moving Averages ({p['fast']}, {p['slow']})",
                   "calculate": calc_ema, "state": state_ema, "plot": plot_ema, "value": value_ema, "panels": 1},
    "MACD":       {"title": lambda p: f"MACD ({p['fast']}, {p['slow']}, {p['signal']})",
                   "calculate": calc_macd, "state": state_macd, "plot": plot_macd, "value": value_macd, "panels": 2},
    "RSI":        {"title": lambda p: f"Relative Strength Index ({p['period']})",
                   "calculate": calc_rsi, "state": state_rsi, "plot": plot_rsi, "value": value_rsi, "panels": 2},
    "BOLLINGER":  {"title": lambda p: f"Bollinger Bands ({p['period']}, {p['width']})",
                   "calculate": calc_bollinger, "state": state_bollinger, "plot": plot_bollinger,
                   "value": value_bollinger, "panels": 1},
    "STOCHASTIC": {"title": lambda p: f"Stochastic Oscillator ({p['period']}, {p['smooth']})",
                   "calculate": calc_stochastic, "state": state_stochastic, "plot": plot_stochastic,
                   "value": value_stochastic, "panels": 2},
    "ATR":        {"title": lambda p: f"Average True Range ({p['period']})",
                   "calculate": calc_atr, "state": None, "plot": plot_atr, "value": value_atr, "panels": 2},
}

# The buy and sell conditions are written in the state functions:
#   SMA, EMA : fast average above the slow average = buy (uptrend), below = sell (downtrend)
#   MACD     : MACD line above the signal line (positive histogram) = buy, below = sell
#   RSI      : below 30 (oversold) = buy, above 70 (overbought) = sell
#   Bollinger: close below the lower band = buy, above the upper band = sell
#   Stochastic: %K below 20 = buy, above 80 = sell
# Each of them stays at 0 when none of its conditions is met. ATR has no state; it supplies the stop-loss level.


# %%
# Step 7: Calculate the Indicators for Every Stock

unknown = [name for name in ENABLED_INDICATORS if name not in INDICATORS]
if unknown:
    raise ValueError(f"Unknown indicator(s) in ENABLED_INDICATORS: {unknown}")
directional = [name for name in ENABLED_INDICATORS if INDICATORS[name]["state"] is not None]

tables = {}
for stock, table in prices.groupby("stock"):
    table = table.reset_index(drop=True)
    for name in ENABLED_INDICATORS:
        spec = INDICATORS[name]
        table = table.join(spec["calculate"](table, PARAMS[name]))
        if spec["state"] is not None:
            table[f"STATE_{name}"] = spec["state"](table, PARAMS[name])
    tables[stock] = table

print(f"Indicators calculated for {len(tables)} stock(s): {', '.join(ENABLED_INDICATORS)}")

# The indicators are calculated for each stock separately. A moving average over 20 days must contain 20 days of the
# same stock; if all stocks were stacked into one long table, the average at the start of a stock would silently include
# the end of the previous one.


# %%
# Step 8: Buy and Sell Signals

def signal_events(state):
    """Days on which an indicator changes to a buy (+1) or a sell (-1) state."""
    previous = state.shift(1)
    changed = state.notna() & previous.notna() & (state != previous) & (state != 0)
    return state[changed]


def point_label(value):
    return {1.0: "BUY", -1.0: "SELL", 0.0: "NEUTRAL"}.get(value, "n/a")


event_rows, summary_rows = [], []
for stock, table in tables.items():
    for name in directional:
        events = signal_events(table[f"STATE_{name}"])
        for index, value in events.items():
            event_rows.append({"date": table.loc[index, "date"], "stock": stock, "indicator": name,
                               "signal": point_label(value), "close": table.loc[index, "close"]})

    last = table.iloc[-1]
    row = {"stock": stock}
    if "sector" in table.columns:
        row["sector"] = last["sector"]
    row["date"] = last["date"].date()
    row["close"] = last["close"]
    points = 0
    for name in directional:
        state = last[f"STATE_{name}"]
        row[name] = point_label(state)
        points += 0 if np.isnan(state) else int(state)
    row["points"] = points
    row["verdict"] = "BUY" if points >= VERDICT_POINTS else "SELL" if points <= -VERDICT_POINTS else "HOLD"
    for name in ENABLED_INDICATORS:
        if INDICATORS[name]["state"] is None or name == "RSI":
            row[f"{name}_value"] = INDICATORS[name]["value"](last, PARAMS[name])
    if "ATR" in ENABLED_INDICATORS:
        row["stop_loss"] = round(float(last["ATR_stop"]), 2)
    summary_rows.append(row)

summary = pd.DataFrame(summary_rows)
events_table = pd.DataFrame(event_rows)

OUTPUT_DIR.mkdir(exist_ok=True)
summary.to_csv(OUTPUT_DIR / "signals_summary.csv", index=False)
events_table.to_csv(OUTPUT_DIR / "signal_events.csv", index=False)

counts = summary["verdict"].value_counts().to_dict()
print(f"\nLatest verdicts: BUY {counts.get('BUY', 0)} | HOLD {counts.get('HOLD', 0)} | SELL {counts.get('SELL', 0)}")
print(f"Saved: {(OUTPUT_DIR / 'signals_summary.csv').relative_to(HERE)} and signal_events.csv")

# Every indicator is turned into a state on every day. A signal event is the day on which the state changes to a buy or a
# sell, for example the day the MACD line crosses above the signal line. The summary table shows, for each stock, the state
# of every indicator on the last day, the points (a buy counts +1, a sell counts -1), and the overall verdict. The events
# table lists every past signal with its date and closing price, so the history of each indicator can be inspected.


# %%
# Step 9: Choose the Stocks to Draw

def ask_for_stocks(available):
    answer = input(f"\n{len(available)} stocks are available. Which stocks should be drawn?\n"
                   "Type the names separated by commas (for example OGDC, HBL), or press Enter for all: ").strip()
    return "all" if answer == "" else [name.strip() for name in answer.split(",") if name.strip()]


wanted = STOCKS if STOCKS is not None else ask_for_stocks(sorted(tables))
if isinstance(wanted, str) and wanted.lower() == "all":
    chart_stocks = sorted(tables)
else:
    lookup = {stock.lower(): stock for stock in tables}
    chart_stocks = [lookup[name.lower()] for name in wanted if name.lower() in lookup]
    not_found = [name for name in wanted if name.lower() not in lookup]
    if not_found:
        print(f"Not found in the file: {not_found}")
if not chart_stocks:
    raise ValueError("No stock to draw. Check the names.")
print(f"Charts will be drawn for {len(chart_stocks)} stock(s).")

# Calculations are done for every stock, but charts are drawn only for the chosen stocks, because each stock needs one
# chart per indicator and a full market would produce hundreds of images.


# %%
# Step 10: Draw One Chart for Every Indicator

def draw_candles(ax, d, x):
    """Candlestick chart: green when the close is above the open, red otherwise."""
    up = d["close"] >= d["open"]
    colors = np.where(up, "#2ca02c", "#d62728")
    ax.vlines(x, d["low"], d["high"], color=colors, lw=0.9)
    body_height = (d["close"] - d["open"]).abs().clip(lower=d["close"].max() * 0.0005)
    ax.bar(x, body_height, bottom=np.minimum(d["open"], d["close"]), color=colors, width=0.7)


def draw_chart(stock, table, name):
    spec, p = INDICATORS[name], PARAMS[name]
    d = table.tail(CHART_DAYS).reset_index(drop=True)
    x = np.arange(len(d))
    two_panels = spec["panels"] == 2

    if two_panels:
        fig, axes = plt.subplots(2, 1, figsize=(13, 8), sharex=True, gridspec_kw={"height_ratios": [3, 1.4]})
        ax_price, ax_ind = axes
    else:
        fig, ax_price = plt.subplots(figsize=(13, 6.5))
        ax_ind = None

    draw_candles(ax_price, d, x)
    spec["plot"](ax_price, ax_ind, d, x, p)

    if spec["state"] is not None:
        events = signal_events(d[f"STATE_{name}"])
        buys = events[events > 0].index
        sells = events[events < 0].index
        ax_price.scatter(buys, d.loc[buys, "low"] * 0.985, marker="^", s=90, color="#2ca02c", zorder=5, label="Buy signal")
        ax_price.scatter(sells, d.loc[sells, "high"] * 1.015, marker="v", s=90, color="#d62728", zorder=5, label="Sell signal")

    ax_price.set_title(f"{stock} | {spec['title'](p)}")
    ax_price.set_ylabel("Price")
    ax_price.grid(alpha=0.25)
    ax_price.legend(loc="upper left", fontsize=8, ncol=3)
    last_axis = ax_ind if two_panels else ax_price
    if two_panels:
        ax_ind.grid(alpha=0.25)
        ax_ind.legend(loc="upper left", fontsize=8, ncol=4)

    positions = np.linspace(0, len(d) - 1, 8, dtype=int)
    last_axis.set_xticks(positions)
    last_axis.set_xticklabels(d.loc[positions, "date"].dt.strftime("%d %b %y"))
    ax_price.set_xlim(-1, len(d))

    folder = OUTPUT_DIR / "charts" / stock
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{stock}_{name}.png"
    fig.tight_layout()
    fig.savefig(path, dpi=110)
    plt.close(fig)
    return path


chart_paths = {}
for number, stock in enumerate(chart_stocks, start=1):
    for name in ENABLED_INDICATORS:
        chart_paths[(stock, name)] = draw_chart(stock, tables[stock], name)
    print(f"Charts drawn: {number}/{len(chart_stocks)} ({stock})")
print(f"Saved in: {(OUTPUT_DIR / 'charts').relative_to(HERE)}/<stock>/")

# Each indicator has its own chart, drawn like a market chart: candles for the price and, where the indicator has its own
# scale (MACD, RSI, stochastic, ATR), a second panel below. The MACD panel shows the MACD line, the signal line and the
# histogram. Green triangles mark the days an indicator turned to a buy and red triangles the days it turned to a sell.
# Only the last CHART_DAYS trading days are drawn so that the candles stay readable.


# %%
# Step 11: Latest Results for GitHub

latest_folder = OUTPUT_DIR / "latest"
latest_folder.mkdir(exist_ok=True)
for old_file in latest_folder.glob("*.png"):
    old_file.unlink()

first_stock = chart_stocks[0]
for name in ("MACD", "RSI", "BOLLINGER"):
    if (first_stock, name) in chart_paths:
        shutil.copy(chart_paths[(first_stock, name)], latest_folder / f"{name.lower()}_latest.png")

print(f"\nAll done. Everything is in: {OUTPUT_DIR}")
print(summary[["stock", "close", "points", "verdict"] + (["stop_loss"] if "stop_loss" in summary.columns else [])]
      .head(15).to_string(index=False))

# Three charts of the first drawn stock are copied to outputs/latest/ with fixed names. The README shows these files, and
# Git keeps this small folder (the rest of outputs/ is ignored), so a normal commit and push updates the pictures on GitHub.
# The indicators describe past prices only. They are not a promise about future prices.
