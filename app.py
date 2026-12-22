import os
import pandas as pd
import streamlit as st
import yfinance as yf
import altair as alt
from google import genai
from dotenv import load_dotenv
from portfolio_helper import analyze_portfolio

# Load API key from .env
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

st.set_page_config(page_title="PennyPay", layout="wide")

# ---------------- REFINED DARK MODE UI & TYPOGRAPHY ----------------
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
}

.block-container {
    padding-top: 2rem;
    padding-bottom: 3rem;
    max-width: 1120px;
}

/* Header Card */
.hero-header {
    background: linear-gradient(135deg, #1E293B 0%, #0F172A 100%);
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 24px 28px;
    margin-bottom: 1.5rem;
}

.main-title {
    font-size: 2.1rem;
    font-weight: 800;
    color: #F8FAFC;
    letter-spacing: -0.025em;
    margin-bottom: 0.25rem;
}

.sub-caption {
    font-size: 0.98rem;
    font-weight: 400;
    color: #94A3B8;
    margin: 0;
}

/* Section Titles */
.section-heading {
    font-size: 1.15rem;
    font-weight: 700;
    color: #F1F5F9;
    margin-top: 0.75rem;
    margin-bottom: 0.65rem;
    letter-spacing: -0.01em;
}

/* Watchlist Badges */
.ticker-badge {
    display: inline-block;
    background-color: #1E293B;
    color: #E2E8F0;
    border: 1px solid #475569;
    border-radius: 8px;
    padding: 6px 14px;
    font-size: 0.88rem;
    font-weight: 700;
    margin-right: 8px;
    margin-bottom: 10px;
    letter-spacing: 0.02em;
}

/* Headline Cards */
.headline-card {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-left: 4px solid #3B82F6;
    padding: 13px 16px;
    margin-bottom: 10px;
    border-radius: 8px;
    font-size: 0.94rem;
    color: #E2E8F0;
    line-height: 1.5;
}

.headline-ticker {
    color: #60A5FA;
    font-weight: 700;
    margin-right: 6px;
}

/* Tabs */
.stTabs [data-baseweb="tab-list"] {
    gap: 1.75rem;
    border-bottom: 1px solid #334155;
    margin-bottom: 1rem;
}

.stTabs [data-baseweb="tab"] {
    font-size: 0.96rem;
    font-weight: 600;
    color: #94A3B8;
    padding-bottom: 12px;
}

.stTabs [aria-selected="true"] {
    font-weight: 700;
    color: #60A5FA;
}

/* Metric Cards */
[data-testid="stMetric"] {
    background-color: #1E293B;
    border: 1px solid #334155;
    border-radius: 10px;
    padding: 16px 20px;
}

[data-testid="stMetricLabel"] {
    font-weight: 700 !important;
    color: #94A3B8 !important;
    font-size: 0.88rem !important;
    text-transform: uppercase;
    letter-spacing: 0.04em;
}

[data-testid="stMetricValue"] {
    font-weight: 800 !important;
    color: #F8FAFC !important;
    font-size: 1.75rem !important;
}

/* Buttons */
.stButton > button {
    border-radius: 8px;
    font-weight: 600;
    padding: 0.45rem 1.2rem;
}
</style>
""", unsafe_allow_html=True)

# ---------------- CSV VALIDATION HELPER ----------------
def clean_portfolio_csv(df: pd.DataFrame):
    """Validates headers, removes empty/invalid rows, and returns (clean_df, warning_msg, error_msg)."""
    df = df.copy()
    # Standardize column names (trim spaces + match case-insensitively)
    col_map = {str(c).strip().lower(): str(c).strip() for c in df.columns}
    required_map = {
        "ticker": "Ticker",
        "shares": "Shares",
        "buy_price": "Buy_Price"
    }

    missing = [std_name for key, std_name in required_map.items() if key not in col_map]
    if missing:
        return None, None, (
            f"Missing required column(s): {', '.join(missing)}. "
            "Please make sure your CSV header is exactly: Ticker, Shares, Buy_Price"
        )

    df = df.rename(columns={col_map[k]: v for k, v in required_map.items()})
    df = df[["Ticker", "Shares", "Buy_Price"]]

    initial_rows = len(df)
    df["Ticker"] = df["Ticker"].astype(str).str.strip().str.upper()
    df["Shares"] = pd.to_numeric(df["Shares"], errors="coerce")
    df["Buy_Price"] = pd.to_numeric(df["Buy_Price"], errors="coerce")

    # Drop blank/invalid tickers and non-positive or missing numbers
    valid_mask = (
        df["Ticker"].ne("")
        & df["Ticker"].ne("NAN")
        & df["Shares"].notna()
        & (df["Shares"] > 0)
        & df["Buy_Price"].notna()
        & (df["Buy_Price"] > 0)
    )
    clean_df = df[valid_mask].reset_index(drop=True)
    dropped = initial_rows - len(clean_df)

    if clean_df.empty:
        return None, None, "No valid rows found in the CSV. Check that Ticker, Shares, and Buy_Price are filled properly."

    warning_msg = None
    if dropped > 0:
        warning_msg = f"Skipped {dropped} row(s) containing empty values or invalid numbers."

    return clean_df, warning_msg, None
# ---------------- CACHED DATA FETCHERS ----------------
@st.cache_data(ttl=300)  # Cache for 5 minutes (300 seconds)
def fetch_headlines(tickers):
    headlines = []
    headline_pairs = []
    for t in tickers:
        try:
            news_items = yf.Ticker(t).news or []
            for item in news_items[:2]:
                title = item.get("title") or item.get("content", {}).get("title", "")
                if title:
                    headlines.append(f"[{t}] {title}")
                    headline_pairs.append((t, title))
        except Exception:
            pass
    return headlines, headline_pairs


@st.cache_data(ttl=300)
def cached_analyze_portfolio(df: pd.DataFrame):
    return analyze_portfolio(df)

# ---------------- HEADER ----------------
st.markdown("""
<div class="hero-header">
    <div class="main-title">PennyPay</div>
    <p class="sub-caption">AI-Powered Financial Education & Portfolio Companion</p>
</div>
""", unsafe_allow_html=True)

# Configure Gemini
if api_key:
    client = genai.Client(api_key=api_key)
else:
    st.warning("Add your GEMINI_API_KEY in a .env file to enable AI summaries and tutor features.")
    client = None

tab1, tab2, tab3 = st.tabs([
    "Daily Market News",
    "Portfolio Analyzer",
    "AI Finance Tutor"
])

# ---------------- TAB 1: DAILY NEWS ----------------
with tab1:
    st.markdown('<div class="section-heading">Tracked Companies</div>', unsafe_allow_html=True)

    # Fixed, non-editable watchlist
    tickers = ["TCS.NS", "RELIANCE.NS", "AAPL", "NVDA"]
    badges_html = "".join([f'<span class="ticker-badge">{t}</span>' for t in tickers])
    st.markdown(badges_html, unsafe_allow_html=True)

    st.markdown('<div class="section-heading">Latest Market Headlines</div>', unsafe_allow_html=True)

    headlines, headline_pairs = fetch_headlines(tickers)

    if headline_pairs:
        for t, title in headline_pairs:
            st.markdown(
                f'<div class="headline-card"><span class="headline-ticker">[{t}]</span>{title}</div>',
                unsafe_allow_html=True
            )
    else:
        st.info("Could not fetch live headlines right now. Try again in a moment.")

    st.write("")
    if st.button("Summarize Today's News", type="primary"):
        if not client:
            st.error("Gemini model is not loaded. Check your GEMINI_API_KEY in .env.")
        elif not headlines:
            st.warning("No headlines loaded yet to summarize.")
        else:
            with st.spinner("Summarizing for beginners..."):
                try:
                    prompt = (
                        "Summarize these stock market headlines in 3 short, beginner-friendly bullet points. "
                        "Explain any jargon in plain English:\n\n" + "\n".join(headlines)
                    )
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=prompt
)
                    
                    st.session_state["news_summary"] = response.text
                except Exception as e:
                    st.error(f"Could not generate summary: {e}")

    # Display saved summary even after switching tabs
    if st.session_state.get("news_summary"):
        st.success(st.session_state["news_summary"])

# ---------------- TAB 2: PORTFOLIO ANALYZER ----------------
with tab2:
    st.markdown('<div class="section-heading">Portfolio Report Card</div>', unsafe_allow_html=True)
    st.write("Upload a CSV with columns: `Ticker`, `Shares`, `Buy_Price` (or load the sample portfolio below).")

    col_up, col_sample = st.columns([3, 1])
    with col_up:
        uploaded_file = st.file_uploader("Upload Portfolio CSV", type=["csv"], label_visibility="collapsed")
    with col_sample:
        if st.button("Load Sample Portfolio", use_container_width=True):
            st.session_state["user_df"] = pd.read_csv("sample_portfolio.csv")
            st.session_state["csv_warning"] = None
            st.session_state["csv_error"] = None
            st.session_state["portfolio_feedback"] = None
    if uploaded_file is not None:
        try:
            raw_df = pd.read_csv(uploaded_file)
            clean_df, warn_msg, err_msg = clean_portfolio_csv(raw_df)
            st.session_state["csv_warning"] = warn_msg
            st.session_state["csv_error"] = err_msg
            if clean_df is not None:
                st.session_state["user_df"] = clean_df
                st.session_state["portfolio_feedback"] = None
            else:
                st.session_state["user_df"] = None
        except Exception as e:
            st.session_state["csv_error"] = f"Could not read CSV file: {e}"
            st.session_state["user_df"] = None

    if st.session_state.get("csv_error"):
        st.error(st.session_state["csv_error"])
    if st.session_state.get("csv_warning"):
        st.warning(st.session_state["csv_warning"])

    user_df = st.session_state.get("user_df")

    if user_df is not None:
        with st.spinner("Fetching live prices..."):
            result_df, total_val, total_pl = cached_analyze_portfolio(user_df)

        st.divider()
        col1, col2 = st.columns(2)
        col1.metric("Total Portfolio Value", f"₹{total_val:,.2f}")
        col2.metric("Total Profit / Loss", f"₹{total_pl:,.2f}")

        st.write("")
        st.dataframe(result_df, use_container_width=True, hide_index=True)

        st.markdown('<div class="section-heading">Portfolio Allocation (%)</div>', unsafe_allow_html=True)

        bars = alt.Chart(result_df).mark_bar(
            color="#3B82F6",
            cornerRadiusTopLeft=6,
            cornerRadiusTopRight=6
        ).encode(
            x=alt.X(
                "Ticker:N",
                title="Companies",
                axis=alt.Axis(
                    labelAngle=0,
                    labelColor="#F8FAFC",
                    labelFontSize=13,
                    labelFontWeight="bold",
                    titleColor="#CBD5E1",
                    titleFontSize=13,
                    titleFontWeight="bold",
                    tickColor="#475569",
                    domainColor="#475569"
                )
            ),
            y=alt.Y(
                "Allocation %:Q",
                title="Allocation (%)",
                axis=alt.Axis(
                    labelColor="#E2E8F0",
                    labelFontSize=12,
                    labelFontWeight="bold",
                    titleColor="#CBD5E1",
                    titleFontSize=13,
                    titleFontWeight="bold",
                    gridColor="#334155"
                )
            ),
            tooltip=["Ticker", "Allocation %"]
        )

        labels = bars.mark_text(
            align="center",
            baseline="bottom",
            dy=-6,
            color="#F8FAFC",
            fontSize=13,
            fontWeight="bold"
        ).encode(
            text=alt.Text("Allocation %:Q", format=".1f")
        )

        chart = (bars + labels).properties(height=360).configure_view(strokeWidth=0)
        st.altair_chart(chart, use_container_width=True)

        if st.button("Get Educational Feedback", type="primary") and client:
            summary_lines = [
                f"{row['Ticker']}: {row['Allocation %']}%"
                for _, row in result_df.iterrows()
            ]
            prompt = (
                "A beginner investor has this sample portfolio allocation:\n"
                + ", ".join(summary_lines)
                + "\nGive 3 short educational observations about diversification and concentration risk. "
                "Do NOT give direct buy or sell advice."
            )
            with st.spinner("Analyzing allocation..."):
                try:
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=prompt
                    )
                    st.session_state["portfolio_feedback"] = response.text
                except Exception as e:
                    st.error(f"Could not generate feedback: {e}")

        # Must be OUTSIDE the if st.button(...) block so it stays on screen
        if st.session_state.get("portfolio_feedback"):
            st.info(st.session_state["portfolio_feedback"])

# ---------------- TAB 3: AI FINANCE TUTOR ----------------
with tab3:
    st.markdown('<div class="section-heading">Beginner Finance Academy</div>', unsafe_allow_html=True)

    with st.expander("What is Compounding?"):
        st.write("Compounding means earning returns on both your original money and the returns you already earned. Over years, it grows like a snowball.")
    with st.expander("Stocks vs. ETFs"):
        st.write("A stock is a piece of one company (higher risk). An ETF bundles many companies together (built-in diversification).")
    with st.expander("Risk vs. Return"):
        st.write("Higher potential return usually comes with higher risk of losing money in the short term.")

    st.divider()
    st.markdown('<div class="section-heading">Ask the AI Tutor</div>', unsafe_allow_html=True)

    # Initialize chat history
    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = []

    # Optional button to clear chat
    if st.session_state["chat_history"]:
        if st.button("Clear Chat"):
            st.session_state["chat_history"] = []
            st.rerun()

    # Display previous messages
    for msg in st.session_state["chat_history"]:
        with st.chat_message(msg["role"]):
            st.write(msg["content"])

    user_q = st.chat_input("Ask a question (e.g., What is a P/E ratio?)")
    if user_q and client:
        # Save and display user message
        st.session_state["chat_history"].append({"role": "user", "content": user_q})
        with st.chat_message("user"):
            st.write(user_q)

        # Build recent conversation context (last 6 messages)
        history_text = "\n".join(
            f"{m['role'].capitalize()}: {m['content']}"
            for m in st.session_state["chat_history"][-6:]
        )

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                try:
                    prompt = (
                        "You are a friendly finance tutor for a college beginner. "
                        "Understand the user's question even if it has spelling or grammar mistakes. "
                        "Use the conversation history to answer follow-up questions clearly in under 5 sentences.\n\n"
                        f"{history_text}\nAssistant:"
                    )
                    response = client.models.generate_content(
                       model="gemini-3.5-flash-lite",
                       contents=prompt
)
                    
                    reply = response.text
                    st.write(reply)
                    st.session_state["chat_history"].append({"role": "assistant", "content": reply})
                except Exception as e:
                    st.error(f"Could not answer right now: {e}")
    # ---------------- FOOTER DISCLAIMER ----------------
st.divider()
st.markdown(
    """
    <p style='text-align: center; color: #8B949E; font-size: 0.85rem; margin-top: -10px;'>
        <strong>Disclaimer:</strong> PennyPay is for educational purposes only and does not provide financial, investment, or tax advice. 
        Market data may be delayed; always consult a licensed financial advisor before making investment decisions.
    </p>
    """,
    unsafe_allow_html=True,
)