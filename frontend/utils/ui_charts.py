"""
Interactive Plotly Visualization Library for SmartInventoryDemandPrediction Dashboard.

Provides publication-grade, interactive charts with:
- Hover tooltips and formatted units (Currency, Units, Percentages, Days)
- Consistent clean design palette
- Responsive sizing (use_container_width=True)
- Zero sample/hardcoded data (strictly binds to actual database and artifact outputs)
"""

import pandas as pd
import numpy as np
from typing import Optional, Dict, Any, List
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots


# Global styling constants
THEME_TEMPLATE = "plotly_white"
PRIMARY_COLOR = "#2b5c8f"
SECONDARY_COLOR = "#e07a5f"
SUCCESS_COLOR = "#2a9d8f"
WARNING_COLOR = "#f4a261"
DANGER_COLOR = "#e76f51"
NEUTRAL_COLOR = "#6c757d"
COLOR_SEQUENCE = [
    "#2b5c8f", "#e07a5f", "#2a9d8f", "#f4a261", "#8338ec",
    "#3a86ff", "#ff006e", "#fb5607", "#06d6a0", "#118ab2"
]


def _create_empty_figure(message: str = "No data available for the selected filters.") -> go.Figure:
    """Returns a clean empty figure with a descriptive placeholder."""
    fig = go.Figure()
    fig.add_annotation(
        text=message,
        xref="paper", yref="paper",
        x=0.5, y=0.5,
        showarrow=False,
        font=dict(size=14, color=NEUTRAL_COLOR)
    )
    fig.update_layout(
        template=THEME_TEMPLATE,
        xaxis=dict(showgrid=False, showticklabels=False),
        yaxis=dict(showgrid=False, showticklabels=False),
        margin=dict(l=20, r=20, t=30, b=20),
        height=320
    )
    return fig


def plot_sales_trend(trend_df: pd.DataFrame) -> go.Figure:
    """
    Plots interactive daily sales volume trend with 7-day rolling average overlay
    and daily revenue on hover.
    """
    if trend_df.empty or "date" not in trend_df.columns:
        return _create_empty_figure("No sales trend records found.")

    df = trend_df.copy()
    df["date"] = pd.to_datetime(df["date"])
    df["units_sold"] = pd.to_numeric(df.get("units_sold", 0), errors="coerce").fillna(0)
    df["revenue"] = pd.to_numeric(df.get("revenue", 0), errors="coerce").fillna(0)
    df = df.sort_values("date")

    # Calculate 7-day rolling average
    df["rolling_7"] = df["units_sold"].rolling(window=7, min_periods=1).mean()

    fig = go.Figure()

    # Daily Volume Bar
    fig.add_trace(go.Bar(
        x=df["date"],
        y=df["units_sold"],
        name="Daily Units Sold",
        marker_color="rgba(43, 92, 143, 0.4)",
        hovertemplate="<b>%{x|%Y-%m-%d}</b><br>Daily Units: %{y:,}<extra></extra>"
    ))

    # 7-Day Rolling Mean Line
    fig.add_trace(go.Scatter(
        x=df["date"],
        y=df["rolling_7"],
        name="7-Day Rolling Mean",
        mode="lines",
        line=dict(color=PRIMARY_COLOR, width=2.5),
        hovertemplate="<b>%{x|%Y-%m-%d}</b><br>7-Day Avg: %{y:.1f} units<extra></extra>"
    ))

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text="<b>Daily Units Sold & 7-Day Moving Trend</b>", font=dict(size=14)),
        xaxis=dict(title="Date", showgrid=True, gridcolor="#f0f0f0"),
        yaxis=dict(title="Units Sold", showgrid=True, gridcolor="#f0f0f0"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=40, r=20, t=40, b=30),
        height=360,
        hovermode="x unified"
    )
    return fig


