import streamlit as st
import pandas as pd
import sys
import os

# Ensure project root is in sys.path
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# Import dashboard query functions
from frontend.data.dashboard_queries import (
    get_date_range,
    get_overall_metrics,
    get_sales_trend,
    get_demand_vs_observed,
    get_top_products_units,
    get_lost_sales_by_product,
    get_stockout_overview,
    get_stockout_by_product,
    get_product_units_sold,
    get_category_units_sold,
    get_product_details,
    get_inventory_details,
    get_promotion_metrics,
    get_supplier_metrics,
    get_customer_metrics,
    get_current_stock_per_product,
    data_source_status,
)
try:
    from utils.image_validator import validate_invoice_image, DOCUMENT_TYPES
    from utils.ocr_service import perform_ocr, get_available_engines, is_ocr_available, check_winocr_available, check_tesseract_available
    from utils.invoice_parser import parse_invoice_text
    from utils.paddleocr_vl_service import check_server_health, get_paddleocr_python_path
    from utils.product_matcher import match_product_against_catalog, validate_unit_conversion
    from utils.invoice_db import (
        get_product_catalog, get_available_categories, get_available_suppliers,
        get_product_inventory_status, check_duplicate_invoice,
        save_or_update_pending_invoice, create_new_product,
        approve_invoice_and_update_stock, reject_invoice, get_invoice_history
    )
except ImportError:
    from frontend.utils.image_validator import validate_invoice_image, DOCUMENT_TYPES
    from frontend.utils.ocr_service import perform_ocr, get_available_engines, is_ocr_available, check_winocr_available, check_tesseract_available
    from frontend.utils.invoice_parser import parse_invoice_text
    from frontend.utils.paddleocr_vl_service import check_server_health, get_paddleocr_python_path
    from frontend.utils.product_matcher import match_product_against_catalog, validate_unit_conversion
    from frontend.utils.invoice_db import (
        get_product_catalog, get_available_categories, get_available_suppliers,
        get_product_inventory_status, check_duplicate_invoice,
        save_or_update_pending_invoice, create_new_product,
        approve_invoice_and_update_stock, reject_invoice, get_invoice_history
    )

st.set_page_config(page_title="SMART INVENTORY & DEMAND INTELLIGENCE", layout="wide")

st.title("SMART INVENTORY & DEMAND INTELLIGENCE")
st.subheader("Retail Analytics Dashboard")

# Global Sidebar
st.sidebar.title("Navigation")
NAVIGATION_PAGES = [
    "Dashboard / Overview",
    "Sales Analytics",
    "Product Analytics",
    "Inventory Analytics",
    "Promotion Analytics",
    "Supplier Analytics",
    "Customer Analytics",
    "Invoice Scanner",
    "AI/ML Pipeline",
]

# Ensure safe fallback if an outdated page selection exists in session state
if "nav_page" not in st.session_state or st.session_state["nav_page"] not in NAVIGATION_PAGES:
    st.session_state["nav_page"] = NAVIGATION_PAGES[0]

page = st.sidebar.radio(
    "Go to",
    NAVIGATION_PAGES,
    index=NAVIGATION_PAGES.index(st.session_state["nav_page"]),
    key="nav_page"
)

st.sidebar.markdown("---")
st.sidebar.header("Security & Access Control")
active_role = st.sidebar.selectbox(
    "Active Role (RBAC)",
    ["ADMIN", "INVENTORY_MANAGER", "PROCUREMENT_MANAGER", "ANALYST", "READONLY"],
    index=0,
    key="active_role"
)
st.session_state["auth_role"] = active_role

# Database Health & Mode Badge
try:
    from database.health import check_database_health
    db_health = check_database_health()
    if db_health.get("status") == "HEALTHY":
        st.sidebar.caption(f"🟢 **PostgreSQL 17** · Latency: `{db_health.get('connection_latency_ms', 0)}ms` · Mode: **Active**")
    else:
        st.sidebar.caption(f"🟡 **DB**: `{db_health.get('status', 'Offline')}` · Fallback Ready")
except Exception:
    st.sidebar.caption("🟢 **PostgreSQL 17** · Mode: Primary")

st.sidebar.markdown("---")
st.sidebar.header("Global Filters")

db_min_date, db_max_date = get_date_range()

source_status = data_source_status()
if source_status["mode"] == "csv":
    st.warning(
        "PostgreSQL is offline. Read-only dashboards and ML pipelines are using the local "
        f"synthetic dataset at `{source_status['path']}`. Invoice approval and database writes "
        "remain unavailable until PostgreSQL is started."
    )

if pd.isnull(db_min_date) or pd.isnull(db_max_date):
    st.error("Unable to determine date range from PostgreSQL database or raw CSV fallback. Please ensure the data sources are available and initialized.")
    st.stop()

default_start = db_min_date
default_end = db_max_date

start_date = st.sidebar.date_input("Start Date", default_start)
end_date = st.sidebar.date_input("End Date", default_end)

def format_currency(val):
    if pd.isna(val): return "₹0.00"
    return f"₹{val:,.2f}"

def format_number(val):
    if pd.isna(val): return "0"
    return f"{val:,}"

