import datetime
from concurrent.futures import ThreadPoolExecutor
import logging
import os
import re
from zoneinfo import ZoneInfo
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st
import yfinance as yf
from FinMind.data import DataLoader
try:
    from streamlit_autorefresh import st_autorefresh
    HAS_AUTO_REFRESH = True
except ImportError:
    HAS_AUTO_REFRESH = False
# ============================================================
# 網頁頁面設定
# ============================================================
st.set_page_config(
    page_title="台股籌碼與處置股專業實戰戰情室",
    page_icon="📈",
    layout="wide",
)
TZ_TAIPEI = ZoneInfo("Asia/Taipei")
APP_VERSION = "v5.2-NoFakeData"
# ============================================================
# AI 族群對照表
# ============================================================
# 已修正族群歸類：6933 / 3715 / 8358 / 3533 / 1513（請自行再核對）
INDUSTRY_MAP = {
    # 1. 晶圓代工與先進製程
    "2330": "台積電與先進製程",
    "3711": "台積電與先進製程",
    # 2. AI 伺服器與組裝代工
    "2382": "AI伺服器與代工",
    "3231": "AI伺服器與代工",
    "2357": "AI伺服器與代工",
    "6669": "AI伺服器與代工",
    "6933": "AI伺服器與代工",
    "2376": "AI伺服器與代工",
    # 3. 液冷散熱與機殼
    "3017": "液冷散熱與機殼",
    "3324": "液冷散熱與機殼",
    "3533": "AI伺服器與代工",
    "8210": "液冷散熱與機殼",
    "1513": "PA微波與電源",
    # 4. CPO 光傳輸 / 矽光子
    "3450": "CPO光傳輸/矽光子",
    "3081": "CPO光傳輸/矽光子",
    "3163": "CPO光傳輸/矽光子",
    "3363": "CPO光傳輸/矽光子",
    "4979": "CPO光傳輸/矽光子",
    # 5. IP / ASIC
    "3661": "IP/ASIC矽智財",
    "3035": "IP/ASIC矽智財",
    "8054": "IP/ASIC矽智財",
    "3529": "IP/ASIC矽智財",
    "3443": "IP/ASIC矽智財",
    # 6. PCB 載板 / CCL / 鑽針
    "2383": "PCB與高階載板",
    "3037": "PCB與高階載板",
    "8046": "PCB與高階載板",
    "6274": "PCB與高階載板",
    "8021": "PCB與高階載板",
    # 7. 半導體設備與廠務
    "6620": "半導體設備與廠務",
    "3583": "半導體設備與廠務",
    "6187": "半導體設備與廠務",
    "3680": "半導體設備與廠務",
    "3131": "半導體設備與廠務",
    "3413": "半導體設備與廠務",
    # 8. 高階封測
    "3715": "PCB與高階載板",
    "2449": "高階封測",
    "6239": "高階封測",
    "8150": "高階封測",
    # 9. 網通與高速傳輸
    "2345": "網通與高速傳輸",
    "5388": "網通與高速傳輸",
    "6285": "網通與高速傳輸",
    "3596": "網通與高速傳輸",
    # 10. PA 微波通訊 / 電源
    "8358": "PCB與高階載板",
    "2455": "PA微波與電源",
    "2308": "PA微波與電源",
    "6799": "PA微波與電源",
    # 11. 記憶體與 HBM
    "2344": "記憶體與HBM",
    "2408": "記憶體與HBM",
    "8299": "記憶體與HBM",
    "3260": "記憶體與HBM",
    # 12. 機器人與智慧自動化
    "4583": "機器人與自動化",
    "1597": "機器人與自動化",
    "2049": "機器人與自動化",
    "4562": "機器人與自動化",
}
STOCK_NAMES = {
    "2330": "台積電",
    "3711": "日月光投控",
    "2382": "廣達",
    "3231": "緯創",
    "2357": "華碩",
    "6669": "緯穎",
    "6933": "AMAX-KY",
    "2376": "技嘉",
    "3017": "奇鋐",
    "3324": "雙鴻",
    "3533": "嘉澤",
    "8210": "勤誠",
    "1513": "中興電",
    "3450": "聯鈞",
    "3081": "聯亞",
    "3163": "波若威",
    "3363": "上詮",
    "4979": "華星光",
    "3661": "世芯-KY",
    "3035": "智原",
    "8054": "安國",
    "3529": "力旺",
    "3443": "創意",
    "2383": "台光電",
    "3037": "欣興",
    "8046": "南電",
    "6274": "台燿",
    "8021": "尖點",
    "6620": "漢科",
    "3583": "辛耘",
    "6187": "萬潤",
    "3680": "家登",
    "3131": "弘塑",
    "3413": "京鼎",
    "3715": "定穎投控",
    "2449": "京元電子",
    "6239": "力成",
    "8150": "南茂",
    "2345": "智邦",
    "5388": "中磊",
    "6285": "啟碁",
    "3596": "智易",
    "8358": "金居",
    "2455": "全新",
    "2308": "台達電",
    "6799": "來億-KY",
    "2344": "華邦電",
    "2408": "南亞科",
    "8299": "群聯",
    "3260": "威剛",
    "4583": "台灣精銳",
    "1597": "直得",
    "2049": "上銀",
    "4562": "穎漢",
}


# ============================================================
# 共用工具：日誌、產業、日期、交易日曆
# ============================================================
LOG = logging.getLogger("tw_screener")


def get_industry(stock_id):
    return INDUSTRY_MAP.get(str(stock_id).strip(), "AI綜合供應鏈")


def get_industry_label(stock_id):
    """Tab 2 用：先查 AI 族群表，查不到就用 FinMind 官方產業，不再硬塞『AI綜合供應鏈』。"""
    sid = str(stock_id).strip()
    if sid in INDUSTRY_MAP:
        return INDUSTRY_MAP[sid]
    try:
        info = fetch_finmind_stock_market_map()
        if info is not None and not info.empty:
            row = info[info["stock_id"] == sid]
            if not row.empty:
                cat = str(row.iloc[-1].get("industry_category", "")).strip()
                if cat:
                    return cat
    except Exception as exc:
        LOG.warning("官方產業查詢失敗 %s：%s", sid, exc)
    return "未分類"


def get_stock_display_name(stock_id):
    sid = str(stock_id).strip()
    name = STOCK_NAMES.get(sid, "個股")
    return f"{sid} {name}"


def taipei_now():
    return datetime.datetime.now(TZ_TAIPEI)


@st.cache_data(ttl=43200, show_spinner=False)
def fetch_trading_dates():
    """FinMind 交易日曆（含國定假日）；取不到時回傳空 list，由週一～週五邏輯備援。"""
    try:
        dl = get_finmind_loader()
        today = taipei_now().date()
        df = dl.get_data(
            dataset="TaiwanStockTradingDate",
            start_date=(today - datetime.timedelta(days=400)).strftime("%Y-%m-%d"),
            end_date=(today + datetime.timedelta(days=60)).strftime("%Y-%m-%d"),
        )
        if df is not None and not df.empty and "date" in df.columns:
            dates = sorted({d.date() for d in pd.to_datetime(df["date"], errors="coerce").dropna()})
            if len(dates) > 50:
                return dates
    except Exception as exc:
        LOG.warning("交易日曆取得失敗，改用週一至週五推算：%s", exc)
    return []


def get_latest_trade_date():
    today = taipei_now().date()
    dates = fetch_trading_dates()
    if dates:
        past = [d for d in dates if d <= today]
        if past:
            return past[-1]
    d = today
    while d.weekday() >= 5:
        d -= datetime.timedelta(days=1)
    return d


def get_next_calendar_business_date(start_date=None):
    d = start_date or get_latest_trade_date()
    dates = fetch_trading_dates()
    if dates:
        future = [x for x in dates if x > d]
        if future:
            return future[0]
    d = d + datetime.timedelta(days=1)
    while d.weekday() >= 5:
        d += datetime.timedelta(days=1)
    return d


def count_trading_days(start, end):
    """含頭含尾的交易日數；交易日曆涵蓋不到的日期以週一至週五推算。"""
    if start is None or end is None or end < start:
        return 0
    dates = fetch_trading_dates()
    date_set = set(dates)
    last = dates[-1] if dates else None
    n, d = 0, start
    while d <= end:
        if last is not None and d <= last:
            n += 1 if d in date_set else 0
        else:
            n += 1 if d.weekday() < 5 else 0
        d += datetime.timedelta(days=1)
    return n


# ============================================================
# 價格資料：批次下載，抓不到就回傳空，絕不偽造
# ============================================================
PRICE_COLS = ["date", "open", "max", "min", "close", "Trading_Volume"]


def _normalize_price_df(df, drop_partial_today=True):
    """統一欄位與型別；盤中（14:00 前）不採用當天尚未收完的 K 棒。"""
    if df is None or len(df) == 0:
        return pd.DataFrame()
    d = df.copy()
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = d.columns.get_level_values(0)
    d = d.reset_index()
    if not {"date", "Date", "Datetime"} & set(d.columns) and "index" in d.columns:
        d = d.rename(columns={"index": "date"})  # 索引沒有名稱時的保險
    d = d.rename(
        columns={
            "Date": "date", "Datetime": "date", "Open": "open", "High": "max",
            "Low": "min", "Close": "close", "Volume": "Trading_Volume",
        }
    )
    d = d.loc[:, ~d.columns.duplicated()]
    if any(c not in d.columns for c in PRICE_COLS):
        return pd.DataFrame()
    d = d[PRICE_COLS].copy()
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    for c in PRICE_COLS[1:]:
        d[c] = pd.to_numeric(d[c], errors="coerce")
    d = d.dropna(subset=["date", "close"])
    d = d[d["close"] > 0]
    d["date"] = d["date"].dt.strftime("%Y-%m-%d")
    if drop_partial_today:
        now = taipei_now()
        if now.weekday() < 5 and now.hour < 14:
            d = d[d["date"] != now.strftime("%Y-%m-%d")]
    return d.sort_values("date").drop_duplicates("date", keep="last").reset_index(drop=True)


def _yf_batch(ids, period, suffix, chunk=60):
    """yfinance 一次下載多檔；回傳 {stock_id: DataFrame}。"""
    out = {}
    ids = [str(i).strip() for i in ids if str(i).strip()]
    for k in range(0, len(ids), chunk):
        part = ids[k:k + chunk]
        tickers = [f"{i}{suffix}" for i in part]
        try:
            raw = yf.download(
                tickers, period=period, group_by="ticker",
                auto_adjust=False, progress=False, threads=True,
            )
        except Exception as exc:
            LOG.warning("yfinance 批次下載失敗 %s：%s", suffix, exc)
            continue
        if raw is None or raw.empty:
            continue
        for sid, tk in zip(part, tickers):
            try:
                if isinstance(raw.columns, pd.MultiIndex):
                    if tk in raw.columns.get_level_values(0):
                        sub = raw[tk]
                    elif len(part) == 1:
                        sub = raw
                    else:
                        continue
                else:
                    sub = raw if len(part) == 1 else None
                if sub is None:
                    continue
                d = _normalize_price_df(sub.dropna(how="all"))
                if len(d) >= 10:
                    out[sid] = d
            except Exception as exc:
                LOG.warning("解析 %s 失敗：%s", tk, exc)
    return out


def _finmind_price(sid, days=130):
    try:
        dl = get_finmind_loader()
        end = get_latest_trade_date()
        df = dl.taiwan_stock_daily(
            stock_id=sid,
            start_date=(end - datetime.timedelta(days=days)).strftime("%Y-%m-%d"),
            end_date=end.strftime("%Y-%m-%d"),
        )
        return _normalize_price_df(df, drop_partial_today=False)
    except Exception as exc:
        LOG.warning("FinMind 價格備援失敗 %s：%s", sid, exc)
        return pd.DataFrame()


def _market_hint_map():
    try:
        info = fetch_finmind_stock_market_map()
        if info is not None and not info.empty:
            return dict(zip(info["stock_id"], info["type"]))
    except Exception as exc:
        LOG.warning("市場別對照表取得失敗：%s", exc)
    return {}


def fetch_prices_batch(ids, period="3mo", finmind_fallback_limit=8):
    """依市場別決定 .TW / .TWO，失敗再換另一個，最後才用 FinMind；仍失敗就不回傳該檔。"""
    ids = [str(i).strip() for i in ids if str(i).strip()]
    hint = _market_hint_map()
    tw_ids = [i for i in ids if hint.get(i) != "tpex"]
    two_ids = [i for i in ids if hint.get(i) == "tpex"]
    out = _yf_batch(tw_ids, period, ".TW")
    missing_tw = [i for i in tw_ids if i not in out]
    out.update(_yf_batch(two_ids + missing_tw, period, ".TWO"))
    still = [i for i in ids if i not in out]
    for sid in still[:finmind_fallback_limit]:
        d = _finmind_price(sid)
        if len(d) >= 10:
            out[sid] = d
    lost = [i for i in ids if i not in out]
    if lost:
        LOG.warning("無法取得價格資料 %d 檔：%s", len(lost), lost[:15])
    return out


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_stock_data_robust(stock_id):
    """近 3 個月日線；取不到時回傳空 DataFrame（不再產生隨機假價格）。"""
    sid = str(stock_id).strip()
    d = fetch_prices_batch((sid,), "3mo").get(sid)
    return d if d is not None else pd.DataFrame()


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_stock_history_year(stock_id, market_type=""):
    """約兩年日線，供自身 52 週報酬分布使用；取不到回傳空 DataFrame。"""
    sid = str(stock_id).strip()
    d = fetch_prices_batch((sid,), "2y").get(sid)
    return d if d is not None else pd.DataFrame()


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_watchlist_snapshot():
    """AI 觀察清單的最新價量快照：Tab 1 / 3 / 4 共用，一次批次下載。"""
    prices = fetch_prices_batch(tuple(INDUSTRY_MAP.keys()), "3mo")
    rows = []
    for sid, df in prices.items():
        d = df.sort_values("date").reset_index(drop=True)
        if len(d) < 21:
            continue
        close = d["close"]
        vol = d["Trading_Volume"].fillna(0)
        c, prev = float(close.iloc[-1]), float(close.iloc[-2])
        ma5, ma10, ma20 = (float(close.tail(n).mean()) for n in (5, 10, 20))
        hi20, lo20 = float(d["max"].tail(20).max()), float(d["min"].tail(20).min())
        hi60, lo60 = float(d["max"].tail(60).max()), float(d["min"].tail(60).min())
        rows.append(
            {
                "StockID": sid,
                "StockName": STOCK_NAMES.get(sid, "個股"),
                "Industry": get_industry(sid),
                "Date": d["date"].iloc[-1],
                "Close": c,
                "PctChg": (c / prev - 1) * 100,
                "MA5": ma5, "MA10": ma10, "MA20": ma20,
                "Consolidation_Range": (hi20 - lo20) / lo20 if lo20 > 0 else None,
                "Position60": (c - lo60) / (hi60 - lo60) if hi60 > lo60 else None,
                "BIAS20": (c - ma20) / ma20 * 100 if ma20 else None,
                "Volume": float(vol.iloc[-1]),
                "Vol5": float(vol.tail(5).sum()),
                "VolAvg20Prev": float(vol.iloc[-21:-1].mean()),
                "Value": c * float(vol.iloc[-1]),
            }
        )
    df_all = pd.DataFrame(rows)
    if df_all.empty:
        return df_all, "", 0
    latest = df_all["Date"].max()
    stale = int((df_all["Date"] != latest).sum())
    return df_all[df_all["Date"] == latest].reset_index(drop=True), latest, stale


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_all_ai_sector_ranks():
    """各族群平均漲跌幅（全部來自真實收盤資料，缺資料的個股直接略過）。"""
    snap, _, _ = fetch_watchlist_snapshot()
    perf, details, stocks_map = {}, {}, {}
    if snap is None or snap.empty:
        return perf, details, stocks_map
    for sec, g in snap.groupby("Industry"):
        perf[sec] = float(g["PctChg"].mean())
        details[sec] = " / ".join(
            f"{get_stock_display_name(r.StockID)} ({r.PctChg:+.1f}%)" for r in g.itertuples()
        )
        stocks_map[sec] = ", ".join(get_stock_display_name(s) for s in g["StockID"])
    return perf, details, stocks_map


