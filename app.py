"""Volume Candle + 5 SMA: Erweiterung fuer den Pine-Script-Analyse-Tab.
Aufruf innerhalb von `with t_pine:`: show_volume_sma(history)
`history` ist die vorhandene Funktion aus app.py.
"""
import pandas as pd
import streamlit as st
import plotly.graph_objects as go


def show_volume_sma(load_history):
    st.subheader('🕯️ Volume Candle + Dynamische SMA Farben')
    c1, c2, c3 = st.columns(3)
    ticker = c1.text_input('Ticker', 'BTC-USD', key='volume_sma_ticker')
    timeframe = c2.selectbox('Intervall', ['1d', '1h', '30m', '5m'], key='volume_sma_tf')
    volume_period = c3.number_input('Volumen-EMA-Periode', 1, 500, 20, key='volume_sma_period')
    factor = st.number_input('Volumenfaktor', min_value=0.0, max_value=100.0,
                             value=1.25, step=0.05, key='volume_sma_factor')
    periods = []
    columns = st.columns(5)
    for i, default in enumerate([7, 20, 50, 100, 200]):
        periods.append(columns[i].number_input(f'SMA {i + 1}', min_value=1,
                                                max_value=1000, value=default,
                                                key=f'volume_sma_len_{i}'))
    lookback = {'1d': '2y', '1h': '3mo', '30m': '1mo', '5m': '5d'}[timeframe]
    try:
        df = load_history(ticker.strip(), lookback, timeframe).copy()
        if df.empty or len(df) < 2:
            st.warning('Keine ausreichenden Kursdaten verfügbar.')
            return
        required = ['Open', 'High', 'Low', 'Close', 'Volume']
        if any(col not in df.columns for col in required):
            st.warning('OHLCV-Daten fehlen.')
            return
        for col in required:
            df[col] = pd.to_numeric(df[col], errors='coerce')
        df = df.dropna(subset=required)
        if df.empty:
            st.warning('Keine gültigen Kursdaten vorhanden.')
            return
        vol_ema = df['Volume'].ewm(span=volume_period, adjust=False).mean()
        heavy = df['Volume'] > vol_ema * factor
        rising = df['Close'] > df['Open']
        falling = df['Close'] < df['Open']
        colors = [('#00ff00' if hv and up else '#ff0000' if hv and down
                   else '#c0c0c0' if up else '#808080')
                  for hv, up, down in zip(heavy, rising, falling)]
        fig = go.Figure()
        # Eine Candlestick-Spur pro Kerze erhält die individuelle Pine-barcolor-Farbe.
        # Mit showlegend=False bleibt die Legende übersichtlich.
        for i, (_, row) in enumerate(df.iterrows()):
            fig.add_trace(go.Candlestick(
                x=[df.index[i]], open=[row['Open']], high=[row['High']],
                low=[row['Low']], close=[row['Close']],
                increasing_line_color=colors[i], decreasing_line_color=colors[i],
                increasing_fillcolor=colors[i], decreasing_fillcolor=colors[i],
                showlegend=False, hoverinfo='x+y'))
        for length, color in zip(periods, ['blue', 'green', 'yellow', 'red', 'white']):
            sma = df['Close'].rolling(window=length, min_periods=length).mean()
            fig.add_trace(go.Scatter(x=df.index, y=sma, mode='lines',
                                     name=f'SMA {length}', line=dict(color=color, width=1.7)))
        fig.update_layout(template='plotly_dark', height=620, xaxis_rangeslider_visible=False,
                          title=f'{ticker.upper()} | Volume Candle + SMA',
                          xaxis_title='Zeit', yaxis_title='Kurs',
                          margin=dict(l=20, r=20, t=50, b=20))
        st.plotly_chart(fig, use_container_width=True)
        st.caption('Pine-Logik nachgebildet. Die Kursdaten stammen von Yahoo Finance; Abweichungen zu TradingView sind möglich.')
    except Exception as exc:
        st.error(f'Chart konnte nicht geladen werden: {exc}')


import os
import json
import hmac
import html
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import yfinance as yf
import requests

st.set_page_config(page_title='Investment Center Pro 2026', layout='wide')
PORT='portfolio.csv'; WATCH='signals_watchlist.csv'; CHARTS='charts_config.csv'; PINE='pine_scripts.csv'

