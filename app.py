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
@st.cache_data(ttl=1800)  # caches for 30 minutes
def fetch_general_market_news(max_items=6):
    # Broad market indices instead of specific company stocks
    index_tickers = ["^NSEI", "^BSESN", "^GSPC"]
    seen_titles = set()
    articles = []

    for symbol in index_tickers:
        try:
            news_items = yf.Ticker(symbol).news or []
            for item in news_items:
                # Handles both newer and older yfinance news formats
                content = item.get("content", item)
                title = content.get("title") or item.get("title")
                link = (
                    (content.get("canonicalUrl") or {}).get("url")
                    or item.get("link")
                    or ""
                )
                publisher = (
                    (content.get("provider") or {}).get("displayName")
                    or item.get("publisher")
                    or "Market News"
                )

                if title and title not in seen_titles:
                    seen_titles.add(title)
                    articles.append({
                        "title": title,
                        "link": link,
                        "publisher": publisher,
                    })
                if len(articles) >= max_items:
                    return articles
        except Exception:
            continue
    return articles


@st.cache_data(ttl=300, show_spinner=False)
def cached_analyze_portfolio(df):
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

st.caption("Your beginner-friendly hub for market news, everyday banking, AI tutoring, and portfolio analysis.")

tab1, tab2, tab3, tab4 = st.tabs([
    "Market News",
    "Banking Basics",
    "AI Tutor",
    "Portfolio Analyzer"
])

# ---------------- TAB 1: DAILY NEWS ----------------
with tab1:
    st.subheader("Daily Market News")
    st.write("Top headlines from Indian and global financial markets.")

    news = fetch_general_market_news(max_items=6)

    if not news:
        st.info("No market headlines available right now. Please try again shortly.")
    else:
        for article in news:
            if article["link"]:
                st.markdown(f"- **[{article['title']}]({article['link']})** — *{article['publisher']}*")
            else:
                st.markdown(f"- **{article['title']}** — *{article['publisher']}*")

        st.divider()
        if st.button("Summarize Today's News with AI", key="summarize_news_btn") and client:
            headlines_text = "\n".join(f"- {a['title']}" for a in news)
            prompt = (
                "Summarize these market headlines into 3 short, beginner-friendly bullet points "
                "explaining what is happening in the markets today. No buy/sell advice.\n\n"
                f"{headlines_text}"
            )
            with st.spinner("Summarizing headlines..."):
                try:
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=prompt,
                    )
                    st.session_state["news_summary"] = response.text
                except Exception as e:
                    st.error(f"Could not summarize news: {e}")

        if st.session_state.get("news_summary"):
            st.info(st.session_state["news_summary"])

# ---------------- TAB 2: BANKING BASICS ----------------
with tab2:
    st.subheader("Banking Basics")
    st.write("Quick, beginner-friendly guides for everyday banking tasks.")

    topic = st.selectbox(
        "Choose a topic to learn:",
        [
            "Depositing & Withdrawing Cash",
            "Digital Transfers (UPI, IMPS, NEFT, RTGS)",
            "Cheques & KYC Basics",
            "Savings vs. Current Accounts & Cards",
        ],
    )

    # Clear the old AI answer if the user switches topics
    if st.session_state.get("last_banking_topic") != topic:
        st.session_state["banking_answer"] = None
        st.session_state["last_banking_topic"] = topic

    if topic == "Depositing & Withdrawing Cash":
        with st.expander("ATM Withdrawal", expanded=True):
            st.markdown(
                "1. Insert card and select language\n"
                "2. Choose account type (Savings/Current)\n"
                "3. Enter amount and PIN\n"
                "4. Collect cash, receipt, and card"
            )
        with st.expander("Cash Deposit Machine (CDM)"):
            st.markdown(
                "1. Insert card or enter your account number\n"
                "2. Place flat, unstapled notes in the tray\n"
                "3. Confirm the total count on screen\n"
                "4. Collect your receipt"
            )
        with st.expander("Bank Branch Slip"):
            st.markdown(
                "Fill out a **pay-in/deposit slip** (date, account number, name, denomination breakdown) "
                "or a **withdrawal slip** and submit it at the teller counter."
            )

    elif topic == "Digital Transfers (UPI, IMPS, NEFT, RTGS)":
        transfer_df = pd.DataFrame([
            {"Method": "UPI", "Speed": "Instant", "Availability": "24/7", "Best For": "Everyday mobile payments"},
            {"Method": "IMPS", "Speed": "Instant", "Availability": "24/7", "Best For": "Bank-to-bank urgent transfers"},
            {"Method": "NEFT", "Speed": "Half-hourly batches", "Availability": "24/7", "Best For": "Any amount, no minimum"},
            {"Method": "RTGS", "Speed": "Instant", "Availability": "24/7", "Best For": "High-value (₹2 lakh+)"},
        ])
        st.dataframe(transfer_df, use_container_width=True, hide_index=True)

    elif topic == "Cheques & KYC Basics":
        with st.expander("Writing a Cheque", expanded=True):
            st.markdown(
                "* Write the **date**, **payee name**, and amount in **words & figures** (end words with *\"Only\"*).\n"
                "* Sign exactly as per your bank records.\n"
                "* Cross the top-left corner with two lines (`A/C Payee`) for safety."
            )
        with st.expander("KYC (Know Your Customer)"):
            st.markdown(
                "Mandatory identity and address verification required by banks using documents like "
                "**Aadhaar**, **PAN**, **passport**, or **voter ID**."
            )

    elif topic == "Savings vs. Current Accounts & Cards":
        with st.expander("Savings vs. Current Account", expanded=True):
            st.markdown(
                "* **Savings Account:** For individuals; earns interest on your balance with daily transaction limits.\n"
                "* **Current Account:** For businesses; supports high-volume daily transactions, usually with zero interest."
            )
        with st.expander("Debit vs. Credit Card"):
            st.markdown(
                "* **Debit Card:** Pulls money straight from your bank balance.\n"
                "* **Credit Card:** Lets you borrow up to a set limit and pay the bill later."
            )

    st.divider()
    st.markdown("### Have a different banking doubt?")
    banking_q = st.text_input(
        "Ask anything about banks, accounts, cards, loans, or transfers:",
        placeholder="e.g., What is an IFSC code? or Give me an example of RTGS",
        key="banking_question_input",
    )

    if st.button("Get Answer", type="primary", key="bank_ask_btn") and client:
        if not banking_q.strip():
            st.warning("Please type a banking question first.")
        else:
            prompt = (
                "You are a helpful banking basics guide for beginners in India. "
                "Answer this question clearly and practically in under 5 sentences, "
                "including a short real-life example if helpful. "
                "Handle minor typos gracefully. Do NOT give personal financial advice.\n\n"
                f"Question: {banking_q.strip()}"
            )
            with st.spinner("Finding answer..."):
                try:
                    response = client.models.generate_content(
                        model="gemini-3.5-flash-lite",
                        contents=prompt,
                    )
                    st.session_state["banking_answer"] = response.text
                except Exception as e:
                    st.error(f"Could not generate answer: {e}")

    if st.session_state.get("banking_answer"):
        st.info(st.session_state["banking_answer"])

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

# ---------------- TAB 4: PORTFOLIO ANALYZER ----------------
with tab4:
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