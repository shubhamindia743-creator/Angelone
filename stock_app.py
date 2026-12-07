"""
India Stock Dashboard - live prices + live news + rule-based signals
Run:
    pip install streamlit yfinance feedparser pandas plotly
    streamlit run stock_app.py
Note: yfinance data for NSE can be ~15 min delayed. Signals are NOT advice.
"""
import urllib.parse
import feedparser
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import yfinance as yf

st.set_page_config(page_title="India Stock Dashboard", layout="wide")
st.title("📈 India Stock Dashboard")
st.caption("Live data + news + rule-based signals. Educational tool, not investment advice.")

DEFAULT = "RELIANCE, TCS, HDFCBANK, INFY, ICICIBANK, SBIN, ITC, TATAMOTORS"
raw = st.sidebar.text_area("Watchlist (NSE symbols, comma separated)", DEFAULT)
symbols = [s.strip().upper() for s in raw.split(",") if s.strip()]
interval = st.sidebar.selectbox("Chart interval", ["5m", "15m", "1h", "1d"], index=1)
refresh = st.sidebar.slider("Auto-refresh (seconds)", 30, 300, 60)

POS = ["surge", "jump", "rally", "gain", "profit", "beat", "upgrade", "record", "buy", "growth", "order win", "dividend"]
NEG = ["fall", "drop", "plunge", "loss", "miss", "downgrade", "fraud", "probe", "penalty", "sell", "decline", "debt", "raid"]


def rsi(close, n=14):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


@st.cache_data(ttl=60)
def get_prices(sym, interval):
    period = {"5m": "5d", "15m": "5d", "1h": "1mo", "1d": "1y"}[interval]
    df = yf.download(f"{sym}.NS", period=period, interval=interval, progress=False, auto_adjust=True)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.dropna()


@st.cache_data(ttl=300)
def get_news(sym):
    q = urllib.parse.quote(f"{sym} share NSE")
    url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
    return feedparser.parse(url).entries[:8]


def news_score(entries):
    s = 0
    for e in entries:
        t = e.title.lower()
        s += sum(w in t for w in POS) - sum(w in t for w in NEG)
    return s


def signal(df, nscore):
    """Transparent scoring: each rule adds/subtracts a point."""
    c = df["Close"]
    score, why = 0, []
    r = rsi(c).iloc[-1]
    sma20, sma50 = c.rolling(20).mean().iloc[-1], c.rolling(50).mean().iloc[-1]
    macd = c.ewm(span=12).mean() - c.ewm(span=26).mean()
    hist = (macd - macd.ewm(span=9).mean()).iloc[-1]
    if r < 30: score += 1; why.append(f"RSI {r:.0f} oversold")
    elif r > 70: score -= 1; why.append(f"RSI {r:.0f} overbought")
    else: why.append(f"RSI {r:.0f} neutral")
    if pd.notna(sma50):
        if sma20 > sma50: score += 1; why.append("SMA20 > SMA50 (uptrend)")
        else: score -= 1; why.append("SMA20 < SMA50 (downtrend)")
    if hist > 0: score += 1; why.append("MACD positive")
    else: score -= 1; why.append("MACD negative")
    if nscore >= 2: score += 1; why.append("News tone positive")
    elif nscore <= -2: score -= 1; why.append("News tone negative")
    label = "🟢 Bullish" if score >= 2 else "🔴 Bearish" if score <= -2 else "🟡 Neutral"
    return label, score, why


@st.fragment(run_every=refresh)
def dashboard():
    rows, cache = [], {}
    for s in symbols:
        try:
            df = get_prices(s, interval)
            if len(df) < 30:
                continue
            news = get_news(s)
            label, score, why = signal(df, news_score(news))
            last = df["Close"].iloc[-1]
            prev = df["Close"].iloc[-2]
            rows.append({"Symbol": s, "Price ₹": round(last, 2),
                         "Change %": round((last / prev - 1) * 100, 2),
                         "Signal": label, "Score": score})
            cache[s] = (df, news, why)
        except Exception as e:
            st.warning(f"{s}: data nahi mila ({e})")
    if not rows:
        st.info("Koi data nahi mila. Symbols check karo (e.g. RELIANCE, TCS).")
        return
    table = pd.DataFrame(rows).sort_values("Score", ascending=False)
    st.subheader("Watchlist signals")
    st.dataframe(table, use_container_width=True, hide_index=True)

    pick = st.selectbox("Details dekhne ke liye stock chuno", table["Symbol"].tolist())
    df, news, why = cache[pick]
    c1, c2 = st.columns([2, 1])
    with c1:
        fig = go.Figure(go.Candlestick(x=df.index, open=df["Open"], high=df["High"],
                                       low=df["Low"], close=df["Close"]))
        fig.update_layout(height=420, xaxis_rangeslider_visible=False, margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig, use_container_width=True)
        st.write("**Signal kyun:** " + " • ".join(why))
    with c2:
        st.subheader("📰 Live news")
        for e in news:
            st.markdown(f"- [{e.title}]({e.link})")
    st.caption(f"Last updated: {pd.Timestamp.now(tz='Asia/Kolkata'):%d %b %Y, %H:%M:%S IST}")


dashboard()
st.warning("⚠️ Ye signals sirf simple indicators (RSI, MACD, moving averages, news keywords) par based hain. "
           "Ye guaranteed profit nahi dete. Pehle paper trading karo, aur stop-loss ke bina trade mat karo.")
