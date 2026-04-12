"""
Gnani AI Data Analytics Agent — Main Application
==================================================
Cyberpunk Neon Dynamic Layout Engine.
Users can drag & drop (configure) widgets dynamically onto their dashboard.
"""

import streamlit as st
import pandas as pd
import json
import os
import logging
import uuid
import ui_components

import database as db
import processor
import mailer
from config import (
    APP_NAME, APP_TAGLINE, APP_VERSION,
    MAX_UPLOAD_SIZE_MB, MAX_UPLOAD_ROWS,
    GEMINI_API_KEY, OPENAI_API_KEY,
    SENDER_EMAIL, SENDER_APP_PASSWORD,
)

# ── Logging Setup ─────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(name)s: %(message)s')
logger = logging.getLogger(__name__)

# ── Initialize Database (once) ────────────────────────────────
db.init_db()

# ── Page Configuration ────────────────────────────────────────
st.set_page_config(page_title=APP_NAME, page_icon="📊", layout="wide", initial_sidebar_state="expanded")

# ── Safe File Load helper to prevent circular imports ─────────
def safe_load_file(uploaded_file):
    file_size_mb = uploaded_file.size / (1024 * 1024)
    if file_size_mb > MAX_UPLOAD_SIZE_MB:
        return None, f"File too large: {file_size_mb:.1f} MB"
    try:
        if uploaded_file.name.endswith('.csv'):
            df = pd.read_csv(uploaded_file, nrows=MAX_UPLOAD_ROWS + 1)
        elif uploaded_file.name.endswith('.json'):
            df = pd.read_json(uploaded_file)
        else:
            df = pd.read_excel(uploaded_file, nrows=MAX_UPLOAD_ROWS + 1)
    except Exception as e:
        return None, f"Error loading file: {e}"
    if len(df) > MAX_UPLOAD_ROWS:
        return None, "File has too many rows."
    return df, None


# ══════════════════════════════════════════════════════════════
# DATA & STATE INITIALIZATION
# ══════════════════════════════════════════════════════════════

# 1. Select Client
existing_schemas = db.get_schemas()
client_options = ["-- Select/Create Client --", "General"] + list(existing_schemas.keys())
selected_client = st.sidebar.selectbox("Active Workspace", client_options)

if selected_client == "-- Select/Create Client --":
    st.sidebar.info("Select 'General' to use without schemas, or create a new client.")

# 2. Get Layout Config from DB
layout_data = db.get_user_layout(selected_client)
if 'widgets' not in st.session_state or st.session_state.get('active_client') != selected_client:
    # Load from DB on client change
    st.session_state['active_client'] = selected_client
    
    # Default layout if new
    default_widgets = [
        {"id": str(uuid.uuid4()), "type": "📤 Data Upload", "row": 0, "col_span": 2},
        {"id": str(uuid.uuid4()), "type": "🔌 API Connector", "row": 0, "col_span": 1},
        {"id": str(uuid.uuid4()), "type": "🚀 Data Builder", "row": 1, "col_span": 3},
        {"id": str(uuid.uuid4()), "type": "🤖 AI Chat", "row": 2, "col_span": 1},
        {"id": str(uuid.uuid4()), "type": "📊 Chart (Distribution)", "row": 2, "col_span": 2},
    ]
    st.session_state['widgets'] = layout_data['layout'] if layout_data['layout'] else default_widgets
    
    default_theme = {
        '--neon-primary': '#00f3ff',
        '--neon-secondary': '#ff00ea',
        '--bg-color': '#0d0d12',
        '--card-bg': 'rgba(20, 20, 30, 0.6)',
        '--blur-radius': '12px'
    }
    st.session_state['theme'] = layout_data['theme'] if layout_data['theme'] else default_theme

# ── Dynamic CSS Injection ─────────────────────────────────────
css_path = os.path.join(os.path.dirname(__file__), "assets", "style.css")
if os.path.exists(css_path):
    with open(css_path) as f:
        core_css = f.read()
        
        # Inject dynamic CSS variables into the theme
        dynamic_vars = "\\n".join([f"{k}: {v};" for k,v in st.session_state['theme'].items()])
        injected_css = f":root {{ {dynamic_vars} }}"
        
        st.markdown(f"<style>{core_css} {injected_css}</style>", unsafe_allow_html=True)


# ══════════════════════════════════════════════════════════════
# SIDEBAR RE-DESIGN
# ══════════════════════════════════════════════════════════════
st.sidebar.divider()
st.sidebar.subheader("🎨 Neon Theme Builder")
primary = st.sidebar.color_picker("Primary Neon Glow", st.session_state['theme'].get('--neon-primary', '#00f3ff'))
secondary = st.sidebar.color_picker("Secondary Accent", st.session_state['theme'].get('--neon-secondary', '#ff00ea'))
dark_mode = st.sidebar.slider("Background Darkness", 0.0, 1.0, 0.95, 0.05)

if st.sidebar.button("💾 Apply Theme", use_container_width=True):
    st.session_state['theme']['--neon-primary'] = primary
    st.session_state['theme']['--neon-secondary'] = secondary
    bg_hex = f"#{int(255*(1-dark_mode)):02x}{int(255*(1-dark_mode)):02x}{int(255*(1-dark_mode)):02x}"
    if dark_mode > 0.9: bg_hex = "#0d0d12"
    st.session_state['theme']['--bg-color'] = bg_hex
    db.save_user_layout(selected_client, st.session_state['widgets'], st.session_state['theme'])
    st.rerun()

st.sidebar.divider()

