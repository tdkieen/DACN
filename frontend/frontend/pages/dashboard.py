"""Trang Tổng quan tồn kho — Figma frame "02 · Tổng quan tồn kho"."""

import reflex as rx

from frontend import theme as t
from frontend.components import insights, stockout, ui
from frontend.components.header import layout
from frontend.state import State
from frontend.state_workflow import OrderState
from frontend.pages.settings import setup_progress_card, setup_wizard


def kpi(title, value, hint, hint_color) -> rx.Component:
    return ui.card(
        rx.vstack(
            rx.text(title, font_size="13px", font_weight="500", color=t.TEXT),
            rx.text(value, font_size="30px", font_weight="600", color=t.INK, line_height="42px"),
            rx.text(hint, font_size="12px", font_weight="500", color=hint_color),
            spacing="0",
            gap="4px",
            align_items="start",
        ),
        padding="15px 20px",
        min_height="115px",
    )


def alert_banner() -> rx.Component:
    return rx.cond(
        State.shortage_names != "",
        rx.hstack(
            rx.vstack(
                rx.text("Cần chú ý: " + State.shortage_names + " đang dưới điểm đặt hàng lại.", font_size="13px", font_weight="600", color=t.DANGER),
                rx.text(
                    rx.cond(
                        State.pending_proposals_count > 0,
                        "Đã có " + State.pending_proposals_count.to_string() + " phiếu đề xuất chờ duyệt. Hãy xem xét trước khi đặt hàng.",
                        "Chưa có phiếu đề xuất chờ duyệt — hãy bấm “Tạo đề xuất với AI” hoặc vào Kho xem mức cần đặt thêm.",
                    ),
                    font_size="12px",
                    color="#D1665C",
                ),
                spacing="0",
                gap="5px",
                align_items="start",
            ),
            rx.spacer(),
            rx.cond(
                State.pending_proposals_count > 0,
                ui.text_link("Xem đề xuất  →", href="/proposals", color=t.DANGER, font_size="12px"),
                ui.text_link("Xem kho ngay  →", href="/inventory", color=t.DANGER, font_size="12px"),
            ),
            width="100%",
            align="center",
            padding="12px 20px",
            min_height="64px",
            background=t.DANGER_SOFT,
            border=f"1px solid {t.DANGER_BORDER}",
            border_radius=t.RADIUS,
            wrap="wrap",
            gap="8px",
            margin_bottom="20px",
        ),
        rx.fragment(),
    )


def forecast_mini_chart() -> rx.Component:
    return ui.card(
        rx.hstack(
            rx.vstack(
                rx.text("Dự báo nhu cầu 7 ngày", font_size="16px", font_weight="600", color=t.INK),
                rx.text(State.active_forecast_name + " · " + State.active_forecast_unit, font_size="12px", color=t.MUTED),
                spacing="0",
                gap="6px",
                align_items="start",
            ),
            rx.spacer(),
            ui.pill("Tổng " + State.forecast_total_fmt, tone="primary", border_radius="4px", font_size="11px"),
            width="100%",
            align="start",
        ),
        rx.cond(
            State.active_forecast_data.length() > 0,
            rx.recharts.area_chart(
                rx.recharts.cartesian_grid(vertical=False, stroke=t.BORDER),
                rx.recharts.x_axis(data_key="t", axis_line=False, tick_line=False, tick={"fontSize": 11, "fill": t.MUTED}),
                rx.recharts.y_axis(axis_line=False, tick_line=False, tick={"fontSize": 11, "fill": t.MUTED}, width=30),
                rx.recharts.graphing_tooltip(),
                rx.recharts.area(
                    data_key="so_luong",
                    name="Nhu cầu dự báo",
                    stroke=t.PRIMARY,
                    stroke_width=2,
                    fill="#DCE8F5",
                    fill_opacity=0.8,
                    dot={"r": 4, "fill": t.PRIMARY, "stroke": t.PRIMARY},
                    type_="linear",
                ),
                data=State.active_forecast_data,
                height=190,
                width="100%",
                margin={"top": 16, "right": 8, "left": 0, "bottom": 0},
            ),
            ui.empty_state("Chưa có dữ liệu dự báo.", "chart-line"),
        ),
        padding="18px 20px 12px 20px",
        min_height="281px",
    )


