import streamlit as st
import yfinance as yf
import pandas as pd
import mplfinance as mpf
import requests
from io import StringIO
import numpy as np

# ================= 網頁設定 =================
st.set_page_config(page_title="超級選股機器人", layout="wide")
st.title("📱 George 的雲端選股戰情室 (嚴格版)")
st.caption("策略同步 v5.0：量增 (>1.0) + OBV籌碼集中 + 均線多頭 + RSI/MACD確認")

# 側邊欄
st.sidebar.header("⚙️ 參數設定")
scan_limit = st.sidebar.slider("掃描檔數", 10, 500, 500) # 預設拉到 500
run_btn = st.sidebar.button("🚀 開始掃描")

# ================= 函數區 =================
@st.cache_data
def get_sp500_tickers():
    url = 'https://en.wikipedia.org/wiki/List_of_S%26P_500_companies'
    headers = {"User-Agent": "Mozilla/5.0"}
    try:
        response = requests.get(url, headers=headers)
        tables = pd.read_html(StringIO(response.text))
        return tables[0]['Symbol'].tolist()
    except:
        return ['AAPL', 'MSFT', 'NVDA', 'TSLA', 'AMD', 'BEN', 'BA', 'INTC']

def get_stock_info(ticker):
    try:
        t = yf.Ticker(ticker)
        return t.info.get('sector', '未知'), t.info.get('industry', '未知')
    except:
        return "未知", "未知"

def calculate_obv(close, volume):
    change = close.diff()
    direction = np.where(change > 0, 1, np.where(change < 0, -1, 0))
    obv = (direction * volume).cumsum()
    return obv

# 補回這兩個關鍵函數
def calculate_rsi(series, period=14):
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).ewm(alpha=1/period, adjust=False).mean()
    loss = (-delta.where(delta < 0, 0)).ewm(alpha=1/period, adjust=False).mean()
    rs = gain / loss
    return 100 - (100 / (1 + rs))

def calculate_macd(series, fast=12, slow=26, signal=9):
    ema_fast = series.ewm(span=fast, adjust=False).mean()
    ema_slow = series.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    return macd_line, signal_line

# ================= 主程式邏輯 =================
if run_btn:
    st.write("🔍 全市場掃描中... (運算較複雜，請耐心等候)")
    my_bar = st.progress(0)
    
    tickers = get_sp500_tickers()
    target_tickers = tickers[:scan_limit]
    
    results = []
    chart_placeholder = st.container()

    for i, ticker in enumerate(target_tickers):
        my_bar.progress((i + 1) / len(target_tickers))
        
        ticker_fixed = ticker.replace('.', '-')
        try:
            df = yf.download(ticker_fixed, period="6mo", progress=False)
            
            # 資料清洗
            if len(df) == 0: continue
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)
            cols = ['Open', 'High', 'Low', 'Close', 'Volume']
            for col in cols:
                if col in df.columns:
                    df[col] = pd.to_numeric(df[col], errors='coerce')
            df.dropna(inplace=True)
            if len(df) < 60: continue

            # 取出數據
            close = df['Close']
            volume = df['Volume']
            
            # 1. 計算所有指標 (跟 Excel 版一模一樣)
            ma20 = close.rolling(window=20).mean()
            ma60 = close.rolling(window=60).mean()
            vol_ma20 = volume.rolling(window=20).mean()
            obv = calculate_obv(close, volume)
            rsi = calculate_rsi(close)
            macd_line, signal_line = calculate_macd(close)

            # 2. 取得最新值
            last_close = float(close.iloc[-1])
            last_ma20 = float(ma20.iloc[-1])
            last_ma60 = float(ma60.iloc[-1])
            last_vol = float(volume.iloc[-1])
            last_vol_ma = float(vol_ma20.iloc[-1])
            vol_ratio = last_vol / last_vol_ma if last_vol_ma > 0 else 0
            
            last_obv = float(obv.iloc[-1])
            prev_obv = float(obv.iloc[-21])
            
            last_rsi = float(rsi.iloc[-1])
            last_macd = float(macd_line.iloc[-1])
            last_sig = float(signal_line.iloc[-1])

            # ================= 嚴格篩選區 =================
            # 條件 A: 趨勢 + RSI健康 + MACD金叉
            cond_tech = (last_close > last_ma20 > last_ma60) and (50 < last_rsi < 75) and (last_macd > last_sig)
            
            # 條件 B: 爆量 (改回 1.0)
            cond_vol = vol_ratio > 1.0 
            
            # 條件 C: OBV 籌碼集中
            cond_obv = last_obv > prev_obv

            if cond_tech and cond_vol and cond_obv:
                price_20d = float(close.iloc[-21])
                profit = ((last_close - price_20d) / price_20d) * 100
                
                sector, industry = get_stock_info(ticker_fixed)

                results.append({
                    "代號": ticker,
                    "產業": sector,
                    "現價": round(last_close, 2),
                    "20日漲幅%": round(profit, 1),
                    "爆量倍數": round(vol_ratio, 2),
                    "RSI": round(last_rsi, 1),
                    "停損價": round(last_ma20, 2)
                })
                
                with chart_placeholder:
                    st.subheader(f"🔥 {ticker} - {industry}")
                    col1, col2 = st.columns([1, 3])
                    with col1:
                        st.metric("爆量倍數", f"{vol_ratio:.2f}x", delta=f"{profit:.1f}%")
                        st.write(f"RSI: {last_rsi:.1f}")
                        st.write(f"OBV: 籌碼集中 ⬆️")
                    with col2:
                        mc = mpf.make_marketcolors(up='r', down='g', inherit=True)
                        s  = mpf.make_mpf_style(marketcolors=mc)
                        fig, ax = mpf.plot(df, type='candle', mav=(20, 60), mavcolors=['blue','orange'],
                                         volume=True, title=ticker, style=s, returnfig=True)
                        st.pyplot(fig)
                    st.divider()

        except Exception:
            continue
            
    my_bar.empty()
    
    if results:
        st.success(f"嚴格掃描完成！共發現 {len(results)} 檔。")
        df_res = pd.DataFrame(results).sort_values(by="爆量倍數", ascending=False)
        st.dataframe(df_res)
    else:
        st.warning("今日無符合「嚴格條件」的股票。")