def plot_stockout_lost_sales(inv_df: pd.DataFrame, limit: int = 10) -> go.Figure:
    """
    Plots horizontal dual-comparison bar chart for products with the highest
    stockout days and lost sales units.
    """
    if inv_df.empty or "product_name" not in inv_df.columns:
        return _create_empty_figure("No stockout or lost sales records found.")

    df = inv_df.copy()
    col_stockout = "total_stockout_days" if "total_stockout_days" in df.columns else "stockout_days"
    col_lost = "total_lost_sales" if "total_lost_sales" in df.columns else "lost_sales_units"

    df[col_stockout] = pd.to_numeric(df.get(col_stockout, 0), errors="coerce").fillna(0)
    df[col_lost] = pd.to_numeric(df.get(col_lost, 0), errors="coerce").fillna(0)

    top_df = df.sort_values(col_lost, ascending=False).head(limit)
    top_df = top_df.sort_values(col_lost, ascending=True)  # ascending for horizontal bars

    fig = go.Figure()

    fig.add_trace(go.Bar(
        y=top_df["product_name"],
        x=top_df[col_lost],
        name="Lost Sales (Units)",
        orientation="h",
        marker_color=DANGER_COLOR,
        hovertemplate="Product: %{y}<br>Lost Sales: %{x:,} units<extra></extra>"
    ))

    fig.add_trace(go.Bar(
        y=top_df["product_name"],
        x=top_df[col_stockout],
        name="Stockout Days",
        orientation="h",
        marker_color=WARNING_COLOR,
        hovertemplate="Product: %{y}<br>Stockout Days: %{x} days<extra></extra>"
    ))

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text=f"<b>Top {limit} Products Impacted by Stockouts & Lost Sales</b>", font=dict(size=14)),
        barmode="group",
        xaxis=dict(title="Quantity / Days", showgrid=True, gridcolor="#f0f0f0"),
        yaxis=dict(title="", showgrid=False),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=150, r=20, t=40, b=30),
        height=360
    )
    return fig


def plot_price_vs_demand(prod_df: pd.DataFrame) -> go.Figure:
    """
    Plots Price vs Demand scatter plot with bubble sizing proportional to revenue
    and color-coded by category.
    """
    if prod_df.empty:
        return _create_empty_figure("No product performance data available.")

    df = prod_df.copy()
    col_price = "unit_price" if "unit_price" in df.columns else "base_price"
    col_units = "total_units_sold" if "total_units_sold" in df.columns else "units_sold"
    col_rev = "total_revenue" if "total_revenue" in df.columns else "revenue"
    col_cat = "category_name" if "category_name" in df.columns else "category_id"

    for c in [col_price, col_units, col_rev]:
        df[c] = pd.to_numeric(df.get(c, 0), errors="coerce").fillna(0)

    fig = px.scatter(
        df,
        x=col_price,
        y=col_units,
        size=col_rev,
        color=col_cat if col_cat in df.columns else None,
        hover_name="product_name" if "product_name" in df.columns else None,
        color_discrete_sequence=COLOR_SEQUENCE,
        title="<b>Price Elasticity: Unit Price vs Demand Volume</b>",
        labels={
            col_price: "Unit Price (₹)",
            col_units: "Total Units Sold",
            col_cat: "Category"
        },
        template=THEME_TEMPLATE
    )

    fig.update_traces(marker=dict(opacity=0.85, line=dict(width=1, color="DarkSlateGrey")))
    fig.update_layout(
        margin=dict(l=40, r=20, t=40, b=30),
        height=360,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )
    return fig


def plot_category_distribution(cat_df: pd.DataFrame) -> go.Figure:
    """
    Plots interactive donut chart comparing sales volume or revenue share across categories.
    """
    if cat_df.empty:
        return _create_empty_figure("No category sales records found.")

    df = cat_df.copy()
    col_cat = "category_name" if "category_name" in df.columns else "category_id"
    col_val = "total_revenue" if "total_revenue" in df.columns else "units_sold"

    df[col_val] = pd.to_numeric(df[col_val], errors="coerce").fillna(0)

    fig = px.pie(
        df,
        names=col_cat,
        values=col_val,
        hole=0.45,
        title=f"<b>Share by Product Category ({col_val.replace('_', ' ').title()})</b>",
        color_discrete_sequence=COLOR_SEQUENCE,
        template=THEME_TEMPLATE
    )
    fig.update_traces(textposition="inside", textinfo="percent+label")
    fig.update_layout(margin=dict(l=20, r=20, t=40, b=20), height=360)
    return fig


