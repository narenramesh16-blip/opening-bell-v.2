"""Opening Bell's Streamlit interface for a single private, shared paper desk."""
import os
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from cloud_storage import HostedDesk, PostgresJournal
from engine import IST
from server import DataError, UNIVERSES


st.set_page_config(page_title="Opening Bell · Paper Desk", page_icon="◫", layout="wide")


def secret(name):
    try:
        return st.secrets.get(name, os.environ.get(name, ""))
    except FileNotFoundError:
        return os.environ.get(name, "")


@st.cache_resource
def shared_desk():
    url = secret("DATABASE_URL")
    journal = PostgresJournal(url) if url else None
    desk = HostedDesk(Path(__file__).resolve().parent / "data" / "journal.json", journal)
    token = secret("INDSTOCKS_TOKEN")
    if token:
        try:
            desk.control({"action": "verify", "token": token})
        except DataError as exc:
            desk.error = str(exc)
    return desk


def control(desk, action, **values):
    try:
        desk.control({"action": action, **values})
    except DataError as exc:
        st.error(str(exc))
    except OSError:
        st.error("The server could not save the change.")
    else:
        st.success({
            "scan_live": "Live scan armed. Qualifying trades enter automatically.",
            "catch": "Today's catch-up queued.",
            "verify": "Indstocks token verified.",
        }.get(action, "Updated."))


def money(value):
    return "—" if value is None else f"₹{value:,.2f}"


def percent(value):
    return "—" if value is None else f"{value:.2%}"


def clock(value):
    return "—" if value is None else f"{(555 + value) // 60:02d}:{(555 + value) % 60:02d}"


def optional_chart(points, column):
    if not points:
        st.info("No values recorded for this view.")
    else:
        st.line_chart(pd.DataFrame(points, columns=["Date", column]), x="Date", y=column)


def overview(desk, state):
    m, p = state["metrics"], state["performance"]
    tiles = st.columns(5)
    tiles[0].metric("Today’s gross P&L", money(m["pnl"]))
    tiles[1].metric("Paper trades", m["trades"])
    tiles[2].metric("Win rate", percent(m["wins"] / m["closed"]) if m["closed"] else "—")
    tiles[3].metric("Capital invested", money(m["invested"]))
    tiles[4].metric("Peak margin", money(m["peak"]))
    st.subheader("Intraday P&L")
    if m["trades"]:
        st.line_chart(pd.DataFrame([(clock(minute), pnl) for minute, pnl in m["chart"]],
                                   columns=["Time (IST)", "P&L (₹)"]), x="Time (IST)", y="P&L (₹)")
    else:
        st.info("Today’s P&L will appear once the engine records a paper trade.")
    st.subheader("Account performance")
    for tile, label, value in zip(st.columns(5),
                                  ["Paper equity", "Account return", "XIRR", "CAGR", "Max drawdown"],
                                  [money(p["equity"]), *[percent(p[k]) for k in ("return", "xirr", "cagr", "drawdown")]]):
        tile.metric(label, value)
    chart = st.radio("Performance chart", ["Daily P&L", "Equity"], horizontal=True, key="performance_view")
    optional_chart(p["pnl_series"] if chart == "Daily P&L" else p["equity_series"],
                   "Cumulative P&L (₹)" if chart == "Daily P&L" else "Equity (₹)")
    today = date.fromisoformat(state["day"])
    with st.expander("Paper capital and cash flows"):
        with st.form("capital"):
            c1, c2 = st.columns(2)
            amount = c1.number_input("Starting capital (₹)", min_value=0.01, value=float(p["capital"] or 10_000))
            day = c2.date_input("Start date", value=date.fromisoformat(p["start"] or p["suggested_start"]), max_value=today)
            if st.form_submit_button("Save paper capital"):
                control(desk, "capital", amount=amount, day=day.isoformat())
        if p["start"]:
            with st.form("paper_cash_flow"):
                c1, c2, c3 = st.columns(3)
                kind = c1.selectbox("Type", ["deposit", "withdrawal"])
                amount = c2.number_input("Cash flow (₹)", min_value=0.01, value=500.0)
                day = c3.date_input("Date", value=today, min_value=date.fromisoformat(p["start"]), max_value=today)
                if st.form_submit_button("Add cash flow"):
                    control(desk, "cash_flow", kind=kind, amount=amount, day=day.isoformat())
            if p["flows"]:
                flows = {item["id"]: item for item in p["flows"]}
                selected = st.selectbox("Recorded cash flows", flows,
                    format_func=lambda key: f"{flows[key]['day']} · {money(flows[key]['amount'])}")
                if st.button("Remove selected cash flow"):
                    control(desk, "remove_cash_flow", id=selected)