# ============================================================
# 法人 / 融資券 / 營收：共用計算
# ============================================================
def _load_inst(dl, sid, start_date, end_date):
    inst = dl.taiwan_stock_institutional_investors(
        stock_id=sid, start_date=start_date, end_date=end_date
    )
    if inst is None or inst.empty:
        return pd.DataFrame()
    inst = inst.copy()
    inst["date"] = pd.to_datetime(inst["date"], errors="coerce")
    inst["buy"] = pd.to_numeric(inst["buy"], errors="coerce").fillna(0)
    inst["sell"] = pd.to_numeric(inst["sell"], errors="coerce").fillna(0)
    inst["net"] = inst["buy"] - inst["sell"]
    return inst.dropna(subset=["date"])


def inst_daily_table(inst):
    """FinMind 法人資料每天有多列（外資/投信/自營商…）；先依日期彙總再算 N 日。"""
    if inst is None or len(inst) == 0:
        return pd.DataFrame()

    def grp(name):
        n = str(name)
        if n.startswith("Foreign"):
            return "foreign"
        if n == "Investment_Trust":
            return "trust"
        if n.startswith("Dealer"):
            return "dealer"
        return "other"

    d = inst[["date", "name", "net"]].copy()
    d["group"] = d["name"].map(grp)
    piv = d.pivot_table(index="date", columns="group", values="net", aggfunc="sum", fill_value=0.0)
    for c in ("foreign", "trust", "dealer"):
        if c not in piv.columns:
            piv[c] = 0.0
    piv["total"] = piv[["foreign", "trust", "dealer"]].sum(axis=1)
    return piv.sort_index()


def _load_margin(dl, sid, start_date, end_date):
    margin = dl.get_data(
        dataset="TaiwanStockMarginPurchaseShortSale",
        data_id=sid, start_date=start_date, end_date=end_date,
    )
    if margin is None or margin.empty:
        return pd.DataFrame()
    margin = margin.copy()
    margin["date"] = pd.to_datetime(margin["date"], errors="coerce")
    for col in [
        "MarginPurchaseTodayBalance", "ShortSaleTodayBalance",
        "MarginPurchaseBuy", "MarginPurchaseSell", "ShortSaleBuy", "ShortSaleSell",
    ]:
        if col in margin.columns:
            margin[col] = pd.to_numeric(margin[col], errors="coerce").fillna(0)
    return margin.dropna(subset=["date"])


def calc_balance_change(df, col, days=10):
    """餘額 N 個交易日變化率(%)；需要 N+1 筆資料。"""
    if df is None or len(df) == 0 or col not in df.columns:
        return None
    bal = pd.to_numeric(df.sort_values("date")[col], errors="coerce").dropna()
    if len(bal) <= days:
        return None
    base = bal.iloc[-days - 1]
    if base == 0:
        return None
    return float((bal.iloc[-1] / base - 1) * 100.0)


def calc_revenue_yoy(rev_df):
    """最新一個月營收對去年同月的年增率(%)；資料不足回傳 None。"""
    if rev_df is None or len(rev_df) == 0 or "revenue" not in rev_df.columns:
        return None
    d = rev_df.copy()
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d["revenue"] = pd.to_numeric(d["revenue"], errors="coerce")
    d = d.dropna(subset=["date", "revenue"])
    if {"revenue_year", "revenue_month"} <= set(d.columns):
        d["ry"] = pd.to_numeric(d["revenue_year"], errors="coerce")
        d["rm"] = pd.to_numeric(d["revenue_month"], errors="coerce")
    else:
        d["ry"], d["rm"] = d["date"].dt.year, d["date"].dt.month
    d = d.dropna(subset=["ry", "rm"]).sort_values(["ry", "rm"])
    if d.empty:
        return None
    last = d.iloc[-1]
    prev = d[(d["ry"] == last["ry"] - 1) & (d["rm"] == last["rm"])]
    if prev.empty or prev.iloc[-1]["revenue"] <= 0:
        return None
    return float((last["revenue"] / prev.iloc[-1]["revenue"] - 1) * 100.0)


def _streak_positive(series):
    n = 0
    for v in series.iloc[::-1]:
        if v > 0:
            n += 1
        else:
            break
    return n


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_trust_flow(ids, start_date, end_date):
    """Tab 1：投信近 5/10 日買賣超（股）與連續買超天數；失敗的個股不放進結果。"""
    ids = tuple(ids)
    dl = get_finmind_loader()

    def work(sid):
        try:
            tbl = inst_daily_table(_load_inst(dl, sid, start_date, end_date))
            if tbl.empty:
                return sid, None
            tr = tbl["trust"]
            return sid, {
                "trust_5d": float(tr.tail(5).sum()),
                "trust_10d": float(tr.tail(10).sum()),
                "trust_streak": int(_streak_positive(tr)),
                "last_date": tr.index[-1].strftime("%Y-%m-%d"),
            }
        except Exception as exc:
            LOG.warning("投信資料失敗 %s：%s", sid, exc)
            return sid, None

    with ThreadPoolExecutor(max_workers=5) as ex:
        results = list(ex.map(work, ids))
    return {sid: v for sid, v in results if v}


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_fundamental_chip(ids):
    """Tab 4：真實月營收 YoY、法人 5 日淨買超、融資 10 日變化；失敗欄位為 None。"""
    ids = tuple(ids)
    dl = get_finmind_loader()
    end = get_latest_trade_date()
    end_s = end.strftime("%Y-%m-%d")
    chip_start = (end - datetime.timedelta(days=45)).strftime("%Y-%m-%d")
    rev_start = (end - datetime.timedelta(days=460)).strftime("%Y-%m-%d")

    def work(sid):
        res = {"rev_yoy": None, "inst5": None, "margin_chg10": None}
        try:
            rev = dl.get_data(dataset="TaiwanStockMonthRevenue", data_id=sid,
                              start_date=rev_start, end_date=end_s)
            res["rev_yoy"] = calc_revenue_yoy(rev)
        except Exception as exc:
            LOG.warning("月營收失敗 %s：%s", sid, exc)
        try:
            tbl = inst_daily_table(_load_inst(dl, sid, chip_start, end_s))
            if len(tbl) >= 5:
                res["inst5"] = float(tbl["total"].tail(5).sum())
        except Exception as exc:
            LOG.warning("法人資料失敗 %s：%s", sid, exc)
        try:
            res["margin_chg10"] = calc_balance_change(
                _load_margin(dl, sid, chip_start, end_s), "MarginPurchaseTodayBalance", 10
            )
        except Exception as exc:
            LOG.warning("融資資料失敗 %s：%s", sid, exc)
        return sid, res

    with ThreadPoolExecutor(max_workers=4) as ex:
        results = list(ex.map(work, ids))
    return dict(results)


# ============================================================
# 🚨 處置股：官方資料源（解析器沿用原版）
# ============================================================
OFFICIAL_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/140 Safari/537.36"
    ),
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8",
    "Referer": "https://www.twse.com.tw/",
}


def normalize_text(value):
    if value is None:
        return ""
    if isinstance(value, float) and pd.isna(value):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def roc_or_western_date_to_date(value):
    """
    支援：
    115/09/18
    115-09-18
    115.09.18
    1150918
    2026/09/18
    2026-09-18
    20260918
    """
    s = normalize_text(value)
    if not s:
        return None
    s = s.replace("民國", "").strip()
    s = re.sub(r"\s+", "", s)
    # 先抓 YYYY/MM/DD 或 ROC/MM/DD
    m = re.search(r"^(\d{3,4})[./-](\d{1,2})[./-](\d{1,2})$", s)
    if m:
        y, mo, d = map(int, m.groups())
        if y < 1911:
            y += 1911
        try:
            return datetime.date(y, mo, d)
        except ValueError:
            return None
    # 再抓 7 碼 ROC YYYYMMDD
    if re.fullmatch(r"\d{7}", s):
        y = int(s[:3]) + 1911
        mo = int(s[3:5])
        d = int(s[5:7])
        try:
            return datetime.date(y, mo, d)
        except ValueError:
            return None
    # 再抓 8 碼西元 YYYYMMDD
    if re.fullmatch(r"\d{8}", s):
        y = int(s[:4])
        mo = int(s[4:6])
        d = int(s[6:8])
        try:
            return datetime.date(y, mo, d)
        except ValueError:
            return None
    return None


def parse_disposal_period(value):
    """
    支援：
    115/09/18～115/09/30
    115/09/18~115/09/30
    1150918~1150930
    2026/09/18~2026/09/30
    """
    raw = normalize_text(value)
    if not raw:
        return None, None, ""
    normalized = (
        raw.replace("至", "~")
        .replace("～", "~")
        .replace("—", "~")
        .replace("－", "~")
        .replace("–", "~")
    )
    parts = [p.strip() for p in normalized.split("~") if p.strip()]
    if len(parts) < 2:
        return None, None, raw
    start = roc_or_western_date_to_date(parts[0])
    end = roc_or_western_date_to_date(parts[1])
    if start is None or end is None:
        return None, None, raw
    display = f"{start:%Y-%m-%d}～{end:%Y-%m-%d}"
    return start, end, display


def find_dict_value(obj, aliases):
    if not isinstance(obj, dict):
        return ""
    # 先精準匹配
    for key in aliases:
        if key in obj:
            val = obj.get(key)
            if normalize_text(val):
                return normalize_text(val)
    # 再做「去符號、去空白」後比對
    cleaned = {
        re.sub(r"[\s_\-./]", "", str(k).lower()): v for k, v in obj.items()
    }
    for alias in aliases:
        a = re.sub(r"[\s_\-./]", "", str(alias).lower())
        if a in cleaned and normalize_text(cleaned[a]):
            return normalize_text(cleaned[a])
    return ""


def find_period_in_text(text):
    text = normalize_text(text)
    if not text:
        return None, None, ""
    patterns = [
        r"(\d{3,4}/\d{1,2}/\d{1,2})\s*[～~至-]\s*(\d{3,4}/\d{1,2}/\d{1,2})",
        r"(\d{7})\s*[～~至-]\s*(\d{7})",
        r"(\d{8})\s*[～~至-]\s*(\d{8})",
    ]
    for pattern in patterns:
        m = re.search(pattern, text)
        if m:
            return parse_disposal_period(f"{m.group(1)}~{m.group(2)}")
    return None, None, ""


def infer_disposal_period_from_row_values(values):
    for value in values:
        start, end, display = parse_disposal_period(value)
        if start and end:
            return start, end, display
        start, end, display = find_period_in_text(value)
        if start and end:
            return start, end, display
    return None, None, ""


def classify_status(start_date, end_date, latest_trade_date, next_trade_date):
    if not start_date or not end_date:
        return "日期待確認"
    if start_date <= latest_trade_date <= end_date:
        return "處置中"
    if latest_trade_date < start_date <= next_trade_date and end_date >= next_trade_date:
        return "次一營業日生效"
    if end_date < latest_trade_date:
        return "已結束"
    if start_date > next_trade_date:
        return "尚未生效"
    return "日期待確認"


def build_record(
    market,
    code,
    name,
    publication_date="",
    period="",
    reason="",
    measure="",
    detail="",
    note="",
    raw=None,
):
    code = re.sub(r"\D", "", normalize_text(code))
    name = normalize_text(name)
    if len(code) != 4:
        return None
    start_date, end_date, period_display = parse_disposal_period(period)
    if not start_date or not end_date:
        # 可能 period 本身不是單獨欄位，從其他文字再找一次
        all_text = " ".join(
            [normalize_text(x) for x in [period, reason, measure, detail, note]]
        )
        start_date, end_date, period_display = find_period_in_text(all_text)
    return {
        "stock_id": code,
        "stock_name": name or STOCK_NAMES.get(code, "未知"),
        "market": market,
        "announce_date": normalize_text(publication_date),
        "start_date": start_date,
        "end_date": end_date,
        "start_dt": start_date.strftime("%Y-%m-%d") if start_date else "",
        "end_dt": end_date.strftime("%Y-%m-%d") if end_date else "",
        "period": period_display,
        "reason": normalize_text(reason),
        "measure": normalize_text(measure),
        "detail": normalize_text(detail),
        "note": normalize_text(note),
        "raw": raw or {},
    }


def parse_twse_disposal_json(payload):
    """
    TWSE /rwd/zh/announcement/punish?response=json
    現行格式通常含：
    fields = [編號, 公布日期, 證券代號, 證券名稱, 累計, 處置條件,
              處置起迄時間, 處置措施, 處置內容, 備註]
    """
    records = []
    tables = payload.get("tables") if isinstance(payload, dict) else None
    if tables:
        target = None
        for table in tables:
            fields = table.get("fields", [])
            if "證券代號" in fields and (
                "處置起迄時間" in fields or "處置起訖時間" in fields
            ):
                target = table
                break
        if target is not None:
            fields = target.get("fields", [])
            rows = target.get("data", [])
            field_map = {str(v).strip(): i for i, v in enumerate(fields)}
            def get_col(row, *names):
                for name in names:
                    idx = field_map.get(name)
                    if idx is not None and idx < len(row):
                        return row[idx]
                return ""
            for row in rows:
                code = get_col(row, "證券代號")
                name = get_col(row, "證券名稱")
                publication_date = get_col(row, "公布日期")
                reason = get_col(row, "處置條件")
                period = get_col(row, "處置起迄時間", "處置起訖時間")
                measure = get_col(row, "處置措施")
                detail = get_col(row, "處置內容")
                note = get_col(row, "備註")
                rec = build_record(
                    market="上市",
                    code=code,
                    name=name,
                    publication_date=publication_date,
                    period=period,
                    reason=reason,
                    measure=measure,
                    detail=detail,
                    note=note,
                    raw=dict(zip(fields, row)),
                )
                if rec:
                    records.append(rec)
            return records
    # 相容較扁平的 data 結構
    rows = payload.get("data", []) if isinstance(payload, dict) else []
    fields = payload.get("fields", []) if isinstance(payload, dict) else []
    if rows and fields:
        field_map = {str(v).strip(): i for i, v in enumerate(fields)}
        def get_flat(row, *names):
            for name in names:
                idx = field_map.get(name)
                if idx is not None and idx < len(row):
                    return row[idx]
            return ""
        for row in rows:
            rec = build_record(
                market="上市",
                code=get_flat(row, "證券代號"),
                name=get_flat(row, "證券名稱"),
                publication_date=get_flat(row, "公布日期"),
                period=get_flat(row, "處置起迄時間", "處置起訖時間"),
                reason=get_flat(row, "處置條件"),
                measure=get_flat(row, "處置措施"),
                detail=get_flat(row, "處置內容"),
                note=get_flat(row, "備註"),
                raw=dict(zip(fields, row)),
            )
            if rec:
                records.append(rec)
    return records


