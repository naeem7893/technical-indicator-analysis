# Technical Indicator Analysis

Calculates technical indicators from the daily price history of any number of stocks, draws one chart for every indicator, and states for each stock whether the indicators point to a buy, a sell or no clear signal. The code runs on any stock data with open, high, low and close prices and asks for the data file when it starts.

## Results

The pictures below are replaced by the newest run each time the code finishes.

![MACD chart](outputs/latest/macd_latest.png)

![RSI chart](outputs/latest/rsi_latest.png)

![Bollinger Bands chart](outputs/latest/bollinger_latest.png)

## Indicators and signal rules

| Indicator | Calculation | Buy | Sell |
|---|---|---|---|
| SMA (20, 50) | Mean of the last n closing prices | Fast average above slow average | Fast average below slow average |
| EMA (20, 50) | EMA(t) = a x(t) + (1 - a) EMA(t-1), a = 2 / (n + 1) | Fast average above slow average | Fast average below slow average |
| MACD (12, 26, 9) | MACD = EMA(12) - EMA(26); signal = EMA(9) of MACD | MACD line above signal line | MACD line below signal line |
| RSI (14) | RSI = 100 - 100 / (1 + average gain / average loss) | RSI below 30 | RSI above 70 |
| Bollinger Bands (20, 2) | SMA(20) plus and minus 2 standard deviations | Close below lower band | Close above upper band |
| Stochastic (14, 3) | %K = (Close - lowest low) / (highest high - lowest low) x 100; %D = SMA(3) of %K | %K below 20 | %K above 80 |
| ATR (14) | Wilder average of the true range | no direction | no direction |

ATR measures the usual daily movement. It is used to place a stop-loss level at Close - 2 x ATR.

Overall verdict: every indicator that points to a buy adds one point and every indicator that points to a sell subtracts one point. The verdict is BUY at +3 points or more, SELL at -3 points or less, and HOLD in between. The limit is set by VERDICT_POINTS in the settings.

## Setup

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows   (macOS / Linux: source .venv/bin/activate)
pip install -r requirements.txt
```

## Data

A CSV or Excel file with one row per stock per day:

| date | ticker | open | high | low | close |
|---|---|---|---|---|---|

Column names are recognised in several spellings (for example symbol or company instead of ticker). A sector column is optional and, if present, is added to the summary. A file with one stock only, or an Excel file with one sheet per company, also works. Market data is usually licensed, so it is not part of this repository; keep the file outside the repository or in a data folder, which Git ignores.

## How to run (VS Code)

1. Open the repository folder in VS Code.
2. Open technical_indicator_analysis.py and run it (Run Python File).
3. Select the price file in the window that opens.
4. Type the stocks to draw, for example OGDC, HBL, or press Enter for all.

## Output

```
outputs/
    signals_summary.csv       latest state of every indicator, points and verdict for every stock
    signal_events.csv         every past buy and sell signal with date and closing price
    charts/<stock>/           one chart per indicator for each drawn stock
    latest/                   three charts that are shown in this README
```

## Adding an indicator

Write four functions (calculate, state, plot, value), add one entry to INDICATORS and one to PARAMS in Step 6, and put the name in ENABLED_INDICATORS. The rest of the code does not change. Example: rate of change.

```python
def calc_roc(d, p):
    return pd.DataFrame({"ROC": d["close"].pct_change(p["period"]) * 100})

def state_roc(d, p):
    return sign_state(d.index, d["ROC"] > 0, d["ROC"] < 0, d["ROC"].notna())

def plot_roc(ax_price, ax_ind, d, x, p):
    ax_ind.plot(x, d["ROC"], color="#1f77b4", label="ROC")
    ax_ind.axhline(0, color="grey", lw=0.8)

def value_roc(row, p):
    return f"{row['ROC']:.1f}%"

INDICATORS["ROC"] = {"title": lambda p: f"Rate of Change ({p['period']})", "calculate": calc_roc,
                     "state": state_roc, "plot": plot_roc, "value": value_roc, "panels": 2}
PARAMS["ROC"] = {"period": 12}
ENABLED_INDICATORS.append("ROC")
```

## Notes

The EMA and the Wilder averages (RSI, ATR) start from the simple average of the first n values, so the first few dozen values differ slightly from platforms that start from the first price. After the warm-up period the values are identical.

Educational use only. Indicators describe past prices and are not investment advice.