def plot_stock_vs_reorder(recom_df: pd.DataFrame, limit: int = 15) -> go.Figure:
    """
    Plots current stock level vs reorder point and safety stock.
    Flags items requiring immediate replenishment in red.
    """
    if recom_df.empty or "reorder_point" not in recom_df.columns:
        return _create_empty_figure("No replenishment recommendation data available.")

    df = recom_df.copy().head(limit)
    df["reorder_point"] = pd.to_numeric(df["reorder_point"], errors="coerce").fillna(0)
    df["safety_stock"] = pd.to_numeric(df["safety_stock"], errors="coerce").fillna(0)
    df["current_stock"] = pd.to_numeric(df["current_stock"], errors="coerce").fillna(0)

    # Color code bars based on stock health
    colors = [DANGER_COLOR if row["current_stock"] <= row["reorder_point"] else SUCCESS_COLOR for _, row in df.iterrows()]

    fig = go.Figure()

    # Current Stock Bar
    fig.add_trace(go.Bar(
        y=df["product_name"] if "product_name" in df.columns else df["product_id"],
        x=df["current_stock"],
        name="Current On-Hand Stock",
        orientation="h",
        marker_color=colors,
        hovertemplate="Product: %{y}<br>Current Stock: %{x:,} units<extra></extra>"
    ))

    # Reorder Point Marker
    fig.add_trace(go.Scatter(
        y=df["product_name"] if "product_name" in df.columns else df["product_id"],
        x=df["reorder_point"],
        name="Reorder Point (ROP)",
        mode="markers",
        marker=dict(color="#1d3557", size=10, symbol="line-ns-open", line=dict(width=3, color="#1d3557")),
        hovertemplate="Product: %{y}<br>Reorder Point: %{x:,} units<extra></extra>"
    ))

    # Safety Stock Marker
    fig.add_trace(go.Scatter(
        y=df["product_name"] if "product_name" in df.columns else df["product_id"],
        x=df["safety_stock"],
        name="Safety Stock (SS)",
        mode="markers",
        marker=dict(color=SECONDARY_COLOR, size=8, symbol="diamond"),
        hovertemplate="Product: %{y}<br>Safety Stock: %{x:,} units<extra></extra>"
    ))

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text="<b>Stock Level vs Reorder Point (Red = Below ROP)</b>", font=dict(size=14)),
        xaxis=dict(title="Units", showgrid=True, gridcolor="#f0f0f0"),
        yaxis=dict(title="", showgrid=False, autorange="reversed"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=150, r=20, t=40, b=30),
        height=380
    )
    return fig


def plot_supplier_otif(sup_df: pd.DataFrame) -> go.Figure:
    """
    Plots Supplier OTIF (On-Time In-Full) reliability score and lead-time variance.
    """
    if sup_df.empty or "supplier_name" not in sup_df.columns:
        return _create_empty_figure("No supplier performance records available.")

    df = sup_df.copy()
    col_otif = "otif_rate" if "otif_rate" in df.columns else "reliability_score"
    col_lt = "avg_lead_time_days" if "avg_lead_time_days" in df.columns else "lead_time_variance"

    df[col_otif] = pd.to_numeric(df.get(col_otif, 0), errors="coerce").fillna(0)
    # If 0-1, convert to %
    if df[col_otif].max() <= 1.0:
        df["otif_pct"] = df[col_otif] * 100.0
    else:
        df["otif_pct"] = df[col_otif]

    fig = go.Figure()

    fig.add_trace(go.Bar(
        x=df["supplier_name"],
        y=df["otif_pct"],
        name="OTIF Reliability Rate (%)",
        marker_color=SUCCESS_COLOR,
        hovertemplate="Supplier: %{x}<br>OTIF: %{y:.1f}%<extra></extra>"
    ))

    # Benchmark target line (95%)
    fig.add_hline(
        y=95.0,
        line_dash="dash",
        line_color=DANGER_COLOR,
        annotation_text="95% Target SLA",
        annotation_position="bottom right"
    )

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text="<b>Supplier OTIF (On-Time In-Full) Fulfillment vs Target SLA</b>", font=dict(size=14)),
        xaxis=dict(title="Supplier", showgrid=False),
        yaxis=dict(title="Fulfillment Rate (%)", range=[0, 105], showgrid=True, gridcolor="#f0f0f0"),
        margin=dict(l=40, r=20, t=40, b=30),
        height=340
    )
    return fig