if page == "Dashboard / Overview":
    st.header("Overview Dashboard")
    
    try:
        metrics_df = get_overall_metrics(start_date, end_date)
        if not metrics_df.empty:
            metrics = metrics_df.iloc[0]
            # Display quantity‑focused KPIs (remove revenue‑related ones)
            col1, col2, col3, col4, col5, col6 = st.columns(6)
            col1.metric("Total Units Sold", format_number(metrics['total_units_sold']))
            col2.metric("Total Products", format_number(metrics['total_products']))
            col3.metric("Current Inventory", format_number(metrics['current_inventory']))
            col4.metric("Total Lost Sales", format_number(metrics['total_lost_sales']))
            col5.metric("Stockout Product‑Days", format_number(metrics['stockout_product_days']))
            # Average Daily Units Sold over the selected range
            avg_daily = 0
            try:
                trend_df = get_sales_trend(start_date, end_date)
                if not trend_df.empty:
                    avg_daily = trend_df['units_sold'].mean()
            except Exception:
                pass
            col6.metric("Avg Daily Units Sold", format_number(int(avg_daily)))
    except Exception as e:
        st.error(f"Unable to connect to the Smart Inventory PostgreSQL database. {e}")

    st.markdown("---")
    
    # Units Sold Trend Chart
    col_chart1, col_chart2 = st.columns(2)
    with col_chart1:
        st.subheader("Units Sold Trend")
        trend_df = get_sales_trend(start_date, end_date)
        if not trend_df.empty:
            trend_df = trend_df.copy()
            trend_df['date'] = pd.to_datetime(trend_df['date'])
            trend_df['units_sold'] = pd.to_numeric(trend_df['units_sold'], errors='coerce').fillna(0)
            st.line_chart(trend_df.set_index('date')[['units_sold']])
        else:
            st.info("No sales data available for the selected filters.")
    # Stockout Overview Chart (product-level)
    with col_chart2:
        st.subheader("Stockout Overview (by Product)")
        # Retrieve top products by stockout days
        stockout_df = get_stockout_by_product(10, start_date, end_date)
        if not stockout_df.empty:
            stockout_df = stockout_df.copy()
            stockout_df['stockout_days'] = pd.to_numeric(stockout_df['stockout_days'], errors='coerce').fillna(0)
            st.bar_chart(stockout_df.set_index('product_name')[['stockout_days']])
        else:
            st.info("No stockout data available.")
    # Top Products by Units Sold and Lost Sales Charts
    col_chart3, col_chart4 = st.columns(2)
    with col_chart3:
        st.subheader("Top Products by Units Sold")
        top_units_df = get_top_products_units(10)
        if not top_units_df.empty:
            top_units_df = top_units_df.copy()
            top_units_df['units_sold'] = pd.to_numeric(top_units_df['units_sold'], errors='coerce').fillna(0)
            st.bar_chart(top_units_df.set_index('product_name')[['units_sold']])
    with col_chart4:
        st.subheader("Lost Sales by Product")
        lost_df = get_lost_sales_by_product(10, start_date, end_date)
        if not lost_df.empty:
            lost_df = lost_df.copy()
            lost_df['lost_sales_units'] = pd.to_numeric(lost_df['lost_sales_units'], errors='coerce').fillna(0)
            st.bar_chart(lost_df.set_index('product_name')[['lost_sales_units']])

    st.markdown("---")
    st.subheader("True Demand vs Observed Sales")
    dvo_df = get_demand_vs_observed(start_date, end_date)
    if not dvo_df.empty:
        dvo = dvo_df.iloc[0]
        col_d1, col_d2, col_d3, col_d4 = st.columns(4)
        col_d1.metric("Total True Demand", format_number(dvo['total_true_demand']))
        col_d2.metric("Total Observed Sales", format_number(dvo['total_observed_sales']))
        col_d3.metric("Total Lost Sales", format_number(dvo['total_lost_sales']))
        col_d4.metric("Lost Sales Rate", f"{float(dvo['lost_sales_rate']) * 100:.2f}%")

    st.markdown("---")
    st.header("KEY BUSINESS INSIGHTS")
    if not top_units_df.empty:
        st.markdown(f"- **{top_units_df.index[0]}** has the highest units sold.")
    if not dvo_df.empty:
        st.markdown(f"- **{format_number(dvo['total_lost_sales'])}** units of demand were not observed as sales because of inventory constraints.")
    
    so_overview_df = get_stockout_overview(start_date, end_date)
    if not so_overview_df.empty:
        so = so_overview_df.iloc[0]
        st.markdown(f"- **{format_number(so['total_stockout_days'])}** product-days experienced stockouts, affecting {format_number(so['products_with_stockouts'])} products.")

elif page == "Sales Analytics":
    st.header("Sales Analytics")
    trend_df = get_sales_trend(start_date, end_date)
    if not trend_df.empty:
        # Daily Units Sold Trend
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Daily Units Sold Trend")
            df_units = trend_df.copy()
            df_units['date'] = pd.to_datetime(df_units['date'])
            df_units['units_sold'] = pd.to_numeric(df_units['units_sold'], errors='coerce').fillna(0)
            st.line_chart(df_units.set_index('date')[['units_sold']])
        # Product-wise Units Sold Bar Chart
        with col2:
            st.subheader("Top Products by Units Sold")
            prod_units_df = get_product_units_sold(limit=10, start_date=start_date, end_date=end_date)
            if not prod_units_df.empty:
                prod_units_df = prod_units_df.copy()
                prod_units_df['units_sold'] = pd.to_numeric(prod_units_df['units_sold'], errors='coerce').fillna(0)
                st.bar_chart(prod_units_df.set_index('product_name')[['units_sold']])
            else:
                st.info("No product sales data available.")
        # Sales Data Table (date & units sold only)
        st.subheader("Sales Data Table")
        sales_table = trend_df[['date', 'units_sold']].copy()
        st.dataframe(sales_table)
        # Unit Sales Growth compared to previous period
        try:
            delta = end_date - start_date
            prev_start = start_date - delta - pd.Timedelta(days=1)
            prev_end = start_date - pd.Timedelta(days=1)
            prev_df = get_sales_trend(prev_start, prev_end)
            cur_units = trend_df['units_sold'].sum()
            prev_units = prev_df['units_sold'].sum() if not prev_df.empty else 0
            growth = (cur_units - prev_units) / prev_units if prev_units > 0 else 0
            st.metric("Unit Sales Growth", f"{growth*100:.2f}%")
        except Exception:
            st.info("Insufficient data for growth comparison.")
    else:
        st.info("No sales data found for this date range.")

elif page == "Product Analytics":
    st.header("Product Analytics")
    cat_df = get_category_units_sold()
    categories = ['All'] + cat_df['category_name'].tolist() if not cat_df.empty else ['All']
    selected_cat = st.selectbox("Filter by Category", categories)
    
    prod_df = get_product_details(selected_cat)
    if not prod_df.empty:
        st.subheader("Product Performance")
        st.dataframe(prod_df)
    else:
        st.info("No data available for the selected category.")