def scanner(desk, state):
    st.subheader("Opening range scanner")
    st.caption("09:15–09:30 opening range · 09:33, 09:36 and 09:39 checks · automatic paper entries")
    with st.expander("5× leverage and position sizing"):
        st.markdown(
            "- Below ₹800: ₹2,000 margin → ₹10,000 buying power. At ₹500, that buys 20 shares.\n"
            "- ₹800–₹1,250: ₹2,500 margin → ₹12,500 buying power.\n"
            "- Above ₹1,250 through ₹2,000: one share’s price as margin → five shares.\n"
            "- Actual margin used equals the position value divided by five."
        )
    columns = st.columns(3)
    if columns[0].button("Scan live", type="primary", disabled=not state["verified"] or
                         not state["scan_can_start"] or state["active"], key="scan_live"):
        control(desk, "scan_live")
    if columns[1].button("Pause paper trading", disabled=not state["active"], key="scan_pause"):
        control(desk, "pause")
    if columns[2].button("Catch up today", disabled=not state["verified"] or state["pending"], key="scan_catch"):
        control(desk, "catch")
    if state["progress"]:
        st.caption(state["progress"])
    if state["error"]:
        st.warning(state["error"])
    with st.expander("Scanner universe"):
        with st.form("universe"):
            names = list(UNIVERSES)
            universe = st.selectbox("Universe", names, index=names.index(state["universe"]))
            custom = st.text_area("Custom NSE symbols", value=", ".join(state["custom"]))
            if st.form_submit_button("Apply", disabled=state["active"]):
                control(desk, "universe", universe=universe, custom=custom)
    q = st.text_input("Filter symbols", key="scan_filter").strip().upper()
    mode = st.selectbox("Show", ["All stocks", "Breakouts", "Paper trades"], key="scan_mode")
    now = datetime.now(IST).timestamp() * 1000
    trades = {item["symbol"]: item for item in state["trades"]}
    rows = []
    for row in sorted(state["scanner"], key=lambda item: (item.get("breakout") is None, item["symbol"])):
        symbol = row["symbol"]
        if q not in symbol or (mode == "Breakouts" and row.get("breakout") is None) or (mode == "Paper trades" and symbol not in trades):
            continue
        quote = state["quotes"].get(symbol)
        fresh = quote and state["feed"] and state["quote_session"] and not state["quote_error"] and now - quote["received"] < 20_000
        trade = trades.get(symbol, row)
        rows.append({"Symbol": symbol, "LTP": money(quote["price"]) if quote else "—",
                     "Quote": (("Live · " if fresh else "Last · ") +
                               datetime.fromtimestamp(quote["received"] / 1000, IST).strftime("%H:%M:%S")) if quote else "—",
                     "High": row.get("high"), "Low": row.get("low"), "Side": row.get("side"),
                     "Breakout": clock(row.get("breakout")), "Entry time": clock(row.get("entry_minute")),
                     "Volume": row.get("volume"), "Entry": trade.get("entry"), "Shares": trade.get("quantity"),
                     "Position value": trade.get("notional"), "Margin used": trade.get("margin"), "Target": trade.get("target"),
                     "Stop": trade.get("stop"), "Status": trade["status"]})
    if rows:
        st.dataframe(rows, hide_index=True)
    else:
        st.info("No screened stocks match this view.")