def plot_simulation_scenarios(sim_data: Dict[str, Any]) -> go.Figure:
    """
    Plots multi-scenario comparison of Service Level (%) and Stockout Days
    from the 30-day Monte Carlo inventory simulation.
    """
    scenarios = sim_data.get("scenarios", {})
    if not scenarios:
        return _create_empty_figure("No Monte Carlo simulation results available.")

    names = []
    service_levels = []
    stockout_rates = []

    for name, s in scenarios.items():
        names.append(s.get("scenario_name", name))
        service_levels.append(s.get("mean_service_level", 0.0) * 100.0)
        stockout_rates.append(s.get("mean_stockout_rate", 0.0) * 100.0)

    fig = go.Figure()

    fig.add_trace(go.Bar(
        x=names,
        y=service_levels,
        name="Achieved Service Level (%)",
        marker_color=PRIMARY_COLOR,
        hovertemplate="Scenario: %{x}<br>Service Level: %{y:.2f}%<extra></extra>"
    ))

    fig.add_trace(go.Bar(
        x=names,
        y=stockout_rates,
        name="Stockout Rate (%)",
        marker_color=DANGER_COLOR,
        hovertemplate="Scenario: %{x}<br>Stockout Rate: %{y:.2f}%<extra></extra>"
    ))

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text="<b>30-Day Monte Carlo Inventory Simulation: Policy Trade-Offs</b>", font=dict(size=14)),
        barmode="group",
        xaxis=dict(title="Replenishment Policy Scenario", showgrid=False),
        yaxis=dict(title="Percentage (%)", range=[0, 105], showgrid=True, gridcolor="#f0f0f0"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=40, r=20, t=40, b=30),
        height=360
    )
    return fig


def plot_model_comparison_benchmark(model_comp_df: pd.DataFrame) -> go.Figure:
    """
    Plots grouped bar chart comparing candidate forecasting algorithms across MAE and WAPE.
    """
    if model_comp_df.empty or "model_name" not in model_comp_df.columns:
        return _create_empty_figure("No model comparison benchmark data available.")

    df = model_comp_df.copy()
    df["mae"] = pd.to_numeric(df["mae"], errors="coerce").fillna(0)
    df["wape"] = pd.to_numeric(df["wape"], errors="coerce").fillna(0)
    df["wape_pct"] = df["wape"] * 100.0 if df["wape"].max() <= 1.0 else df["wape"]

    fig = go.Figure()

    fig.add_trace(go.Bar(
        x=df["model_name"],
        y=df["mae"],
        name="Test MAE (Units)",
        marker_color=PRIMARY_COLOR,
        hovertemplate="Model: %{x}<br>MAE: %{y:.3f} units<extra></extra>"
    ))

    fig.add_trace(go.Bar(
        x=df["model_name"],
        y=df["wape_pct"],
        name="Test WAPE (%)",
        marker_color=SECONDARY_COLOR,
        hovertemplate="Model: %{x}<br>WAPE: %{y:.2f}%<extra></extra>"
    ))

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text="<b>Model Benchmark Comparison (Lower is Better)</b>", font=dict(size=14)),
        barmode="group",
        xaxis=dict(title="Candidate Forecasting Algorithm", showgrid=False, tickangle=-15),
        yaxis=dict(title="Error Metric Score", showgrid=True, gridcolor="#f0f0f0"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=40, r=20, t=40, b=40),
        height=380
    )
    return fig


