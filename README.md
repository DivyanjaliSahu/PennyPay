# PennyPay

PennyPay is a 4-tab, dark-mode personal finance and AI tutoring web app built with Python, Streamlit, and the Google Gemini API. It helps beginner investors stay updated on daily market news, learn everyday banking essentials, analyze mixed-currency stock portfolios (USD & INR), and explore investing concepts through a context-aware AI tutor.

![Python](https://img.shields.io/badge/Python-3.10+-blue?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-App-FF4B4B?logo=streamlit&logoColor=white)
![Gemini API](https://img.shields.io/badge/Google%20Gemini-google--genai-4285F4?logo=google&logoColor=white)
![Yahoo Finance](https://img.shields.io/badge/Market%20Data-yfinance-6001D2)
![Altair](https://img.shields.io/badge/Charts-Altair-2ca02c)


## Features

### 1. Daily Market News (Tab 1)
- Fetches broad Indian and global market headlines automatically via Yahoo Finance index tickers (`^NSEI`, `^BSESN`, `^GSPC`) with duplicate filtering.
- Generates beginner-friendly, 3-bullet AI summaries of the day's headlines using Gemini (`google-genai`).
- Persists generated summaries in `st.session_state` so they remain visible when switching tabs.

### 2. Banking Basics & AI Q&A (Tab 2)
- Interactive beginner guides for everyday banking tasks in India: depositing & withdrawing cash (ATM, CDM, branch slips), digital transfers (UPI, IMPS, NEFT, RTGS comparison table), cheques & KYC, and accounts/cards.
- Clean `st.expander` cards and a built-in comparison DataFrame for quick scanning.
- **Universal AI Banking Q&A:** Ask any banking question—with real-life examples and typo handling—powered by Gemini (`google-genai`).

### 3. AI Finance Tutor (Tab 3)
- Multi-turn chat interface backed by `st.session_state` that remembers recent conversation history for natural follow-up questions.
- Understands informal phrasing and typos, delivering clear, college-level explanations in under 5 sentences.
- Includes a one-click **Clear Chat** button to reset the conversation.

### 4. Portfolio Analyzer (Tab 4)
- Accepts custom portfolio CSV uploads or loads a built-in sample portfolio (`sample_portfolio.csv`).
- **Real-time multi-currency conversion:** Automatically converts US equities (USD) into INR (`₹`) using live `USDINR=X` FX data so mixed global/Indian portfolios (e.g., `RELIANCE.NS` + US stocks) can be compared accurately.
- **Defensive CSV validation:** Gracefully handles typos, missing fields, and formatting issues without crashing the UI.
- **Interactive visualization:** Displays allocation breakdowns in a bold, high-contrast Altair bar chart designed for dark mode.
- **AI Educational Feedback:** Evaluates diversification and concentration risk without giving buy/sell advice, resetting automatically only when a new CSV is uploaded.
  

## Tech Stack
- **Frontend / App Framework:** Streamlit
- **LLM Integration:** Google Gemini API (`google-genai` SDK)
- **Financial Data:** Yahoo Finance (`yfinance`)
- **Data Processing:** Pandas
- **Data Visualization:** Altair
- **State & Performance:** `@st.cache_data` (API caching) & `st.session_state` (persistent UI state)



## Project Structure
```text
PennyPay/
├── app.py                  # Main 4-tab Streamlit application & UI
├── portfolio_helper.py     # CSV cleaning, validation & portfolio analytics helpers
├── sample_portfolio.csv    # Sample multi-currency portfolio for quick testing
├── requirements.txt        # Python dependencies
├── .gitignore              # Excludes .env and __pycache__
└── README.md               # Project documentation