# Edit Mode Toggle
st.sidebar.subheader("⚙️ Layout Engine")
edit_mode = st.sidebar.toggle('🛠️ Enable Layout Editor')

if edit_mode:
    st.sidebar.info("Add new widgets and assign them to rows and columns.")
    with st.sidebar.form("add_widget_form"):
        w_type = st.selectbox("Widget Feature", [
            "📤 Data Upload", "🔌 API Connector", "🚀 Data Builder", 
            "🤖 AI Chat", "📊 Chart (Distribution)", "📊 Chart (Pie)", 
            "📊 Chart (Correlation)", "📊 Chart (Nulls)"
        ])
        w_row = st.number_input("Grid Row ID", min_value=0, max_value=20, value=0)
        w_span = st.slider("Grid Columns Span (1-3)", 1, 3, 1)
        if st.form_submit_button("➕ Add to Dashboard"):
            st.session_state['widgets'].append({
                "id": str(uuid.uuid4())[:8],
                "type": w_type,
                "row": w_row,
                "col_span": w_span
            })
            db.save_user_layout(selected_client, st.session_state['widgets'], st.session_state['theme'])
            st.rerun()

    if st.sidebar.button("🗑️ Reset Layout to Default", type="primary"):
        st.session_state['widgets'] = []
        db.save_user_layout(selected_client, [], st.session_state['theme'])
        st.rerun()


# ── AI Engine Helper ──────────────────────────────────────────
def get_ai_engine():
    from ai_engine import GnaniAIEngine
    # Auto-load keys from .env without asking in UI if possible
    return GnaniAIEngine(
        gemini_key=GEMINI_API_KEY,
        openai_key=OPENAI_API_KEY,
    )


# ══════════════════════════════════════════════════════════════
# DYNAMIC DASHBOARD RENDERER
# ══════════════════════════════════════════════════════════════

st.title(f"{APP_NAME} ⚡")
st.caption("Cyberpunk Dashboard active. Workspace: " + selected_client)

if edit_mode:
    st.warning("⚠️ Edit Mode Active. Configure widgets directly via the cards.")

# Group widgets by row
rows = {}
for w in st.session_state['widgets']:
    r = w.get('row', 0)
    if r not in rows:
        rows[r] = []
    rows[r].append(w)

# Sort rows 0, 1, 2...
for r_idx in sorted(rows.keys()):
    row_widgets = rows[r_idx]
    
    # Calculate column ratios
    total_spans = sum(w.get('col_span', 1) for w in row_widgets)
    if total_spans == 0: total_spans = 1 # fallback
    
    # Create the columns array based on user spans
    cols = st.columns([w.get('col_span', 1) for w in row_widgets])
    
    for idx, col in enumerate(cols):
        w = row_widgets[idx]
        with col:
            # Wrap in glass container
            st.markdown('<div class="glass-container">', unsafe_allow_html=True)
            
            if edit_mode:
                ed_c1, ed_c2, ed_c3, ed_c4 = st.columns(4)
                with ed_c1: st.write(f"**{w['type']}**")
                with ed_c2: 
                    new_row = st.number_input("Row", value=w['row'], key=f"r_{w['id']}")
                with ed_c3:
                    new_span = st.number_input("Span", value=w['col_span'], key=f"s_{w['id']}")
                with ed_c4:
                    if st.button("❌ Remove", key=f"del_{w['id']}"):
                        st.session_state['widgets'] = [xw for xw in st.session_state['widgets'] if xw['id'] != w['id']]
                        db.save_user_layout(selected_client, st.session_state['widgets'], st.session_state['theme'])
                        st.rerun()
                
                # Update logic if row or span changed
                if new_row != w['row'] or new_span != w['col_span']:
                    w['row'] = new_row
                    w['col_span'] = new_span
                    db.save_user_layout(selected_client, st.session_state['widgets'], st.session_state['theme'])
                    st.rerun()
                st.divider()

            # --- Widget Dispatcher ---
            try:
                if w['type'] == "📤 Data Upload":
                    ui_components.render_upload_widget(w['id'])
                elif w['type'] == "🔌 API Connector":
                    ui_components.render_api_connector_widget(w['id'])
                elif w['type'] == "🚀 Data Builder":
                    schema = db.get_schema(selected_client) if selected_client != "General" else []
                    ui_components.render_data_processing_widget(selected_client, schema, SENDER_EMAIL, SENDER_APP_PASSWORD, w['id'])
                elif w['type'] == "🤖 AI Chat":
                    df_target = st.session_state.get('processed_df', st.session_state.get('raw_df'))
                    ui_components.render_ai_chat_widget(df_target, get_ai_engine(), selected_client, w['id'])
                elif w['type'].startswith("📊 Chart"):
                    df_target = st.session_state.get('processed_df', st.session_state.get('raw_df'))
                    if "(Distribution)" in w['type']: ui_components.render_chart_widget(df_target, 'distribution', w['id'])
                    elif "(Pie)" in w['type']: ui_components.render_chart_widget(df_target, 'pie', w['id'])
                    elif "(Correlation)" in w['type']: ui_components.render_chart_widget(df_target, 'correlation', w['id'])
                    elif "(Nulls)" in w['type']: ui_components.render_chart_widget(df_target, 'null_analysis', w['id'])
            except Exception as e:
                st.error(f"Error rendering widget {w['type']}: {e}")
            
            st.markdown('</div>', unsafe_allow_html=True)

if not st.session_state['widgets']:
    st.info("Your dashboard is empty! Turn on Layout Editor in the sidebar to add widgets.")

st.markdown("<br><br><br><br>", unsafe_allow_html=True)