def plot_actual_vs_predicted_scatter(errors_df: pd.DataFrame, limit: int = 500) -> go.Figure:
    """
    Plots Actual vs Predicted scatter plot with 45-degree parity line (y = x).
    """
    if errors_df.empty or "actual" not in errors_df.columns or "predicted" not in errors_df.columns:
        return _create_empty_figure("No prediction error evaluation records available.")

    df = errors_df.sample(min(limit, len(errors_df)), random_state=42).copy()
    max_val = max(df["actual"].max(), df["predicted"].max()) * 1.05

    fig = go.Figure()

    # Parity Line
    fig.add_trace(go.Scatter(
        x=[0, max_val],
        y=[0, max_val],
        name="Perfect Parity (y = x)",
        mode="lines",
        line=dict(color=DANGER_COLOR, dash="dash", width=2)
    ))

    # Actual vs Predicted Points
    fig.add_trace(go.Scatter(
        x=df["actual"],
        y=df["predicted"],
        name="Model Predictions",
        mode="markers",
        marker=dict(color=PRIMARY_COLOR, size=6, opacity=0.7),
        hovertemplate="Actual: %{x:.1f}<br>Predicted: %{y:.1f}<extra></extra>"
    ))

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text="<b>Actual vs Predicted Demand (Holdout Test Partition)</b>", font=dict(size=14)),
        xaxis=dict(title="Actual Demand (Units)", range=[0, max_val], showgrid=True, gridcolor="#f0f0f0"),
        yaxis=dict(title="Predicted Demand (Units)", range=[0, max_val], showgrid=True, gridcolor="#f0f0f0"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=40, r=20, t=40, b=30),
        height=380
    )
    return fig


def plot_residual_distribution(errors_df: pd.DataFrame) -> go.Figure:
    """
    Plots residual histogram (y - y_hat) showing error normality and mean bias error.
    """
    if errors_df.empty or "residual" not in errors_df.columns:
        return _create_empty_figure("No residual distribution data available.")

    df = errors_df.copy()
    mean_res = df["residual"].mean()

    fig = go.Figure()

    fig.add_trace(go.Histogram(
        x=df["residual"],
        nbinsx=40,
        name="Residuals (y - ŷ)",
        marker_color=PRIMARY_COLOR,
        opacity=0.75,
        hovertemplate="Error Range: %{x}<br>Observations: %{y}<extra></extra>"
    ))

    fig.add_vline(
        x=0,
        line_dash="solid",
        line_color=NEUTRAL_COLOR,
        annotation_text="Zero Error"
    )

    fig.add_vline(
        x=mean_res,
        line_dash="dash",
        line_color=DANGER_COLOR,
        annotation_text=f"Mean Bias ({mean_res:+.2f})",
        annotation_position="top right"
    )

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text=f"<b>Residual Error Distribution (Mean Bias = {mean_res:+.3f})</b>", font=dict(size=14)),
        xaxis=dict(title="Prediction Error / Residual (Units)", showgrid=True, gridcolor="#f0f0f0"),
        yaxis=dict(title="Frequency", showgrid=True, gridcolor="#f0f0f0"),
        margin=dict(l=40, r=20, t=40, b=30),
        height=360
    )
    return fig


def plot_feature_importance_ranking(feat_imp_df: pd.DataFrame, top_n: int = 15) -> go.Figure:
    """
    Plots horizontal bar chart of top permutation feature importance scores.
    """
    if feat_imp_df.empty or "feature" not in feat_imp_df.columns:
        return _create_empty_figure("No feature importance metrics available.")

    col_imp = "importance_mean" if "importance_mean" in feat_imp_df.columns else "importance"
    df = feat_imp_df.sort_values(col_imp, ascending=False).head(top_n).copy()
    df = df.sort_values(col_imp, ascending=True)

    fig = go.Figure()

    fig.add_trace(go.Bar(
        y=df["feature"],
        x=df[col_imp],
        orientation="h",
        marker_color=PRIMARY_COLOR,
        hovertemplate="Feature: %{y}<br>Permutation Drop: %{x:.4f} MAE<extra></extra>"
    ))

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text=f"<b>Top {top_n} Feature Importance (Permutation MAE Impact)</b>", font=dict(size=14)),
        xaxis=dict(title="Importance (Increase in MAE when Shuffled)", showgrid=True, gridcolor="#f0f0f0"),
        yaxis=dict(title="", showgrid=False),
        margin=dict(l=160, r=20, t=40, b=30),
        height=380
    )
    return fig


