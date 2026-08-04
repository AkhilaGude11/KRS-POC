import html
import os
import uuid
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv

from services.content_formatting import (
    build_deduplicated_composite_text,
    build_table_display_rows,
    item_modality,
    normalize_display_text,
    parse_table_to_rows,
)
from services.staleness_service import summarize_composite_staleness

load_dotenv(Path(__file__).resolve().parent / ".env")

# Configure Streamlit page
st.set_page_config(
    page_title="Knowledge Retrieval System",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")


def normalize_retrieval_response(api_response):
    """Map platform /retrieve response into the shape expected by the UI."""
    ctx = api_response.get("krsContext") or api_response
    normalized_results = []

    for item in ctx.get("results", []):
        provenance = item.get("provenance") or {}
        metadata = {
            "document_id": provenance.get("document_id", "Unknown"),
            "source": provenance.get("source", "Unknown"),
            "document_name": provenance.get("document_name"),
            "version_id": provenance.get("version_id"),
            "modality": provenance.get("modality"),
            "tier": item.get("tier", "Unknown"),
            "source_confidence": item.get("confidence", 0.0),
            "chunk_index": provenance.get("chunk_index", 0),
            "table_title": provenance.get("table_title"),
        }
        normalized_results.append(
            {
                "document": item.get("document", ""),
                "metadata": metadata,
                "distance": item.get("distance", 0.0),
                "staleness": item.get("staleness", "Unknown"),
                "modality": provenance.get("modality") or item.get("modality"),
                "media_url": item.get("media_url"),
            }
        )

    return {
        "context_confidence": ctx.get("context_confidence", 0.0),
        "composite_context": ctx.get("composite_context", ""),
        "composite_staleness": ctx.get("composite_staleness"),
        "results": normalized_results,
    }


def render_table_content(document):
    table_data = build_table_display_rows(document)
    if table_data is not None:
        import pandas as pd

        headers, data_rows = table_data
        try:
            st.dataframe(
                pd.DataFrame(data_rows, columns=headers),
                use_container_width=True,
                hide_index=True,
            )
        except ValueError:
            st.markdown(normalize_display_text(document))
        return

    rows = parse_table_to_rows(document)
    if len(rows) >= 2:
        st.markdown(normalize_display_text(document))
        return

    st.text(normalize_display_text(document))


def render_composite_context(results, composite_context):
    table_items = [
        item for item in results if item_modality(item) == "table"
    ]
    text_items = [
        item
        for item in results
        if item_modality(item) not in {"table", "image"}
    ]

    if table_items:
        st.markdown("**Retrieved Tables**")
        for item in table_items:
            metadata = item.get("metadata") or {}
            title = metadata.get("table_title") or "Retrieved Table"
            st.markdown(f"**{html.escape(str(title))}**")
            render_table_content(item.get("document", ""))

    if text_items:
        text_context = build_deduplicated_composite_text(
            [item.get("document", "") for item in text_items]
        )
        if text_context:
            st.markdown("**Related Text**")
            st.markdown(text_context)
            return

    if not table_items:
        st.markdown(normalize_display_text(composite_context))


def inject_css():
    st.markdown(
        """
        <style>
            :root {
                --bg: #111827;
                --card: #1F2937;
                --primary: #4F6BED;
                --primary-hover: #3F57D6;
                --border: #374151;
                --text: #F3F4F6;
                --muted: #9CA3AF;
                --success: #22C55E;
                --error: #EF4444;
                --warning: #F59E0B;
                --sidebar: #0B1220;
                --input-bg: #111827;
                --radius: 10px;
                --control-height: 2.7rem;
                color-scheme: dark;
            }

            html, body, [class*="css"] {
                font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
            }

            .stApp {
                background: var(--bg);
                color: var(--text);
            }

            .block-container {
                padding-top: 1.6rem;
                padding-bottom: 3rem;
                padding-left: 2rem;
                padding-right: 2rem;
                max-width: 1080px;
            }

            /* Keep sidebar collapse controls visible */
            #MainMenu { visibility: hidden; }
            footer { visibility: hidden; }
            header[data-testid="stHeader"] {
                background: transparent;
                border: none;
            }
            [data-testid="stToolbarActions"] {
                display: none;
            }
            [data-testid="stSidebarCollapseButton"],
            [data-testid="stExpandSidebarButton"],
            [data-testid="collapsedControl"],
            [data-testid="stBaseButton-headerNoPadding"] {
                display: flex !important;
                visibility: visible !important;
                opacity: 1 !important;
                pointer-events: auto !important;
                z-index: 1000 !important;
            }

            /* ---------- Sidebar ---------- */
            [data-testid="stSidebar"] {
                background: var(--sidebar);
                border-right: 1px solid var(--border);
            }

            [data-testid="stSidebar"] > div:first-child {
                padding: 1.25rem 1rem 1.5rem;
            }

            [data-testid="stSidebar"] .sidebar-brand,
            [data-testid="stSidebar"] .sidebar-brand *,
            [data-testid="stSidebar"] .sidebar-nav-label,
            [data-testid="stSidebar"] .sidebar-footer,
            [data-testid="stSidebar"] .stRadio label p,
            [data-testid="stSidebar"] .stRadio label span {
                color: var(--text) !important;
            }

            .sidebar-brand {
                display: flex;
                align-items: center;
                gap: 0.75rem;
                padding: 0.1rem 0.35rem 1.15rem;
                margin-bottom: 0.85rem;
                border-bottom: 1px solid var(--border);
            }

            .sidebar-brand-icon {
                width: 36px;
                height: 36px;
                border-radius: 8px;
                background: rgba(79, 107, 237, 0.12);
                border: 1px solid rgba(79, 107, 237, 0.22);
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 1rem;
                flex-shrink: 0;
            }

            .sidebar-brand-text {
                display: flex;
                flex-direction: column;
                gap: 0.1rem;
                min-width: 0;
            }

            .sidebar-brand-title {
                font-size: 0.92rem;
                font-weight: 650;
                color: var(--text);
                line-height: 1.25;
            }

            .sidebar-brand-sub {
                font-size: 0.72rem;
                color: var(--muted);
                font-weight: 500;
                line-height: 1.3;
            }

            .sidebar-nav-label {
                font-size: 0.7rem;
                font-weight: 600;
                letter-spacing: 0.06em;
                text-transform: uppercase;
                color: var(--muted);
                margin: 0.1rem 0 0.6rem 0.4rem;
            }

            [data-testid="stSidebar"] .stRadio > label {
                display: none;
            }

            [data-testid="stSidebar"] .stRadio div[role="radiogroup"] {
                gap: 0.35rem;
                display: flex;
                flex-direction: column;
            }

            [data-testid="stSidebar"] .stRadio div[role="radiogroup"] label {
                background: transparent;
                border: 1px solid transparent;
                border-radius: 8px;
                padding: 0.65rem 0.8rem;
                transition: background 0.12s ease, border-color 0.12s ease;
                cursor: pointer;
            }

            [data-testid="stSidebar"] .stRadio div[role="radiogroup"] label:hover {
                background: rgba(255, 255, 255, 0.04);
                border-color: var(--border);
            }

            [data-testid="stSidebar"] .stRadio div[role="radiogroup"] label:has(input:checked) {
                background: rgba(79, 107, 237, 0.12);
                border-color: rgba(79, 107, 237, 0.35);
            }

            [data-testid="stSidebar"] .stRadio div[role="radiogroup"] label p,
            [data-testid="stSidebar"] .stRadio div[role="radiogroup"] label span {
                font-size: 0.9rem !important;
                font-weight: 550 !important;
            }

            .sidebar-footer {
                margin-top: 1.5rem;
                padding: 0.85rem 0.75rem 0;
                border-top: 1px solid var(--border);
                font-size: 0.72rem;
                color: var(--muted);
                line-height: 1.45;
            }

            /* ---------- Page header ---------- */
            .page-header {
                display: flex;
                align-items: flex-start;
                gap: 0.85rem;
                margin-bottom: 1.4rem;
                padding-bottom: 1rem;
                border-bottom: 1px solid var(--border);
            }

            .page-header-icon {
                width: 38px;
                height: 38px;
                border-radius: 8px;
                background: rgba(79, 107, 237, 0.1);
                border: 1px solid rgba(79, 107, 237, 0.2);
                display: flex;
                align-items: center;
                justify-content: center;
                font-size: 1.05rem;
                flex-shrink: 0;
                margin-top: 0.1rem;
            }

            .page-header h1 {
                font-size: 1.55rem;
                margin: 0 0 0.25rem;
                font-weight: 650;
                letter-spacing: -0.02em;
                color: var(--text);
                line-height: 1.3;
            }

            .page-header p {
                margin: 0;
                font-size: 0.9rem;
                color: var(--muted);
                line-height: 1.5;
                max-width: 620px;
            }

            /* ---------- Cards & panels ---------- */
            .panel-card,
            .result-card,
            .metric-card,
            .empty-state {
                background: var(--card);
                border: 1px solid var(--border);
                border-radius: var(--radius);
                box-shadow: 0 1px 2px rgba(0, 0, 0, 0.12);
            }

            .panel-intro {
                padding: 1.1rem 1.2rem 0.95rem;
                margin-bottom: 0;
                border-bottom-left-radius: 0;
                border-bottom-right-radius: 0;
                border-bottom: none;
                box-shadow: none;
            }

            .panel-title {
                font-size: 1rem;
                font-weight: 650;
                color: var(--text);
                margin: 0 0 0.25rem;
            }

            .panel-subtitle {
                font-size: 0.88rem;
                color: var(--muted);
                margin: 0;
                line-height: 1.5;
            }

            .section-label {
                font-size: 0.75rem;
                font-weight: 600;
                letter-spacing: 0.04em;
                text-transform: uppercase;
                color: var(--muted);
                margin: 0.3rem 0 0.5rem;
            }

            .section-gap {
                height: 0.5rem;
            }

            .metric-card {
                padding: 1rem 1.1rem;
            }

            .metric-label {
                display: block;
                font-size: 0.7rem;
                text-transform: uppercase;
                color: var(--muted);
                letter-spacing: 0.05em;
                margin-bottom: 0.35rem;
                font-weight: 600;
            }

            .metric-value {
                font-size: 0.98rem;
                font-weight: 600;
                color: var(--text);
                word-break: break-all;
                line-height: 1.4;
            }

            .result-card {
                padding: 1.15rem 1.2rem;
                margin-bottom: 0.9rem;
            }

            .result-header {
                display: flex;
                justify-content: space-between;
                align-items: center;
                gap: 0.75rem;
                flex-wrap: wrap;
                margin-bottom: 0.15rem;
            }

            .result-title {
                font-size: 0.98rem;
                font-weight: 650;
                color: var(--text);
                margin-bottom: 0.15rem;
            }

            .result-subtitle {
                font-size: 0.88rem;
                color: var(--muted);
            }

            .pill {
                display: inline-block;
                padding: 0.28rem 0.65rem;
                border-radius: 6px;
                background: rgba(79, 107, 237, 0.12);
                border: 1px solid rgba(79, 107, 237, 0.25);
                color: #C7D2FE;
                font-size: 0.74rem;
                font-weight: 600;
                white-space: nowrap;
            }

            .meta-grid {
                display: grid;
                grid-template-columns: repeat(2, minmax(0, 1fr));
                gap: 0.7rem;
                margin: 0.95rem 0;
            }

            .meta-item {
                background: rgba(17, 24, 39, 0.55);
                border: 1px solid var(--border);
                border-radius: 8px;
                padding: 0.7rem 0.8rem;
            }

            .meta-label {
                display: block;
                font-size: 0.68rem;
                color: var(--muted);
                text-transform: uppercase;
                letter-spacing: 0.05em;
                margin-bottom: 0.25rem;
                font-weight: 600;
            }

            .meta-value {
                color: var(--text);
                font-size: 0.9rem;
                font-weight: 550;
                word-break: break-word;
                line-height: 1.4;
            }

            .result-body {
                background: rgba(17, 24, 39, 0.55);
                border: 1px solid var(--border);
                border-radius: 8px;
                padding: 1rem;
                margin-top: 0.15rem;
            }

            .result-body h4 {
                color: var(--muted);
                margin: 0 0 0.5rem;
                font-size: 0.75rem;
                font-weight: 600;
                letter-spacing: 0.04em;
                text-transform: uppercase;
            }

            .result-text {
                color: var(--text);
                line-height: 1.65;
                font-size: 0.92rem;
                white-space: pre-wrap;
            }

            .results-count {
                font-size: 0.88rem;
                color: var(--muted);
                margin: 0.2rem 0 0.85rem;
                font-weight: 500;
            }

            .empty-state {
                padding: 2rem 1.4rem;
                text-align: center;
                margin-top: 0.3rem;
            }

            .empty-state-title {
                font-size: 0.98rem;
                font-weight: 650;
                color: var(--text);
                margin-bottom: 0.3rem;
            }

            .empty-state-text {
                font-size: 0.88rem;
                color: var(--muted);
                line-height: 1.5;
                max-width: 420px;
                margin: 0 auto;
            }

            .search-wrap {
                max-width: 920px;
                margin: 0 auto;
            }

            /* ---------- Forms as cards ---------- */
            [data-testid="stForm"] {
                background: var(--card);
                border: 1px solid var(--border);
                border-radius: 0 0 var(--radius) var(--radius);
                border-top: none;
                box-shadow: 0 1px 2px rgba(0, 0, 0, 0.12);
                padding: 0.3rem 1.2rem 1.25rem;
                margin-bottom: 1.15rem;
            }

            .card-stack {
                margin-bottom: 1.15rem;
            }

            .card-stack .panel-intro {
                margin-bottom: 0;
            }

            /* ---------- Buttons (force readable white text) ---------- */
            .stButton > button,
            .stDownloadButton > button,
            .stFormSubmitButton > button,
            [data-testid="stFileUploader"] button {
                border: 1px solid #3F57D6 !important;
                border-radius: 8px !important;
                background: var(--primary) !important;
                color: #FFFFFF !important;
                padding: 0.6rem 1.15rem !important;
                min-height: var(--control-height) !important;
                font-weight: 600 !important;
                font-size: 0.94rem !important;
                letter-spacing: 0.01em;
                box-shadow: none !important;
                transition: background 0.12s ease, border-color 0.12s ease;
            }

            .stButton > button *,
            .stDownloadButton > button *,
            .stFormSubmitButton > button *,
            [data-testid="stFileUploader"] button * {
                color: #FFFFFF !important;
                fill: #FFFFFF !important;
            }

            .stButton > button p,
            .stDownloadButton > button p,
            .stFormSubmitButton > button p,
            [data-testid="stFileUploader"] button p {
                color: #FFFFFF !important;
                font-weight: 600 !important;
                font-size: 0.94rem !important;
                margin: 0 !important;
            }

            .stButton > button:hover,
            .stDownloadButton > button:hover,
            .stFormSubmitButton > button:hover,
            [data-testid="stFileUploader"] button:hover {
                background: var(--primary-hover) !important;
                border-color: #3549C4 !important;
                color: #FFFFFF !important;
                box-shadow: none !important;
            }

            .stButton > button:hover *,
            .stFormSubmitButton > button:hover *,
            [data-testid="stFileUploader"] button:hover * {
                color: #FFFFFF !important;
            }

            .stButton > button:focus,
            .stFormSubmitButton > button:focus {
                box-shadow: 0 0 0 2px rgba(79, 107, 237, 0.28) !important;
                color: #FFFFFF !important;
            }

            .stButton > button:disabled,
            .stFormSubmitButton > button:disabled {
                background: #4B5563 !important;
                border-color: #4B5563 !important;
                color: #E5E7EB !important;
                box-shadow: none !important;
                cursor: not-allowed;
                opacity: 0.85;
            }

            .stButton > button:disabled *,
            .stFormSubmitButton > button:disabled * {
                color: #E5E7EB !important;
            }

            /* ---------- Inputs ---------- */
            .stTextInput > div > div > input,
            .stNumberInput input,
            .stTextArea textarea,
            .stSelectbox > div > div > div {
                border-radius: 8px !important;
                border: 1px solid var(--border) !important;
                background: var(--input-bg) !important;
                color: var(--text) !important;
                padding: 0.58rem 0.8rem !important;
                min-height: var(--control-height) !important;
                font-size: 0.92rem !important;
            }

            .stTextInput > div > div > input:focus,
            .stNumberInput input:focus,
            .stTextArea textarea:focus {
                border-color: #6B7FE8 !important;
                box-shadow: 0 0 0 1px rgba(79, 107, 237, 0.25) !important;
            }

            .stSelectbox [data-baseweb="select"] > div {
                border-radius: 8px !important;
                border-color: var(--border) !important;
                background: var(--input-bg) !important;
                min-height: var(--control-height) !important;
                color: var(--text) !important;
            }

            .stSlider {
                padding-top: 0.55rem;
                padding-bottom: 0.8rem;
            }

            .stSlider [data-testid="stThumbValue"] {
                color: var(--text) !important;
            }

            [data-testid="stFileUploader"] {
                border: 1px dashed var(--border);
                border-radius: var(--radius);
                background: rgba(17, 24, 39, 0.45);
                padding: 1.2rem 1rem;
                transition: border-color 0.12s ease, background 0.12s ease;
                margin-bottom: 0.3rem;
            }

            [data-testid="stFileUploader"]:hover {
                border-color: #6B7FE8;
                background: rgba(17, 24, 39, 0.65);
            }

            [data-testid="stFileUploader"] section {
                border: none !important;
                background: transparent !important;
            }

            [data-testid="stFileUploader"] small,
            [data-testid="stFileUploader"] span,
            [data-testid="stFileUploader"] p {
                color: var(--muted) !important;
            }

            /* Field labels only — do not override button text */
            [data-testid="stWidgetLabel"] p,
            [data-testid="stWidgetLabel"] label,
            .stTextInput label p,
            .stSelectbox label p,
            .stNumberInput label p,
            .stSlider label p,
            .stFileUploader label p {
                color: var(--muted) !important;
                font-weight: 550 !important;
                font-size: 0.86rem !important;
            }

            /* Alerts */
            [data-testid="stAlert"] {
                border-radius: 8px;
                border: 1px solid var(--border);
            }

            div[data-testid="stVerticalBlock"] > div:has(> .card-stack) {
                gap: 0;
            }

            @media (max-width: 800px) {
                .page-header h1 { font-size: 1.35rem; }
                .meta-grid { grid-template-columns: 1fr; }
                .block-container {
                    padding-top: 1.1rem;
                    padding-left: 1rem;
                    padding-right: 1rem;
                }
                .search-wrap { max-width: 100%; }
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_brand():
    st.sidebar.markdown(
        """
        <div class="sidebar-brand">
            <div class="sidebar-brand-icon">🧠</div>
            <div class="sidebar-brand-text">
                <div class="sidebar-brand-title">Knowledge Retrieval</div>
                <div class="sidebar-brand-sub">Enterprise AI Platform</div>
            </div>
        </div>
        <div class="sidebar-nav-label">Navigation</div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_footer():
    st.sidebar.markdown(
        """
        <div class="sidebar-footer">
            Knowledge Retrieval System<br/>
            Secure document ingestion &amp; search
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_header(title, subtitle, icon="📄"):
    st.markdown(
        f"""
        <div class="page-header">
            <div class="page-header-icon">{icon}</div>
            <div>
                <h1>{title}</h1>
                <p>{subtitle}</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_card_intro(title, subtitle):
    st.markdown(
        f"""
        <div class="card-stack">
            <div class="panel-card panel-intro">
                <div class="panel-title">{title}</div>
                <div class="panel-subtitle">{subtitle}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


inject_css()
render_sidebar_brand()

page = st.sidebar.radio(
    "Navigation",
    ["📄 Document Ingestion", "🔍 Knowledge Retrieval"],
    label_visibility="collapsed",
)

render_sidebar_footer()

# Normalize page labels for logic (icons are UI-only)
if "Document Ingestion" in page:
    page_key = "Document Ingestion"
else:
    page_key = "Knowledge Retrieval"

if page_key == "Document Ingestion":
    render_header(
        "Document Ingestion",
        "Upload and ingest documents into the knowledge system.",
        icon="📄",
    )
    render_card_intro(
        "Upload & Ingest",
        "Add a PDF, DOCX, TXT, MD, or CSV file. Text, tables, and images are extracted automatically.",
    )

    with st.form("ingestion_form"):
        st.markdown('<div class="section-label">Document file</div>', unsafe_allow_html=True)
        uploaded_file = st.file_uploader(
            "Upload Document",
            type=["pdf", "docx", "txt", "md", "csv"],
        )

        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
        st.markdown('<div class="section-label">Document metadata</div>', unsafe_allow_html=True)

        col1, col2 = st.columns(2, gap="medium")

        with col1:
            document_name = st.text_input("Document Name")
            tier = st.selectbox("Tier", ["Universal", "Enterprise", "Team"])

        with col2:
            source = st.text_input("Source")
            source_confidence = st.slider(
                "Source Confidence",
                min_value=0.0,
                max_value=1.0,
                value=0.90,
                step=0.01,
            )

        st.markdown('<div class="section-gap"></div>', unsafe_allow_html=True)
        submit_button = st.form_submit_button("Ingest Document", use_container_width=True)

        if submit_button:
            if not uploaded_file:
                st.error("Please upload a supported document file.")
            elif not document_name:
                st.error("Please enter a document name.")
            elif not source:
                st.error("Please enter a source.")
            else:
                try:
                    file_extension = uploaded_file.name.rsplit(".", 1)[-1].lower()
                    content_types = {
                        "pdf": "application/pdf",
                        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        "txt": "text/plain",
                        "md": "text/markdown",
                        "csv": "text/csv",
                    }
                    files = {
                        "file": (
                            uploaded_file.name,
                            uploaded_file.getvalue(),
                            content_types.get(file_extension, "application/octet-stream"),
                        )
                    }
                    data = {
                        "document_name": document_name,
                        "tier": tier,
                        "source": source,
                        "source_confidence": source_confidence,
                    }

                    response = requests.post(
                        f"{API_BASE_URL}/ingest",
                        files=files,
                        data=data,
                        timeout=300,
                    )

                    if response.status_code == 200:
                        result = response.json()
                        st.success(result.get("message", "Document ingested successfully."))

                        modality_counts = result.get("modality_counts", {})
                        if modality_counts:
                            summary = ", ".join(
                                f"{count} {modality}"
                                for modality, count in modality_counts.items()
                            )
                            st.info(f"Stored chunks: {summary}")

                        col1, col2 = st.columns(2, gap="medium")
                        with col1:
                            st.markdown(
                                f"""
                                <div class="metric-card">
                                    <span class="metric-label">Document ID</span>
                                    <div class="metric-value">{result.get('document_id', 'N/A')}</div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )
                        with col2:
                            st.markdown(
                                f"""
                                <div class="metric-card">
                                    <span class="metric-label">Version ID</span>
                                    <div class="metric-value">{result.get('version_id', 'N/A')}</div>
                                </div>
                                """,
                                unsafe_allow_html=True,
                            )
                    else:
                        try:
                            error_detail = response.json()
                            st.error(f"Error: {response.status_code} - {str(error_detail)}")
                        except Exception:
                            st.error(f"Error: {response.status_code} - {response.text}")

                except requests.exceptions.ConnectionError:
                    st.error("Unable to connect to the backend.")
                except requests.exceptions.Timeout:
                    st.error("Request timed out. Please try again.")
                except Exception as e:
                    st.error(f"An error occurred: {str(e)}")

elif page_key == "Knowledge Retrieval":
    render_header(
        "Knowledge Retrieval",
        "Search across knowledge tiers and review retrieved content.",
        icon="🔍",
    )
    render_card_intro(
        "Search & Retrieve",
        "Ask a question, retrieve the best matching chunks, and explore the results.",
    )

    if "retrieval_response" not in st.session_state:
        st.session_state.retrieval_response = None
    if "retrieval_error" not in st.session_state:
        st.session_state.retrieval_error = ""
    if "retrieval_query" not in st.session_state:
        st.session_state.retrieval_query = ""
    if "retrieval_top_k" not in st.session_state:
        st.session_state.retrieval_top_k = 5

    st.markdown('<div class="search-wrap">', unsafe_allow_html=True)

    with st.form("retrieval_form"):
        col1, col2, col3 = st.columns([3, 1, 1], gap="medium")

        with col1:
            st.text_input(
                "Query",
                placeholder="Enter your search query...",
                key="retrieval_query",
            )

        with col2:
            st.text_input(
                "Company ID",
                value="demo-company",
                key="retrieval_company_id",
                help="Required by the runtime retrieval API.",
            )

        with col3:
            if "retrieval_top_k" not in st.session_state:
                st.session_state["retrieval_top_k"] = 5

            st.number_input(
                "Top K",
                min_value=1,
                max_value=20,
                key="retrieval_top_k",
            )

        submit_button = st.form_submit_button("Retrieve Knowledge", use_container_width=True)

        if submit_button:
            st.session_state.retrieval_error = ""
            st.session_state.retrieval_response = None

            if not st.session_state.retrieval_query:
                st.session_state.retrieval_error = "Please enter a query."
            elif not st.session_state.get("retrieval_company_id", "").strip():
                st.session_state.retrieval_error = "Please enter a company ID."
            else:
                try:
                    request_body = {
                        "traceId": str(uuid.uuid4()),
                        "company_id": st.session_state.retrieval_company_id.strip(),
                        "query": st.session_state.retrieval_query,
                        "top_k": st.session_state.retrieval_top_k,
                    }

                    response = requests.post(
                        f"{API_BASE_URL}/retrieve",
                        json=request_body,
                        timeout=120,
                    )

                    if response.status_code == 200:
                        st.session_state.retrieval_response = normalize_retrieval_response(
                            response.json()
                        )
                    else:
                        try:
                            error_detail = response.json()
                            st.session_state.retrieval_error = f"Error: {response.status_code} - {error_detail}"
                        except Exception:
                            st.session_state.retrieval_error = f"Error: {response.status_code} - {response.text}"

                except requests.exceptions.ConnectionError:
                    st.session_state.retrieval_error = "Unable to connect to the backend."
                except requests.exceptions.Timeout:
                    st.session_state.retrieval_error = "Request timed out. Please try again."
                except Exception as e:
                    st.session_state.retrieval_error = f"An error occurred: {str(e)}"

    st.markdown("</div>", unsafe_allow_html=True)

    if st.session_state.retrieval_error:
        st.error(st.session_state.retrieval_error)

    if st.session_state.retrieval_response is not None:
        result = st.session_state.retrieval_response
        results = result.get("results", [])
        composite_context = result.get("composite_context", "")
        composite_staleness = result.get("composite_staleness") or summarize_composite_staleness(results)
        staleness_overall = composite_staleness.get("overall", "Unknown")
        staleness_counts = composite_staleness.get("counts") or {}
        staleness_flag = composite_staleness.get("staleness_flag", False)
        current_count = staleness_counts.get("Current", 0)
        stale_count = staleness_counts.get("Stale", 0)
        outdated_count = staleness_counts.get("Outdated", 0)
        unknown_count = staleness_counts.get("Unknown", 0)

        st.markdown(
            f"""
            <div class="panel-card" style="padding: 1.2rem 1.3rem; margin-bottom: 1.15rem;">
                <div class="panel-title">Search Summary</div>
                <div class="panel-subtitle">Context confidence, staleness, and number of retrieved chunks.</div>
                <div class="meta-grid">
                    <div class="meta-item">
                        <span class="meta-label">Context Confidence</span>
                        <div class="meta-value">{result.get('context_confidence', 0.0):.2f}</div>
                    </div>
                    <div class="meta-item">
                        <span class="meta-label">Composite Staleness</span>
                        <div class="meta-value">{html.escape(str(staleness_overall))}</div>
                    </div>
                    <div class="meta-item">
                        <span class="meta-label">Retrieved Chunks</span>
                        <div class="meta-value">{len(results)}</div>
                    </div>
                    <div class="meta-item">
                        <span class="meta-label">Staleness Flag (CAS)</span>
                        <div class="meta-value">{html.escape(str(staleness_flag))}</div>
                    </div>
                    <div class="meta-item">
                        <span class="meta-label">Current / Stale / Outdated</span>
                        <div class="meta-value">{current_count} / {stale_count} / {outdated_count}</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if composite_context:
            staleness_note = (
                f"Overall staleness: {staleness_overall} "
                f"(flag={staleness_flag}; {current_count} current, {stale_count} stale, "
                f"{outdated_count} outdated"
                + (f", {unknown_count} unknown" if unknown_count else "")
                + ")."
            )
            st.markdown(
                f"""
                <div class="panel-card" style="padding: 1.2rem 1.3rem; margin-bottom: 1.15rem;">
                    <div class="panel-title">Composite Context</div>
                    <div class="panel-subtitle">Combined content from all retrieved chunks across all tiers, deduplicated and ordered by relevance. {html.escape(staleness_note)}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            st.markdown("**Combined Chunks**")
            render_composite_context(results, composite_context)

        if not results:
            st.info("No matching knowledge found. Try a different query or increase Top K.")
        else:
            st.markdown(
                f"<div class='results-count'>Found {len(results)} result(s)</div>",
                unsafe_allow_html=True,
            )

            for idx, item in enumerate(results):
                document = item.get("document", "")
                metadata = item.get("metadata", {})
                distance = item.get("distance", 0.0)
                staleness = item.get("staleness", "Unknown")
                modality = item.get("modality") or metadata.get("modality", "text")
                media_url = item.get("media_url")

                doc_name = metadata.get("document_name") or metadata.get("title") or metadata.get("source") or "Unknown"
                source = metadata.get("source") or "Unknown"
                doc_id = metadata.get("document_id", "Unknown")
                version_id = metadata.get("version_id", "Unknown")
                tier = metadata.get("tier", "Unknown")
                chunk_index = metadata.get("chunk_index", 0)
                source_confidence = metadata.get("source_confidence", 0.0)

                st.markdown(
                    f"""
                    <div class="result-card">
                        <div class="result-header">
                            <div>
                                <div class="result-title">Result #{idx + 1}</div>
                                <div class="result-subtitle">{html.escape(str(doc_name))}</div>
                            </div>
                            <div class="pill">{html.escape(str(modality).title())} | Confidence {source_confidence:.2f}</div>
                        </div>
                        <div class="meta-grid">
                            <div class="meta-item">
                                <span class="meta-label">Content Type</span>
                                <div class="meta-value">{html.escape(str(modality).title())}</div>
                            </div>
                            <div class="meta-item">
                                <span class="meta-label">Document Name</span>
                                <div class="meta-value">{html.escape(str(doc_name))}</div>
                            </div>
                            <div class="meta-item">
                                <span class="meta-label">Document ID</span>
                                <div class="meta-value">{html.escape(str(doc_id))}</div>
                            </div>
                            <div class="meta-item">
                                <span class="meta-label">Chunk Number</span>
                                <div class="meta-value">{html.escape(str(chunk_index))}</div>
                            </div>
                            <div class="meta-item">
                                <span class="meta-label">Confidence</span>
                                <div class="meta-value">{source_confidence:.2f}</div>
                            </div>
                            <div class="meta-item">
                                <span class="meta-label">Version</span>
                                <div class="meta-value">{html.escape(str(version_id))}</div>
                            </div>
                            <div class="meta-item">
                                <span class="meta-label">Stale Status</span>
                                <div class="meta-value">{html.escape(str(staleness))}</div>
                            </div>
                            <div class="meta-item">
                                <span class="meta-label">Source</span>
                                <div class="meta-value">{html.escape(str(source))}</div>
                            </div>
                            <div class="meta-item">
                                <span class="meta-label">Tier</span>
                                <div class="meta-value">{html.escape(str(tier))}</div>
                            </div>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

                st.markdown("**Retrieved Content**")
                if modality == "image" and media_url:
                    st.caption(normalize_display_text(document))
                    st.image(f"{API_BASE_URL}{media_url}", caption=f"Retrieved image from {doc_name}")
                elif modality == "table":
                    table_title = metadata.get("table_title")
                    if table_title:
                        st.markdown(f"**{html.escape(str(table_title))}**")
                    render_table_content(document)
                else:
                    st.markdown(normalize_display_text(document))
    elif not st.session_state.retrieval_error:
        st.markdown(
            """
            <div class="empty-state">
                <div class="empty-state-title">Results will appear here</div>
                <div class="empty-state-text">
                    Enter a query above and click Retrieve Knowledge to search the knowledge base.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
