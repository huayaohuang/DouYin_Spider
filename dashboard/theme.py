"""Streamlit 全局视觉主题（浅色）。"""

import streamlit as st


def inject_theme():
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,400;0,9..40,500;0,9..40,600;0,9..40,700;1,9..40,400&display=swap');

        :root {
            --dy-pink: #FE2C55;
            --dy-cyan: #25F4EE;
            --dy-bg: #ffffff;
            --dy-surface: #f8f9fb;
            --dy-card: #ffffff;
            --dy-border: #e8eaef;
            --dy-text: #1a1a2e;
            --dy-muted: #6b7280;
        }

        html, body, [class*="css"] {
            font-family: 'DM Sans', 'Segoe UI', system-ui, sans-serif;
            color: var(--dy-text);
        }

        .stApp {
            background: linear-gradient(180deg, #ffffff 0%, #f9fafb 50%, #f5f6f8 100%);
        }

        [data-testid="stSidebar"] {
            background: #ffffff;
            border-right: 1px solid var(--dy-border);
            box-shadow: 2px 0 12px rgba(0, 0, 0, 0.04);
        }

        [data-testid="stSidebar"] .stMarkdown,
        [data-testid="stSidebar"] .stMarkdown p {
            color: var(--dy-text);
        }

        [data-testid="stSidebar"] .stMarkdown h1 {
            font-size: 1.15rem !important;
            font-weight: 700 !important;
            background: linear-gradient(90deg, var(--dy-pink), #ff6b8a);
            -webkit-background-clip: text;
            -webkit-text-fill-color: transparent;
        }

        [data-testid="stMainBlockContainer"] {
            color: var(--dy-text);
        }

        div[data-testid="stMetric"] {
            background: var(--dy-card);
            border: 1px solid var(--dy-border);
            border-radius: 14px;
            padding: 14px 16px;
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
        }

        div[data-testid="stMetric"] label {
            color: var(--dy-muted) !important;
            font-size: 0.78rem !important;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }

        div[data-testid="stMetric"] [data-testid="stMetricValue"] {
            color: var(--dy-text) !important;
            font-weight: 700 !important;
        }

        .dy-hero {
            background: linear-gradient(135deg, rgba(254,44,85,0.06) 0%, rgba(37,244,238,0.04) 100%);
            border: 1px solid var(--dy-border);
            border-radius: 18px;
            padding: 28px 32px;
            margin-bottom: 1.5rem;
            box-shadow: 0 2px 12px rgba(0, 0, 0, 0.03);
        }

        .dy-hero h1 {
            margin: 0 0 8px 0;
            font-size: 1.85rem;
            font-weight: 700;
            color: var(--dy-text);
        }

        .dy-hero p {
            margin: 0;
            color: var(--dy-muted);
            font-size: 0.95rem;
            line-height: 1.5;
        }

        .dy-card {
            background: var(--dy-card);
            border: 1px solid var(--dy-border);
            border-radius: 14px;
            padding: 20px;
            margin-bottom: 12px;
            box-shadow: 0 1px 6px rgba(0, 0, 0, 0.04);
            transition: box-shadow 0.15s, border-color 0.15s;
        }

        .dy-card:hover {
            border-color: rgba(254, 44, 85, 0.25);
            box-shadow: 0 4px 16px rgba(254, 44, 85, 0.08);
        }

        .dy-card h3 {
            margin: 0 0 6px 0;
            font-size: 1rem;
            color: var(--dy-text);
        }

        .dy-card p {
            margin: 0;
            font-size: 0.85rem;
            color: var(--dy-muted);
        }

        .stTabs [data-baseweb="tab-list"] {
            gap: 6px;
            background: transparent;
        }

        .stTabs [data-baseweb="tab"] {
            background: var(--dy-surface);
            border-radius: 10px;
            border: 1px solid var(--dy-border);
            padding: 8px 16px;
            color: var(--dy-muted);
        }

        .stTabs [aria-selected="true"] {
            background: rgba(254, 44, 85, 0.08) !important;
            border-color: rgba(254, 44, 85, 0.35) !important;
            color: var(--dy-pink) !important;
            font-weight: 600;
        }

        .stButton > button[kind="primary"] {
            background: linear-gradient(90deg, #FE2C55, #e91e63);
            color: #ffffff !important;
            border: none;
            border-radius: 10px;
            font-weight: 600;
            transition: transform 0.15s, box-shadow 0.15s;
        }

        .stButton > button[kind="primary"]:hover {
            transform: translateY(-1px);
            box-shadow: 0 4px 16px rgba(254, 44, 85, 0.3);
        }

        .stButton > button[kind="secondary"] {
            background: #ffffff;
            border: 1px solid var(--dy-border);
            color: var(--dy-text);
            border-radius: 10px;
        }

        .stButton > button[kind="secondary"]:hover {
            border-color: rgba(254, 44, 85, 0.4);
            color: var(--dy-pink);
        }

        .stDownloadButton > button {
            border-radius: 10px;
            border-color: var(--dy-border);
            background: #ffffff;
        }

        [data-testid="stExpander"] {
            background: #ffffff;
            border: 1px solid var(--dy-border);
            border-radius: 12px;
        }

        hr {
            border-color: var(--dy-border) !important;
            opacity: 1;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def hero(title: str, subtitle: str):
    st.markdown(
        f'<div class="dy-hero"><h1>{title}</h1><p>{subtitle}</p></div>',
        unsafe_allow_html=True,
    )


def feature_card(title: str, desc: str):
    st.markdown(
        f'<div class="dy-card"><h3>{title}</h3><p>{desc}</p></div>',
        unsafe_allow_html=True,
    )