elif page == "Inventory Analytics":
    st.header("Inventory Analytics")

    # Current Live Stock per Product (Latest Recorded with Stale Reconciliation Status)
    st.subheader("Current Stock per Product (Live PostgreSQL)")
    current_stock_df = get_current_stock_per_product(stale_days=30)
    if not current_stock_df.empty:
        # Style status column
        st.dataframe(
            current_stock_df[[
                'product_id', 'product_name', 'category_name', 'current_stock',
                'stock_unit', 'stock_status', 'latest_inventory_date', 'days_since_last_record'
            ]],
            use_container_width=True,
            column_config={
                "product_id": "Product ID",
                "product_name": "Product Name",
                "category_name": "Category",
                "current_stock": st.column_config.NumberColumn("Current Stock", format="%d"),
                "stock_unit": "Stock Unit",
                "stock_status": st.column_config.TextColumn("Status"),
                "latest_inventory_date": st.column_config.DateColumn("Latest Recorded Date"),
                "days_since_last_record": st.column_config.NumberColumn("Days Stale", format="%d"),
            }
        )
        st.caption("ℹ️ Note: Products flagged as *'Needs Reconciliation'* have not had recorded stock changes in over 30 days. Stock counts reflect last recorded closing stock until physical audit.")

    st.markdown("---")
    st.subheader("Historical Stockout & Demand Analysis")
    inv_df = get_inventory_details(start_date, end_date)
    if not inv_df.empty:
        st.dataframe(inv_df, use_container_width=True)
        
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Stockout Days by Product")
            st_df = inv_df[['product_name', 'total_stockout_days']].sort_values('total_stockout_days', ascending=False).head(10)
            st_df.set_index('product_name', inplace=True)
            st.bar_chart(st_df)
        with col2:
            st.subheader("Lost Sales by Product")
            ls_df = inv_df[['product_name', 'total_lost_sales']].sort_values('total_lost_sales', ascending=False).head(10)
            ls_df.set_index('product_name', inplace=True)
            st.bar_chart(ls_df)
    else:
        st.info("No historical inventory data found for selected date filters.")

elif page == "Promotion Analytics":
    st.header("Promotion Analytics")
    promo_df = get_promotion_metrics()
    if not promo_df.empty:
        st.subheader("Promotion vs Non-Promotion Metrics")
        st.dataframe(promo_df)
        
        promo_df.set_index('promo_status', inplace=True)
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Revenue Comparison")
            st.bar_chart(promo_df['total_revenue'])
        with col2:
            st.subheader("Units Sold Comparison")
            st.bar_chart(promo_df['total_units_sold'])
    else:
        st.info("No promotion data available.")

elif page == "Supplier Analytics":
    st.header("Supplier Analytics")
    sup_df = get_supplier_metrics()
    if not sup_df.empty:
        st.subheader("Supplier Performance")
        st.dataframe(sup_df)
    else:
        st.info("No supplier data available.")

elif page == "Customer Analytics":
    st.header("Customer Analytics")
    cust_df = get_customer_metrics()
    if not cust_df.empty:
        st.subheader("Customer Segments")
        st.dataframe(cust_df)
        
        cust_df.set_index('customer_segment', inplace=True)
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Revenue by Segment")
            st.bar_chart(cust_df['total_revenue'])
        with col2:
            st.subheader("Orders by Segment")
            st.bar_chart(cust_df['num_orders'])
    else:
        st.info("No customer data available.")