@st.cache_data(ttl=120)
def history(ticker, period='3mo', interval='1d'):
    data=yf.download(ticker, period=period, interval=interval, auto_adjust=True, progress=False)
    if isinstance(data.columns,pd.MultiIndex): data.columns=data.columns.get_level_values(0)
    return data.dropna(subset=['Close']) if not data.empty else data

@st.cache_data(ttl=300)
def live(ticker):
    t=yf.Ticker(ticker); f=t.fast_info
    return float(f.last_price), float(f.previous_close or f.last_price), str(f.currency or 'USD')

@st.cache_data(ttl=3600)
def fx(a,b):
    if a==b: return 1.0
    a={'GBp':'GBP','ILA':'ILS'}.get(a,a)
    try: return float(yf.Ticker(f'{a}{b}=X').fast_info.last_price)
    except Exception: return 1.0

def indicators(df):
    d=df.copy(); c=d['Close'].astype(float)
    d['ema20']=c.ewm(span=20,adjust=False).mean(); d['ema50']=c.ewm(span=50,adjust=False).mean()
    delta=c.diff(); up=delta.clip(lower=0); down=-delta.clip(upper=0)
    ag=up.ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    al=down.ewm(alpha=1/14,adjust=False,min_periods=14).mean()
    rs=ag/al.replace(0,float('nan'))
    d['rsi']=100-100/(1+rs)
    d.loc[(al==0)&(ag>0),'rsi']=100
    d.loc[(al==0)&(ag==0),'rsi']=50
    low=d['Low'].rolling(14).min(); high=d['High'].rolling(14).max()
    d['k']=100*(c-low)/(high-low).replace(0,float('nan'))
    d['d']=d['k'].rolling(3).mean()
    e12=c.ewm(span=12,adjust=False).mean(); e26=c.ewm(span=26,adjust=False).mean()
    d['macd']=e12-e26; d['macd_signal']=d['macd'].ewm(span=9,adjust=False).mean()
    vol=d.get('Volume',pd.Series(0,index=d.index)).fillna(0)
    d['cvd_proxy']=(((c-d['Open'])/(d['High']-d['Low']).replace(0,float('nan')))*vol).fillna(0).rolling(20).sum()
    return d

def decision(d):
    if len(d)<55: return 'WAIT 🟡'
    a,b=d.iloc[-1],d.iloc[-2]
    if pd.isna(a['k']) or pd.isna(a['d']): return 'WAIT 🟡'
    if a['k']>a['d'] and b['k']<=b['d'] and a['k']<=10:
        return 'STRONG LONG 🚀' if a['rsi']<40 else 'LONG 🟢'
    if a['k']<a['d'] and b['k']>=b['d'] and a['k']>=90:
        return 'STRONG SHORT 🔴' if a['rsi']>60 else 'SHORT 🔴'
    return 'TREND UP 📈' if a['Close']>a['ema20'] else 'TREND DOWN 📉'

def read_csv(path,columns):
    try:
        x=pd.read_csv(path)
        return x if all(c in x.columns for c in columns) else pd.DataFrame(columns=columns)
    except (FileNotFoundError,pd.errors.EmptyDataError): return pd.DataFrame(columns=columns)

def save_csv(path,df): df.to_csv(path,index=False)

with st.sidebar:
    st.header('⚙️ Steuerung')
    base=st.radio('Basis-Währung',['EUR','USD'])
    tf=st.selectbox('Signal-Intervall',['5m','30m','1h','4h','8h','12h','1d'],index=6)
    try:
        r=requests.get('https://api.alternative.me/fng/',timeout=5).json()['data'][0]
        st.metric('Fear & Greed',f"{r['value']}/100",r['value_classification'])
        st.progress(int(r['value'])/100)
    except Exception: st.caption('Sentiment N/A')
    num_charts=st.slider('Anzahl Charts',1,16,4)
    cols_layout=st.select_slider('Spalten',[1,2,3,4],value=2)

# Passwort in Streamlit Cloud unter App Settings > Secrets als APP_PASSWORD setzen.
try: password=str(st.secrets.get('APP_PASSWORD',''))
except Exception: password=os.environ.get('APP_PASSWORD','')
if not password:
    st.error('APP_PASSWORD fehlt. Bitte in Streamlit Cloud unter App Settings > Secrets eintragen.')
    st.stop()