def parse_tpex_disposal_json(payload):
    """
    優先處理 TPEx OpenAPI:
    https://www.tpex.org.tw/openapi/v1/tpex_disposal_information
    不假設固定欄位位置，改用欄位名稱 alias 解析。
    """
    records = []
    if isinstance(payload, dict):
        if isinstance(payload.get("data"), list):
            rows = payload["data"]
        elif isinstance(payload.get("aaData"), list):
            rows = payload["aaData"]
        else:
            rows = []
    elif isinstance(payload, list):
        rows = payload
    else:
        rows = []
    code_aliases = [
        "SecuritiesCompanyCode",
        "SecuritiesCode",
        "SecurityCode",
        "股票代號",
        "證券代號",
        "代號",
    ]
    name_aliases = [
        "CompanyName",
        "SecuritiesCompanyName",
        "SecurityName",
        "股票名稱",
        "證券名稱",
        "名稱",
    ]
    period_aliases = [
        "DispositionPeriod",
        "DisposalPeriod",
        "DispositionDate",
        "DisposalDate",
        "處置期間",
        "處置起迄時間",
        "處置起訖時間",
    ]
    reason_aliases = [
        "DisposalCondition",
        "DispositionCondition",
        "Condition",
        "處置條件",
        "處置原因",
    ]
    measure_aliases = [
        "DisposalMeasure",
        "DispositionMeasure",
        "Measure",
        "處置措施",
    ]
    detail_aliases = [
        "DisposalContent",
        "DispositionContent",
        "Content",
        "處置內容",
    ]
    announce_aliases = [
        "AnnouncementDate",
        "PublishDate",
        "Date",
        "公布日期",
        "公告日期",
    ]
    note_aliases = ["Note", "備註", "Remarks"]
    for row in rows:
        if isinstance(row, dict):
            code = find_dict_value(row, code_aliases)
            name = find_dict_value(row, name_aliases)
            period = find_dict_value(row, period_aliases)
            reason = find_dict_value(row, reason_aliases)
            measure = find_dict_value(row, measure_aliases)
            detail = find_dict_value(row, detail_aliases)
            announce = find_dict_value(row, announce_aliases)
            note = find_dict_value(row, note_aliases)
            if not period:
                # 某些版本會把日期拆成 start/end 欄位
                start_raw = find_dict_value(
                    row,
                    [
                        "StartDate",
                        "DispositionStartDate",
                        "處置開始日",
                        "處置起始日",
                    ],
                )
                end_raw = find_dict_value(
                    row,
                    [
                        "EndDate",
                        "DispositionEndDate",
                        "處置結束日",
                        "處置終止日",
                    ],
                )
                if start_raw and end_raw:
                    period = f"{start_raw}~{end_raw}"
            rec = build_record(
                market="上櫃",
                code=code,
                name=name,
                publication_date=announce,
                period=period,
                reason=reason,
                measure=measure,
                detail=detail,
                note=note,
                raw=row,
            )
            if rec:
                records.append(rec)
        elif isinstance(row, (list, tuple)):
            # 相容舊版 TPEx aaData：
            # 不把 row[2]/row[3] 強制當成日期，而是掃整列找可解析期間。
            values = [normalize_text(x) for x in row]
            start, end, period = infer_disposal_period_from_row_values(values)
            # 常見舊格式第一、二欄為代號、名稱；仍做驗證
            code = values[0] if len(values) > 0 else ""
            name = values[1] if len(values) > 1 else ""
            rec = build_record(
                market="上櫃",
                code=code,
                name=name,
                period=period,
                reason="；".join(values),
                raw={"row": values},
            )
            if rec:
                records.append(rec)
    return records


def safe_get_json(url, session=None, timeout=15, retries=2):
    session = session or requests.Session()
    last_error = None
    for attempt in range(retries + 1):
        try:
            resp = session.get(
                url,
                headers=OFFICIAL_HEADERS,
                timeout=timeout,
            )
            resp.raise_for_status()
            return resp.json(), resp.status_code
        except Exception as exc:
            last_error = exc
            if attempt < retries:
                continue
    raise RuntimeError(f"{url}：{last_error}")


def get_finmind_token():
    """Read FinMind token from Streamlit Secrets or environment."""
    token = os.getenv("FINMIND_TOKEN", "").strip()
    if token:
        return token
    try:
        token = str(st.secrets.get("FINMIND_TOKEN", "")).strip()
    except Exception:
        token = ""
    return token


@st.cache_resource(show_spinner=False)
def get_finmind_loader():
    token = get_finmind_token()
    dl = DataLoader()
    if token:
        dl.login_by_token(api_token=token)
    return dl


@st.cache_data(ttl=86400, show_spinner=False)
def fetch_finmind_stock_market_map():
    """
    TaiwanStockInfo：用最新 date 判斷目前市場別。
    FinMind 官方文件說明：同一股票若曾由興櫃轉上市/上櫃，
    會保留歷史列，因此必須取同一 stock_id 最新 date 那列。
    """
    try:
        dl = get_finmind_loader()
        info = dl.taiwan_stock_info()
        if info is None or info.empty:
            return pd.DataFrame()
        info = info.copy()
        info["date"] = pd.to_datetime(info["date"], errors="coerce")
        info = info.dropna(subset=["date"])
        info = info.sort_values("date").drop_duplicates(
            subset=["stock_id"], keep="last"
        )
        if "industry_category" not in info.columns:
            info["industry_category"] = ""
        info = info[["stock_id", "stock_name", "type", "industry_category"]].copy()
        info["stock_id"] = info["stock_id"].astype(str).str.strip()
        info["industry_category"] = info["industry_category"].fillna("").astype(str).str.strip()
        return info
    except Exception:
        return pd.DataFrame()


def parse_finmind_disposal_dataframe(df):
    """Normalize FinMind TaiwanStockDispositionSecuritiesPeriod."""
    if df is None or df.empty:
        return pd.DataFrame()
    df = df.copy()
    required = [
        "date",
        "stock_id",
        "stock_name",
        "disposition_cnt",
        "condition",
        "measure",
        "period_start",
        "period_end",
    ]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"FinMind 處置資料缺少欄位：{missing}")
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df["period_start_date"] = pd.to_datetime(
        df["period_start"], errors="coerce"
    ).dt.date
    df["period_end_date"] = pd.to_datetime(
        df["period_end"], errors="coerce"
    ).dt.date
    df["stock_id"] = df["stock_id"].astype(str).str.strip()
    df["stock_name"] = df["stock_name"].astype(str).str.strip()
    df["condition"] = df["condition"].fillna("").astype(str).str.strip()
    df["measure"] = df["measure"].fillna("").astype(str).str.strip()
    # 用 disposition_cnt 判斷處置次數，而不是從中文文字猜。
    df["disposition_cnt"] = pd.to_numeric(
        df["disposition_cnt"], errors="coerce"
    ).fillna(0).astype(int)
    return df


def finmind_records_to_app(df):
    """Convert normalized FinMind data to the app's common record schema."""
    if df is None or df.empty:
        return []
    info = fetch_finmind_stock_market_map()
    if not info.empty:
        market_map = info.set_index("stock_id")["type"].to_dict()
        name_map = info.set_index("stock_id")["stock_name"].to_dict()
    else:
        market_map = {}
        name_map = {}
    records = []
    for _, row in df.iterrows():
        sid = str(row["stock_id"]).strip()
        market_type = market_map.get(sid, "")
        # 使用者目前 TAB 2 以 TWSE / TPEx 為主；興櫃資料先排除。
        if market_type not in {"twse", "tpex"}:
            continue
        start_date = row["period_start_date"]
        end_date = row["period_end_date"]
        announce = row["date"].date() if pd.notna(row["date"]) else None
        if not start_date or not end_date:
            continue
        market = "上市" if market_type == "twse" else "上櫃"
        name = str(row["stock_name"]).strip() or str(
            name_map.get(sid, STOCK_NAMES.get(sid, "未知"))
        )
        records.append(
            {
                "stock_id": sid,
                "stock_name": name,
                "market": market,
                "announce_date": (
                    announce.strftime("%Y-%m-%d") if announce else ""
                ),
                "start_date": start_date,
                "end_date": end_date,
                "start_dt": start_date.strftime("%Y-%m-%d"),
                "end_dt": end_date.strftime("%Y-%m-%d"),
                "period": f"{start_date:%Y-%m-%d}～{end_date:%Y-%m-%d}",
                "reason": str(row["condition"]).strip(),
                "measure": str(row["measure"]).strip(),
                "detail": "",
                "note": f"累計第 {int(row['disposition_cnt'])} 次",
                "disposition_cnt": int(row["disposition_cnt"]),
                "source": "FinMind TaiwanStockDispositionSecuritiesPeriod",
            }
        )
    return records


@st.cache_data(ttl=900, show_spinner=False)
def fetch_finmind_disposal_records(refresh_key):
    """
    Primary source for TAB 2.
    FinMind currently documents TaiwanStockDispositionSecuritiesPeriod as:
    - covering TWSE / TPEx / ESB
    - update window Mon-Sat 20:00-23:00
    - providing announcement date, cumulative count, condition, measure,
      period_start and period_end
    """
    _ = refresh_key
    token = get_finmind_token()
    if not token:
        raise RuntimeError(
            "尚未設定 FINMIND_TOKEN。此資料集的『單次取得全市場資料』"
            "需要 FinMind Backer/Sponsor 權限，請在 Streamlit Secrets"
            "加入 FINMIND_TOKEN。"
        )
    end_date = get_latest_trade_date()
    start_date = end_date - datetime.timedelta(days=365)
    dl = get_finmind_loader()
    df = dl.taiwan_stock_disposition_securities_period(
        start_date=start_date.strftime("%Y-%m-%d"),
        end_date=end_date.strftime("%Y-%m-%d"),
    )
    normalized = parse_finmind_disposal_dataframe(df)
    return finmind_records_to_app(normalized)


def safe_get_text(url, session=None, timeout=15, retries=1, params=None):
    """HTTP helper for official CSV/HTML sources."""
    session = session or requests.Session()
    last_error = None
    for _ in range(retries + 1):
        try:
            resp = session.get(
                url,
                headers=OFFICIAL_HEADERS,
                timeout=timeout,
                params=params,
            )
            resp.raise_for_status()
            return resp.text, resp.status_code, resp.headers
        except Exception as exc:
            last_error = exc
    raise RuntimeError(f"{url}：{last_error}")


def parse_tpex_disposal_csv_text(text):
    """
    TPEx official CSV export.
    The web endpoint can return CSV even when the JSON/API endpoint is 403.
    We do NOT assume row[2]/row[3] date positions; instead inspect headers.
    """
    if not text or len(text.strip()) < 5:
        return []
    raw = text.lstrip("\ufeff")
    # Try UTF-8 first; requests.text may already be decoded correctly.
    from io import StringIO
    frames = []
    for encoding in [None, "utf-8", "big5"]:
        try:
            if encoding is None:
                df = pd.read_csv(StringIO(raw), dtype=str)
            else:
                df = pd.read_csv(
                    StringIO(raw.encode("utf-8", errors="ignore").decode(encoding, errors="ignore")),
                    dtype=str,
                )
            if len(df.columns) >= 3:
                frames.append(df)
                break
        except Exception:
            continue
    if not frames:
        return []
    df = frames[0].fillna("")
    df.columns = [normalize_text(c) for c in df.columns]
    def col_by_alias(aliases):
        exact = {c: c for c in df.columns}
        for alias in aliases:
            if alias in exact:
                return alias
        normalized = {
            re.sub(r"[\s_\-./]", "", c.lower()): c for c in df.columns
        }
        for alias in aliases:
            k = re.sub(r"[\s_\-./]", "", alias.lower())
            if k in normalized:
                return normalized[k]
        return None
    code_col = col_by_alias(["證券代號", "代號", "SecuritiesCode"])
    name_col = col_by_alias(["證券名稱", "證券英文名稱", "名稱", "CompanyName"])
    announce_col = col_by_alias(["公布日期", "公告日期", "AnnouncementDate"])
    start_col = col_by_alias(["處置開始日期", "處置起始日", "StartDate"])
    end_col = col_by_alias(["處置結束日期", "處置終止日", "EndDate"])
    reason_col = col_by_alias(["處置原因", "處置條件", "Condition"])
    measure_col = col_by_alias(["處置內容", "處置措施", "Measure"])
    # 一些匯出格式可能直接只有「處置起訖時間」欄。
    period_col = col_by_alias(["處置起訖時間", "處置起迄時間", "處置期間"])
    if not code_col or not name_col:
        return []
    records = []
    for _, row in df.iterrows():
        code = normalize_text(row.get(code_col, ""))
        code = re.sub(r"\D", "", code)
        if len(code) != 4:
            continue
        start_date = (
            roc_or_western_date_to_date(row.get(start_col, ""))
            if start_col
            else None
        )
        end_date = (
            roc_or_western_date_to_date(row.get(end_col, ""))
            if end_col
            else None
        )
        if (not start_date or not end_date) and period_col:
            start_date, end_date, _ = parse_disposal_period(
                row.get(period_col, "")
            )
        if not start_date or not end_date:
            continue
        records.append(
            {
                "stock_id": code,
                "stock_name": normalize_text(row.get(name_col, "")),
                "market": "上櫃",
                "announce_date": normalize_text(
                    row.get(announce_col, "") if announce_col else ""
                ),
                "start_date": start_date,
                "end_date": end_date,
                "start_dt": start_date.strftime("%Y-%m-%d"),
                "end_dt": end_date.strftime("%Y-%m-%d"),
                "period": f"{start_date:%Y-%m-%d}～{end_date:%Y-%m-%d}",
                "reason": normalize_text(
                    row.get(reason_col, "") if reason_col else ""
                ),
                "measure": normalize_text(
                    row.get(measure_col, "") if measure_col else ""
                ),
                "detail": "",
                "note": "",
                "disposition_cnt": None,
                "source": "TPEx official CSV",
            }
        )
    return records


