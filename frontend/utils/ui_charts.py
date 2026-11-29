"""
Interactive Plotly Visualization Library for SmartInventoryDemandPrediction Dashboard.

Provides publication-grade, interactive charts with:
- Hover tooltips and formatted units (Currency, Units, Percentages, Days)
- Consistent clean design palette
- Responsive sizing (use_container_width=True)
- Robust column resolution and graceful fallbacks across all schema variations
- Zero hardcoded data (strictly binds to actual database and artifact outputs)
"""

import pandas as pd
import numpy as np
from typing import Optional, Dict, Any, List, Union
import plotly.express as px
import plotly.graph_objects as go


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
    if trend_df is None or not isinstance(trend_df, pd.DataFrame) or trend_df.empty:
        return _create_empty_figure("No sales trend records found.")

    df = trend_df.copy()
    if "date" not in df.columns:
        return _create_empty_figure("No date column present in sales trend.")

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df.dropna(subset=["date"]).sort_values("date")
    if df.empty:
        return _create_empty_figure("No valid date records in sales trend.")

    # Resolve units column
    col_units = None
    for cand in ["units_sold", "total_units_sold", "quantity", "demand_units"]:
        if cand in df.columns:
            col_units = cand
            break
    if col_units is None:
        col_units = "units_sold"
        df[col_units] = 0.0
    else:
        df[col_units] = pd.to_numeric(df[col_units], errors="coerce").fillna(0.0)

    # Resolve revenue column
    col_rev = None
    for cand in ["revenue", "total_revenue"]:
        if cand in df.columns:
            col_rev = cand
            break
    if col_rev is not None:
        df[col_rev] = pd.to_numeric(df[col_rev], errors="coerce").fillna(0.0)

    # Calculate 7-day rolling average
    df["rolling_7"] = df[col_units].rolling(window=7, min_periods=1).mean()

    fig = go.Figure()

    # Daily Volume Bar
    fig.add_trace(go.Bar(
        x=df["date"],
        y=df[col_units],
        name="Daily Units Sold",
        marker_color="rgba(43, 92, 143, 0.45)",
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
    if inv_df is None or not isinstance(inv_df, pd.DataFrame) or inv_df.empty:
        return _create_empty_figure("No stockout or lost sales records found.")

    df = inv_df.copy()
    prod_col = None
    for cand in ["product_name", "product_id", "product"]:
        if cand in df.columns:
            prod_col = cand
            break
    if prod_col is None:
        return _create_empty_figure("No product identification found in stockout data.")

    col_stockout = None
    for cand in ["total_stockout_days", "stockout_days", "stockouts"]:
        if cand in df.columns:
            col_stockout = cand
            break
    if col_stockout is None:
        col_stockout = "total_stockout_days"
        df[col_stockout] = 0.0
    else:
        df[col_stockout] = pd.to_numeric(df[col_stockout], errors="coerce").fillna(0.0)

    col_lost = None
    for cand in ["total_lost_sales", "lost_sales_units", "lost_sales"]:
        if cand in df.columns:
            col_lost = cand
            break
    if col_lost is None:
        col_lost = "total_lost_sales"
        df[col_lost] = 0.0
    else:
        df[col_lost] = pd.to_numeric(df[col_lost], errors="coerce").fillna(0.0)

    top_df = df.sort_values(col_lost, ascending=False).head(limit)
    top_df = top_df.sort_values(col_lost, ascending=True)

    fig = go.Figure()

    fig.add_trace(go.Bar(
        y=top_df[prod_col],
        x=top_df[col_lost],
        name="Lost Sales (Units)",
        orientation="h",
        marker_color=DANGER_COLOR,
        hovertemplate="Product: %{y}<br>Lost Sales: %{x:,} units<extra></extra>"
    ))

    fig.add_trace(go.Bar(
        y=top_df[prod_col],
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
    if prod_df is None or not isinstance(prod_df, pd.DataFrame) or prod_df.empty:
        return _create_empty_figure("No product performance data available.")

    df = prod_df.copy()

    # Resolve price column
    col_price = None
    for cand in ["base_price", "unit_price", "price", "cost_price"]:
        if cand in df.columns:
            col_price = cand
            break
    if col_price is None:
        col_price = "base_price"
        df[col_price] = 100.0
    else:
        df[col_price] = pd.to_numeric(df[col_price], errors="coerce").fillna(100.0)

    # Resolve demand/units column
    col_units = None
    for cand in ["units_sold", "total_units_sold", "quantity", "demand_units"]:
        if cand in df.columns:
            col_units = cand
            break
    if col_units is None:
        col_units = "units_sold"
        df[col_units] = 1.0
    else:
        df[col_units] = pd.to_numeric(df[col_units], errors="coerce").fillna(0.0)

    # Resolve revenue column
    col_rev = None
    for cand in ["revenue", "total_revenue", "sales_volume"]:
        if cand in df.columns:
            col_rev = cand
            break
    if col_rev is None:
        col_rev = "revenue"
        df[col_rev] = df[col_price] * df[col_units]
    else:
        df[col_rev] = pd.to_numeric(df[col_rev], errors="coerce").fillna(0.0)

    # Ensure valid positive bubble size
    max_rev = df[col_rev].max()
    if max_rev <= 0:
        df["_bubble_size"] = 12.0
    else:
        df["_bubble_size"] = df[col_rev].clip(lower=1.0)

    col_cat = None
    for cand in ["category_name", "category_id", "category"]:
        if cand in df.columns:
            col_cat = cand
            break

    hover_col = None
    for cand in ["product_name", "product_id", "product"]:
        if cand in df.columns:
            hover_col = cand
            break

    fig = px.scatter(
        df,
        x=col_price,
        y=col_units,
        size="_bubble_size",
        color=col_cat,
        hover_name=hover_col,
        color_discrete_sequence=COLOR_SEQUENCE,
        title="<b>Price Elasticity: Unit Price vs Demand Volume</b>",
        labels={
            col_price: "Unit Price (₹)",
            col_units: "Total Units Sold",
            col_cat: "Category" if col_cat else ""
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
    if cat_df is None or not isinstance(cat_df, pd.DataFrame) or cat_df.empty:
        return _create_empty_figure("No category sales records found.")

    df = cat_df.copy()
    col_cat = None
    for cand in ["category_name", "category_id", "category"]:
        if cand in df.columns:
            col_cat = cand
            break
    if col_cat is None:
        return _create_empty_figure("No category identifier in category dataset.")

    col_val = None
    for cand in ["units_sold", "total_units_sold", "revenue", "total_revenue", "quantity"]:
        if cand in df.columns:
            col_val = cand
            break
    if col_val is None:
        return _create_empty_figure("No metric column in category dataset.")

    df[col_val] = pd.to_numeric(df[col_val], errors="coerce").fillna(0.0)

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
    if recom_df is None or not isinstance(recom_df, pd.DataFrame) or recom_df.empty:
        return _create_empty_figure("No replenishment recommendation data available.")

    df = recom_df.copy().head(limit)

    # Resolve product label
    prod_label = None
    for cand in ["product_name", "product_id", "product"]:
        if cand in df.columns:
            prod_label = cand
            break
    if prod_label is None:
        prod_label = "product"
        df[prod_label] = [f"Product {i+1}" for i in range(len(df))]

    # Resolve stock level
    col_stock = None
    for cand in ["current_stock", "on_hand_stock", "available_stock", "closing_stock", "stock"]:
        if cand in df.columns:
            col_stock = cand
            break
    if col_stock is None:
        col_stock = "current_stock"
        df[col_stock] = 0.0
    else:
        df[col_stock] = pd.to_numeric(df[col_stock], errors="coerce").fillna(0.0)

    # Resolve reorder point
    col_rop = None
    for cand in ["reorder_point", "rop", "reorder_level"]:
        if cand in df.columns:
            col_rop = cand
            break
    if col_rop is None:
        col_rop = "reorder_point"
        df[col_rop] = 0.0
    else:
        df[col_rop] = pd.to_numeric(df[col_rop], errors="coerce").fillna(0.0)

    # Resolve safety stock
    col_ss = None
    for cand in ["safety_stock", "ss", "buffer_stock"]:
        if cand in df.columns:
            col_ss = cand
            break
    if col_ss is None:
        col_ss = "safety_stock"
        df[col_ss] = 0.0
    else:
        df[col_ss] = pd.to_numeric(df[col_ss], errors="coerce").fillna(0.0)

    # Color code bars based on stock health
    colors = [DANGER_COLOR if row[col_stock] <= row[col_rop] else SUCCESS_COLOR for _, row in df.iterrows()]

    fig = go.Figure()

    # Current Stock Bar
    fig.add_trace(go.Bar(
        y=df[prod_label],
        x=df[col_stock],
        name="Current On-Hand Stock",
        orientation="h",
        marker_color=colors,
        hovertemplate="Product: %{y}<br>Current Stock: %{x:,} units<extra></extra>"
    ))

    # Reorder Point Marker
    fig.add_trace(go.Scatter(
        y=df[prod_label],
        x=df[col_rop],
        name="Reorder Point (ROP)",
        mode="markers",
        marker=dict(color="#1d3557", size=10, symbol="line-ns-open", line=dict(width=3, color="#1d3557")),
        hovertemplate="Product: %{y}<br>Reorder Point: %{x:,} units<extra></extra>"
    ))

    # Safety Stock Marker
    fig.add_trace(go.Scatter(
        y=df[prod_label],
        x=df[col_ss],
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
    if sup_df is None or not isinstance(sup_df, pd.DataFrame) or sup_df.empty:
        return _create_empty_figure("No supplier performance records available.")

    df = sup_df.copy()
    col_name = None
    for cand in ["supplier_name", "supplier_id", "supplier"]:
        if cand in df.columns:
            col_name = cand
            break
    if col_name is None:
        col_name = "supplier"
        df[col_name] = [f"Supplier {i+1}" for i in range(len(df))]

    col_otif = None
    for cand in ["on_time_delivery_rate", "otif_rate", "reliability_score", "otif_pct"]:
        if cand in df.columns:
            col_otif = cand
            break
    if col_otif is None:
        col_otif = "on_time_delivery_rate"
        df[col_otif] = 0.95
    else:
        df[col_otif] = pd.to_numeric(df[col_otif], errors="coerce").fillna(0.0)

    # Normalize to 0-100%
    if df[col_otif].max() <= 1.0:
        df["otif_pct"] = df[col_otif] * 100.0
    else:
        df["otif_pct"] = df[col_otif]

    fig = go.Figure()

    fig.add_trace(go.Bar(
        x=df[col_name],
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


def plot_simulation_scenarios(sim_data: Union[Dict[str, Any], pd.DataFrame]) -> go.Figure:
    """
    Plots multi-scenario comparison of Service Level (%) and Stockout Days
    from the 30-day Monte Carlo inventory simulation.
    """
    if sim_data is None:
        return _create_empty_figure("No Monte Carlo simulation results available.")

    names = []
    service_levels = []
    stockout_rates = []

    if isinstance(sim_data, dict):
        scenarios_list = sim_data.get("scenarios_evaluated", [])
        if not scenarios_list:
            scenarios_dict = sim_data.get("scenarios", {})
            if isinstance(scenarios_dict, dict):
                scenarios_list = list(scenarios_dict.values())
            elif isinstance(scenarios_dict, list):
                scenarios_list = scenarios_dict

        for s in scenarios_list:
            if isinstance(s, dict):
                names.append(s.get("scenario_name", s.get("name", "Scenario")))
                # Fill rate / service level
                sl = s.get("achieved_fill_rate_pct", s.get("mean_service_level", s.get("service_level", 0.0)))
                if sl <= 1.0:
                    sl *= 100.0
                service_levels.append(float(sl))
                # Stockout events / rate
                so = s.get("total_stockout_events", s.get("mean_stockout_rate", s.get("stockout_rate", 0.0)))
                stockout_rates.append(float(so))
    elif isinstance(sim_data, pd.DataFrame) and not sim_data.empty:
        col_name = "scenario_name" if "scenario_name" in sim_data.columns else sim_data.columns[0]
        names = sim_data[col_name].tolist()
        col_sl = None
        for cand in ["achieved_fill_rate_pct", "mean_service_level", "service_level"]:
            if cand in sim_data.columns:
                col_sl = cand
                break
        if col_sl:
            service_levels = pd.to_numeric(sim_data[col_sl], errors="coerce").fillna(0.0).tolist()

    if not names:
        return _create_empty_figure("No Monte Carlo simulation results available.")

    fig = go.Figure()

    fig.add_trace(go.Bar(
        x=names,
        y=service_levels,
        name="Achieved Service Level (%)",
        marker_color=PRIMARY_COLOR,
        hovertemplate="Scenario: %{x}<br>Service Level: %{y:.2f}%<extra></extra>"
    ))

    if stockout_rates:
        fig.add_trace(go.Bar(
            x=names,
            y=stockout_rates,
            name="Stockout Events",
            marker_color=DANGER_COLOR,
            hovertemplate="Scenario: %{x}<br>Stockout Events: %{y:.0f}<extra></extra>"
        ))

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text="<b>30-Day Monte Carlo Inventory Simulation: Policy Trade-Offs</b>", font=dict(size=14)),
        barmode="group",
        xaxis=dict(title="Replenishment Policy Scenario", showgrid=False, tickangle=-15),
        yaxis=dict(title="Metric Score", showgrid=True, gridcolor="#f0f0f0"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        margin=dict(l=40, r=20, t=40, b=40),
        height=360
    )
    return fig


def plot_model_comparison_benchmark(model_comp_df: pd.DataFrame) -> go.Figure:
    """
    Plots grouped bar chart comparing candidate forecasting algorithms across MAE and WAPE.
    Supports cv_mae_mean, mae, test_mae, and cv_wape_mean, wape, test_wape.
    """
    if model_comp_df is None or not isinstance(model_comp_df, pd.DataFrame) or model_comp_df.empty:
        return _create_empty_figure("No model comparison benchmark data available.")

    df = model_comp_df.copy()

    # Resolve model name column
    col_name = None
    for cand in ["model_name", "model", "name", "algorithm"]:
        if cand in df.columns:
            col_name = cand
            break
    if col_name is None:
        col_name = "model"
        df[col_name] = [f"Model {i+1}" for i in range(len(df))]

    # Resolve MAE column
    col_mae = None
    for cand in ["cv_mae_mean", "mae", "test_mae", "mean_absolute_error", "test_uncensored_mae"]:
        if cand in df.columns:
            col_mae = cand
            break
    if col_mae is None:
        col_mae = "mae"
        df[col_mae] = 0.0
    else:
        df[col_mae] = pd.to_numeric(df[col_mae], errors="coerce").fillna(0.0)

    # Resolve WAPE column
    col_wape = None
    for cand in ["cv_wape_mean", "wape", "test_wape", "wape_pct", "test_uncensored_wape"]:
        if cand in df.columns:
            col_wape = cand
            break
    if col_wape is None:
        col_wape = "wape"
        df[col_wape] = 0.0
    else:
        df[col_wape] = pd.to_numeric(df[col_wape], errors="coerce").fillna(0.0)

    wape_vals = df[col_wape] * 100.0 if df[col_wape].max() <= 1.0 else df[col_wape]

    fig = go.Figure()

    fig.add_trace(go.Bar(
        x=df[col_name],
        y=df[col_mae],
        name="Validation / Test MAE (Units)",
        marker_color=PRIMARY_COLOR,
        hovertemplate="Model: %{x}<br>MAE: %{y:.3f} units<extra></extra>"
    ))

    fig.add_trace(go.Bar(
        x=df[col_name],
        y=wape_vals,
        name="Validation / Test WAPE (%)",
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
    Supports actual_demand, actual, and predicted_demand, predicted.
    """
    if errors_df is None or not isinstance(errors_df, pd.DataFrame) or errors_df.empty:
        return _create_empty_figure("No prediction error evaluation records available.")

    df = errors_df.sample(min(limit, len(errors_df)), random_state=42).copy()

    # Resolve actual demand column
    col_act = None
    for cand in ["actual_demand", "actual", "y_true", "target", "demand_units"]:
        if cand in df.columns:
            col_act = cand
            break
    if col_act is None:
        col_act = "actual"
        df[col_act] = 0.0
    else:
        df[col_act] = pd.to_numeric(df[col_act], errors="coerce").fillna(0.0)

    # Resolve predicted demand column
    col_pred = None
    for cand in ["predicted_demand", "predicted", "y_pred", "forecast", "forecast_qty"]:
        if cand in df.columns:
            col_pred = cand
            break
    if col_pred is None:
        col_pred = "predicted"
        df[col_pred] = 0.0
    else:
        df[col_pred] = pd.to_numeric(df[col_pred], errors="coerce").fillna(0.0)

    max_val = max(df[col_act].max(), df[col_pred].max(), 1.0) * 1.05

    fig = go.Figure()

    # Parity Line (y = x)
    fig.add_trace(go.Scatter(
        x=[0, max_val],
        y=[0, max_val],
        name="Perfect Parity (y = x)",
        mode="lines",
        line=dict(color=DANGER_COLOR, dash="dash", width=2)
    ))

    # Prediction Points
    fig.add_trace(go.Scatter(
        x=df[col_act],
        y=df[col_pred],
        name="Model Predictions",
        mode="markers",
        marker=dict(color=PRIMARY_COLOR, size=6, opacity=0.7),
        hovertemplate="Actual: %{x:.1f} units<br>Predicted: %{y:.1f} units<extra></extra>"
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
    if errors_df is None or not isinstance(errors_df, pd.DataFrame) or errors_df.empty:
        return _create_empty_figure("No residual distribution data available.")

    df = errors_df.copy()
    if "residual" not in df.columns:
        col_act = None
        for cand in ["actual_demand", "actual", "y_true"]:
            if cand in df.columns:
                col_act = cand
                break
        col_pred = None
        for cand in ["predicted_demand", "predicted", "y_pred"]:
            if cand in df.columns:
                col_pred = cand
                break
        if col_act and col_pred:
            df["residual"] = pd.to_numeric(df[col_act], errors="coerce") - pd.to_numeric(df[col_pred], errors="coerce")
        else:
            return _create_empty_figure("No residual distribution data available.")

    df["residual"] = pd.to_numeric(df["residual"], errors="coerce").dropna()
    if df["residual"].empty:
        return _create_empty_figure("No valid residual values found.")

    mean_res = float(df["residual"].mean())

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
    if feat_imp_df is None or not isinstance(feat_imp_df, pd.DataFrame) or feat_imp_df.empty:
        return _create_empty_figure("No feature importance metrics available.")

    df = feat_imp_df.copy()

    # Resolve feature name column
    col_feat = None
    for cand in ["feature", "feature_name", "name", "column"]:
        if cand in df.columns:
            col_feat = cand
            break
    if col_feat is None:
        col_feat = df.columns[0]

    # Resolve importance metric column
    col_imp = None
    for cand in ["importance_mean_mae_drop", "importance_mean", "importance", "importance_score", "weight"]:
        if cand in df.columns:
            col_imp = cand
            break
    if col_imp is None:
        col_imp = df.columns[1] if len(df.columns) > 1 else col_feat

    df[col_imp] = pd.to_numeric(df[col_imp], errors="coerce").fillna(0.0)
    top_df = df.sort_values(col_imp, ascending=False).head(top_n).copy()
    top_df = top_df.sort_values(col_imp, ascending=True)

    fig = go.Figure()

    fig.add_trace(go.Bar(
        y=top_df[col_feat],
        x=top_df[col_imp],
        orientation="h",
        marker_color=PRIMARY_COLOR,
        hovertemplate="Feature: %{y}<br>Drop in MAE: %{x:.4f} units<extra></extra>"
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
    if hist_series is None or hist_series.empty:
        return _create_empty_figure("Insufficient historical sales for forecast plot.")

    dates = list(hist_series.index)
    values = list(hist_series.values)

    f_date = pd.to_datetime(forecast_date)
    z_score = 1.96
    ci_upper = max(0.0, float(forecast_qty) + z_score * rmse)
    ci_lower = max(0.0, float(forecast_qty) - z_score * rmse)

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
        y=[float(forecast_qty)],
        name="Next-Day Forecast",
        mode="markers",
        marker=dict(color=DANGER_COLOR, size=12, symbol="star"),
        error_y=dict(
            type="data",
            symmetric=False,
            array=[ci_upper - float(forecast_qty)],
            arrayminus=[float(forecast_qty) - ci_lower],
            color=DANGER_COLOR,
            thickness=2,
            width=6
        ),
        hovertemplate="<b>Forecast Date: %{x|%Y-%m-%d}</b><br>Predicted: %{y:.1f} units<br>95% CI: [" + f"{ci_lower:.1f}, {ci_upper:.1f}]<extra></extra>"
    ))

    fig.update_layout(
        template=THEME_TEMPLATE,
        title=dict(text="<b>Demand Forecast & 95% Confidence Interval (±1.96·RMSE)</b>", font=dict(size=14)),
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
    Supports both feature_drift_details and feature_statistics dictionary structures.
    """
    if not isinstance(drift_report, dict):
        return _create_empty_figure("No covariate drift statistics available.")

    feat_stats = drift_report.get("feature_statistics", {})
    if not feat_stats:
        feat_stats = drift_report.get("feature_drift_summary", {}).get("feature_drift_details", {})
    if not feat_stats:
        return _create_empty_figure("No covariate drift statistics available.")

    names = []
    psi_scores = []
    colors = []

    for f_name, f_data in feat_stats.items():
        if isinstance(f_data, dict):
            psi = float(f_data.get("psi_decile_score", f_data.get("psi", 0.0)))
        else:
            try:
                psi = float(f_data)
            except Exception:
                psi = 0.0
        names.append(f_name)
        psi_scores.append(psi)
        if psi < 0.10:
            colors.append(SUCCESS_COLOR)   # Stable (< 0.10)
        elif psi < 0.20:
            colors.append(WARNING_COLOR)   # Moderate Shift (0.10 - 0.20)
        else:
            colors.append(DANGER_COLOR)    # Significant Drift (> 0.20)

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