if not st.session_state.get('logged_in',False):
    with st.form('login'):
        pwd=st.text_input('Sicherheitscode',type='password')
        if st.form_submit_button('Anmelden'):
            if hmac.compare_digest(pwd,password): st.session_state.logged_in=True; st.rerun()
            else: st.error('Falscher Sicherheitscode')
    st.stop()

st.subheader('📊 Global Market Watch')
markets={
'DAX':'^GDAXI','S&P 500':'^GSPC','Nasdaq':'^NDX','Dow Jones':'^DJI','Russell':'^RUT','BIST':'XU100.IS','Kospi':'^KS11','Russland':'^RTX','SDAX':'^SDAXI','MDAX':'^MDAXI','TecDAX':'^TECDAX','EUROSTOXX':'^STOXX50E','England':'^FTSE','Irland':'^ISEQ','Norwegen':'^OSEAX','Frankreich':'^FCHI','Spanien':'^IBEX','Schweiz':'^SSMI','Österreich':'^ATX','Italien':'FTSEMIB.MI','Australien':'^AXJO','Neuseeland':'^NZ50','Nikkei 225':'^N225','CSI300':'000300.SS','Singapur':'^STI','Brasilien':'^BVSP','Mexiko':'^MXX','Argentinien':'^MERV','Ägypten':'^CASE30','Südafrika':'^J200.JO','Dubai':'DFMGI.AE','Saudi-Arabien':'^TASI.SR','Israel':'^TA125.TA','BTC-USD':'BTC-USD','ETH-USD':'ETH-USD','ETH-EUR':'ETH-EUR','Gold':'GC=F','Silber':'SI=F','Brent':'BZ=F','VIX':'^VIX','EUR/TRY':'EURTRY=X','EUR/USD':'EURUSD=X','USD/GBP':'USDGBP=X','USD/JPY':'JPY=X','RINF':'RINF','MOVE':'^MOVE3M','EXY':'^129992-USD-CURW','DXY':'DX-Y.NYB'}
with st.expander('🌍 Weltmärkte',expanded=True):
    mc=st.columns(8)
    for i,(name,tick) in enumerate(markets.items()):
        try:
            price,prev,_=live(tick); change=(price/prev-1)*100 if prev else 0
            mc[i%8].metric(name,f'{price:.4f}' if '=X' in tick else f'{price:.2f}',f'{change:+.2f}%')
        except Exception: mc[i%8].metric(name,'N/A')

t_port,t_sig,t_multi,t_sec,t_pine=st.tabs(['💰 PORTFOLIO','🚦 SIGNAL MONITOR','🖼️ TERMINAL','📈 SEKTOREN','🧠 PINE SCRIPT ANALYSE'])