def journal(state, positions_only=False):
    today = date.fromisoformat(state["day"])
    rows = state["trades"]
    if positions_only:
        st.subheader("Open paper positions")
        rows = [trade for trade in rows if trade["status"] == "Open"]
    else:
        start, end = st.columns(2)
        from_day = start.date_input("From", today, max_value=today)
        to_day = end.date_input("To", today, max_value=today)
        low, high = sorted((from_day.isoformat(), to_day.isoformat()))
        daily = [{"Date": key, "P&L": pnl, "Capital invested": state["daily_capital"].get(key, {}).get("invested"),
                  "Peak margin": state["daily_capital"].get(key, {}).get("peak")}
                 for key, pnl in sorted(state["calendar"].items(), reverse=True) if low <= key <= high]
        if daily:
            st.dataframe(daily, hide_index=True)
        if not low <= state["day"] <= high:
            st.caption("Past dates retain daily totals. Individual trades are available on the current IST date.")
            return
        filter_text = st.text_input("Filter journal symbols", key="journal_filter").upper().strip()
        rows = [trade for trade in rows if filter_text in trade["symbol"]]
    if rows:
        records = []
        for t in rows:
            records.append({"Symbol": t["symbol"], "Side": t["side"], "Shares": t["quantity"],
                            "Entry time": clock(t["entry_minute"]), "Entry": t["entry"],
                            "Capital invested": t["margin"], "Entry value": t["notional"],
                            "Target": t["target"], "Stop": t["stop"], "Exit time": clock(t.get("exit_minute")),
                            "Exit": t.get("exit"), "Exit value": t["exit"] * t["quantity"] if "exit" in t else None,
                            "P&L": t["pnl"], "Unleveraged return": percent(t["pnl"] / t["notional"]),
                            "Margin return": percent(t["pnl"] / t["margin"]),
                            "Status": t["status"], "Mode": t["mode"]})
        data = pd.DataFrame(records)
        st.dataframe(data, hide_index=True)
        st.download_button("Download visible trades", data.to_csv(index=False), "opening-bell-trades.csv", "text/csv")
    else:
        st.info("No paper trades in this view.")


def feed(desk, state):
    with st.form("market_token", clear_on_submit=True):
        token = st.text_input("Indstocks token", type="password")
        if st.form_submit_button("Verify token"):
            control(desk, "verify", token=token)
    a, b = st.columns(2)
    if a.button("Enable live feed", disabled=not state["verified"] or state["feed"]):
        control(desk, "feed_on")
    if b.button("Disable live feed", disabled=not state["feed"]):
        control(desk, "feed_off")
    st.caption("NIFTY 50 · completed 1-minute candles")
    if state["index"]:
        st.dataframe([{"Time (IST)": clock(bar["minute"]), "Open": bar["o"], "High": bar["h"],
                       "Low": bar["l"], "Close": bar["c"], "Volume": bar["v"]}
                      for bar in reversed(state["index"])], hide_index=True)
    else:
        st.info(state["index_error"] or "No index candles received today.")


@st.fragment(run_every="5s")
def render(page):
    desk = shared_desk()
    state = desk.state()
    now = datetime.now(IST)
    indicators = [now.strftime("%d %b %Y · %H:%M:%S IST"), "Indstocks verified" if state["verified"] else "Indstocks disconnected",
                  "Live feed on" if state["feed"] else "Live feed off", "Paper session armed" if state["active"] else "Paper session paused"]
    st.caption("  •  ".join(indicators))
    if desk.storage_error:
        st.warning("The journal is available on this host. The database sync failed and will retry on the next save.")
    if page == "Overview":
        overview(desk, state)
    elif page == "Scanner":
        scanner(desk, state)
    elif page == "Trade journal":
        journal(state)
    elif page == "Paper positions":
        journal(state, positions_only=True)
    else:
        feed(desk, state)


st.title("Opening Bell")
st.caption("Shared intraday dashboard · Paper trading only")
page = st.sidebar.radio("Navigate", ["Overview", "Scanner", "Trade journal", "Paper positions", "Market feed"])
try:
    shared_desk()
except Exception:
    st.error("Could not start the paper desk. Check the database settings or remove DATABASE_URL to use host-local storage.")
    st.stop()
render(page)