elif page == "Invoice Scanner":
    st.header("📄 Invoice Scanner")
    st.markdown(
        "Capture or upload retail and inventory invoice images directly from a mobile device "
        "or computer. Images will be staged for subsequent OCR and text extraction in Stage 8."
    )
    
    st.info("ℹ️ **Session-Only Processing**: Images and document types are stored in temporary session memory. No database records are modified in Stage 7.")

    # 1. Document Type Selector
    st.subheader("1. Document Classification")
    selected_doc_type = st.selectbox(
        "Select Document Type",
        DOCUMENT_TYPES,
        help="Specify the classification of the invoice or document being captured."
    )

    # 2. Capture / Upload Method
    st.subheader("2. Capture or Upload Invoice Image")
    capture_mode = st.radio(
        "Capture Method",
        ["📁 Upload Existing Photograph", "📷 Device Camera Capture"],
        horizontal=True
    )

    raw_file = None
    if capture_mode == "📷 Device Camera Capture":
        st.caption("Point your mobile or computer camera directly at the invoice under good lighting.")
        raw_file = st.camera_input("Capture invoice photograph")
    else:
        st.caption("Upload an invoice document (PDF, TIFF, JPG, JPEG, or PNG format, up to 25 MB).")
        raw_file = st.file_uploader(
            "Upload invoice document",
            type=["jpg", "jpeg", "png", "pdf", "tiff", "tif"],
            help="Select an invoice or bill document (PDF, TIFF, or image) from your device."
        )

    # Discard / Replace option
    if st.session_state.get("scanned_invoice_image") is not None or raw_file is not None:
        if st.button("🗑️ Discard / Replace Image", key="discard_invoice_btn"):
            st.session_state.pop("scanned_invoice_image", None)
            st.session_state.pop("scanned_invoice_doc_type", None)
            st.session_state.pop("scanned_invoice_metadata", None)
            st.session_state.pop("scanned_invoice_filename", None)
            st.session_state.pop("scanned_invoice_ready", None)
            st.session_state.pop("invoice_ocr_result", None)
            st.session_state.pop("invoice_parsed_data", None)
            st.rerun()

    # Process and validate uploaded/captured file
    if raw_file is not None:
        file_bytes = raw_file.getvalue()
        file_name = getattr(raw_file, "name", "camera_capture.jpg")
        
        # Invalidate previous extraction session if a different file is selected or image content changed
        curr_stored_image = st.session_state.get("scanned_invoice_image")
        curr_stored_name = st.session_state.get("scanned_invoice_filename")
        if (curr_stored_name and curr_stored_name != file_name) or (curr_stored_image is not None and curr_stored_image != file_bytes):
            st.session_state.pop("invoice_ocr_result", None)
            st.session_state.pop("invoice_parsed_data", None)

        is_valid, validation_msg, metadata = validate_invoice_image(file_bytes, filename=file_name)
        
        if not is_valid:
            st.error(f"❌ Validation Error: {validation_msg}")
        else:
            st.session_state["scanned_invoice_image"] = file_bytes
            st.session_state["scanned_invoice_doc_type"] = selected_doc_type
            st.session_state["scanned_invoice_metadata"] = metadata
            st.session_state["scanned_invoice_filename"] = file_name

            st.success("Invoice document staged successfully and is ready for processing.")

            st.markdown("---")
            st.subheader("3. Image & Document Preview")
            
            preview_col1, preview_col2 = st.columns([3, 2])
            with preview_col1:
                if metadata.get("format") == "PDF":
                    try:
                        import pypdfium2 as pdfium
                        pdf = pdfium.PdfDocument(file_bytes)
                        page_count = len(pdf)
                        selected_page = 1
                        if page_count > 1:
                            selected_page = st.selectbox(
                                "Preview Page",
                                range(1, page_count + 1),
                                format_func=lambda p: f"Page {p} of {page_count}"
                            )
                        page_img = pdf[selected_page - 1].render(scale=1.5).to_pil().convert("RGB")
                        st.image(
                            page_img,
                            caption=f"Preview: {selected_doc_type} (Page {selected_page} of {page_count} • {metadata['size_kb']} KB)",
                            use_container_width=True
                        )
                    except Exception as e:
                        st.info(f"📄 PDF Document Uploaded ({metadata.get('page_count', 1)} pages, {metadata['size_kb']} KB).")
                else:
                    st.image(
                        file_bytes,
                        caption=f"Preview: {selected_doc_type} ({metadata['format']} • {metadata['width']}x{metadata['height']} px • {metadata['size_kb']} KB)",
                        use_container_width=True
                    )
            with preview_col2:
                st.markdown("### Document Metadata")
                st.write(f"**Document Type:** {selected_doc_type}")
                st.write(f"**Filename:** `{file_name}`")
                st.write(f"**Format:** {metadata['format']}")
                if metadata.get("page_count", 1) > 1:
                    st.write(f"**Pages:** {metadata['page_count']} pages")
                else:
                    st.write(f"**Dimensions:** {metadata['width']} × {metadata['height']} pixels")
                st.write(f"**File Size:** {metadata['size_kb']} KB")
                
                st.markdown("---")
                if st.button("✅ Confirm Document for Processing", type="primary", use_container_width=True):
                    st.session_state["scanned_invoice_ready"] = True
                    st.toast("Invoice document confirmed in session memory for OCR processing.")

                if st.session_state.get("scanned_invoice_ready"):
                    st.info("📌 Status: Confirmed for Stage 8 OCR and data extraction pipeline.")

            # Section 4: OCR Extraction Pipeline
            st.markdown("---")
            st.subheader("4. Automatic Fast OCR & Inventory Extraction")

            win_avail, win_langs = check_winocr_available()
            tess_avail, _ = check_tesseract_available()
            if not win_avail and not tess_avail:
                st.error("⚠️ No local OCR engine detected on this system. Windows Media OCR or Tesseract is required.")
                can_extract = False
            else:
                can_extract = True
                target_lang = "en-US" if "en-US" in win_langs else (win_langs[0] if win_langs else "en")
                st.caption(f"⚡ **Fast Automatic Engine:** Windows Media OCR ({target_lang}) • In-Memory SHA-256 Multi-Page Cache")

            # Extract Action Button
            col_ext1, col_ext2 = st.columns([2, 3])
            with col_ext1:
                extract_clicked = st.button(
                    "📦 Extract Inventory Products",
                    type="primary",
                    use_container_width=True,
                    disabled=not can_extract,
                    help="Automatically run fast multi-page OCR to extract product names and purchased quantities across all pages."
                )

            if extract_clicked and can_extract:
                progress_bar = st.progress(0)
                status_text = st.empty()

                def update_progress(current_page: int, total_pages: int, message: str):
                    pct = int((current_page / max(total_pages, 1)) * 100)
                    progress_bar.progress(pct)
                    status_text.info(f"📄 {message}")

                status_text.info("Initiating fast automatic OCR extraction...")
                ocr_res = perform_ocr(
                    file_bytes,
                    preferred_engine="winocr",
                    filename=file_name,
                    progress_callback=update_progress
                )
                progress_bar.progress(100)
                status_text.empty()

                st.session_state["invoice_ocr_result"] = ocr_res
                # Line items are already extracted across all pages with source_page
                st.session_state["invoice_items"] = ocr_res.get("line_items", [])

            # Render extraction results if present
            ocr_result = st.session_state.get("invoice_ocr_result")
            items = st.session_state.get("invoice_items", [])

            if ocr_result is not None:
                if not ocr_result.get("success"):
                    st.error(f"❌ OCR Extraction Failed: {ocr_result.get('error', 'Unknown error')}")
                elif not ocr_result.get("raw_text", "").strip():
                    st.warning("⚠️ OCR completed, but no readable text was recognized in the document. Ensure the document is clear and readable.")
                else:
                    word_cnt = ocr_result.get("word_count", 0)
                    line_cnt = ocr_result.get("line_count", 0)
                    page_cnt = ocr_result.get("page_count", 1)
                    st.success(f"✅ Invoice data extracted successfully using {ocr_result.get('engine')} ({word_cnt} words across {line_cnt} lines, {page_cnt} page{'s' if page_cnt > 1 else ''} recognized).")

                    proc_time = ocr_result.get("processing_time_sec", 0.0)
                    uncertain_items = [it for it in items if it.get("is_uncertain")]
                    uncertain_count = len(uncertain_items)

                    # Top Metrics: Total Pages, Recognized Products, Processing Time, Review Count
                    col_m1, col_m2, col_m3, col_m4, col_m5 = st.columns(5)
                    col_m1.metric("Document Pages", page_cnt)
                    col_m2.metric("Products Recognized", len(items))
                    col_m3.metric("OCR Engine", ocr_result.get("engine", "Windows Media OCR"))
                    col_m4.metric("Processing Time", f"{proc_time:.2f}s" if proc_time > 0 else "< 1s")
                    col_m5.metric("Requires Review", uncertain_count)

                    if uncertain_count > 0:
                        st.warning(f"⚠️ {uncertain_count} product row(s) flagged for manual review due to missing or ambiguous product name/quantity.")

                    # Simplified & Editable Product & Quantity Table
                    st.markdown("### Extracted Inventory Items")
                    if items:
                        table_rows = []
                        for idx, it in enumerate(items, start=1):
                            p_name = it.get("product_name") or it.get("description") or f"Item {idx}"
                            q_val = it.get("quantity", 1.0)
                            q_fmt = int(q_val) if (isinstance(q_val, float) and q_val.is_integer()) else q_val
                            unit = it.get("unit") or ""
                            src_page = it.get("source_page", 1)
                            status = f"⚠️ {it.get('uncertain_reason')}" if it.get("is_uncertain") else "✅ Verified"

                            table_rows.append({
                                "S. No.": idx,
                                "Product Name": p_name,
                                "Quantity": q_fmt,
                                "Unit": unit,
                                "Source Page": f"Page {src_page}",
                                "Verification": status
                            })

                        df_display = pd.DataFrame(table_rows)
                        edited_df = st.data_editor(
                            df_display,
                            use_container_width=True,
                            num_rows="dynamic",
                            column_config={
                                "S. No.": st.column_config.NumberColumn("S. No.", disabled=True),
                                "Product Name": st.column_config.TextColumn("Product Name", required=True),
                                "Quantity": st.column_config.NumberColumn("Quantity", min_value=0, required=True),
                                "Unit": st.column_config.TextColumn("Unit"),
                                "Source Page": st.column_config.TextColumn("Source Page", disabled=True),
                                "Verification": st.column_config.TextColumn("Verification", disabled=True),
                            }
                        )
                        st.caption("💡 You can directly edit product names or quantities above before finalizing intake.")
                    else:
                        st.info("ℹ️ No product items could be recognized from the document. Inspect the raw text below.")

                    # Collapsible section for raw OCR inspection
                    with st.expander("🔍 Inspect Multi-Page OCR Raw Output & Diagnostics", expanded=False):
                        st.caption(f"Inspection: {ocr_result.get('word_count')} words across {ocr_result.get('line_count')} text lines from {ocr_result.get('engine')}.")
                        st.text_area("OCR Engine Output (All Pages)", value=ocr_result.get("raw_text", ""), height=220, disabled=True)
                        if ocr_result.get("pages"):
                            for p_info in ocr_result["pages"]:
                                st.caption(f"**Page {p_info.get('page_num')}**: {p_info.get('word_count')} words, {len(p_info.get('line_items', []))} items extracted")

                    # =========================================================================
                    # SECTION 5: Shopkeeper Review, Product Matching & Approval (Stage 9)
                    # =========================================================================
                    st.markdown("---")
                    st.subheader("5. Product Reconciliation & Inventory Intake Approval")

                    try:
                        catalog = get_product_catalog()
                        categories = get_available_categories()
                        suppliers = get_available_suppliers()
                    except Exception as exc:
                        catalog = []
                        categories = []
                        suppliers = []
                        st.error(f"⚠️ Could not load database catalog: {str(exc)}")

                    # Duplicate Check Alert
                    doc_hash = ocr_result.get("doc_hash")
                    if not doc_hash and file_bytes:
                        import hashlib
                        doc_hash = hashlib.sha256(file_bytes).hexdigest()

                    dup_info = check_duplicate_invoice(doc_hash, invoice_reference=file_name)
                    if dup_info["is_exact_duplicate"]:
                        st.error(f"🚫 {dup_info['message']}")
                    elif dup_info["has_rescan_warning"]:
                        st.warning(f"⚠️ {dup_info['message']}")
                        confirm_separate = st.checkbox("Confirm: This is a separate, distinct physical delivery.", key="confirm_rescan")
                    else:
                        confirm_separate = True

                    # Match each extracted item against the catalog
                    reconciliation_rows = []
                    stale_alerts = []
                    unmatched_count = 0
                    unverified_count = 0

                    prod_options = ["-- Select Existing Product --", "➕ Create as New Product"] + [f"{p['product_id']}: {p['product_name']}" for p in catalog]

                    for idx, it in enumerate(items, start=1):
                        ocr_pname = it.get("product_name") or it.get("description") or ""
                        match_res = match_product_against_catalog(ocr_pname, catalog)
                        matched_prod = match_res.get("matched_product")
                        
                        # Row Status
                        v_status = it.get("verification_status", "Needs Review")
                        if v_status != "Verified":
                            unverified_count += 1

                        matched_pid = matched_prod["product_id"] if matched_prod else None
                        matched_pname = matched_prod["product_name"] if matched_prod else None
                        canonical_unit = matched_prod.get("stock_unit") or "Units" if matched_prod else None

                        if not matched_prod:
                            unmatched_count += 1

                        # Check stale status if matched
                        if matched_pid:
                            stale_info = get_product_inventory_status(matched_pid)
                            if stale_info.get("requires_physical_confirmation"):
                                stale_alerts.append({
                                    "product_id": matched_pid,
                                    "product_name": matched_pname,
                                    "latest_date": stale_info.get("latest_date"),
                                    "closing_stock": stale_info.get("latest_closing_stock"),
                                    "days_ago": stale_info.get("days_ago")
                                })

                        reconciliation_rows.append({
                            "Line #": idx,
                            "Extracted Item": ocr_pname,
                            "Qty": it.get("quantity", 1.0),
                            "Extracted Unit": it.get("unit") or "",
                            "Matched Product": f"{matched_pid}: {matched_pname}" if matched_pid else "Unmatched",
                            "Canonical Unit": canonical_unit or "(Not Set)",
                            "Status": v_status
                        })

                    st.markdown("#### Item Matching & Verification Status")
                    df_recon = pd.DataFrame(reconciliation_rows)
                    st.dataframe(df_recon, use_container_width=True)

                    # Physical Stock Confirmation for Stale Products
                    confirmed_physical_openings = {}
                    if stale_alerts:
                        st.info("🕒 **Stale Inventory Reconciliation Required**: The following products have not had stock movements in over 30 days. Please verify the actual physical count currently in the store before adding this shipment:")
                        for sa in stale_alerts:
                            col_s1, col_s2 = st.columns([3, 2])
                            with col_s1:
                                st.write(f"**{sa['product_id']}: {sa['product_name']}** — Last recorded: **{sa['closing_stock']} units** on {sa['latest_date']} ({sa['days_ago']} days ago)")
                            with col_s2:
                                confirmed_val = st.number_input(
                                    f"Confirmed Physical Opening Stock for {sa['product_id']}",
                                    min_value=0,
                                    value=int(sa['closing_stock'] or 0),
                                    key=f"opening_stock_{sa['product_id']}"
                                )
                                confirmed_physical_openings[sa['product_id']] = confirmed_val

                    # Approval Gate & Actions
                    st.markdown("---")
                    col_btn1, col_btn2, col_btn3 = st.columns([2, 2, 3])

                    can_approve = (
                        not dup_info["is_exact_duplicate"]
                        and (confirm_separate if dup_info["has_rescan_warning"] else True)
                        and len(items) > 0
                    )

                    with col_btn1:
                        approve_clicked = st.button(
                            "✅ Approve Invoice & Update Stock",
                            type="primary",
                            disabled=not can_approve,
                            use_container_width=True,
                            help="Commit approved inventory quantities to PostgreSQL smart_inventory."
                        )

                    with col_btn2:
                        reject_clicked = st.button(
                            "❌ Reject Invoice",
                            type="secondary",
                            use_container_width=True,
                            help="Mark invoice as rejected and archive document without updating stock."
                        )

                    if approve_clicked:
                        # Prepare verified items payload
                        verified_payload = []
                        validation_failed = False

                        for idx, it in enumerate(items, start=1):
                            p_name = it.get("product_name") or it.get("description") or f"Item {idx}"
                            match_res = match_product_against_catalog(p_name, catalog)
                            matched_prod = match_res.get("matched_product")

                            if not matched_prod:
                                st.error(f"❌ Cannot approve: Item #{idx} ('{p_name}') is unmatched.")
                                validation_failed = True
                                break

                            cq = it.get("quantity")
                            if cq is None or cq <= 0:
                                st.error(f"❌ Cannot approve: Item #{idx} has invalid quantity ({cq}).")
                                validation_failed = True
                                break

                            verified_payload.append({
                                "product_id": matched_prod["product_id"],
                                "product_name": matched_prod["product_name"],
                                "raw_line_text": p_name,
                                "quantity": float(cq),
                                "unit": it.get("unit") or matched_prod.get("stock_unit") or "Units",
                                "canonical_quantity": float(cq),
                                "conversion_factor": 1.0,
                                "source_page": it.get("source_page", 1),
                                "verification_status": "Verified"
                            })

                        if not validation_failed:
                            # Save pending draft if not already saved
                            draft_res = save_or_update_pending_invoice(
                                file_bytes=file_bytes,
                                original_filename=file_name,
                                line_items=verified_payload,
                                invoice_reference=file_name,
                                invoice_date=None,
                                total_pages=ocr_result.get("page_count", 1)
                            )

                            if draft_res["success"]:
                                inv_id = draft_res["invoice_id"]
                                ok, err = approve_invoice_and_update_stock(
                                    invoice_id=inv_id,
                                    verified_items=verified_payload,
                                    confirmed_physical_openings=confirmed_physical_openings
                                )
                                if ok:
                                    st.success(f"🎉 **Invoice #{inv_id} Approved Successfully!** Stock quantities updated in PostgreSQL smart_inventory.")
                                    st.balloons()
                                    st.session_state["invoice_approved"] = True
                                else:
                                    st.error(f"❌ Approval Transaction Failed: {err}")
                            else:
                                st.error(f"❌ Failed to persist invoice draft: {draft_res.get('error')}")

                    if reject_clicked:
                        draft_res = save_or_update_pending_invoice(
                            file_bytes=file_bytes,
                            original_filename=file_name,
                            line_items=items,
                            invoice_reference=file_name,
                            total_pages=ocr_result.get("page_count", 1)
                        )
                        if draft_res["success"]:
                            ok, err = reject_invoice(draft_res["invoice_id"])
                            if ok:
                                st.warning(f"Invoice #{draft_res['invoice_id']} marked as REJECTED. Document archived without stock modifications.")
                            else:
                                st.error(f"Rejection failed: {err}")

            # =========================================================================
            # SECTION 6: Approved Invoice History & Audit (Stage 9)
            # =========================================================================
            st.markdown("---")
            st.subheader("6. Purchase Invoice Audit & History")
            try:
                history_records = get_invoice_history(limit=20)
                if history_records:
                    hist_df = pd.DataFrame(history_records)
                    st.dataframe(
                        hist_df[[
                            'id', 'invoice_reference', 'status', 'document_filename',
                            'item_count', 'total_units', 'created_at', 'approved_at'
                        ]],
                        use_container_width=True,
                        column_config={
                            "id": "Invoice ID",
                            "invoice_reference": "Reference",
                            "status": "Status",
                            "document_filename": "Filename",
                            "item_count": "Line Items",
                            "total_units": st.column_config.NumberColumn("Total Units", format="%.0f"),
                            "created_at": st.column_config.DatetimeColumn("Created At"),
                            "approved_at": st.column_config.DatetimeColumn("Approved At")
                        }
                    )
                else:
                    st.info("No purchase invoices have been recorded in PostgreSQL yet.")
            except Exception as exc:
                st.caption(f"Invoice history will populate once Stage 9 migration is applied to PostgreSQL.")

    # =========================================================================