def fetch_tpex_official_csv_records(session):
    """
    Official TPEx CSV export endpoint.
    The same endpoint is linked from data.gov.tw's TPEx disposition dataset.
    """
    page_url = "https://www.tpex.org.tw/zh-tw/announce/market/disposal.html"
    csv_url = (
        "https://www.tpex.org.tw/web/bulletin/"
        "disposal_information/disposal_information_result.php"
    )
    # Establish a session/cookie first; some TPEx edge layers require the page visit.
    try:
        session.get(
            page_url,
            headers=OFFICIAL_HEADERS,
            timeout=12,
        )
    except Exception:
        pass
    csv_headers = dict(OFFICIAL_HEADERS)
    csv_headers.update(
        {
            "Referer": page_url,
            "Origin": "https://www.tpex.org.tw",
            "Accept": "text/csv,application/octet-stream,text/plain,*/*",
        }
    )
    resp = session.get(
        csv_url,
        headers=csv_headers,
        params={"l": "zh-tw", "o": "data"},
        timeout=15,
    )
    resp.raise_for_status()
    # Try to decode common encodings used by Taiwanese official CSVs.
    raw_bytes = resp.content
    candidates = []
    for enc in ["utf-8-sig", "utf-8", "big5", "cp950"]:
        try:
            candidates.append(raw_bytes.decode(enc))
        except Exception:
            pass
    for text in candidates:
        records = parse_tpex_disposal_csv_text(text)
        if records:
            return records
    raise RuntimeError("TPEx official CSV 回傳內容無法解析")