with t_port:
    st.subheader('🔍 Portfolio verwalten')
    fields=['ticker','name','menge','kaufpreis','typ','curr']
    portfolio=read_csv(PORT,fields)
    with st.expander('➕ Asset-Eingabemaske'):
        with st.form('add_asset'):
            cols=st.columns(5)
            tick=cols[0].text_input('Ticker (z.B. AAPL)')
            name=cols[1].text_input('Name (optional)')
            qty=cols[2].number_input('Menge',min_value=0.0,format='%.4f')
            cost=cols[3].number_input('EK (Lokalwährung)',min_value=0.0,format='%.2f')
            typ=cols[4].selectbox('Typ',['Aktie','Krypto','ETF'])
            if st.form_submit_button('➕ Hinzufügen'):
                if not tick.strip() or qty<=0: st.error('Ticker und positive Menge erforderlich')
                else:
                    try:
                        _,_,curr=live(tick.strip().upper())
                        row={'ticker':tick.strip().upper(),'name':name or tick.upper(),'menge':qty,'kaufpreis':cost,'typ':typ,'curr':curr}
                        save_csv(PORT,pd.concat([portfolio,pd.DataFrame([row])],ignore_index=True)); st.rerun()
                    except Exception as e: st.error(f'Ticker nicht gefunden: {e}')
    entries=[]
    for idx,row in portfolio.iterrows():
        try:
            h=history(str(row.ticker),'5d','1h')
            if h.empty: continue
            p=float(h['Close'].iloc[-1]); currency=live(str(row.ticker))[2] or row.curr
            rate=fx(currency,base); qty=float(row.menge); cost=float(row.kaufpreis)
            v=qty*p*rate; inv=qty*cost*rate
            ch1=(p/float(h['Close'].iloc[-2])-1)*100 if len(h)>1 else 0
            ch24=(p/float(h['Close'].iloc[0])-1)*100 if len(h)>1 else 0
            entries.append((idx,row,v,inv,ch1,ch24,rate))
        except Exception: continue
    if entries:
        tv=sum(x[2] for x in entries); inv=sum(x[3] for x in entries)
        st.metric(f'🏦 GESAMTDEPOT ({base})',f'{tv:,.2f}',f'{(tv/inv-1)*100:+.2f}% ({tv-inv:+,.2f})' if inv else '0%')
    for typ in ['Aktie','Krypto','ETF']:
        subset=[x for x in entries if x[1].typ==typ]
        if not subset: continue
        with st.expander(f'📦 {typ}s',expanded=True):
            for idx,row,v,inv,ch1,ch24,rate in subset:
                c=st.columns([2,1,1,1,1,1,2]); c[0].write(f'**{row["name"]}**  | EK {row.kaufpreis}')
                c[1].write(f'{v:,.2f} {base}'); c[2].write(f'{v-inv:+,.2f}')
                c[3].write(f'1h {ch1:+.2f}%'); c[4].write(f'24h {ch24:+.2f}%'); c[5].write(str(row.menge))
                with c[6]:
                    with st.popover('📝 Bearbeiten'):
                        with st.form(f'edit_{idx}'):
                            nm=st.text_input('Name',str(row['name']))
                            q=st.number_input('Menge',min_value=0.0,value=float(row.menge),key=f'q{idx}')
                            ek=st.number_input('EK',min_value=0.0,value=float(row.kaufpreis),key=f'ek{idx}')
                            if st.form_submit_button('Speichern'):
                                portfolio.loc[idx,['name','menge','kaufpreis']]=[nm,q,ek]; save_csv(PORT,portfolio); st.rerun()
                    with st.popover('💰 Verkaufen'):
                        q=st.number_input('Menge verkaufen',min_value=0.0,max_value=float(row.menge),value=float(row.menge),key=f'sq{idx}')
                        sale=st.number_input('Verkaufspreis (Lokalwährung)',min_value=0.0,value=float(v/float(row.menge)/rate) if float(row.menge)>0 else 0.0,key=f'sp{idx}')
                        if st.button('Verkauf bestätigen',key=f'sell{idx}'):
                            if q<=0: st.error('Menge muss positiv sein')
                            else:
                                profit=(sale-float(row.kaufpreis))*q*rate
                                if q>=float(row.menge): portfolio=portfolio.drop(idx)
                                else: portfolio.at[idx,'menge']=float(row.menge)-q
                                save_csv(PORT,portfolio); st.success(f'Realisierter G/V: {profit:+.2f} {base}'); st.rerun()
                    if st.button('🗑️',key=f'del{idx}'):
                        save_csv(PORT,portfolio.drop(idx)); st.rerun()
    c1,c2=st.columns(2)
    c1.download_button('📥 Portfolio-Backup',portfolio.to_csv(index=False),'portfolio.csv','text/csv')
    upload=c2.file_uploader('📤 Portfolio wiederherstellen',type='csv')
    if upload is not None and st.button('CSV importieren'):
        uploaded=pd.read_csv(upload)
        if all(x in uploaded.columns for x in fields): save_csv(PORT,uploaded); st.rerun()
        else: st.error('CSV-Spalten fehlen')