def ai_recommendation() -> rx.Component:
    return rx.box(
        rx.vstack(
            ui.eyebrow_pill("AI PROCUREMENT AGENT", dark=True),
            rx.text("Bổ sung đúng lúc.", rx.el.br(), "Không mua dư thừa.", font_size="24px", font_weight="600", color="#FFFFFF", line_height="35px", margin_top="18px"),
            rx.text(State.ai_reco["text"], font_size="12px", color=t.NAVY_TEXT, line_height="17px", margin_top="10px"),
            rx.spacer(),
            rx.link(
                rx.box(
                    rx.text("Xem giải trình  →", font_size="13px", font_weight="600", color=t.INK),
                    width="100%",
                    height="40px",
                    padding="0 14px",
                    display="flex",
                    align_items="center",
                    background="#FFFFFF",
                    border_radius="6px",
                    _hover={"background": t.PRIMARY_SOFT},
                ),
                href=State.ai_reco["href"].to(str),
                underline="none",
                width="100%",
                margin_top="20px",
            ),
            spacing="0",
            align_items="start",
            height="100%",
        ),
        background=t.NAVY,
        border_radius=t.RADIUS,
        padding="20px",
        min_height="281px",
        width="100%",
    )


WATCH_COLS = [("Nguyên liệu", "26%"), ("Đơn vị", "10%"), ("Tồn hiện tại", "14.5%"), ("term:safety_stock", "15.5%"), ("term:rop", "16%"), ("Trạng thái", "18%")]


def watch_row(r: rx.Var) -> rx.Component:
    return ui.table_row(
        ui.cell(r["ten_nguyen_lieu"], WATCH_COLS[0][1], font_size="12px", font_weight="600", padding_right="12px"),
        ui.cell(r["don_vi_tinh"], WATCH_COLS[1][1], font_size="12px", color=t.TEXT),
        ui.cell(r["ton_fmt"], WATCH_COLS[2][1], font_size="12px", color=t.TEXT),
        ui.cell(r["an_toan_fmt"], WATCH_COLS[3][1], font_size="12px", color=t.TEXT),
        ui.cell(r["rop_fmt"], WATCH_COLS[4][1], font_size="12px", color=t.TEXT),
        ui.cell(ui.pill(r["status_label"], tone=r["tone"], border_radius="4px", font_size="11px"), WATCH_COLS[5][1]),
        height="48px",
    )


def watchlist() -> rx.Component:
    return ui.card(
        rx.hstack(
            rx.text("Nguyên liệu cần theo dõi", font_size="16px", font_weight="600", color=t.INK),
            rx.spacer(),
            ui.text_link("Xem tất cả nguyên liệu  →", href="/inventory", font_size="11px"),
            width="100%",
            align="center",
            margin_bottom="18px",
        ),
        rx.box(
            ui.table_header_terms(WATCH_COLS, height="37px"),
            rx.foreach(State.watchlist_rows, watch_row),
            overflow_x="auto",
            width="100%",
        ),
        padding="17px 20px 8px 20px",
    )


def pipeline() -> rx.Component:
    """Tuần 10 · Quy trình mua hàng End-to-End: số việc đang nằm ở từng bước."""

    def stage(num: str, title: str, value, hint: str, href: str, color: str) -> rx.Component:
        return rx.link(
            rx.vstack(
                rx.text(num + "  " + title, font_size="12px", font_weight="600", color=t.MUTED, white_space="pre"),
                rx.text(value, font_size="26px", font_weight="700", color=color, line_height="32px"),
                rx.text(hint, font_size="11.5px", color=t.MUTED),
                spacing="0",
                gap="2px",
                align_items="start",
                padding="12px 14px",
                border_radius=t.RADIUS_SM,
                background=t.SURFACE_MUTED,
                width="100%",
                height="100%",
                _hover={"background": t.PRIMARY_SOFT},
            ),
            href=href,
            underline="none",
            width="100%",
        )

    return ui.card(
        rx.hstack(
            rx.text("Quy trình mua hàng hôm nay", font_size="16px", font_weight="600", color=t.INK),
            rx.spacer(),
            ui.text_link("Đơn mua hàng  →", href="/orders", font_size="12px", white_space="pre"),
            width="100%",
            align="center",
        ),
        rx.grid(
            stage("01", "Thiếu hàng", State.kpi_shortage, "Dưới điểm đặt hàng", "/inventory", t.DANGER),
            stage("02", "Chờ duyệt", State.kpi_pending, "Phiếu AI đã lập", "/proposals", t.INK),
            stage("03", "Đơn chờ giao", ui.pad2(OrderState.order_counts["CHO_GIAO"].to(int)), "Đã gửi nhà cung cấp", "/orders", t.PRIMARY),
            stage("04", "Trễ hẹn", ui.pad2(OrderState.order_counts["QUA_HAN"].to(int)), "Cần liên hệ NCC", "/orders", t.WARNING),
            stage("05", "Đã nhập kho", ui.pad2(OrderState.order_counts["HOAN_THANH"].to(int)), "Tồn kho đã cộng", "/orders", t.SUCCESS),
            columns=rx.breakpoints(initial="2", md="5"),
            gap="12px",
            width="100%",
            margin_top="14px",
        ),
        padding="16px 20px 18px 20px",
        margin_bottom="20px",
    )