def get_disposal_refresh_key():
    """
    17:00 後每 10 分鐘形成新的 cache key。
    FinMind 的處置資料目前官方文件標示更新視窗約 20:00-23:00，
    因此傍晚後持續更新即可。
    """
    now = taipei_now()
    if now.hour >= 17:
        bucket_minute = (now.minute // 10) * 10
        return now.strftime("%Y-%m-%d") + f"-{now.hour:02d}-{bucket_minute:02d}"
    return now.strftime("%Y-%m-%d-preclose")


def _periods_overlap(a_start, a_end, b_start, b_end):
    return a_start <= b_end and b_start <= a_end


@st.cache_data(ttl=600, show_spinner=False)
def fetch_all_disposal_stocks(refresh_key):
    """
    全市場處置股來源策略：
    1. 主資料：FinMind TaiwanStockDispositionSecuritiesPeriod（需 FINMIND_TOKEN）
    2. 補漏 / 驗證：TWSE 官方 JSON、TPEx 官方 CSV
       - 同一檔股票若期間重疊就視為同一事件，以 FinMind 為準；
         日期不一致時不重複列出，改在『來源狀態』提示差異（可能是延長或提前解除）。
    不會插入任何虛構資料。
    """
    _ = refresh_key
    session = requests.Session()
    primary_records, twse_records, tpex_records = [], [], []
    errors, sources_used, mismatches = [], [], []

    try:
        primary_records = fetch_finmind_disposal_records(refresh_key)
        if primary_records:
            sources_used.append("FinMind TaiwanStockDispositionSecuritiesPeriod")
    except Exception as exc:
        errors.append(f"FinMind：{exc}")

    twse_url = "https://www.twse.com.tw/rwd/zh/announcement/punish?response=json"
    try:
        payload, _ = safe_get_json(twse_url, session=session)
        twse_records = parse_twse_disposal_json(payload)
        if twse_records:
            sources_used.append("TWSE official JSON")
    except Exception as exc:
        errors.append(f"TWSE：{exc}")

    try:
        tpex_records = fetch_tpex_official_csv_records(session)
        if tpex_records:
            sources_used.append("TPEx official CSV")
    except Exception as exc:
        errors.append(f"TPEx official CSV：{exc}")

    records = list(primary_records)
    primary_by_id = {}
    for r in primary_records:
        primary_by_id.setdefault(r["stock_id"], []).append(r)

    def merge_official(official, label):
        for r in official:
            r["source"] = label
            same = primary_by_id.get(r["stock_id"], [])
            overlap = [
                p for p in same
                if _periods_overlap(p["start_date"], p["end_date"], r["start_date"], r["end_date"])
            ]
            if not overlap:
                records.append(r)
            elif all((p["start_dt"], p["end_dt"]) != (r["start_dt"], r["end_dt"]) for p in overlap):
                mismatches.append(
                    f"資料差異 {r['stock_id']} {r['stock_name']}：FinMind {overlap[0]['period']} "
                    f"≠ {label} {r['period']}（以 FinMind 為準，請與官方公告核對）"
                )

    merge_official(twse_records, "TWSE official JSON")
    merge_official(tpex_records, "TPEx official CSV")
    errors.extend(mismatches[:10])

    df = pd.DataFrame(records)
    if df.empty:
        meta = {
            "last_refresh": taipei_now().strftime("%Y-%m-%d %H:%M:%S"),
            "official_fetch_ok": False,
            "source_counts": {"上市": 0, "上櫃": 0},
            "errors": errors,
            "sources_used": sources_used,
            "finmind_token_configured": bool(get_finmind_token()),
        }
        return df, meta

    df["start_date"] = pd.to_datetime(df["start_date"], errors="coerce").dt.date
    df["end_date"] = pd.to_datetime(df["end_date"], errors="coerce").dt.date
    df = df.dropna(subset=["start_date", "end_date"])
    # 排除 ETF（00 開頭）等非個股
    df = df[~df["stock_id"].astype(str).str.startswith("00")]
    df = df.drop_duplicates(subset=["market", "stock_id", "start_dt", "end_dt"], keep="first").reset_index(drop=True)
    if "disposition_cnt" not in df.columns:
        df["disposition_cnt"] = None

    latest_trade_date = get_latest_trade_date()
    next_trade_date = get_next_calendar_business_date(latest_trade_date)
    df["status"] = df.apply(
        lambda r: classify_status(r.get("start_date"), r.get("end_date"), latest_trade_date, next_trade_date),
        axis=1,
    )
    df = df[df["status"].isin(["處置中", "次一營業日生效"])].copy()
    df["source_display"] = df.apply(lambda row: row.get("source", "未知"), axis=1)
    status_order = {"處置中": 0, "次一營業日生效": 1}
    df["_status_order"] = df["status"].map(status_order).fillna(99)
    df = (
        df.sort_values(by=["_status_order", "start_date", "market", "stock_id"])
        .drop(columns=["_status_order"])
        .reset_index(drop=True)
    )
    meta = {
        "last_refresh": taipei_now().strftime("%Y-%m-%d %H:%M:%S"),
        "official_fetch_ok": True,
        "source_counts": {
            "上市": int((df["market"] == "上市").sum()),
            "上櫃": int((df["market"] == "上櫃").sum()),
        },
        "errors": errors,
        "sources_used": sources_used,
        "finmind_token_configured": bool(get_finmind_token()),
        "latest_trade_date": latest_trade_date.strftime("%Y-%m-%d"),
        "next_trade_date": next_trade_date.strftime("%Y-%m-%d"),
        "source_note": "主資料：FinMind TaiwanStockDispositionSecuritiesPeriod；官方補漏/驗證：TWSE JSON、TPEx CSV",
    }
    return df, meta


# ============================================================
# 分析工具（沿用原版）
# ============================================================


def get_official_industry_context(stock_id, market):
    """由 FinMind TaiwanStockInfo 取得目前官方產業分類與同市場 peer。"""
    info = fetch_finmind_stock_market_map()
    if info is None or info.empty:
        return {"industry_category": "", "market_type": "", "peer_info": pd.DataFrame()}
    sid = str(stock_id).strip()
    target = info[info["stock_id"] == sid]
    if target.empty:
        return {
            "industry_category": "",
            "market_type": "twse" if market == "上市" else "tpex",
            "peer_info": pd.DataFrame(),
        }
    row = target.iloc[-1]
    industry = str(row.get("industry_category", "")).strip()
    market_type = str(row.get("type", "")).strip()
    excluded = {"ETF", "大盤", "Index", "所有證券", "權證"}
    peers = info[
        info["industry_category"].astype(str).str.strip().eq(industry)
        & info["type"].astype(str).str.strip().eq(market_type)
        & ~info["industry_category"].astype(str).str.strip().isin(excluded)
        & info["stock_id"].astype(str).str.fullmatch(r"\d{4}")
    ].copy()
    return {"industry_category": industry, "market_type": market_type, "peer_info": peers}


def score_relative_return(value, full_scale=15.0):
    """初版 heuristic：相對報酬映射到 0-100，待回測校準。"""
    if value is None:
        return 50.0
    return float(max(0.0, min(100.0, 50.0 + (value / full_scale) * 50.0)))


def score_volatility(volatility20):
    if volatility20 is None:
        return 50.0
    if volatility20 <= 35:
        return 90.0
    if volatility20 <= 50:
        return 75.0
    if volatility20 <= 70:
        return 60.0
    if volatility20 <= 90:
        return 40.0
    if volatility20 <= 110:
        return 20.0
    return 5.0


def analyze_market_regime(df_benchmark):
    """加權指數只負責判斷 Market Regime，不做個股 peer RS。"""
    out = {
        "score": 50.0,
        "label": "↔️ 震盪",
        "5日報酬": None,
        "20日報酬": None,
        "signals": [],
    }
    if df_benchmark is None or df_benchmark.empty:
        out["signals"].append("⚠️ 無法取得加權指數資料")
        return out
    bm = df_benchmark.copy().sort_values("date")
    bm["close"] = pd.to_numeric(bm["close"], errors="coerce")
    bm = bm.dropna(subset=["close"])
    if len(bm) < 60:
        return out
    ret5 = pct_return(bm["close"], 5)
    ret20 = pct_return(bm["close"], 20)
    ma20 = float(bm["close"].tail(20).mean())
    ma60 = float(bm["close"].tail(60).mean())
    latest = float(bm["close"].iloc[-1])
    score = 50.0
    if ret5 is not None:
        score += 15 if ret5 > 0 else -15
        out["signals"].append(f"大盤5日：{ret5:+.2f}%")
    if ret20 is not None:
        score += 15 if ret20 > 0 else -15
        out["signals"].append(f"大盤20日：{ret20:+.2f}%")
    if latest > ma20:
        score += 10
        out["signals"].append("大盤 > 20MA")
    else:
        score -= 10
        out["signals"].append("大盤 < 20MA")
    if ma20 > ma60:
        score += 10
        out["signals"].append("20MA > 60MA")
    else:
        score -= 10
        out["signals"].append("20MA < 60MA")
    score = max(0.0, min(100.0, score))
    if score >= 75:
        label = "🔥 Risk-On"
    elif score >= 60:
        label = "↗️ 偏多"
    elif score >= 40:
        label = "↔️ 震盪"
    elif score >= 25:
        label = "↘️ 偏空"
    else:
        label = "🔴 Risk-Off"
    out.update({"score": round(score), "label": label, "5日報酬": ret5, "20日報酬": ret20})
    return out


def safe_float(value, default=None):
    """
    安全地把數值轉成 float；NaN / None / 無法轉換時回傳 default。
    """
    try:
        x = float(value)
        if pd.isna(x):
            return default
        return x
    except Exception:
        return default


def pct_return(series, periods):
    """
    計算最近 periods 個交易期的報酬率。
    回傳百分比，例如 5.2 表示 +5.2%。
    """
    if series is None or len(series) <= periods:
        return None
    first = pd.to_numeric(series.iloc[-periods - 1], errors="coerce")
    last = pd.to_numeric(series.iloc[-1], errors="coerce")
    if pd.isna(first) or pd.isna(last) or first == 0:
        return None
    return (last / first - 1.0) * 100.0


def fmt_pct(value):
    return "—" if value is None else f"{value:+.2f}%"


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_taiex_benchmark():
    """
    取得台股加權指數作為 Market Regime 基準。
    本函式只負責「市場環境」，不再把大盤當作個股 Relative Strength。
    """
    try:
        df = yf.download(
            "^TWII",
            period="2y",
            progress=False,
            auto_adjust=False,
        )
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        if df is None or df.empty:
            return pd.DataFrame()
        df = df.reset_index()
        df.rename(
            columns={
                "Date": "date",
                "Close": "close",
            },
            inplace=True,
        )
        if "date" not in df.columns or "close" not in df.columns:
            return pd.DataFrame()
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
        df["close"] = pd.to_numeric(df["close"], errors="coerce")
        return (
            df.dropna(subset=["date", "close"])[["date", "close"]]
            .sort_values("date")
            .reset_index(drop=True)
        )
    except Exception:
        return pd.DataFrame()


def draw_kline(df_stock, stock_info_str, start_dt=None, end_dt=None):
    df_stock = df_stock.sort_values("date")
    fig = go.Figure(
        data=[
            go.Candlestick(
                x=df_stock["date"],
                open=df_stock["open"],
                high=df_stock["max"],
                low=df_stock["min"],
                close=df_stock["close"],
                increasing_line_color="#d62728",
                decreasing_line_color="#2ca02c",
                name="K線",
            )
        ]
    )
    fig.update_layout(
        title=f"【{stock_info_str}】近 60 日 K 線圖",
        xaxis_title="日期",
        yaxis_title="價格",
        xaxis_rangeslider_visible=False,
        height=380,
        margin=dict(l=20, r=20, t=40, b=20),
        hovermode="x unified",
    )
    return fig


def _clean_close_df(df):
    d = df.copy()
    d["date"] = pd.to_datetime(d["date"], errors="coerce")
    d["close"] = pd.to_numeric(d["close"], errors="coerce")
    return d.dropna(subset=["date", "close"]).sort_values("date").reset_index(drop=True)


def calc_market_daily_pr_features(df_stock, df_benchmark, lookback_days=252, min_hist=120):
    """
    當日漲跌幅 PR（皆排除當日，避免 look-ahead）：
    - stock_pr_own_52w：個股當日報酬 在『個股自身』過去約 252 日日報酬分布的百分位
    - market_today_pr ：大盤當日報酬 在『大盤自身』過去約 252 日日報酬分布的百分位
    - pr_gap = 個股 PR − 大盤 PR
    這樣兩邊各自用自己的波動度標準化；舊版拿高波動的處置股對大盤的低波動分布，PR 幾乎永遠接近 99。
    """
    out = {
        "stock_daily_return": None, "market_daily_return": None, "excess_daily_return": None,
        "stock_pr_own_52w": None, "market_today_pr": None, "pr_gap": None,
        "stock_daily_history_count": 0, "market_daily_history_count": 0,
    }
    if df_stock is None or df_stock.empty or df_benchmark is None or df_benchmark.empty:
        return out
    stock, market = _clean_close_df(df_stock), _clean_close_df(df_benchmark)
    if len(stock) < min_hist + 2 or len(market) < min_hist + 2:
        return out
    stock["daily_return"] = stock["close"].pct_change() * 100.0
    market["daily_return"] = market["close"].pct_change() * 100.0
    latest_date = stock["date"].iloc[-1]
    stock_ret = safe_float(stock["daily_return"].iloc[-1])
    same_day = market[market["date"] == latest_date]
    if stock_ret is None or same_day.empty:
        return out  # 大盤沒有同一天的資料時不拿別天硬比
    m_idx = int(same_day.index[-1])
    market_ret = safe_float(market.loc[m_idx, "daily_return"])
    s_hist = stock["daily_return"].iloc[:-1].dropna().tail(lookback_days)
    m_hist = market["daily_return"].iloc[:m_idx].dropna().tail(lookback_days)
    if market_ret is None or len(s_hist) < min_hist or len(m_hist) < min_hist:
        return out
    stock_pr = float((s_hist <= stock_ret).mean() * 100.0)
    market_pr = float((m_hist <= market_ret).mean() * 100.0)
    out.update(
        {
            "stock_daily_return": stock_ret, "market_daily_return": market_ret,
            "excess_daily_return": stock_ret - market_ret,
            "stock_pr_own_52w": stock_pr, "market_today_pr": market_pr,
            "pr_gap": stock_pr - market_pr,
            "stock_daily_history_count": int(len(s_hist)),
            "market_daily_history_count": int(len(m_hist)),
        }
    )
    return out


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_peer_price_data(peer_ids, start_date, end_date, market_type=""):
    """同族群日線：先用 yfinance 批次（同市場同後綴），缺的再向 FinMind 補。"""
    peer_ids = tuple(sorted({str(x).strip() for x in peer_ids if str(x).strip()}))
    if not peer_ids:
        return pd.DataFrame()
    start_ts, end_ts = pd.to_datetime(start_date), pd.to_datetime(end_date)
    frames = []
    got = _yf_batch(peer_ids, "6mo", ".TWO" if market_type == "tpex" else ".TW")
    for sid, d in got.items():
        dd = d[["date", "close"]].copy()
        dd["date"] = pd.to_datetime(dd["date"])
        dd = dd[(dd["date"] >= start_ts) & (dd["date"] <= end_ts)]
        if not dd.empty:
            dd["stock_id"] = sid
            frames.append(dd)
    missing = [i for i in peer_ids if i not in got]
    if missing:
        try:
            dl = get_finmind_loader()
            df = dl.taiwan_stock_daily(
                stock_id_list=missing[:80], start_date=start_date, end_date=end_date, use_async=True
            )
            if df is not None and not df.empty:
                df = df.copy()
                df["date"] = pd.to_datetime(df["date"], errors="coerce")
                df["stock_id"] = df["stock_id"].astype(str).str.strip()
                df["close"] = pd.to_numeric(df["close"], errors="coerce")
                frames.append(df.dropna(subset=["date", "close"])[["date", "close", "stock_id"]])
        except Exception as exc:
            LOG.warning("FinMind 同族群價格補抓失敗：%s", exc)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    return out[["date", "stock_id", "close"]].sort_values(["stock_id", "date"]).reset_index(drop=True)


def build_peer_capital_context(stock_id, market, df_stock, df_benchmark, current_disposal_ids, df_stock_long=None):
    """Market Regime + Peer RS + 自身波動標準化 PR 的資金環境分數。"""
    ctx = {
        "industry_category": "", "peer_count": 0, "peer_data_count": 0,
        "peer_median_5d": None, "peer_median_10d": None, "peer_median_20d": None,
        "peer_rs_5d": None, "peer_rs_10d": None, "peer_rs_20d": None, "peer_breadth_5d": None,
        "stock_daily_return": None, "market_daily_return": None, "excess_daily_return": None,
        "stock_pr_own_52w": None, "market_today_pr": None, "pr_gap": None,
        "stock_daily_history_count": 0, "market_daily_history_count": 0,
        "market_regime_score": 50, "market_regime_label": "—",
        "market_regime_5d": None, "market_regime_20d": None,
        "capital_score": 50, "signals": [], "peer_names": [], "volatility20": None,
    }
    official = get_official_industry_context(stock_id, market)
    ctx["industry_category"] = official["industry_category"] or "官方產業分類待取得"
    regime = analyze_market_regime(df_benchmark)
    ctx["market_regime_score"] = regime["score"]
    ctx["market_regime_label"] = regime["label"]
    ctx["market_regime_5d"] = regime["5日報酬"]
    ctx["market_regime_20d"] = regime["20日報酬"]

    long_df = df_stock_long if df_stock_long is not None and not df_stock_long.empty else df_stock
    ctx.update(calc_market_daily_pr_features(long_df, df_benchmark, lookback_days=252))

    peer_info = official["peer_info"].copy()
    disposal_ids = {str(x).strip() for x in current_disposal_ids}
    if not peer_info.empty:
        pid = peer_info["stock_id"].astype(str).str.strip()
        peer_info = peer_info[~pid.isin(disposal_ids) & (pid != str(stock_id).strip())].copy()
    peer_ids = peer_info["stock_id"].astype(str).str.strip().tolist() if not peer_info.empty else []
    ctx["peer_count"] = len(peer_ids)
    ctx["peer_names"] = [f"{r['stock_id']} {r['stock_name']}" for _, r in peer_info.head(80).iterrows()]

    stock_close = pd.to_numeric(df_stock["close"], errors="coerce") if df_stock is not None and not df_stock.empty else pd.Series(dtype=float)
    if not peer_ids:
        ctx["signals"].append("⚠️ 找不到同市場同官方產業的未處置 peer")
    else:
        end_d = get_latest_trade_date()
        start_s = (end_d - datetime.timedelta(days=90)).strftime("%Y-%m-%d")
        peer_prices = fetch_peer_price_data(peer_ids, start_s, end_d.strftime("%Y-%m-%d"), official.get("market_type", ""))
        if peer_prices is not None and not peer_prices.empty:
            rows = []
            for pid, g in peer_prices.groupby("stock_id"):
                closes = g.sort_values("date")["close"]
                rows.append({"stock_id": pid, "ret5": pct_return(closes, 5),
                             "ret10": pct_return(closes, 10), "ret20": pct_return(closes, 20)})
            peer_ret = pd.DataFrame(rows).dropna(how="all", subset=["ret5", "ret10", "ret20"])
            ctx["peer_data_count"] = len(peer_ret)
            if not peer_ret.empty:
                for k, col in (("5d", "ret5"), ("10d", "ret10"), ("20d", "ret20")):
                    ctx[f"peer_median_{k}"] = safe_float(peer_ret[col].median())
                for k, n in (("5d", 5), ("10d", 10), ("20d", 20)):
                    s_ret = pct_return(stock_close, n)
                    if s_ret is not None and ctx[f"peer_median_{k}"] is not None:
                        ctx[f"peer_rs_{k}"] = s_ret - ctx[f"peer_median_{k}"]
                up = peer_ret["ret5"].dropna() > 0
                if len(up):
                    ctx["peer_breadth_5d"] = float(up.mean() * 100.0)
                if ctx["peer_rs_5d"] is not None:
                    if ctx["peer_rs_5d"] >= 5:
                        ctx["signals"].append("🔥 個股5日明顯強於未處置同族群")
                    elif ctx["peer_rs_5d"] <= -5:
                        ctx["signals"].append("❄️ 個股5日弱於未處置同族群")
                if ctx["peer_breadth_5d"] is not None:
                    if ctx["peer_breadth_5d"] >= 70:
                        ctx["signals"].append("🟢 同族群5日上漲廣度偏高")
                    elif ctx["peer_breadth_5d"] <= 30:
                        ctx["signals"].append("🔴 同族群5日上漲廣度偏低")
        else:
            ctx["signals"].append("⚠️ 取不到同族群價格資料，族群相對強弱以中性 50 分計")

    rs5 = score_relative_return(ctx["peer_rs_5d"], 15)
    rs10 = score_relative_return(ctx["peer_rs_10d"], 20)
    rs20 = score_relative_return(ctx["peer_rs_20d"], 30)
    breadth = ctx["peer_breadth_5d"] if ctx["peer_breadth_5d"] is not None else 50.0
    # PR 差範圍 ±100，乘 0.5 後映射到 0~100，避免輕易飽和
    pr_gap_score = max(0.0, min(100.0, 50.0 + ctx["pr_gap"] * 0.5)) if ctx["pr_gap"] is not None else 50.0
    vol = None
    s_all = stock_close.dropna()
    if len(s_all) >= 21:
        vol = safe_float(s_all.pct_change().dropna().tail(20).std() * (252 ** 0.5) * 100)
    ctx["volatility20"] = vol
    volatility_score = score_volatility(vol)
    # 初版權重（未經回測）：RS5 20% / RS10 15% / RS20 10% / 廣度 10% / PR差 20% / 大盤環境 15% / 波動 10%
    capital_score = (
        rs5 * 0.20 + rs10 * 0.15 + rs20 * 0.10 + breadth * 0.10
        + pr_gap_score * 0.20 + float(regime["score"]) * 0.15 + volatility_score * 0.10
    )
    ctx["capital_score"] = int(round(max(0.0, min(100.0, capital_score))))

    pr = ctx["stock_pr_own_52w"]
    if pr is not None:
        if pr >= 95:
            ctx["signals"].append("🚀 個股當日漲跌幅位於自身52W日報酬95PR以上")
        elif pr >= 80:
            ctx["signals"].append("📈 個股當日漲跌幅明顯強於自身歷史常態")
        elif pr <= 20:
            ctx["signals"].append("🔴 個股當日漲跌幅落在自身52W低分位")
    if ctx["pr_gap"] is not None:
        if ctx["pr_gap"] >= 20:
            ctx["signals"].append("🔥 個股PR至少高於大盤當日PR 20個百分點")
        elif ctx["pr_gap"] <= -20:
            ctx["signals"].append("❄️ 個股PR低於大盤當日PR 20個百分點")
    ctx["signals"].extend(regime["signals"])
    return ctx


@st.cache_data(ttl=1800, show_spinner=False)
def fetch_disposal_chip_data(stock_id, start_date, end_date):
    """真實三大法人（已依日期彙總，含外資/投信/自營商）與融資融券資料。"""
    sid = str(stock_id).strip()
    result = {"institutional": pd.DataFrame(), "margin": pd.DataFrame(), "error": []}
    try:
        dl = get_finmind_loader()
    except Exception as exc:
        result["error"].append(f"FinMind 連線：{exc}")
        return result
    try:
        result["institutional"] = inst_daily_table(_load_inst(dl, sid, start_date, end_date))
    except Exception as exc:
        result["error"].append(f"三大法人：{exc}")
    try:
        result["margin"] = _load_margin(dl, sid, start_date, end_date)
    except Exception as exc:
        result["error"].append(f"融資融券：{exc}")
    return result


def analyze_disposal_event_model(
    df_stock, chip_bundle, df_benchmark, peer_context,
    stock_id, market, start_dt, end_dt, reason="", measure="", disposition_cnt=None,
):
    """事件層 60% + 資金環境層 40%；所有權重皆為未回測的 heuristic。"""
    _ = (df_benchmark, stock_id, market)
    pc = peer_context or {}
    capital_score = int(pc.get("capital_score", 50))
    result = {
        "score": 50, "event_score": 50, "capital_score": capital_score,
        "risk_level": "中性", "direction": "↔️ 中性觀察", "signals": [], "features": {},
    }
    if df_stock is None or df_stock.empty:
        result["risk_level"] = "資料不足"
        result["signals"].append("⚠️ 無法取得個股歷史價格")
        return result

    df = df_stock.copy().sort_values("date").reset_index(drop=True)
    for col in ["open", "max", "min", "close", "Trading_Volume"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["close"]).reset_index(drop=True)
    if len(df) < 21:
        result["risk_level"] = "資料不足"
        result["signals"].append("⚠️ 價格資料少於 21 個交易日，無法計算模型")
        return result

    dstr = df["date"].astype(str).str[:10]
    vols = df["Trading_Volume"] if "Trading_Volume" in df.columns else pd.Series(dtype=float)
    latest = safe_float(df["close"].iloc[-1])
    ma5 = safe_float(df["close"].tail(5).mean())
    ma20 = safe_float(df["close"].tail(20).mean())
    ma60 = safe_float(df["close"].tail(60).mean()) if len(df) >= 60 else None
    high60 = safe_float(df["max"].tail(60).max()) if "max" in df.columns else None
    ret5, ret10, ret20 = (pct_return(df["close"], n) for n in (5, 10, 20))
    bias20 = ((latest - ma20) / ma20 * 100.0) if latest is not None and ma20 else None
    volatility20 = safe_float(df["close"].pct_change().dropna().tail(20).std() * (252 ** 0.5) * 100)

    # ---- 處置期間相關特徵 ----
    before_mask = dstr < str(start_dt)
    during_mask = (dstr >= str(start_dt)) & (dstr <= str(end_dt))
    ret_during = None
    if before_mask.any() and during_mask.any():
        base_close = safe_float(df.loc[before_mask, "close"].iloc[-1])
        if base_close:
            ret_during = (latest / base_close - 1.0) * 100.0
    progress_text, days_total, days_left = "—", None, None
    try:
        s_date = datetime.date.fromisoformat(str(start_dt))
        e_date = datetime.date.fromisoformat(str(end_dt))
        days_total = count_trading_days(s_date, e_date)
        latest_td = get_latest_trade_date()
        elapsed = count_trading_days(s_date, min(latest_td, e_date)) if latest_td >= s_date else 0
        days_left = max(days_total - elapsed, 0)
        progress_text = f"第 {elapsed} / {days_total} 個交易日，剩餘 {days_left} 日" if elapsed else f"尚未開始（共 {days_total} 個交易日）"
    except Exception as exc:
        LOG.warning("處置進度計算失敗：%s", exc)

    latest_vol = safe_float(vols.iloc[-1]) if len(vols) else None
    vol20 = safe_float(vols.tail(20).mean()) if len(vols) else None
    volume_ratio = (latest_vol / vol20) if latest_vol is not None and vol20 and vol20 > 0 else None
    pre_avg = safe_float(vols[before_mask].tail(20).mean()) if before_mask.sum() >= 5 else None
    during_prior = vols[during_mask].iloc[:-1] if during_mask.sum() > 1 else pd.Series(dtype=float)
    during_avg = safe_float(during_prior.mean()) if len(during_prior) >= 3 else None
    vol_vs_during = (latest_vol / during_avg) if latest_vol is not None and during_avg and during_avg > 0 else None
    during_vs_pre = (during_avg / pre_avg) if during_avg and pre_avg and pre_avg > 0 else None

    score = 50.0
    sig = result["signals"]
    text_all = f"{reason} {measure}".strip()

    # 處置次數：優先用結構化欄位 disposition_cnt，沒有才退回文字判斷
    cnt = int(disposition_cnt) if disposition_cnt not in (None, "") and not pd.isna(disposition_cnt) else 0
    if cnt == 0:
        if re.search(r"第[三四五六七八九十]|第[3-9]次|第\d{2}次", measure):
            cnt = 3
        elif re.search(r"第二次|第2次|二次", measure):
            cnt = 2
        elif re.search(r"第一次|第1次|首次", measure):
            cnt = 1
    if cnt >= 3:
        score -= 15; sig.append(f"🔴 累計第 {cnt} 次處置：事件風險顯著提高")
    elif cnt == 2:
        score -= 8; sig.append("⚠️ 第二次處置：事件風險提高")
    elif cnt == 1:
        score += 2; sig.append("🟢 第一次處置")
    if "最近十個營業日已有六次" in text_all:
        score -= 4; sig.append("⚠️ 10日內注意交易次數偏高")
    if "連續五次" in text_all or "連續五個營業日" in text_all:
        score -= 3; sig.append("⚠️ 連續注意交易事件")
    if "當日沖銷" in text_all:
        score -= 2; sig.append("⚠️ 涉及當沖異常條件")

    if ret5 is not None:
        if ret5 >= 8: score += 10; sig.append("🚀 5日動能強")
        elif ret5 >= 3: score += 5; sig.append("📈 5日維持正向動能")
        elif ret5 <= -8: score -= 10; sig.append("🔴 5日跌幅偏大")
        elif ret5 < 0: score -= 4
    if ret20 is not None:
        if ret20 >= 15: score += 6
        elif ret20 <= -15: score -= 8
    if ret_during is not None:
        if ret_during >= 30:
            score -= 3; sig.append(f"⚠️ 處置期間已大漲 {ret_during:+.1f}%：出關後獲利了結壓力")
        elif ret_during <= -15:
            score -= 3; sig.append(f"🔴 處置期間下跌 {ret_during:+.1f}%：資金偏弱")
    if latest is not None and ma5 and ma20:
        if latest > ma5 > ma20: score += 8; sig.append("🟢 短中期均線多頭")
        elif latest < ma20: score -= 8; sig.append("🔴 跌破20MA")
    if ma60 is not None and ma20:
        score += 4 if ma20 > ma60 else -4
    if high60 and latest:
        dist = (latest / high60 - 1) * 100
        if dist >= -5: score += 5; sig.append("🚀 接近60日高點")
        elif dist <= -20: score -= 4

    # 量能：處置期間分盤撮合本來就量縮，因此改用「處置期均量」當基準，量縮本身不加分
    if vol_vs_during is not None:
        hi_th, over_th, basis = 2.0, 3.5, "處置期均量"
        ratio = vol_vs_during
    else:
        hi_th, over_th, basis = 1.5, 2.5, "20日均量"
        ratio = volume_ratio
    if ratio is not None:
        if ratio >= over_th: score -= 4; sig.append(f"⚠️ 量能過度爆量（{ratio:.1f}x {basis}）")
        elif ratio >= hi_th: score += 6; sig.append(f"⚡ 量能明顯放大（{ratio:.1f}x {basis}）")
    if during_vs_pre is not None and during_vs_pre < 0.6:
        sig.append(f"ℹ️ 處置期間均量僅處置前的 {during_vs_pre * 100:.0f}%（分盤撮合造成的機制性量縮，不加分）")

    # 籌碼：先依日期彙總再算近 N 日
    inst_tbl = chip_bundle.get("institutional", pd.DataFrame()) if chip_bundle else pd.DataFrame()
    inst_5 = inst_10 = foreign_5 = trust_5 = dealer_5 = None
    if inst_tbl is not None and not inst_tbl.empty:
        if len(inst_tbl) >= 5:
            inst_5 = safe_float(inst_tbl["total"].tail(5).sum())
            foreign_5 = safe_float(inst_tbl["foreign"].tail(5).sum())
            trust_5 = safe_float(inst_tbl["trust"].tail(5).sum())
            dealer_5 = safe_float(inst_tbl["dealer"].tail(5).sum())
        if len(inst_tbl) >= 10:
            inst_10 = safe_float(inst_tbl["total"].tail(10).sum())
        if inst_5 is not None:
            if inst_5 > 0: score += 7; sig.append("🟢 法人近5日淨買超")
            elif inst_5 < 0: score -= 6; sig.append("🔴 法人近5日淨賣超")
        if trust_5 is not None:
            if trust_5 > 0: score += 3; sig.append("🟢 投信近5日站買方")
            elif trust_5 < 0: score -= 2; sig.append("🔴 投信近5日站賣方")

    margin = chip_bundle.get("margin", pd.DataFrame()) if chip_bundle else pd.DataFrame()
    margin_change_10 = calc_balance_change(margin, "MarginPurchaseTodayBalance", 10)
    short_change_10 = calc_balance_change(margin, "ShortSaleTodayBalance", 10)
    if margin_change_10 is not None:
        if ret10 is not None and ret10 > 0 and margin_change_10 > 10:
            score -= 6; sig.append("⚠️ 股價上漲但融資10日增加 >10%")
        elif margin_change_10 < -5:
            score += 4; sig.append("🟢 融資餘額下降")
    if short_change_10 is not None and short_change_10 > 20 and ret10 is not None and ret10 > 0:
        score += 2; sig.append("🟢 融券10日增加 >20%：具軋空題材（僅小幅加分）")

    if volatility20 is not None:
        if volatility20 >= 100: score -= 8; sig.append("🔴 年化波動率極高")
        elif volatility20 >= 70: score -= 4
        elif volatility20 <= 35: score += 3

    if days_left is not None and days_total and 0 < days_left <= 2:
        sig.append(f"⏳ 處置即將結束（剩 {days_left} 個交易日）")

    event_score = max(0, min(100, round(score)))
    total_score = int(round(event_score * 0.60 + capital_score * 0.40))
    if total_score >= 75: risk_level, direction = "偏多", "🚀 強勢型"
    elif total_score >= 60: risk_level, direction = "中性偏多", "📈 偏多觀察"
    elif total_score >= 45: risk_level, direction = "中性", "↔️ 震盪觀察"
    elif total_score >= 30: risk_level, direction = "中性偏空", "⚠️ 偏空風險"
    else: risk_level, direction = "高風險", "🔴 弱勢型"

    sig.extend(pc.get("signals", []))
    result.update(
        {"score": total_score, "event_score": event_score, "capital_score": capital_score,
         "risk_level": risk_level, "direction": direction}
    )
    g = pc.get
    result["features"] = {
        "5日報酬": ret5, "10日報酬": ret10, "20日報酬": ret20, "BIAS20": bias20,
        "處置期間報酬": ret_during, "處置進度": progress_text,
        "量能比20MA": volume_ratio, "量能比處置期均量": vol_vs_during, "處置期均量/處置前": during_vs_pre,
        "法人5日淨買超": inst_5, "法人10日淨買超": inst_10,
        "外資5日淨買超": foreign_5, "投信5日淨買超": trust_5, "自營5日淨買超": dealer_5,
        "融資10日變化": margin_change_10, "融券10日變化": short_change_10, "20日年化波動": volatility20,
        "官方產業": g("industry_category", "—"), "同族群未處置家數": g("peer_count", 0),
        "同族群有資料家數": g("peer_data_count", 0),
        "族群5日中位數": g("peer_median_5d"), "族群10日中位數": g("peer_median_10d"),
        "族群20日中位數": g("peer_median_20d"),
        "5日族群相對強弱": g("peer_rs_5d"), "10日族群相對強弱": g("peer_rs_10d"),
        "20日族群相對強弱": g("peer_rs_20d"), "族群5日廣度": g("peer_breadth_5d"),
        "個股當日報酬": g("stock_daily_return"), "大盤當日報酬": g("market_daily_return"),
        "個股超額報酬": g("excess_daily_return"),
        "個股自身52W日報酬PR": g("stock_pr_own_52w"), "大盤當日PR": g("market_today_pr"),
        "PR差": g("pr_gap"),
        "個股52W日報酬樣本數": g("stock_daily_history_count", 0),
        "大盤52W日報酬樣本數": g("market_daily_history_count", 0),
        "大盤環境分數": g("market_regime_score", 50), "大盤環境": g("market_regime_label", "—"),
        "大盤5日報酬": g("market_regime_5d"), "大盤20日報酬": g("market_regime_20d"),
    }
    return result


def fmt_number(value):
    return "—" if value is None else f"{value:,.0f}"


def fmt_lots(value):
    """股 → 張（1 張 = 1000 股）"""
    return "—" if value is None else f"{value / 1000:+,.0f} 張"


def apply_sector_cap(df, sector_col, cap, sort_col, ascending=False):
    """同一族群最多顯示 cap 檔（依 sort_col 排序後取前幾名）；cap<=0 代表不限。"""
    if df is None or df.empty or not cap or int(cap) <= 0 or sort_col not in df.columns:
        return df
    d = df.sort_values(sort_col, ascending=ascending)
    return d.groupby(sector_col, sort=False).head(int(cap)).sort_values(sort_col, ascending=ascending)


def sector_concentration_note(df, sector_col, warn_share=0.5, min_n=4):
    """回傳 (說明文字, 是否集中警示)。名單過度集中於單一族群時提醒分散效果有限。"""
    if df is None or df.empty or sector_col not in df.columns:
        return None, False
    counts = df[sector_col].value_counts()
    n = int(len(df))
    share = float(counts.iloc[0]) / n
    text = "🧺 名單族群分布：" + "、".join(f"{k} {v} 檔" for k, v in counts.head(5).items())
    warn = n >= min_n and share >= warn_share
    if warn:
        text += f"｜⚠️ {share:.0%} 集中在「{counts.index[0]}」，題材降溫時可能同步下跌，分散效果有限"
    return text, warn


# ============================================================
# 介面分頁
# ============================================================
tab1, tab2, tab3, tab4 = st.tabs(
    [
        "📈 低檔投信鎖股",
        "🚨 處置追蹤與出關預測",
        "🥧 AI動能與熱力圖",
        "🎯 多維選股戰情室（五維量化質化篩選）",
    ]
)

# ============================================================
# TAB 1：低檔 + 均線多頭 + 波幅收斂 + 投信連買（已加入真實投信資料）
# ============================================================
with tab1:
    st.title("📈 台股精準鎖股 —低檔打底突破選股儀表板")
    st.caption(
        "專注篩選：低檔盤整打底（60日區間位階）+ 均線多頭排列 "
        "(Close > 5MA > 10MA > 20MA) + 波幅收斂 + 投信連買鎖碼"
    )
    t1c1, t1c2, t1c3, t1c4, t1c5 = st.columns(5)
    with t1c1:
        max_cons_range = st.slider("近20日高低價波幅上限 (%)", 10.0, 35.0, 25.0, key="t1_range") / 100
    with t1c2:
        pos_max = st.slider("60日區間位階上限 (%)（0=60日最低，100=最高）", 10, 100, 60, key="t1_pos") / 100
    with t1c3:
        trust_min_lots = st.number_input("投信近5日淨買超下限 (張)", value=1, step=10, key="t1_trust_lots")
    with t1c4:
        trust_min_streak = st.slider("投信連續買超最少天數", 0, 5, 2, key="t1_streak")
    with t1c5:
        sector_cap1 = st.slider("同族群最多顯示 (0=不限)", 0, 5, 0, key="t1_cap")

    with st.spinner("⏳ 正在分析盤整打底、均線多頭排列與投信籌碼..."):
        snap1, latest_date, stale_cnt = fetch_watchlist_snapshot()

    if snap1 is None or snap1.empty:
        st.error("目前無法取得價格資料（yfinance / FinMind 皆失敗），本頁不會顯示任何模擬資料。請稍後重試。")
    else:
        st.subheader(f"📅 最新交易日資料基準：{latest_date}")
        if stale_cnt:
            st.caption(f"ℹ️ 另有 {stale_cnt} 檔最新日期與基準日不同（可能停牌或資料延遲），已排除。")
        heavy_weights = ["2330", "2454", "2317"]
        df_price = snap1[
            (~snap1["StockID"].isin(heavy_weights))
            & (snap1["Close"] > snap1["MA5"])
            & (snap1["MA5"] > snap1["MA10"])
            & (snap1["MA10"] > snap1["MA20"])
            & (snap1["Consolidation_Range"].notna())
            & (snap1["Consolidation_Range"] <= max_cons_range)
            & (snap1["Position60"].notna())
            & (snap1["Position60"] <= pos_max)
        ].copy()

        trust_map = {}
        if not df_price.empty:
            _end = get_latest_trade_date()
            trust_map = fetch_trust_flow(
                tuple(sorted(df_price["StockID"].tolist())),
                (_end - datetime.timedelta(days=30)).strftime("%Y-%m-%d"),
                _end.strftime("%Y-%m-%d"),
            )
        trust_ok = bool(trust_map)
        df_filtered = df_price.copy()
        if not df_price.empty and trust_ok:
            df_filtered["trust_5d"] = df_filtered["StockID"].map(lambda s: trust_map.get(s, {}).get("trust_5d"))
            df_filtered["trust_streak"] = df_filtered["StockID"].map(lambda s: trust_map.get(s, {}).get("trust_streak"))
            df_filtered = df_filtered[
                df_filtered["trust_5d"].notna()
                & (df_filtered["trust_5d"] > 0)
                & (df_filtered["trust_5d"] / 1000.0 >= trust_min_lots)
                & (df_filtered["trust_streak"] >= trust_min_streak)
            ].copy()

        col1, col2 = st.columns(2)
        col1.metric("今日總監控標的", f"{len(snap1)} 檔")
        col2.metric(
            "符合低檔打底+投信鎖股" if trust_ok or df_price.empty else "符合低檔打底+多頭排列（無投信資料）",
            f"{len(df_filtered)} 檔",
        )
        if not df_price.empty and not trust_ok:
            st.warning(
                "⚠️ 取不到投信資料（請確認 FINMIND_TOKEN 與流量上限），本次只用價量條件篩選，"
                "清單未經過投信連買驗證。"
            )
        note1, warn1 = sector_concentration_note(df_filtered, "Industry")
        if sector_cap1 > 0:
            _sort1 = "trust_5d" if "trust_5d" in df_filtered.columns else "Position60"
            df_filtered = apply_sector_cap(df_filtered, "Industry", sector_cap1, _sort1, ascending=(_sort1 == "Position60"))
        if not df_filtered.empty:
            display_df = pd.DataFrame(
                {
                    "股票代號": df_filtered["StockID"],
                    "股票名稱": df_filtered["StockName"],
                    "產業類別": df_filtered["StockID"].apply(get_industry),
                    "今日收盤價": df_filtered["Close"],
                    "近20日高低波幅": df_filtered["Consolidation_Range"].apply(lambda x: f"{x:.1%}"),
                    "60日位階": df_filtered["Position60"].apply(lambda x: f"{x:.0%}"),
                }
            )
            if trust_ok:
                display_df["投信5日買超(張)"] = (df_filtered["trust_5d"] / 1000.0).round(0).astype(int)
                display_df["投信連買天數"] = df_filtered["trust_streak"].astype(int)
                display_df["投信佔5日量"] = (
                    df_filtered["trust_5d"] / df_filtered["Vol5"].replace(0, float("nan"))
                ).apply(lambda x: "—" if pd.isna(x) else f"{x:.1%}")
            st.dataframe(display_df.reset_index(drop=True), use_container_width=True)
            if note1:
                (st.warning if warn1 else st.caption)(
                    note1 + (f"｜已套用同族群最多顯示 {sector_cap1} 檔" if sector_cap1 > 0 else "")
                )
        elif not df_price.empty:
            st.info("💡 價量條件有符合的標的，但沒有任何一檔通過投信連買條件。")
        else:
            st.info("💡 目前沒有符合低檔打底 + 均線多頭 + 波幅收斂的標的。")

# ============================================================
# TAB 2：全市場處置股
# ============================================================
with tab2:
    st.title("🚨 全市場處置股動態追蹤與事件型模型分析")
    st.caption(f"🧩 模型版本：{APP_VERSION}｜本頁 PR 以『個股自身』與『大盤自身』各自過去52週日報酬分布計算。")
    st.caption(
        "第 2 分頁為獨立的處置事件模型。處置主資料優先採用 FinMind"
        "全市場處置事件資料，並以 TWSE / TPEx 官方資料補漏與核對；17:00 後"
        "每 10 分鐘刷新。Peer RS 使用 FinMind TaiwanStockInfo 的產業分類，"
        "排除目前處置股後再比較同市場同族群。"
    )
    now = taipei_now()
    if HAS_AUTO_REFRESH and 17 <= now.hour <= 23:
        st_autorefresh(interval=10 * 60 * 1000, key="disposal_tab_auto_refresh")

    refresh_col1, refresh_col2, refresh_col3 = st.columns([1, 1.5, 5])
    with refresh_col1:
        force_refresh = st.button("🔄 立即更新", type="primary", use_container_width=True)
    if force_refresh:
        # 外層與內層快取都要清，否則仍會拿到 15 分鐘內的舊資料
        fetch_all_disposal_stocks.clear()
        fetch_finmind_disposal_records.clear()
    refresh_key = get_disposal_refresh_key()
    with st.spinner("⏳ 正在讀取最新處置資料（FinMind / TWSE / TPEx）..."):
        df_all_disp, disposal_meta = fetch_all_disposal_stocks(refresh_key)
    with refresh_col2:
        st.metric("資料讀取時間", disposal_meta.get("last_refresh", "—"))
    with refresh_col3:
        st.caption(
            f"最新交易日：{disposal_meta.get('latest_trade_date', '—')} ｜ "
            f"次一營業日：{disposal_meta.get('next_trade_date', '—')} ｜ "
            f"快取節奏：傍晚後 10 分鐘"
        )
    if disposal_meta.get("sources_used"):
        st.caption("📡 已使用來源：" + "、".join(disposal_meta["sources_used"]))
    if disposal_meta.get("finmind_token_configured"):
        st.success("✅ FINMIND_TOKEN 已設定：可取得全市場處置事件資料。")
    else:
        st.warning(
            "⚠️ FINMIND_TOKEN 尚未設定：本頁將無法使用 FinMind 全市場處置資料，"
            "只能依 TWSE / TPEx 官方端點是否可連線而顯示資料。"
        )
    if disposal_meta.get("errors"):
        with st.expander("⚠️ 官方來源連線狀態 / 錯誤紀錄 / 資料差異", expanded=False):
            for err in disposal_meta["errors"]:
                st.warning(err)

    with st.expander("🧠 第二分頁目前採用的事件型模型", expanded=False):
        st.markdown(
            """
            **本分頁與第五維選股完全分離。**

            **A. 事件 / 個股層（佔總分 60%）**
            - 累計處置次數（優先用結構化欄位）與處置條件
            - 處置進度（第幾個 / 共幾個交易日）與**處置期間報酬**
            - 5 / 10 / 20 日價格動能、5 / 20 / 60MA 與 60 日位置
            - 量能：**以處置期間均量為基準**（處置期間分盤撮合，量縮屬機制性，不加分）
            - 三大法人近 5 / 10 日淨買賣（已依日期彙總），並**拆分外資 / 投信 / 自營商**
            - 融資、融券 10 日餘額變化、20 日歷史波動度

            **B. 資金環境層（佔總分 40%）**
            1. Market Regime：加權指數只負責判斷大盤環境。
            2. Peer Relative Strength：同官方產業、同市場、排除處置股，使用 5/10/20 日族群中位數、相對強弱與族群廣度。
            3. 自身波動標準化 PR：個股當日報酬對『自身』過去 52 週日報酬分布的百分位，減去大盤當日對『大盤自身』分布的百分位。

            資金環境內部權重：RS5 20%／RS10 15%／RS20 10%／族群廣度 10%／PR 差 20%／大盤環境 15%／波動度 10%（與程式一致）。

            **所有權重皆為初版 heuristic，尚未經過歷史回測；分數不是統計勝率。**
            """
        )

    if not disposal_meta.get("official_fetch_ok", False):
        st.error(
            "目前無法取得官方處置資料。本版本不會在 API 失敗時顯示任何模擬的股票或日期。"
        )
        st.info("請點「🔄 立即更新」再試一次；若仍失敗，代表資料來源當下可能暫時封鎖、改版或尚未開放。")
    elif df_all_disp.empty:
        st.success("✅ 目前沒有符合「處置中 / 次一營業日生效」條件的處置股票。")
    else:
        active = df_all_disp[df_all_disp["status"] == "處置中"]
        upcoming = df_all_disp[df_all_disp["status"] == "次一營業日生效"]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("目前處置中", f"{len(active)} 檔")
        c2.metric("次一營業日生效", f"{len(upcoming)} 檔")
        c3.metric("上市處置", f"{len(df_all_disp[df_all_disp['market'] == '上市'])} 檔")
        c4.metric("上櫃處置", f"{len(df_all_disp[df_all_disp['market'] == '上櫃'])} 檔")
        st.markdown("---")

        st.subheader("📋 官方處置股票完整總覽")
        cnt_series = pd.to_numeric(
            df_all_disp.get("disposition_cnt", pd.Series(index=df_all_disp.index, dtype=float)),
            errors="coerce",
        )
        display_disp_df = pd.DataFrame(
            {
                "股票代號": df_all_disp.get("stock_id"),
                "股票名稱": df_all_disp.get("stock_name"),
                "市場": df_all_disp.get("market"),
                "狀態": df_all_disp.get("status"),
                "公告日期": df_all_disp.get("announce_date"),
                "處置開始日": df_all_disp.get("start_dt"),
                "處置結束日": df_all_disp.get("end_dt"),
                "處置條件": df_all_disp.get("reason"),
                # 官方來源沒有累計次數，顯示「—」而不是誤導的 0
                "累計處置次數": cnt_series.apply(lambda x: "—" if pd.isna(x) or x <= 0 else str(int(x))),
                "處置措施": df_all_disp.get("measure"),
                "資料來源": df_all_disp.get("source_display"),
            }
        )
        st.dataframe(display_disp_df, use_container_width=True, hide_index=True)
        st.markdown("---")

        st.subheader("📊 處置股精細 K 線與 AI 出關評析")
        options = ["查看全部處置股"] + [
            f"{r['stock_id']} {r['stock_name']} ({r['market']}) [{r['status']}]"
            for _, r in df_all_disp.iterrows()
        ]
        selected_option = st.selectbox(
            "🎯 請選擇欲深入分析的處置股標的：",
            options=options,
            index=0,
            help="『查看全部處置股』會一次呼叫大量外部 API（價格、籌碼、同族群），處置股多時會比較慢。",
        )
        if selected_option == "查看全部處置股":
            target_df = df_all_disp
        else:
            sel_sid = selected_option.split(" ")[0]
            target_df = df_all_disp[df_all_disp["stock_id"] == sel_sid]

        df_taiex = fetch_taiex_benchmark()
        current_disposal_ids = tuple(df_all_disp["stock_id"].astype(str).tolist())

        for _, row in target_df.iterrows():
            try:
                sid, sname, mkt = row["stock_id"], row["stock_name"], row["market"]
                ind = get_industry_label(sid)
                st.markdown(f"### 📌 **{sid} {sname}** `{ind}` ({mkt})")
                st.caption(
                    f"📅 狀態：{row['status']} ｜ 處置期間：{row['start_dt']} ～ {row['end_dt']} ｜ "
                    f"📢 公告日期：{row['announce_date'] or '—'}"
                )
                if row["reason"]:
                    st.caption(f"⚠️ 處置條件：{row['reason']}")
                if row["measure"]:
                    st.caption(f"🛠️ 處置措施：{row['measure']}")

                col_chart, col_ai = st.columns([1.6, 1])

                mt = "tpex" if mkt == "上櫃" else "twse"
                df_long = fetch_stock_history_year(sid, mt)
                if df_long is not None and not df_long.empty:
                    df_stock_k = df_long.tail(66).reset_index(drop=True)
                else:
                    df_stock_k = fetch_stock_data_robust(sid)
                if df_stock_k is None or df_stock_k.empty:
                    st.error(f"⚠️ {sid} {sname}：無法取得真實價格資料，已略過 K 線與模型分析（不使用任何模擬資料）。")
                    st.markdown("---")
                    continue

                end_date_chip = get_latest_trade_date().strftime("%Y-%m-%d")
                start_date_chip = (get_latest_trade_date() - datetime.timedelta(days=100)).strftime("%Y-%m-%d")
                chip_bundle = fetch_disposal_chip_data(sid, start_date_chip, end_date_chip)
                peer_context = build_peer_capital_context(
                    stock_id=sid, market=mkt, df_stock=df_stock_k, df_benchmark=df_taiex,
                    current_disposal_ids=current_disposal_ids, df_stock_long=df_long,
                )
                event_model = analyze_disposal_event_model(
                    df_stock=df_stock_k, chip_bundle=chip_bundle, df_benchmark=df_taiex,
                    peer_context=peer_context, stock_id=sid, market=mkt,
                    start_dt=row["start_dt"], end_dt=row["end_dt"],
                    reason=row.get("reason", ""), measure=row.get("measure", ""),
                    disposition_cnt=row.get("disposition_cnt"),
                )

                with col_chart:
                    chart_key = f"disposal_kline_{sid}_{row['start_dt']}_{row['end_dt']}_{row['status']}"
                    st.plotly_chart(
                        draw_kline(df_stock_k, f"{sid} {sname} ({ind})"),
                        use_container_width=True, key=chart_key,
                    )

                with col_ai:
                    if event_model["risk_level"] == "資料不足":
                        st.warning("⚠️ " + "；".join(event_model["signals"]))
                        st.markdown("---")
                        continue
                    f = event_model["features"]
                    st.metric("處置事件特徵分數（未回測）", f"{event_model['score']} / 100", delta=event_model["direction"])
                    st.write(
                        f"**事件層：** {event_model['event_score']} / 100 "
                        f"｜ **資金環境層：** {event_model['capital_score']} / 100"
                    )
                    st.write(f"**事件風險：** {event_model['risk_level']}")
                    st.write(f"**處置進度：** {f['處置進度']} ｜ **處置期間報酬：** {fmt_pct(f['處置期間報酬'])}")

                    st.markdown("#### 🌐 1. 市場環境 Market Regime")
                    st.write(
                        f"**市場環境：** {f['大盤環境']} ｜ **分數：** {f['大盤環境分數']}/100 "
                        f"｜ **5日：** {fmt_pct(f['大盤5日報酬'])} ｜ **20日：** {fmt_pct(f['大盤20日報酬'])}"
                    )
                    st.markdown("#### 🏭 2. 同族群未處置 Peer Relative Strength")
                    st.write(
                        f"**官方產業：** {f['官方產業']} ｜ **未處置家數：** {f['同族群未處置家數']} 檔 "
                        f"｜ **有資料：** {f['同族群有資料家數']} 檔"
                    )
                    st.write(
                        f"**5D RS：** {fmt_pct(f['5日族群相對強弱'])} ｜ "
                        f"**10D RS：** {fmt_pct(f['10日族群相對強弱'])} ｜ "
                        f"**20D RS：** {fmt_pct(f['20日族群相對強弱'])}"
                    )
                    st.write(
                        f"**族群5D中位數：** {fmt_pct(f['族群5日中位數'])} ｜ "
                        f"**5D上漲廣度：** {'—' if f['族群5日廣度'] is None else format(f['族群5日廣度'], '.0f') + '%'}"
                    )
                    st.markdown("#### 📊 3. 自身52週日報酬 PR 相對強弱")
                    st.write(
                        f"**個股當日：** {fmt_pct(f['個股當日報酬'])} ｜ **大盤當日：** {fmt_pct(f['大盤當日報酬'])} ｜ "
                        f"**個股超額：** {fmt_pct(f['個股超額報酬'])}"
                    )
                    _pr = lambda v: "—" if v is None else f"{v:.0f} PR"
                    st.write(
                        f"**個股自身52W PR：** {_pr(f['個股自身52W日報酬PR'])} ｜ "
                        f"**大盤自身52W PR：** {_pr(f['大盤當日PR'])} ｜ "
                        f"**PR差：** {'—' if f['PR差'] is None else format(f['PR差'], '+.0f')}"
                    )
                    st.caption(
                        f"📚 基準樣本：個股前 {int(f['個股52W日報酬樣本數'] or 0)} 日、"
                        f"大盤前 {int(f['大盤52W日報酬樣本數'] or 0)} 日；排除當日，避免 look-ahead。"
                    )
                    st.markdown("#### 📌 4. 原事件 / 個股條件")
                    vt = lambda v: "—" if v is None else f"{v:.2f}x"
                    st.write(
                        f"**5日：** {fmt_pct(f['5日報酬'])} ｜ **20日：** {fmt_pct(f['20日報酬'])} ｜ "
                        f"**BIAS20：** {fmt_pct(f['BIAS20'])}"
                    )
                    st.write(
                        f"**量能比20MA：** {vt(f['量能比20MA'])} ｜ **量能比處置期均量：** {vt(f['量能比處置期均量'])} ｜ "
                        f"**處置期均量/處置前：** {vt(f['處置期均量/處置前'])}"
                    )
                    st.write(
                        f"**法人5日：** {fmt_lots(f['法人5日淨買超'])} ｜ **外資：** {fmt_lots(f['外資5日淨買超'])} ｜ "
                        f"**投信：** {fmt_lots(f['投信5日淨買超'])} ｜ **自營：** {fmt_lots(f['自營5日淨買超'])}"
                    )
                    st.write(
                        f"**融資10日變化：** {fmt_pct(f['融資10日變化'])} ｜ **融券10日變化：** {fmt_pct(f['融券10日變化'])}"
                    )
                    st.caption("⚠️ 以上為初版事件型 heuristic 分數，不是歷史回測勝率；正式權重應由歷史處置事件回測校準。")
                    if event_model["signals"]:
                        st.write("**模型關鍵訊號：**")
                        for signal in list(dict.fromkeys(event_model["signals"])):
                            st.write(signal)
                    if peer_context.get("peer_names"):
                        with st.expander("🔎 查看同族群未處置樣本", expanded=False):
                            st.write("、".join(peer_context["peer_names"]))
                    if chip_bundle.get("error"):
                        with st.expander("⚠️ 籌碼資料來源狀態", expanded=False):
                            for err in chip_bundle["error"]:
                                st.warning(err)

                    latest_close = safe_float(df_stock_k["close"].iloc[-1])
                    ma20 = safe_float(df_stock_k["close"].tail(20).mean())
                    if ma20 is not None and latest_close is not None:
                        stop_loss = round(ma20 * 0.97, 2)
                        if latest_close < stop_loss:
                            st.write(f"**模型風險線：** {stop_loss:.2f} 元（20MA × 97%）｜ 🔴 現價 {latest_close:.2f} 已低於風險線")
                        else:
                            st.write(f"**模型風險線：** {stop_loss:.2f} 元（20MA × 97%）")
                    score = event_model["score"]
                    if score >= 75:
                        advice = "事件特徵偏強，可觀察出關後第一個交易日的量價是否延續；不要單靠模型分數追價。"
                    elif score >= 60:
                        advice = "偏多但仍需確認出關後量價；若跌破20MA，事件優勢可能快速減弱。"
                    elif score >= 45:
                        advice = "事件特徵中性，等待價格與量能表態；不宜把處置結束本身視為買進訊號。"
                    else:
                        advice = "事件風險偏高，優先觀察是否跌破20MA與法人持續賣超，避免僅因出關而預設反彈。"
                    st.info(f"💡 **事件型策略建議：** {advice}")
                st.markdown("---")
            except Exception as exc:
                LOG.exception('處置股 %s 分析失敗', row.get('stock_id'))
                st.error(f"⚠️ {row.get('stock_id')} {row.get('stock_name')} 分析時發生錯誤，已略過此檔：{exc}")
                st.markdown("---")

# ============================================================
# TAB 3：AI 動能與熱力圖（全部使用真實收盤資料）
# ============================================================
with tab3:
    st.title("🗺️ 台股全 AI 與延伸供應鏈 — 次產業資金分佈與 nStock 專業熱力圖")
    st.markdown(
        "模擬 **nStock 專業看盤介面**：上方圓餅圖滑鼠懸停時會"
        "**直接顯示該次產業對應的所有股票代號與名稱**，"
        "下方展示漲跌熱力圖（紅色上漲、綠色下跌）。"
    )
    with st.spinner("⏳ 正在計算全面 AI 供應鏈動能與建構圖表..."):
        snap3, snap3_date, _ = fetch_watchlist_snapshot()
        sector_perf, sector_details, sector_stocks_map = fetch_all_ai_sector_ranks()

    if snap3 is None or snap3.empty or not sector_perf:
        st.error("目前無法取得價格資料，本頁不會顯示任何模擬圖表。請稍後重試。")
    else:
        st.caption(
            f"📅 資料基準日：{snap3_date}（日線收盤資料，非盤中即時）｜ "
            "資金權重 = 各股『收盤價 × 成交股數』的成交值佔比。"
        )
        sec_value = snap3.groupby("Industry")["Value"].sum()
        df_pie = pd.DataFrame(
            [
                {"Sector": sec, "Weight": float(sec_value.get(sec, 0.0)),
                 "StockList": sector_stocks_map.get(sec, "無對應股票")}
                for sec in sector_perf.keys()
            ]
        )
        st.subheader("🥧 全 AI 供應鏈次產業資金權重分佈 (Hover 顯示對應股票)")
        fig_pie = px.pie(
            df_pie, names="Sector", values="Weight", custom_data=["StockList"], hole=0.4,
            color_discrete_sequence=px.colors.qualitative.Prism,
        )
        fig_pie.update_traces(
            textposition="inside", textinfo="percent+label",
            hovertemplate=(
                "<b>📦 產業類別: %{label}</b><br>"
                "💰 成交值佔比: %{percent}<br>"
                "────────────────────<br>"
                "📌 <b>包含股票清單:</b><br>"
                "%{customdata[0]}<extra></extra>"
            ),
        )
        fig_pie.update_layout(
            height=450, margin=dict(l=20, r=20, t=10, b=10),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig_pie, use_container_width=True, key="ai_sector_pie_chart")
        st.markdown("---")

        st.subheader("🗺️ nStock 風格股價漲跌熱力圖 (Treemap)")
        df_tree = pd.DataFrame(
            {
                "Sector": snap3["Industry"].map(lambda s: f"📌 {s}"),
                "Stock": snap3["StockID"].map(get_stock_display_name),
                "Weight": snap3["Value"].clip(lower=1.0),
                "Perf": snap3["PctChg"],
            }
        )
        fig_tree = px.treemap(
            df_tree, path=["Sector", "Stock"], values="Weight", color="Perf",
            color_continuous_scale=["#1a9641", "#a6d96a", "#ffffbf", "#fdae61", "#d7191c"],
            color_continuous_midpoint=0, range_color=[-5.0, 5.0],
        )
        fig_tree.update_traces(
            hovertemplate=(
                "<b>%{parent}</b><br>🔲 <b>%{label}</b><br>"
                "📈 <b>漲跌幅: %{color:+.2f}%</b><extra></extra>"
            ),
            textfont=dict(size=14, family="Microsoft JhengHei", color="white"),
        )
        fig_tree.update_layout(
            margin=dict(l=5, r=5, t=10, b=10), height=620,
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            coloraxis_colorbar=dict(title="漲跌幅 (%)", thickness=18, len=0.8, x=1.01),
        )
        st.plotly_chart(fig_tree, use_container_width=True, key="ai_supply_chain_treemap")
        st.markdown("---")

        st.subheader("📋 各 AI 次產業監控成分股與表現細節一覽")
        summary_list = [
            {"AI 次產業類別": sec, "_avg": avg_p, "平均漲跌幅": f"{avg_p:+.2f}%",
             "包含監控標的 (代號 / 名稱 / 漲幅)": sector_details.get(sec, "-")}
            for sec, avg_p in sector_perf.items()
        ]
        df_sec_summary = pd.DataFrame(summary_list).sort_values(by="_avg", ascending=False).drop(columns=["_avg"])
        st.dataframe(df_sec_summary, use_container_width=True)

# ============================================================
# TAB 4：五維選股（營收 / 法人 / 融資皆為 FinMind 真實資料）
# ============================================================
@st.cache_data(ttl=3600, show_spinner=False)
def fetch_smart_screening_results_five_dimensions(bias_min=0.0, bias_max=8.5, rev_min=8.0):
    snap, _, _ = fetch_watchlist_snapshot()
    if snap is None or snap.empty:
        return pd.DataFrame()
    df = snap.copy()
    df["cond_tech"] = (df["Close"] > df["MA5"]) & (df["MA5"] > df["MA10"]) & (df["MA10"] > df["MA20"])
    df["cond_vol"] = (df["Volume"] > df["VolAvg20Prev"] * 1.1) & (df["PctChg"] > 1.0)
    df["cond_safe"] = df["BIAS20"].between(bias_min, bias_max)
    # 要湊到 4 項以上，三個價量條件至少得過 2 項 → 必有『技術或量價』其一；
    # 只替這些候選股查營收/籌碼，大幅減少 FinMind 呼叫量，且快取不受滑桿影響。
    cand = df.loc[df["cond_tech"] | df["cond_vol"], "StockID"].tolist()
    fund = fetch_fundamental_chip(tuple(sorted(cand))) if cand else {}
    rows = []
    for r in df.itertuples():
        fd = fund.get(r.StockID)
        yoy = fd["rev_yoy"] if fd else None
        inst5 = fd["inst5"] if fd else None
        mchg = fd["margin_chg10"] if fd else None
        cond_fund = yoy is not None and yoy >= rev_min
        cond_chip = inst5 is not None and mchg is not None and inst5 > 0 and mchg <= 10.0
        matched = sum([cond_fund, cond_chip, bool(r.cond_tech), bool(r.cond_vol), bool(r.cond_safe)])
        rows.append(
            {
                "StockID": r.StockID, "StockName": r.StockName, "Industry": r.Industry,
                "Close": r.Close, "PctChg": r.PctChg, "RevenueYoY": yoy,
                "InstBuy": "—" if fd is None or inst5 is None else ("買超" if inst5 > 0 else "賣超/觀望"),
                "MarginStatus": "—" if fd is None or mchg is None else ("沉澱" if mchg <= 10.0 else "暴增"),
                "BIAS20": r.BIAS20,
                "Cond1_Fund": cond_fund, "Cond2_Chip": cond_chip, "Cond3_Tech": bool(r.cond_tech),
                "Cond4_Vol": bool(r.cond_vol), "Cond5_Safety": bool(r.cond_safe),
                "DataGap": bool(fd is not None and (yoy is None or inst5 is None or mchg is None)),
                "MatchedCount": matched,
            }
        )
    return pd.DataFrame(rows)


with tab4:
    st.title("🎯 智慧多維選股戰情室 — 五維量化質化進階篩選")
    st.markdown(
        """
        **【五維一體選股體系說明】**：
        1. 📊 **基本面**：近月營收 YoY 年增率 > 8.0%
        2. 🛡️ **籌碼質化**：三大法人買超且融資未暴增
        3. 📈 **技術面**：均線多頭排列（Close > 5MA > 10MA > 20MA）
        4. ⚡ **健康量價**：當日量 > 前20日均量 1.1 倍且股價大漲 > 1.0%
        5. 🛡️ **安全邊界**：BIAS 20MA 介於 -2.0% ~ 8.5%
        """
    )
    st.caption("營收 YoY、法人與融資皆為 FinMind 真實資料；查詢失敗的欄位顯示「—」並視為未通過，不會以亂數或預設值代替。")
    col_cfg1, col_cfg2, col_cfg3 = st.columns(3)
    with col_cfg1:
        bias_range = st.slider(
            "🛡️ 第5濾網：月線乖離率 (BIAS 20MA %) 防追高區間",
            min_value=-5.0, max_value=20.0, value=(-2.0, 8.5), step=0.5,
            help="設定在 -2.0%~8.5% 代表只挑選剛突破起漲或回測月線尋求支撐成功的個股。",
        )
    with col_cfg2:
        rev_min_input = st.number_input("📊 第1濾網：營收年增率 (YoY %) 最低門檻", value=8.0, step=1.0)
    with col_cfg3:
        sector_cap4 = st.number_input("🧺 同族群最多顯示檔數 (0=不限)", min_value=0, max_value=10, value=0, step=1)

    with st.spinner("⏳ 正在執行五維量化、籌碼質化與安全邊界交叉運算..."):
        df_smart = fetch_smart_screening_results_five_dimensions(
            bias_min=bias_range[0], bias_max=bias_range[1], rev_min=rev_min_input,
        )

    if df_smart is None or df_smart.empty:
        st.error("目前無法取得價格資料，本頁不會顯示任何模擬結果。請稍後重試。")
    else:
        df_five = df_smart[df_smart["MatchedCount"] == 5].sort_values(by="PctChg", ascending=False)
        df_four = df_smart[df_smart["MatchedCount"] == 4].sort_values(by="PctChg", ascending=False)
        col_m1, col_m2, col_m3, col_m4 = st.columns(4)
        col_m1.metric("監控總標的數", f"{len(df_smart)} 檔")
        col_m2.metric("🏆 完美通過 5 維全滿貫", f"{len(df_five)} 檔", delta="核心精選")
        col_m3.metric("⭐ 符合 4 維強勢標的", f"{len(df_four)} 檔", delta="潛力觀察")
        col_m4.metric("安全乖離率上限", f"+{bias_range[1]}%", delta="防追高門檻")
        st.markdown("---")

        note4, warn4 = sector_concentration_note(pd.concat([df_five, df_four]), "Industry")
        if note4:
            (st.warning if warn4 else st.caption)(note4)
        if sector_cap4 and sector_cap4 > 0:
            df_five = apply_sector_cap(df_five, "Industry", sector_cap4, "PctChg")
            df_four = apply_sector_cap(df_four, "Industry", sector_cap4, "PctChg")
            st.caption(f"已套用同族群最多顯示 {int(sector_cap4)} 檔（依今日漲幅排序）。")

        fmt_yoy = lambda v: "—" if v is None or pd.isna(v) else f"{v:+.1f}%"

        st.subheader("🏆 1. 五維全滿貫精英名單 (同時滿足 5 項硬核條件)")
        if df_five.empty:
            st.info("💡 目前無同時滿足 5 項嚴格條件的標的。")
        else:
            display_five = [
                {
                    "股票代號": r["StockID"], "股票名稱": r["StockName"], "產業類別": r["Industry"],
                    "收盤價": f"{r['Close']:.2f}", "今日漲跌": f"{r['PctChg']:+.2f}%",
                    "營收 YoY": fmt_yoy(r["RevenueYoY"]), "月線乖離率": f"{r['BIAS20']:+.2f}%",
                    "法人籌碼": r["InstBuy"], "融資籌碼": r["MarginStatus"],
                    "均線排列": "多頭", "量價狀態": "健康攻擊量", "安全防禦": "✅ 起漲位階",
                    "綜合評級": "🏆 5/5 全滿貫",
                }
                for _, r in df_five.iterrows()
            ]
            st.dataframe(pd.DataFrame(display_five), use_container_width=True)
        st.markdown("---")

        st.subheader("⭐ 2. 符合 4 維條件標的（備選觀察名單）")
        if df_four.empty:
            st.info("💡 目前無符合 4 項條件的標的。")
        else:
            display_four = []
            for _, r in df_four.iterrows():
                missing = []
                gap = " (資料不足)" if r["DataGap"] else ""
                if not r["Cond1_Fund"]: missing.append("營收成長動能" + gap)
                if not r["Cond2_Chip"]: missing.append("法人鎖碼/融資沉澱" + gap)
                if not r["Cond3_Tech"]: missing.append("均線多頭排列")
                if not r["Cond4_Vol"]: missing.append("健康攻擊量能")
                if not r["Cond5_Safety"]: missing.append("安全乖離率(位階過高或低於月線)")
                display_four.append(
                    {
                        "股票代號": r["StockID"], "股票名稱": r["StockName"], "產業類別": r["Industry"],
                        "收盤價": f"{r['Close']:.2f}", "今日漲跌": f"{r['PctChg']:+.2f}%",
                        "營收 YoY": fmt_yoy(r["RevenueYoY"]), "月線乖離率": f"{r['BIAS20']:+.2f}%",
                        "法人籌碼": r["InstBuy"], "融資籌碼": r["MarginStatus"],
                        "缺口追蹤": f"⚠️ 缺少: {', '.join(missing)}",
                    }
                )
            st.dataframe(pd.DataFrame(display_four), use_container_width=True)

st.markdown("---")
st.caption(
    "⚠️ 免責聲明：本站為個人研究與資料整理工具，所有分數、訊號與『建議』皆為未經回測的 heuristic，"
    "資料來自 yfinance / FinMind / TWSE / TPEx，可能有延遲或錯誤，不構成任何投資建議或買賣邀約，"
    "投資請自行判斷並承擔風險。"
)