def plot_forecast_with_uncertainty(
    hist_series: pd.Series,
    forecast_qty: float,
    forecast_date: str,
    rmse: float = 2.8789
) -> go.Figure:
    """
    Plots recent historical demand alongside the next-day forecast point and
    a statistically justified 95% uncertainty interval (+/- 1.96 * RMSE).
    """
    if hist_series.empty:
        return _create_empty_figure("Insufficient historical sales for forecast plot.")

    dates = list(hist_series.index)
    values = list(hist_series.values)

    # Next day
    f_date = pd.to_datetime(forecast_date)
    z_score = 1.96
    ci_upper = max(0, forecast_qty + z_score * rmse)
    ci_lower = max(0, forecast_qty - z_score * rmse)

    fig = go.Figure()

    # Historical Series
    fig.add_trace(go.Scatter(
        x=dates,
        y=values,
        name="Historical Demand",
        mode="lines+markers",
        line=dict(color=PRIMARY_COLOR, width=2),
        marker=dict(size=5),
        hovertemplate="%{x|%Y-%m-%d}: %{y:.0f} units<extra></extra>"
    ))

    # Forecast Point with Error Bar
    fig.add_trace(go.Scatter(
        x=[f_date],
        y=[forecast_qty],
        name="Next-Day Forecast",
        mode="markers",
        marker=dict(color=DANGER_COLOR, size=12, symbol="star"),
        error_y=dict(
            type="data",
            symmetric=False,
            array=[ci_upper - forecast_qty],
            arrayminus=[forecast_qty - ci_lower],
            color=DANGER_COLOR,
            thickness=2,
            width=6
        ),
        hovertemplate="<b>Forecast Date: %{x|%Y-%m-%d}</b><br>Predicted: %{y:.1f} units<br>95% CI: [" + f"{ci_lower:.1f}, {ci_upper:.1f}]<extra></extra>"
    ))

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text=f"<b>Demand Forecast & 95% Confidence Interval (±1.96·RMSE)</b>", font=dict(size=14)),
        xaxis=dict(title="Date", showgrid=True, gridcolor="#f0f0f0"),
        yaxis=dict(title="Demand Units", showgrid=True, gridcolor="#f0f0f0"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=40, r=20, t=40, b=30),
        height=360
    )
    return fig


def plot_drift_psi_distribution(drift_report: Dict[str, Any]) -> go.Figure:
    """
    Plots Population Stability Index (PSI) scores per feature with industry drift zones.
    """
    feat_stats = drift_report.get("feature_statistics", {})
    if not feat_stats:
        return _create_empty_figure("No covariate drift statistics available.")

    names = []
    psi_scores = []
    colors = []

    for f_name, f_data in feat_stats.items():
        psi = f_data.get("psi_decile_score", 0.0)
        names.append(f_name)
        psi_scores.append(psi)
        if psi < 0.10:
            colors.append(SUCCESS_COLOR)  # Stable
        elif psi < 0.20:
            colors.append(WARNING_COLOR)  # Moderate Drift
        else:
            colors.append(DANGER_COLOR)   # Significant Drift

    fig = go.Figure()

    fig.add_trace(go.Bar(
        x=names,
        y=psi_scores,
        name="PSI Score",
        marker_color=colors,
        hovertemplate="Feature: %{x}<br>PSI: %{y:.4f}<extra></extra>"
    ))

    # Threshold horizontal lines
    fig.add_hline(y=0.10, line_dash="dash", line_color=WARNING_COLOR, annotation_text="0.10 Moderate Threshold")
    fig.add_hline(y=0.20, line_dash="dash", line_color=DANGER_COLOR, annotation_text="0.20 Critical Drift")

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text="<b>Covariate Feature Drift: Population Stability Index (PSI)</b>", font=dict(size=14)),
        xaxis=dict(title="Monitored Feature", tickangle=-45, showgrid=False),
        yaxis=dict(title="PSI Score", showgrid=True, gridcolor="#f0f0f0"),
        margin=dict(l=40, r=20, t=40, b=80),
        height=380
    )
    return fig