def store_pulse_row() -> rx.Component:
    """Chỉ số vận hành hằng ngày cho chủ quán: Doanh thu hôm nay, Giá trị tồn kho và Lô sắp hết hạn."""
    def pulse_card(icon_name: str, title: str, value, hint, href: str, accent: str) -> rx.Component:
        return rx.link(
            ui.card(
                rx.hstack(
                    rx.center(
                        rx.icon(icon_name, size=18, color=accent),
                        width="36px",
                        height="36px",
                        border_radius="8px",
                        background=t.SURFACE_MUTED,
                        flex_shrink="0",
                    ),
                    rx.vstack(
                        rx.text(title, font_size="12px", font_weight="500", color=t.MUTED),
                        rx.text(value, font_size="20px", font_weight="700", color=t.INK, line_height="26px"),
                        rx.text(hint, font_size="11.5px", color=accent),
                        spacing="0",
                        gap="2px",
                        align_items="start",
                    ),
                    align="center",
                    gap="14px",
                    width="100%",
                ),
                padding="14px 18px",
                _hover={"border_color": t.PRIMARY},
            ),
            href=href,
            underline="none",
            width="100%",
        )

    return rx.grid(
        pulse_card("banknote", "Doanh thu bán hàng hôm nay", State.kpi_today_revenue, State.kpi_today_cups_hint, "/ban-hang", t.SUCCESS),
        pulse_card("warehouse", "Giá trị tồn kho ước tính", State.kpi_inventory_value, "Tính theo báo giá NCC & lô nhập", "/inventory", t.PRIMARY),
        pulse_card(
            "clock-alert",
            "Lô hàng cần ưu tiên HSD",
            State.kpi_expiring_batches,
            State.kpi_expiring_hint,
            "/inventory",
            rx.cond(State.kpi_expiring_count > 0, t.WARNING, t.SUCCESS),
        ),
        columns=rx.breakpoints(initial="1", md="3"),
        gap="20px",
        width="100%",
        margin_bottom="20px",
    )


def dashboard_page() -> rx.Component:
    return layout(
        rx.vstack(
            ui.page_title(
                "Tổng quan tồn kho",
                State.today_text,
                rx.hstack(
                insights.export_menu("Xuất báo cáo Excel"),
                rx.cond(
                    State.can_run_agent,
                    ui.primary_button(
                        rx.cond(State.generating, "AI đang phân tích…", "Tạo đề xuất với AI"),
                        on_click=State.generate_ai_proposal,
                        disabled=State.generating,
                        width="180px",
                        justify_content="flex-start",
                    ),
                    rx.tooltip(
                        ui.secondary_button(
                            "Tạo đề xuất với AI",
                            disabled=True,
                            width="180px",
                            justify_content="flex-start",
                        ),
                        content="Chỉ tài khoản Quản lý cửa hàng được kích hoạt AI lập phiếu đề xuất.",
                    ),
                ),
                gap="10px",
                wrap="wrap",
                ),
            ),
            rx.grid(
                kpi("Nguyên liệu đang theo dõi", State.kpi_tracked, State.kpi_tracked_hint, t.SUCCESS),
                kpi("Nguy cơ thiếu hàng", State.kpi_shortage, State.kpi_shortage_hint, t.DANGER),
                kpi("Nguy cơ tồn dư", State.kpi_overstock, State.kpi_overstock_hint, t.WARNING),
                kpi("Đề xuất chờ duyệt", State.kpi_pending, "Tổng dự kiến " + State.pending_total_fmt, t.PRIMARY),
                columns=rx.breakpoints(initial="1", sm="2", lg="4"),
                gap="20px",
                width="100%",
                margin_bottom="20px",
            ),
            store_pulse_row(),
            setup_progress_card(),
            setup_wizard(),
            alert_banner(),
            pipeline(),
            insights.accuracy_dashboard_card(),
            rx.grid(
                forecast_mini_chart(),
                ai_recommendation(),
                grid_template_columns=rx.breakpoints(initial="1fr", lg="730fr 398fr"),
                gap="20px",
                width="100%",
                margin_bottom="20px",
            ),
            stockout.dashboard_stockout_card(),
            watchlist(),
            stockout.stockout_detail_dialog(show_chart_jump=False),
            spacing="0",
            width="100%",
        ),
        active_page="dashboard",
    )