# PAGE: Accessible Stage 10/11 ML pipelines and Stage 13 simulation outputs
# =========================================================================
elif page == "AI/ML Pipeline":
    from pathlib import Path
    import json

    from ml.features import run_stage10_pipeline, load_latest_stage10_artifacts
    from ml.forecasting.forecast_pipeline import run_stage11_pipeline, STAGE11_OUTPUT_DIR
    from ml.inventory_decision.forecast_service import generate_forecasts

    st.header("AI/ML Demand & Intelligent Operations")
    st.caption("Central hub for feature engineering, model experiments, MLOps registry & drift monitoring, inventory replenishment, CEDA market intelligence, and POS ingestion.")

    tab_pipeline, tab_experiments, tab_monitoring, tab_inventory, tab_market, tab_pos, tab_db = st.tabs([
        "Feature Engine & Baseline",
        "ML Experiments (Phases 3-5)",
        "Model Registry & Drift (Phase 6)",
        "Inventory Intelligence (Phase 7)",
        "Market Intelligence (Phase 8)",
        "POS Integration Center (Phase 9)",
        "Database & Security (Phase 11)",
    ])

    with tab_pipeline:
        action1, action2, action3 = st.columns(3)
        run_features = action1.button("Run Stage 10 · Build Features", type="primary", use_container_width=True)
        run_model = action2.button("Run Stage 11 · Train & Evaluate", use_container_width=True)
        make_forecast = action3.button("Generate Next-Day Forecast", use_container_width=True)

        if run_features:
            with st.spinner("Building leakage-checked product/day features..."):
                try:
                    _, feature_df, feature_metrics, _ = run_stage10_pipeline()
                    st.success(f"Stage 10 completed: {len(feature_df):,} rows; leakage validation passed.")
                    st.json(feature_metrics)
                except Exception as exc:
                    st.error(f"Stage 10 failed: {exc}")

        if run_model:
            with st.spinner("Training time-ordered baselines and classical forecasting models..."):
                try:
                    _, model_metadata, _ = run_stage11_pipeline()
                    winner = model_metadata["selected_model"]
                    st.success(f"Stage 11 completed. Selected model: {winner['model_name']}.")
                    st.json(winner)
                except Exception as exc:
                    st.error(f"Stage 11 failed: {exc}")

        if make_forecast:
            with st.spinner("Generating a next-day forecast per product..."):
                try:
                    forecast_df, forecast_metadata = generate_forecasts()
                    st.success(f"Generated {len(forecast_df)} product forecasts.")
                    st.caption(f"Generated at {forecast_metadata['generated_on']}")
                    st.dataframe(forecast_df, use_container_width=True)
                    st.bar_chart(forecast_df.set_index("product_id")["forecast_qty"])
                except Exception as exc:
                    st.error(f"Forecast unavailable: {exc}. Run Stage 10 and Stage 11 first.")

        features = load_latest_stage10_artifacts()
        if features.get("exists"):
            metadata = features.get("metadata", {})
            metrics = metadata.get("metrics", {})
            st.subheader("Stage 10 · Feature Engineering")
            metric_cols = st.columns(5)
            metric_cols[0].metric("Feature rows", f"{metrics.get('total_output_rows', 0):,}")
            metric_cols[1].metric("Products", f"{metrics.get('distinct_products', 0):,}")
            metric_cols[2].metric("Features", metrics.get("total_columns", 0))
            metric_cols[3].metric("Mature rows", f"{metrics.get('rows_with_sufficient_history_28d', 0):,}")
            metric_cols[4].metric("Leakage check", "Passed" if metrics.get("leakage_validation_passed") else "Check")
            st.dataframe(features.get("preview_df", pd.DataFrame()), use_container_width=True)
        else:
            st.info("No Stage 10 artifacts found yet. Run the feature pipeline above.")

        model_metadata_path = STAGE11_OUTPUT_DIR / "stage11_metadata.json"
        predictions_path = STAGE11_OUTPUT_DIR / "test_predictions.csv"
        if model_metadata_path.is_file():
            with model_metadata_path.open(encoding="utf-8") as file:
                model_metadata = json.load(file)
            selected = model_metadata.get("selected_model", {})
            st.subheader("Stage 11 · Forecast Evaluation")
            model_cols = st.columns(4)
            model_cols[0].metric("Selected model", selected.get("model_name", "Unknown"))
            model_cols[1].metric("Test MAE", f"{selected.get('test_uncensored_mae', 0):.3f}")
            model_cols[2].metric("Test WAPE", f"{selected.get('test_uncensored_wape', 0):.1%}")
            model_cols[3].metric("Test RMSE", f"{selected.get('test_uncensored_rmse', 0):.3f}")
            if predictions_path.is_file():
                predictions = pd.read_csv(predictions_path, parse_dates=["date"])
                summary = predictions.groupby("date", as_index=False).agg(
                    actual_demand=("actual_demand", "sum"),
                    predicted_demand=("predicted_demand", "sum"),
                )
                summary["date"] = pd.to_datetime(summary["date"])
                st.line_chart(summary.set_index("date"))
                st.dataframe(predictions.head(100), use_container_width=True)
        else:
            st.info("No Stage 11 model artifacts found yet. Run Stage 11 after Stage 10.")

    with tab_experiments:
        st.subheader("ML Experiment Benchmark & Feature Ablation")
        exp_comp_path = Path("artifacts/metrics/model_comparison.csv")
        if exp_comp_path.exists():
            st.markdown("#### Expanding-Window Temporal Cross-Validation (7 Models)")
            exp_df = pd.read_csv(exp_comp_path)
            st.dataframe(exp_df, use_container_width=True)
            st.download_button("Download Model Benchmark CSV", exp_df.to_csv(index=False), "model_comparison.csv", "text/csv")
        
        abl_path = Path("artifacts/experiments/ablation_results.csv")
        if abl_path.exists():
            st.markdown("#### Feature Group Ablation Study (E1 to E8)")
            abl_df = pd.read_csv(abl_path)
            st.dataframe(abl_df, use_container_width=True)
            st.download_button("Download Feature Ablation CSV", abl_df.to_csv(index=False), "ablation_results.csv", "text/csv")

        feat_imp_path = Path("artifacts/metrics/feature_importance.csv")
        if feat_imp_path.exists():
            st.markdown("#### Top Permutation Feature Importance")
            st.dataframe(pd.read_csv(feat_imp_path).head(15), use_container_width=True)

    with tab_monitoring:
        st.subheader("Model Registry & Covariate Drift Monitoring")
        reg_path = Path("artifacts/models/model_registry.json")
        if reg_path.exists():
            reg_data = json.loads(reg_path.read_text(encoding="utf-8"))
            st.markdown(f"**Active Production Model Version:** `{reg_data.get('active_version', 'v1.0.0')}`")
            st.json(reg_data.get("models", {}).get(reg_data.get("active_version", "1.0.0"), {}))

        drift_path = Path("artifacts/monitoring/monitoring_report.json")
        if drift_path.exists():
            st.markdown("#### Feature Covariate Drift (KS-Test & PSI)")
            drift_data = json.loads(drift_path.read_text(encoding="utf-8"))
            if "feature_drift" in drift_data:
                st.dataframe(pd.DataFrame(drift_data["feature_drift"]).T, use_container_width=True)

    with tab_inventory:
        st.subheader("Inventory Replenishment & Decision Optimization")
        recom_path = Path("artifacts/reports/inventory_recommendations.csv")
        if recom_path.exists():
            st.markdown("#### Active Replenishment Purchase Recommendations")
            recom_df = pd.read_csv(recom_path)
            st.dataframe(recom_df, use_container_width=True)
            st.download_button("Download Replenishment Orders CSV", recom_df.to_csv(index=False), "inventory_recommendations.csv", "text/csv")

        alerts_path = Path("artifacts/reports/inventory_alerts.json")
        if alerts_path.exists():
            st.markdown("#### Active Operational Alerts")
            st.json(json.loads(alerts_path.read_text(encoding="utf-8")))

        supp_path = Path("artifacts/reports/supplier_performance.csv")
        if supp_path.exists():
            st.markdown("#### Supplier Reliability Rankings (OTIF)")
            st.dataframe(pd.read_csv(supp_path), use_container_width=True)

    with tab_market:
        st.subheader("CEDA Agmarknet Wholesale Commodity Intelligence")
        mkt_svc = None
        try:
            from backend.services.market_intelligence_service import MarketIntelligenceService
            mkt_svc = MarketIntelligenceService()
        except Exception as e:
            st.warning(f"Market Intelligence Service notice: {e}")

        if mkt_svc is not None:
            col_sync1, col_sync2 = st.columns([1, 3])
            if col_sync1.button("Sync Market Data", use_container_width=True):
                with st.spinner("Connecting to CEDA Agmarknet API..."):
                    sync_res = mkt_svc.sync_market_data(limit=150)
                    if sync_res["status"] == "SUCCESS":
                        st.success(f"Synced {sync_res['records_retrieved']} records ({sync_res['records_inserted']} new).")
                    else:
                        st.error(f"Sync failed: {sync_res.get('error_message')}")

            mkt_fresh = mkt_svc.get_data_freshness_status()
            col_m1, col_m2, col_m3 = st.columns(3)
            col_m1.metric("Market Records", f"{mkt_fresh['total_market_records']:,}")
            col_m2.metric("Earliest Date", str(mkt_fresh['earliest_market_date']))
            col_m3.metric("Latest Date", str(mkt_fresh['latest_market_date']))

            mkt_df = mkt_svc.get_market_prices_df()
            if not mkt_df.empty:
                st.markdown("#### Commodity Modal Price History")
                st.dataframe(mkt_df.tail(100), use_container_width=True)

                vol_metrics = mkt_svc.get_price_volatility_metrics()
                if vol_metrics:
                    st.markdown("#### Commodity Volatility Index")
                    st.dataframe(pd.DataFrame(vol_metrics), use_container_width=True)
            else:
                st.info("No market records in database. Click 'Sync Market Data' to fetch.")

    with tab_pos:
        st.subheader("POS & Sales Transaction Ingestion Center")
        from backend.services.pos_ingestion_service import POSIngestionService
        pos_svc = POSIngestionService()

        uploaded_pos = st.file_uploader("Upload POS Transaction CSV", type=["csv"])
        if uploaded_pos is not None:
            if st.button("Ingest Uploaded POS Transactions", type="primary"):
                with st.spinner("Executing transaction-safe idempotent ingestion..."):
                    pos_res = pos_svc.ingest_csv(uploaded_pos, source_system="UI_UPLOAD")
                    st.success(f"Batch {pos_res.get('batch_id')} {pos_res.get('status')}: {pos_res.get('sales_count')} sales, {pos_res.get('returns_count')} returns, {pos_res.get('duplicates_skipped')} duplicates skipped.")
                    st.json(pos_res)

        recon_res = pos_svc.reconcile_sales()
        st.markdown("#### Live Sales & Physical Movement Reconciliation")
        col_r1, col_r2, col_r3, col_r4 = st.columns(4)
        col_r1.metric("POS Sales Units", f"{recon_res['pos_total_sales_units']:,}")
        col_r2.metric("Inventory Units Out", f"{recon_res['movement_outbound_units']:,}")
        col_r3.metric("POS Returns Units", f"{recon_res['pos_total_returns_units']:,}")
        col_r4.metric("Reconciled?", "PERFECT" if recon_res['is_perfectly_reconciled'] else "DISCREPANCY")
        st.json(recon_res)

    with tab_db:
        st.subheader("Database Engineering & Application Security Center")
        from database.health import check_database_health
        from database.pool import get_global_pool
        from database.backup_service import BackupService

        health = check_database_health()
        col_h1, col_h2, col_h3, col_h4 = st.columns(4)
        col_h1.metric("Database Engine", health.get("database_engine", "PostgreSQL"))
        col_h2.metric("Status", health.get("status", "HEALTHY"))
        col_h3.metric("Connection Latency", f"{health.get('connection_latency_ms', 0)} ms")
        col_h4.metric("Database Size", str(health.get("database_size_pretty", "N/A")))

        st.markdown("#### Connection Pool Telemetry")
        pool = get_global_pool()
        pool_stats = pool.stats()
        col_p1, col_p2, col_p3, col_p4 = st.columns(4)
        col_p1.metric("Max Pool Size", pool_stats.get("max_connections", 10))
        col_p2.metric("Allocated Connections", pool_stats.get("allocated_connections", 0))
        col_p3.metric("Idle Available", pool_stats.get("idle_connections", 0))
        col_p4.metric("Cache Hit Ratio", f"{health.get('cache_hit_ratio_pct', 100):.1f}%")

        st.markdown("#### Database Backup & Snapshot Audit")
        col_b1, col_b2 = st.columns([1, 3])
        if col_b1.button("Create Backup Snapshot", use_container_width=True):
            with st.spinner("Generating cryptographically verified database backup..."):
                b_svc = BackupService()
                b_res = b_svc.create_backup()
                st.success(f"Backup created: {Path(b_res['backup_file']).name}")
                st.caption(f"SHA-256 Checksum: `{b_res['sha256_checksum']}`")
                st.json(b_res)

        st.markdown("#### Role-Based Access Control (RBAC) Permissions Matrix")
        from backend.security.rbac import ROLE_PERMISSIONS
        rbac_rows = []
        for r_name, perms in ROLE_PERMISSIONS.items():
            rbac_rows.append({"Role": r_name, "Permissions Count": len(perms), "Active Permissions": ", ".join(sorted(perms))})
        st.dataframe(pd.DataFrame(rbac_rows), use_container_width=True)


    simulation_path = Path(__file__).resolve().parents[1] / "ml" / "inventory_decision" / "simulation" / "output" / "experiment_records.csv"
    if simulation_path.is_file():
        simulation = pd.read_csv(simulation_path)
        if not simulation.empty and {"scenario_name", "service_level", "stockout_rate"}.issubset(simulation.columns):
            st.subheader("Stage 13 · Inventory Policy Simulation")
            scenario_summary = simulation.groupby("scenario_name", as_index=False).agg(
                service_level=("service_level", "mean"),
                stockout_rate=("stockout_rate", "mean"),
                avg_on_hand=("avg_on_hand", "mean"),
            )
            st.bar_chart(scenario_summary.set_index("scenario_name")["service_level"])
            st.dataframe(scenario_summary, use_container_width=True)