with t_sig:
    defaults=['^GDAXI','BTC-USD','ETH-USD','^GSPC','^NDX','^DJI','^KS11','^SDAXI','^MDAXI','^TECDAX','^RUT','^N225','000300.SS','GC=F','SI=F','BZ=F','AAPL','INTC','ADBE','META','GOOG','^VIX','EURTRY=X','EURUSD=X','JPY=X','GBPEUR=X','RINF','^MOVE3M','DX-Y.NYB']
    stored=read_csv(WATCH,['ticker']); watch=stored.ticker.dropna().astype(str).tolist() if not stored.empty else defaults
    with st.form('add_watch'):
        tick=st.text_input('Ticker zur Watchlist hinzufügen')
        if st.form_submit_button('Add') and tick.strip():
            if tick.upper() not in watch: watch.append(tick.upper()); save_csv(WATCH,pd.DataFrame({'ticker':watch})); st.rerun()
    for tick in watch:
        try:
            intr={'5m':'5m','30m':'30m','1h':'1h','4h':'1h','8h':'1h','12h':'1h','1d':'1d'}[tf]
            period='1mo' if intr=='5m' else '2mo'
            d=history(tick,period,intr)
            if tf in ['4h','8h','12h'] and not d.empty:
                d=d.resample({'4h':'4h','8h':'8h','12h':'12h'}[tf]).agg({'Open':'first','High':'max','Low':'min','Close':'last','Volume':'sum'}).dropna()
            if len(d)<20: continue
            x=indicators(d); a=x.iloc[-1]; signal=decision(x)
            c=st.columns([1,1,1,1,2,.5]); c[0].write(f'**{tick}**')
            c[1].write(f"RSI: {a['rsi']:.1f}"); c[2].write('BULLISH 🚀' if a['rsi']>50 else 'BEARISH 📉')
            c[3].write('CVD: 📈' if a['cvd_proxy']>0 else 'CVD: 📉'); c[4].write(signal)
            if c[5].button('🗑️',key=f'wd{tick}'):
                watch.remove(tick); save_csv(WATCH,pd.DataFrame({'ticker':watch})); st.rerun()
        except Exception: continue

with t_multi:
    saved=read_csv(CHARTS,['ticker']).ticker.fillna('BTCUSD').tolist()
    saved=(saved+['BTCUSD']*16)[:16]
    tv_tf={'5m':'5','30m':'30','1h':'60','4h':'240','8h':'480','12h':'720','1d':'D'}[tf]
    cols=st.columns(cols_layout)
    def save_charts():
        vals=[st.session_state.get(f'tm_{j}',saved[j]) for j in range(16)]
        save_csv(CHARTS,pd.DataFrame({'ticker':vals}))
    for i in range(num_charts):
        with cols[i%cols_layout]:
            ticker=st.text_input(f'Fenster {i+1}',value=saved[i],key=f'tm_{i}',on_change=save_charts)
            config={'autosize':True,'symbol':ticker,'interval':tv_tf,'timezone':'Europe/Berlin','theme':'dark','style':'1','locale':'de','enable_publishing':False,'hide_side_toolbar':False,'allow_symbol_change':True,'container_id':f'tv_{i}'}
            widget=f'<div id="tv_{i}" style="height:450px"></div><script src="https://s3.tradingview.com/tv.js"></script><script>new TradingView.widget({json.dumps(config)});</script>'
            components.html(widget,height=460)
    st.success('✅ Chart-Ticker werden nach ENTER gespeichert.')

with t_sec:
    st.subheader('🌐 Sektor-Trend (ca. 5 Handelstage)')
    sectors={'Technology':'XLK','Energy':'XLE','Health Care':'XLV','Financials':'XLF','Communication':'XLC','Consumer Disc.':'XLY','Industrials':'XLI','Semiconductors':'SOXX'}
    performance=[]
    for name,tick in sectors.items():
        try:
            d=history(tick,'7d','1d'); v=(float(d.Close.iloc[-1])/float(d.Close.iloc[0])-1)*100
            performance.append({'Sektor':name,'ETF':tick,'Trend %':round(v,2)})
        except Exception: pass
    if performance:
        perf=pd.DataFrame(performance).sort_values('Trend %',ascending=False)
        for i in range(0,len(perf),4):
            cols=st.columns(4)
            for j,(_,r) in enumerate(perf.iloc[i:i+4].iterrows()):
                cols[j].metric(f"{r['Sektor']} ({r['ETF']})",f"{r['Trend %']:+.2f}%")
    else: st.info('Sektordaten derzeit nicht verfügbar.')

