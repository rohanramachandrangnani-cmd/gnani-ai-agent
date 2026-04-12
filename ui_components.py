import streamlit as st
import pandas as pd
from fuzzywuzzy import fuzz
import database as db
import processor
import mailer
from analytics import DataProfiler, ChartFactory

def render_data_processing_widget(selected_client, schema_cols, sender_email, app_password, widget_id):
    if selected_client == "-- Select/Create Client --":
        st.info("👈 Start by selecting or creating a Client from the sidebar.")
        return

    st.subheader(f"🚀 Process Files — {selected_client}")
    
    pc1, pc2 = st.columns([3, 1])
    with pc2:
        is_paid_file = st.checkbox("📝 Paid file?", key=f"w_paid_file_{widget_id}")

    if 'raw_df' in st.session_state and st.session_state['raw_df'] is not None:
        df = st.session_state['raw_df']
        raw_columns = list(df.columns)
        
        # KPI row
        k1, k2, k3 = st.columns(3)
        k1.metric("Rows Loaded", f"{len(df):,}")
        k2.metric("Columns", len(raw_columns))
        null_pct = round(df.isnull().sum().sum() / (df.shape[0] * df.shape[1]) * 100, 1) if df.size else 0
        k3.metric("Data Quality", f"{100 - null_pct}%")

        saved_mappings = db.get_saved_mappings(selected_client)
        mapping_selections = {}
        missing_mandatory_flags = []

        cols = st.columns(3)
        col_idx = 0
        fuzzy_limit = st.session_state.get('fuzzy_limit', 70)

        for target in schema_cols:
            best_guess = "-- Please Select --"
            options = ["-- Please Select --"] + raw_columns

            memory_match = next((k for k, v in saved_mappings.items() if v == target and k in raw_columns), None)
            if memory_match:
                best_guess = memory_match
            else:
                best_score = 0
                for col in raw_columns:
                    score = fuzz.ratio(target.lower(), col.lower())
                    if score > fuzzy_limit and score > best_score:
                        best_score = score
                        best_guess = col

            with cols[col_idx % 3]:
                selected_col = st.selectbox(f"Map: '{target}'", options, index=options.index(best_guess), key=f"w_map_{target}_{widget_id}")
            col_idx += 1

            if selected_col == "-- Please Select --":
                missing_mandatory_flags.append(target)
            else:
                mapping_selections[selected_col] = target

        if missing_mandatory_flags:
            st.warning(f"⚠️ Missing mappings: {', '.join(missing_mandatory_flags)}")
        else:
            st.success("✅ All target fields mapped!")

        if st.button("⚡ Apply Transformation Engine", key=f"w_transform_btn_{widget_id}"):
            with st.spinner("Standardizing formatting..."):
                for raw, target in mapping_selections.items():
                    db.save_mapping(selected_client, raw, target)
                out_df, warnings = processor.process_dataframe(
                    df, mapping_selections, schema_cols, paid_flag_enabled=is_paid_file
                )
                st.session_state['processed_df'] = out_df

                for w in warnings:
                    st.warning(w)
                st.success(f"✅ Processing Complete! Cleaned {len(out_df)} rows.")

        if 'processed_df' in st.session_state:
            st.dataframe(st.session_state['processed_df'].head(5), use_container_width=True)
    else:
        st.info("Upload data in the Data Upload widget first to see mapping options.")

def render_chart_widget(df, chart_type, widget_id):
    if df is None:
        st.info("No data available to plot.")
        return
        
    numeric_cols = df.select_dtypes(include='number').columns.tolist()
    categorical_cols = df.select_dtypes(include=['object', 'category']).columns.tolist()
    
    if chart_type == 'distribution':
        if numeric_cols:
            dist_col = st.selectbox("Select column", numeric_cols, key=f"w_dist_col_{widget_id}")
            fig = ChartFactory.distribution_histogram(df, dist_col)
            st.plotly_chart(fig, use_container_width=True)
    elif chart_type == 'pie':
        if categorical_cols:
            cat_col = st.selectbox("Categorical breakdown", categorical_cols, key=f"w_cat_col_{widget_id}")
            fig = ChartFactory.pie_chart(df, cat_col)
            st.plotly_chart(fig, use_container_width=True)
    elif chart_type == 'correlation':
        corr = DataProfiler.correlation_matrix(df)
        if corr is not None and not corr.empty:
            fig = ChartFactory.correlation_heatmap(corr)
            st.plotly_chart(fig, use_container_width=True)
    elif chart_type == 'null_analysis':
        null_fig = ChartFactory.null_analysis_bar(df)
        if null_fig:
            st.plotly_chart(null_fig, use_container_width=True)
        else:
            st.success("🎉 No null values found!")

def render_ai_chat_widget(df, ai_engine, selected_client, widget_id):
    if df is None:
        st.info("Upload data to start analyzing.")
        return
        
    st.subheader("💬 Ask Your Data")
    question = st.text_area("Ask anything about your dataset:", key=f"w_ai_question_{widget_id}")
    if st.button("🚀 Ask AI", key=f"w_ask_ai_{widget_id}"):
        if question:
            with st.spinner("Thinking..."):
                answer = ai_engine.analyze_dataframe(df, question)
                st.markdown(answer)
                client_name = selected_client if selected_client != "-- Select/Create Client --" else "General"
                db.log_insight(client_name, "question", f"Q: {question}\n\nA: {answer}")

def render_upload_widget(widget_id):
    st.subheader("📁 Data Source")
    uploaded_file = st.file_uploader("Upload CSV or Excel", type=['csv', 'xlsx', 'xls', 'json'], key=f"w_upload_{widget_id}")
    
    from app import safe_load_file # avoid circular imports
    
    if uploaded_file is not None:
        df, error = safe_load_file(uploaded_file)
        if error:
            st.error(error)
        else:
            st.session_state['raw_df'] = df
            st.success(f"✅ Loaded {len(df)} rows.")

def render_api_connector_widget(widget_id):
    st.subheader("🔌 API Connector")
    endpoints = db.get_api_endpoints()

    if endpoints:
        for ep in endpoints[:3]: # show top 3 max to save space
            with st.container():
                ec1, ec2 = st.columns([3, 1])
                with ec1:
                    st.write(f"**{ep['name']}**")
                with ec2:
                    if st.button("📥 Pull", key=f"w_pull_{ep['id']}_{widget_id}"):
                        from api_connector import APIConnector
                        with st.spinner("Fetching..."):
                            try:
                                api_df = APIConnector.fetch_data(ep)
                                st.session_state['api_pulled_df'] = api_df
                                st.session_state['raw_df'] = api_df
                                st.success(f"✅ Fetched {len(api_df)} rows")
                            except Exception as e:
                                st.error(f"Error: {e}")
    else:
        st.info("No endpoints saved yet.")
