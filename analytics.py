"""
Gnani AI Agent — Analytics Engine
===================================
DataProfiler for statistical analysis and ChartFactory for Plotly charts.
All methods are static for easy use from app.py.
"""
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go


# ══════════════════════════════════════════════════════════════
# DATA PROFILER — Statistical Analysis
# ══════════════════════════════════════════════════════════════

class DataProfiler:
    """Static utility class for data profiling and statistical analysis."""

    @staticmethod
    def profile(df: pd.DataFrame) -> dict:
        """Full data quality profile of a DataFrame."""
        total_rows = len(df)
        total_cols = len(df.columns)
        total_cells = total_rows * total_cols
        total_missing = int(df.isna().sum().sum())
        duplicate_rows = int(df.duplicated().sum())

        quality_score = round(100 - (total_missing / total_cells * 100), 1) if total_cells > 0 else 100.0

        column_profiles = {}
        for col in df.columns:
            cp = {
                'dtype': str(df[col].dtype),
                'null_count': int(df[col].isna().sum()),
                'null_pct': round(df[col].isna().sum() / total_rows * 100, 1) if total_rows > 0 else 0,
                'unique': int(df[col].nunique()),
            }

            if pd.api.types.is_numeric_dtype(df[col]):
                desc = df[col].describe()
                cp.update({
                    'mean': round(float(desc.get('mean', 0)), 2),
                    'std': round(float(desc.get('std', 0)), 2),
                    'min': float(desc.get('min', 0)),
                    'max': float(desc.get('max', 0)),
                    'median': float(desc.get('50%', 0)),
                    'q1': float(desc.get('25%', 0)),
                    'q3': float(desc.get('75%', 0)),
                })
            else:
                cp.update({
                    'mean': None, 'std': None, 'min': None, 'max': None,
                })

            column_profiles[col] = cp

        return {
            'rows': total_rows,
            'columns': total_cols,
            'data_quality_score': quality_score,
            'total_missing': total_missing,
            'duplicate_rows': duplicate_rows,
            'column_profiles': column_profiles,
        }

    @staticmethod
    def correlation_matrix(df: pd.DataFrame):
        """Return correlation matrix for numeric columns."""
        numeric_df = df.select_dtypes(include=[np.number])
        if numeric_df.empty or len(numeric_df.columns) < 2:
            return None
        return numeric_df.corr().round(3)

    @staticmethod
    def outlier_detection(df: pd.DataFrame, column: str, method: str = 'iqr') -> dict:
        """Detect outliers using IQR or Z-Score method."""
        if column not in df.columns or not pd.api.types.is_numeric_dtype(df[column]):
            return {'error': f"'{column}' is not a numeric column."}

        series = df[column].dropna()
        if series.empty:
            return {'error': f"'{column}' has no non-null values."}

        if method == 'iqr':
            q1 = float(series.quantile(0.25))
            q3 = float(series.quantile(0.75))
            iqr = q3 - q1
            lower = round(q1 - 1.5 * iqr, 2)
            upper = round(q3 + 1.5 * iqr, 2)
            outliers = series[(series < lower) | (series > upper)]
        elif method == 'z-score':
            mean = series.mean()
            std = series.std()
            if std == 0:
                return {'error': 'Standard deviation is 0 — no variation in data.'}
            z_scores = np.abs((series - mean) / std)
            lower = round(float(mean - 3 * std), 2)
            upper = round(float(mean + 3 * std), 2)
            outliers = series[z_scores > 3]
        else:
            return {'error': f"Unknown method: {method}"}

        return {
            'outlier_count': int(len(outliers)),
            'lower_bound': lower,
            'upper_bound': upper,
            'outlier_pct': round(len(outliers) / len(series) * 100, 1),
        }

    @staticmethod
    def trend_analysis(df: pd.DataFrame, date_col: str, value_col: str) -> dict:
        """Analyze time-series trends."""
        try:
            temp = df[[date_col, value_col]].copy()
            temp[date_col] = pd.to_datetime(temp[date_col], errors='coerce')
            temp = temp.dropna()

            if temp.empty or len(temp) < 2:
                return {'error': 'Insufficient data points for trend analysis.'}

            temp = temp.sort_values(date_col)

            # Simple linear trend
            first_half = temp[value_col].iloc[:len(temp)//2].mean()
            second_half = temp[value_col].iloc[len(temp)//2:].mean()

            if first_half == 0:
                pct_change = 0
            else:
                pct_change = round((second_half - first_half) / abs(first_half) * 100, 1)

            if pct_change > 5:
                trend = "📈 Increasing"
            elif pct_change < -5:
                trend = "📉 Decreasing"
            else:
                trend = "➡️ Stable"

            return {
                'trend': trend,
                'pct_change': pct_change,
                'data_points': len(temp),
                'date_range': f"{temp[date_col].min()} → {temp[date_col].max()}",
            }
        except Exception as e:
            return {'error': str(e)}

    @staticmethod
    def segmentation(df: pd.DataFrame, group_col: str, metric_col: str) -> pd.DataFrame:
        """Group-by aggregation for segmentation analysis."""
        if group_col not in df.columns or metric_col not in df.columns:
            return pd.DataFrame()
        return df.groupby(group_col)[metric_col].agg(['count', 'sum', 'mean', 'min', 'max']).reset_index()


# ══════════════════════════════════════════════════════════════
# CHART FACTORY — Plotly Visualization
# ══════════════════════════════════════════════════════════════

class ChartFactory:
    """Static factory for generating dark-themed Plotly charts."""

    @staticmethod
    def _apply_theme(fig):
        fig.update_layout(
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(l=30, r=30, t=50, b=30),
            font=dict(family="Inter, sans-serif"),
        )
        return fig

    @staticmethod
    def distribution_histogram(df: pd.DataFrame, column: str):
        fig = px.histogram(
            df, x=column,
            title=f"Distribution — {column}",
            color_discrete_sequence=['#4ba0ff'],
            marginal="box",
        )
        return ChartFactory._apply_theme(fig)

    @staticmethod
    def pie_chart(df: pd.DataFrame, column: str, top_n: int = 8):
        counts = df[column].value_counts().head(top_n).reset_index()
        counts.columns = ['category', 'count']
        fig = px.pie(
            counts, names='category', values='count',
            title=f"Category Breakdown — {column}",
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
        return ChartFactory._apply_theme(fig)

    @staticmethod
    def correlation_heatmap(corr_matrix: pd.DataFrame):
        fig = px.imshow(
            corr_matrix,
            text_auto=True, aspect="auto",
            color_continuous_scale="RdBu_r",
            title="Feature Correlation Heatmap",
        )
        return ChartFactory._apply_theme(fig)

    @staticmethod
    def box_plot(df: pd.DataFrame, column: str):
        fig = px.box(
            df, y=column,
            title=f"Outlier Detection — {column}",
            color_discrete_sequence=['#ff4b4b'],
        )
        return ChartFactory._apply_theme(fig)

    @staticmethod
    def time_series(df: pd.DataFrame, date_col: str, value_col: str):
        temp = df[[date_col, value_col]].copy()
        temp[date_col] = pd.to_datetime(temp[date_col], errors='coerce')
        temp = temp.dropna().sort_values(date_col)
        fig = px.line(
            temp, x=date_col, y=value_col,
            title=f"Trend — {value_col} over {date_col}",
            color_discrete_sequence=['#4ba0ff'],
        )
        fig.update_traces(line_width=2)
        return ChartFactory._apply_theme(fig)

    @staticmethod
    def null_analysis_bar(df: pd.DataFrame):
        missing = df.isna().sum().reset_index()
        missing.columns = ['Column', 'Missing']
        missing = missing[missing['Missing'] > 0].sort_values('Missing', ascending=False)
        if missing.empty:
            return None
        fig = px.bar(
            missing, x='Column', y='Missing',
            title="Missing Data Analysis",
            color_discrete_sequence=['#ff9c4b'],
        )
        return ChartFactory._apply_theme(fig)

    @staticmethod
    def scatter_plot(df: pd.DataFrame, x_col: str, y_col: str, color_col: str = None):
        """Scatter plot for exploring relationships between columns."""
        fig = px.scatter(
            df, x=x_col, y=y_col, color=color_col,
            title=f"Scatter — {x_col} vs {y_col}",
        )
        return ChartFactory._apply_theme(fig)

    @staticmethod
    def segmentation_bar(seg_df: pd.DataFrame, group_col: str, metric: str = 'sum'):
        """Bar chart for segmentation analysis results."""
        if seg_df.empty:
            return None
        fig = px.bar(
            seg_df, x=seg_df.columns[0], y=metric,
            title=f"Segmentation — {group_col} by {metric}",
            color_discrete_sequence=['#4ba0ff'],
        )
        return ChartFactory._apply_theme(fig)