with t_pine:
    st.subheader('🧠 Pine Script & technische Analyse')
    st.info('Pine Script läuft nicht direkt im Streamlit-Widget. Die Analyse unten wird in Python berechnet. Pine-Code kannst du speichern und in TradingView einfügen.')
    left,right=st.columns([2,1])
    tick=left.text_input('Analyse-Ticker (Yahoo Finance)',value='BTC-USD')
    interval=right.selectbox('Analyse-Zeitrahmen',['1d','1h','30m','5m'])
    lookback={'1d':'1y','1h':'3mo','30m':'1mo','5m':'5d'}[interval]
    try:
        data=history(tick.strip(),lookback,interval)
        if len(data)<55: st.warning('Für diesen Ticker sind zu wenige Kursdaten vorhanden.')
        else:
            d=indicators(data); a=d.iloc[-1]; b=d.iloc[-2]
            signal=decision(d)
            c=st.columns(5)
            c[0].metric('Kurs',f"{a['Close']:.4f}")
            c[1].metric('RSI 14',f"{a['rsi']:.1f}")
            c[2].metric('Stoch %K / %D',f"{a['k']:.1f} / {a['d']:.1f}")
            c[3].metric('MACD',f"{a['macd']:.4f}")
            c[4].metric('Signal',signal)
            st.line_chart(d[['Close','ema20','ema50']].rename(columns={'Close':'Kurs','ema20':'EMA 20','ema50':'EMA 50'}))
            st.line_chart(d[['rsi']].rename(columns={'rsi':'RSI 14'}))
            st.line_chart(d[['macd','macd_signal']].rename(columns={'macd':'MACD','macd_signal':'Signallinie'}))
            st.line_chart(d[['k','d']].rename(columns={'k':'Stoch %K','d':'Stoch %D'}))
            ema_buy=b['ema20']<=b['ema50'] and a['ema20']>a['ema50']
            ema_sell=b['ema20']>=b['ema50'] and a['ema20']<a['ema50']
            macd_buy=b['macd']<=b['macd_signal'] and a['macd']>a['macd_signal']
            macd_sell=b['macd']>=b['macd_signal'] and a['macd']<a['macd_signal']
            st.write('**Kreuzung auf der letzten abgeschlossenen bzw. zuletzt verfügbaren Kerze:**')
            st.write('EMA: '+('🟢 BUY' if ema_buy else '🔴 SELL' if ema_sell else 'Keine neue Kreuzung'))
            st.write('MACD: '+('🟢 BUY' if macd_buy else '🔴 SELL' if macd_sell else 'Keine neue Kreuzung'))
            st.caption('Signale sind rein technisch, keine Anlageempfehlung. Yahoo-Finance-Daten können verzögert oder unvollständig sein.')
    except Exception as e: st.error(f'Analyse fehlgeschlagen: {e}')
    st.divider()
    st.subheader('📝 Pine-Script-Bibliothek')
    example='''//@version=6
indicator("Murat EMA 20/50", overlay=true)
fast = ta.ema(close, 20)
slow = ta.ema(close, 50)
plot(fast, color=color.green)
plot(slow, color=color.red)
plotshape(ta.crossover(fast, slow), title="BUY", location=location.belowbar, color=color.green, style=shape.labelup, text="BUY")
plotshape(ta.crossunder(fast, slow), title="SELL", location=location.abovebar, color=color.red, style=shape.labeldown, text="SELL")'''
    scripts=read_csv(PINE,['name','code'])
    names=scripts['name'].astype(str).tolist()
    selected=st.selectbox('Gespeichertes Script öffnen',['Neues Script']+names)
    current=example if selected=='Neues Script' else str(scripts.loc[scripts.name==selected,'code'].iloc[0])
    title=st.text_input('Script-Name',value='Murat EMA 20/50' if selected=='Neues Script' else selected,key=f'title_{selected}')
    code=st.text_area('Pine-Script-Code (zum Kopieren nach TradingView)',value=current,height=320,key=f'code_{selected}')
    c1,c2=st.columns(2)
    if c1.button('💾 Script speichern'):
        if not title.strip(): st.error('Bitte einen Namen eingeben.')
        else:
            scripts=scripts[scripts.name!=title.strip()]
            scripts=pd.concat([scripts,pd.DataFrame([{'name':title.strip(),'code':code}])],ignore_index=True)
            save_csv(PINE,scripts); st.success('Script gespeichert.')
    c2.download_button('📥 Pine Script herunterladen',code,file_name='murat_indicator.pine',mime='text/plain')
    st.markdown('[TradingView Pine Editor öffnen](https://www.tradingview.com/chart/)')
    st.caption('Das Speichern des Pine-Codes führt ihn nicht in Streamlit aus. Änderungen an Pine-Code verändern die Python-Analyse oben nicht automatisch.')
