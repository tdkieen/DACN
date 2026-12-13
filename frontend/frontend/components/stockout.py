"""Khối giao diện dùng chung: Dự đoán ngày hết hàng & Hướng chuẩn bị trước N ngày (mặc định 5 ngày)."""

import reflex as rx

from frontend import stockout as so
from frontend import theme as t
from frontend.components import ui
from frontend.state import State

STOCKOUT_COLS = [
    ("Sản phẩm / Nguyên liệu", "23%"),
    ("Tồn kho & Tốc độ dùng", "15%"),
    ("term:du_bao_het_hang", "16%"),
    ("term:moc_chuan_bi", "16%"),
    ("Hướng chuẩn bị & Thao tác", "30%"),
]

DASH_STOCKOUT_COLS = [
    ("Sản phẩm / Nguyên liệu", "24%"),
    ("Tồn hiện tại", "13%"),
    ("Dự đoán hết ngày", "18%"),
    ("Mốc chuẩn bị (-5 ngày)", "17%"),
    ("Hướng chuẩn bị", "28%"),
]

FILTER_OPTIONS = [
    ("ALL", "Tất cả sản phẩm"),
    ("ACTION", "Cần chuẩn bị ngay (trong mốc)"),
    ("KHAN_CAP", "Khẩn cấp / Đã hết"),
    ("CAN_CHUAN_BI", "Đang trong mốc chuẩn bị"),
    ("SAP_CHUAN_BI", "Sắp tới mốc chuẩn bị"),
    ("AN_TOAN", "An toàn"),
]


def _stat_tile(value, label, hint, color: str = t.INK) -> rx.Component:
    return rx.vstack(
        rx.text(label, font_size="12px", font_weight="500", color=t.MUTED),
        rx.text(value, font_size="24px", font_weight="700", color=color, line_height="30px"),
        rx.text(hint, font_size="11.5px", color=t.MUTED),
        spacing="0",
        gap="3px",
        align_items="start",
        padding="12px 16px",
        border=f"1px solid {t.BORDER}",
        border_radius=t.RADIUS_SM,
        background=t.SURFACE,
        width="100%",
    )


def _prep_day_button(days: int) -> rx.Component:
    active = State.stockout_prep_days == days
    return rx.box(
        rx.text(
            f"{days} ngày",
            font_size="12px",
            font_weight=rx.cond(active, "700", "500"),
            color=rx.cond(active, "#FFFFFF", t.TEXT),
            white_space="nowrap",
        ),
        on_click=State.set_stockout_prep_days(days),
        background=rx.cond(active, t.PRIMARY, t.SURFACE),
        border="1px solid",
        border_color=rx.cond(active, t.PRIMARY, t.BORDER_STRONG),
        border_radius="6px",
        padding="5px 10px",
        cursor="pointer",
        _hover={"border_color": t.PRIMARY},
    )


def _stockout_bar(r: rx.Var) -> rx.Component:
    return rx.box(
        rx.box(
            height="100%",
            width=r["bar_pct"].to(str),
            background=ui._tone_style(r["tone"].to(str))[1],
            border_radius="999px",
        ),
        height="5px",
        width="100%",
        max_width="115px",
        background=t.NEUTRAL_SOFT,
        border_radius="999px",
        margin_top="5px",
    )


def _propose_btn(r: rx.Var) -> rx.Component:
    rid = r["id"].to(int)
    busy = State.creating_proposal_id == rid
    return rx.button(
        rx.cond(busy, rx.spinner(size="1"), rx.icon("file-plus-2", size=13)),
        rx.text(rx.cond(busy, "Đang lập...", "Lập đề xuất")),
        on_click=State.create_proposal_from_stockout(rid),
        disabled=State.creating_proposal_id > 0,
        background=t.PRIMARY,
        color="#FFFFFF",
        height="30px",
        padding="0 10px",
        border_radius="6px",
        font_size="12px",
        font_weight="600",
        cursor="pointer",
        white_space="nowrap",
        _hover={"background": t.PRIMARY_HOVER},
    )


def _stockout_row(r: rx.Var) -> rx.Component:
    r_tone = r["tone"].to(str)
    r_id = r["id"].to(int)
    date_color = rx.cond(
        r_tone == "danger",
        t.DANGER,
        rx.cond(r_tone == "warning", t.WARNING, t.INK),
    )
    return ui.table_row(
        ui.cell(
            rx.vstack(
                rx.text(r["ten"].to(str), font_size="13.5px", font_weight="600", color=t.INK),
                rx.text(r["meta_line"].to(str), font_size="11.5px", color=t.MUTED),
                rx.cond(
                    r["has_affected"].to(bool),
                    rx.text(r["affected_label"].to(str), font_size="11px", color=t.PRIMARY),
                    rx.fragment(),
                ),
                spacing="0",
                gap="2px",
                align_items="start",
            ),
            STOCKOUT_COLS[0][1],
            padding_right="12px",
        ),
        ui.cell(
            rx.vstack(
                rx.hstack(
                    rx.text(r["ton_fmt"].to(str), font_size="13.5px", font_weight="600", color=t.INK),
                    rx.cond(
                        r["has_incoming"].to(bool),
                        ui.pill(r["incoming_badge"].to(str), tone="info", border_radius="4px", font_size="10.5px", height="20px", padding="0 6px"),
                        rx.fragment(),
                    ),
                    align="center",
                    gap="6px",
                    spacing="0",
                    wrap="wrap",
                ),
                _stockout_bar(r),
                rx.text(r["demand_7d_line"].to(str), font_size="11px", color=t.MUTED, margin_top="3px"),
                spacing="0",
                align_items="start",
                width="100%",
                padding_right="10px",
            ),
            STOCKOUT_COLS[1][1],
        ),
        ui.cell(
            rx.vstack(
                rx.text(r["ngay_het_fmt"].to(str), font_size="14px", font_weight="700", color=date_color),
                rx.text(r["con_lai_fmt"].to(str), font_size="12px", font_weight="500", color=date_color),
                rx.cond(
                    r["ton_rieng_note"].to(str) != "",
                    rx.text(r["ton_rieng_note"].to(str), font_size="10.5px", color=t.INFO),
                    rx.fragment(),
                ),
                spacing="0",
                gap="2px",
                align_items="start",
                padding_right="10px",
            ),
            STOCKOUT_COLS[2][1],
        ),
        ui.cell(
            rx.vstack(
                rx.text(r["ngay_chuan_bi_fmt"].to(str), font_size="13.5px", font_weight="600", color=t.INK),
                rx.text(r["moc_chuan_bi_sub"].to(str), font_size="11px", color=t.MUTED),
                ui.pill(r["status_label"].to(str), tone=r_tone, border_radius="4px", font_size="10.5px", height="22px", margin_top="3px"),
                spacing="0",
                gap="2px",
                align_items="start",
                padding_right="10px",
            ),
            STOCKOUT_COLS[3][1],
        ),
        ui.cell(
            rx.vstack(
                rx.text(r["summary_guide"].to(str), font_size="12px", color=t.TEXT, line_height="17px"),
                rx.hstack(
                    rx.button(
                        rx.icon("calendar-clock", size=13),
                        rx.text("Xem lộ trình " + State.stockout_prep_days.to_string() + " ngày"),
                        on_click=State.open_stockout_detail(r_id),
                        background=t.SURFACE,
                        color=t.PRIMARY,
                        border=f"1px solid {t.BORDER_STRONG}",
                        height="30px",
                        padding="0 10px",
                        border_radius="6px",
                        font_size="12px",
                        font_weight="600",
                        cursor="pointer",
                        white_space="nowrap",
                        _hover={"background": t.PRIMARY_SOFT, "border_color": t.PRIMARY},
                    ),
                    rx.cond(
                        r["can_create_proposal"].to(bool),
                        _propose_btn(r),
                        rx.cond(
                            r["show_add_quote"].to(bool),
                            ui.text_link("Thêm báo giá →", href="/suppliers", font_size="12px", color=t.WARNING),
                            rx.fragment(),
                        ),
                    ),
                    align="center",
                    gap="8px",
                    spacing="0",
                    wrap="wrap",
                    margin_top="6px",
                ),
                spacing="0",
                align_items="start",
                width="100%",
            ),
            STOCKOUT_COLS[4][1],
        ),
        height="auto",
        padding_y="12px",
        align="start",
    )


def _plan_wrapper(content: rx.Component, empty: rx.Component, has_rows: rx.Var) -> rx.Component:
    return rx.match(
        State.stockout_status,
        ("loading", ui.loading_state("Đang mô phỏng ngày hết hàng và lập hướng chuẩn bị trước 5 ngày...")),
        ("idle", ui.loading_state("Đang mô phỏng ngày hết hàng và lập hướng chuẩn bị trước 5 ngày...")),
        (
            "error",
            ui.error_state(
                "Chưa tải được lịch dự đoán hết hàng",
                State.stockout_error,
                State.load_stockout_plan,
                ui.secondary_button("Xem dữ liệu mẫu", icon="eye", on_click=State.use_stockout_mock),
            ),
        ),
        rx.cond(has_rows, content, empty),
    )


def stockout_panel() -> rx.Component:
    """Khối đầy đủ: Dự đoán sản phẩm hết vào ngày nào & hướng chuẩn bị trước N ngày (mặc định 5 ngày)."""
    table = rx.box(
        rx.box(
            ui.table_header_terms(STOCKOUT_COLS),
            rx.foreach(State.filtered_stockout_rows, _stockout_row),
            min_width="980px",
        ),
        overflow_x="auto",
        width="100%",
    )
    empty = ui.empty_state("Không có sản phẩm nào phù hợp với bộ lọc hiện tại.", "calendar-check")

    return ui.card(
        # Tiêu đề & chọn số ngày chuẩn bị trước (mặc định 5 ngày)
        rx.hstack(
            rx.vstack(
                rx.hstack(
                    rx.icon("calendar-clock", size=18, color=t.PRIMARY),
                    rx.text(
                        "Dự đoán ngày hết hàng & Hướng chuẩn bị trước " + State.stockout_prep_days.to_string() + " ngày",
                        font_size="17px",
                        font_weight="700",
                        color=t.INK,
                    ),
                    ui.info_tip("du_bao_het_hang"),
                    align="center",
                    gap="8px",
                    spacing="0",
                    wrap="wrap",
                ),
                rx.text(
                    "Mô phỏng tiêu thụ từng ngày theo dự báo AI và hàng đang giao để xác định chính xác ngày cạn kho, "
                    "mốc chuẩn bị trước 5 ngày và hạn chót gửi đơn nhà cung cấp.",
                    font_size="12.5px",
                    color=t.MUTED,
                ),
                spacing="0",
                gap="5px",
                align_items="start",
                flex="1",
                min_width="260px",
            ),
            rx.hstack(
                rx.text("Chuẩn bị trước:", font_size="12px", font_weight="600", color=t.MUTED, white_space="nowrap"),
                *[_prep_day_button(d) for d in so.PREP_DAY_OPTIONS],
                ui.secondary_button(
                    "Xuất lịch CSV",
                    icon="download",
                    on_click=State.export_stockout_plan,
                    height="32px",
                    font_size="12px",
                    padding="0 12px",
                ),
                align="center",
                gap="6px",
                spacing="0",
                wrap="wrap",
            ),
            width="100%",
            align="start",
            justify="between",
            gap="14px",
            wrap="wrap",
            margin_bottom="16px",
        ),
        # 4 thẻ KPI tổng hợp
        rx.grid(
            _stat_tile(
                State.stockout_urgent_count.to_string(),
                "Khẩn cấp / Đã hết",
                "Còn ≤ thời gian giao hoặc ≤ 2 ngày",
                t.DANGER,
            ),
            _stat_tile(
                State.stockout_prep_window_count.to_string(),
                "Cần chuẩn bị ngay",
                "Đang trong cửa sổ trước " + State.stockout_prep_days.to_string() + " ngày",
                t.WARNING,
            ),
            _stat_tile(
                State.stockout_upcoming_count.to_string(),
                "Sắp tới mốc chuẩn bị",
                "Chuẩn bị bước vào mốc trong 5 ngày tới",
                t.INFO,
            ),
            _stat_tile(
                State.stockout_budget_fmt,
                "Ngân sách chuẩn bị dự kiến",
                State.stockout_action_count.to_string() + " sản phẩm cần hành động trong mốc",
                t.PRIMARY,
            ),
            columns=rx.breakpoints(initial="1", sm="2", lg="4"),
            gap="12px",
            width="100%",
            margin_bottom="16px",
        ),
        # Thanh tìm kiếm & lọc trạng thái
        rx.hstack(
            rx.input(
                rx.input.slot(rx.icon("search", size=15, color=t.SUBTLE)),
                placeholder="Tìm nguyên liệu, danh mục, món bị ảnh hưởng hoặc NCC...",
                value=State.stockout_search,
                on_change=State.set_stockout_search,
                width=["100%", "340px"],
                height="38px",
                size="2",
            ),
            rx.select.root(
                rx.select.trigger(width="240px", height="38px"),
                rx.select.content(*[rx.select.item(lbl, value=val) for val, lbl in FILTER_OPTIONS]),
                value=State.stockout_filter,
                on_change=State.set_stockout_filter,
                size="2",
            ),
            rx.spacer(),
            rx.cond(
                State.stockout_source != "",
                ui.pill(State.stockout_source_label, tone=State.stockout_source_tone, border_radius="4px", font_size="11px"),
                rx.fragment(),
            ),
            ui.pill(State.filtered_stockout_rows.length().to_string() + " sản phẩm", tone="neutral", border_radius="4px", font_size="11.5px"),
            width="100%",
            align="center",
            gap="12px",
            wrap="wrap",
            margin_bottom="16px",
        ),
        # Bảng chính
        _plan_wrapper(table, empty, State.filtered_stockout_rows.length() > 0),
        # Ghi chú công thức
        rx.hstack(
            rx.icon("info", size=14, color=t.PRIMARY, flex_shrink="0", margin_top="2px"),
            rx.text(
                "Ngày dự đoán hết được mô phỏng theo từng ngày dựa trên mô hình dự báo nhu cầu AI (có tính mùa vụ cuối tuần) "
                "và các đơn hàng đang giao đúng hạn. Bấm “Xem lộ trình "
                + State.stockout_prep_days.to_string()
                + " ngày” ở từng dòng để xem chi tiết biểu đồ tồn kho giảm dần và từng mốc việc cần làm.",
                font_size="12px",
                color=t.TEXT,
            ),
            align="start",
            gap="8px",
            spacing="0",
            margin_top="16px",
            padding="10px 12px",
            border_radius=t.RADIUS_SM,
            background=t.PRIMARY_TINT,
            width="100%",
        ),
        padding="19px 22px",
        margin_bottom="20px",
    )


def _timeline_step(s: rx.Var) -> rx.Component:
    s_tone = s["tone"].to(str)
    s_urgent = s["urgent"].to(bool)
    return rx.hstack(
        rx.vstack(
            rx.center(
                rx.text(
                    s["num"].to(str),
                    font_size="12px",
                    font_weight="700",
                    color=rx.cond(s_urgent, "#FFFFFF", t.PRIMARY),
                ),
                width="28px",
                height="28px",
                border_radius="999px",
                background=rx.cond(s_urgent, ui._tone_style(s_tone)[1], t.PRIMARY_SOFT),
                flex_shrink="0",
            ),
            rx.box(width="2px", flex="1", min_height="16px", background=t.BORDER),
            spacing="0",
            align="center",
            align_self="stretch",
        ),
        rx.vstack(
            rx.hstack(
                rx.text(s["nhan_moc"].to(str), font_size="11.5px", font_weight="700", color=t.PRIMARY),
                ui.pill(s["status_label"].to(str), tone=s_tone, border_radius="4px", font_size="10.5px", height="21px"),
                align="center",
                gap="8px",
                spacing="0",
                wrap="wrap",
            ),
            rx.text(s["tieu_de"].to(str), font_size="13.5px", font_weight="600", color=t.INK),
            rx.text(s["chi_tiet"].to(str), font_size="12.5px", color=t.TEXT, line_height="18px"),
            spacing="0",
            gap="4px",
            align_items="start",
            padding_bottom="14px",
            width="100%",
            min_width="0",
        ),
        align="start",
        gap="12px",
        spacing="0",
        width="100%",
    )


def _metric_box(eyebrow_txt, value, sub, accent: str | rx.Var = t.INK) -> rx.Component:
    return rx.vstack(
        ui.eyebrow(eyebrow_txt, font_size="10px"),
        rx.text(value, font_size="15px", font_weight="700", color=accent, line_height="20px"),
        rx.text(sub, font_size="11.5px", color=t.MUTED, line_height="16px"),
        spacing="0",
        gap="4px",
        align_items="start",
        padding="10px 12px",
        border=f"1px solid {t.BORDER}",
        border_radius=t.RADIUS_SM,
        background=t.SURFACE_MUTED,
        width="100%",
    )


def stockout_detail_dialog(show_chart_jump: bool = False) -> rx.Component:
    """Hộp thoại chi tiết lộ trình chuẩn bị trước 5 ngày + biểu đồ tồn kho giảm dần theo ngày."""
    d = State.stockout_detail
    d_id = d["id"].to(int)
    d_tone = d["tone"].to(str)
    date_accent = rx.cond(
        d_tone == "danger",
        t.DANGER,
        rx.cond(d_tone == "warning", t.WARNING, t.PRIMARY),
    )
    busy = State.creating_proposal_id == d_id

    return rx.dialog.root(
        rx.dialog.content(
            rx.hstack(
                rx.vstack(
                    rx.hstack(
                        rx.text(d["ten"].to(str), font_size="18px", font_weight="700", color=t.INK),
                        ui.pill(d["status_label"].to(str), tone=d_tone, border_radius="4px", font_size="11px"),
                        align="center",
                        gap="8px",
                        spacing="0",
                        wrap="wrap",
                    ),
                    rx.text(
                        d["danh_muc"].to(str)
                        + " · Tồn hiện tại "
                        + d["ton_fmt"].to(str)
                        + " · Dùng TB "
                        + d["avg_fmt"].to(str)
                        + " · Mô hình "
                        + d["model"].to(str),
                        font_size="12px",
                        color=t.MUTED,
                    ),
                    spacing="0",
                    gap="4px",
                    align_items="start",
                ),
                width="100%",
                margin_bottom="14px",
            ),
            # 4 ô mốc thời gian trọng yếu
            rx.grid(
                _metric_box("DỰ ĐOÁN HẾT VÀO NGÀY", d["ngay_het_thu"].to(str), d["con_lai_fmt"].to(str), date_accent),
                _metric_box(
                    "MỐC CHUẨN BỊ (TRƯỚC " + State.stockout_prep_days.to_string() + " NGÀY)",
                    d["ngay_chuan_bi_fmt"].to(str),
                    d["moc_chuan_bi_sub"].to(str),
                    t.INK,
                ),
                _metric_box("HẠN CHÓT GỬI ĐƠN NCC", d["han_chot_fmt"].to(str), "Thời gian giao: " + d["lead_fmt"].to(str), t.INK),
                _metric_box("ĐỀ XUẤT CHUẨN BỊ NHẬP", d["qty_fmt"].to(str), d["cost_fmt"].to(str) + " · " + d["ncc_name"].to(str), t.PRIMARY),
                columns=rx.breakpoints(initial="1", sm="2"),
                gap="10px",
                width="100%",
                margin_bottom="14px",
            ),
            # Cảnh báo liên quan (món bị ảnh hưởng, đơn đang giao, FEFO)
            rx.vstack(
                rx.cond(
                    d["has_affected"].to(bool),
                    rx.hstack(
                        rx.icon("coffee", size=14, color=t.PRIMARY, flex_shrink="0"),
                        rx.text(d["affected_label"].to(str), font_size="12px", color=t.INK),
                        align="center",
                        gap="8px",
                        padding="8px 10px",
                        background=t.PRIMARY_TINT,
                        border=f"1px solid {t.BORDER_STRONG}",
                        border_radius=t.RADIUS_SM,
                        width="100%",
                    ),
                    rx.fragment(),
                ),
                rx.cond(
                    d["has_order_warning"].to(bool),
                    rx.hstack(
                        rx.icon("truck", size=14, color=t.INFO, flex_shrink="0"),
                        rx.text(d["order_warning"].to(str), font_size="12px", color=t.INFO),
                        align="center",
                        gap="8px",
                        padding="8px 10px",
                        background=t.INFO_SOFT,
                        border=f"1px solid {t.INFO_BORDER}",
                        border_radius=t.RADIUS_SM,
                        width="100%",
                    ),
                    rx.fragment(),
                ),
                rx.cond(
                    d["has_fefo"].to(bool),
                    rx.hstack(
                        rx.icon("clock-alert", size=14, color=t.WARNING, flex_shrink="0"),
                        rx.text(d["fefo_warning"].to(str), font_size="12px", color=t.WARNING),
                        align="center",
                        gap="8px",
                        padding="8px 10px",
                        background=t.WARNING_SOFT,
                        border=f"1px solid {t.WARNING_BORDER}",
                        border_radius=t.RADIUS_SM,
                        width="100%",
                    ),
                    rx.fragment(),
                ),
                spacing="0",
                gap="8px",
                width="100%",
                margin_bottom="14px",
            ),
            # Biểu đồ tồn kho giảm dần theo ngày
            rx.cond(
                d["has_chart"].to(bool),
                rx.box(
                    rx.hstack(
                        rx.text("Diễn biến tồn kho dự kiến theo ngày", font_size="13.5px", font_weight="600", color=t.INK),
                        rx.spacer(),
                        rx.text("Đơn vị: " + d["unit"].to(str) + " · Mức cần đặt thêm: " + d["rop_fmt"].to(str), font_size="11.5px", color=t.MUTED),
                        width="100%",
                        align="center",
                        margin_bottom="6px",
                    ),
                    rx.recharts.area_chart(
                        rx.recharts.cartesian_grid(vertical=False, stroke=t.BORDER),
                        rx.recharts.x_axis(data_key="ngay", axis_line=False, tick_line=False, tick={"fontSize": 11, "fill": t.MUTED}),
                        rx.recharts.y_axis(axis_line=False, tick_line=False, tick={"fontSize": 11, "fill": t.MUTED}, width=40),
                        rx.recharts.graphing_tooltip(),
                        rx.recharts.area(
                            data_key="ton",
                            name="Tồn dự kiến cuối ngày",
                            stroke=t.PRIMARY,
                            stroke_width=2,
                            fill="#DCE8F5",
                            fill_opacity=0.8,
                            dot={"r": 3, "fill": t.PRIMARY},
                            type_="linear",
                        ),
                        rx.recharts.area(
                            data_key="rop",
                            name="Mức cần đặt thêm (ROP)",
                            stroke=t.DANGER,
                            stroke_dasharray="4 4",
                            stroke_width=1.5,
                            fill="transparent",
                            fill_opacity=0,
                            dot=False,
                            type_="linear",
                        ),
                        data=State.stockout_detail_chart,
                        height=180,
                        width="100%",
                        margin={"top": 8, "right": 12, "left": 0, "bottom": 0},
                    ),
                    padding="12px 14px",
                    border=f"1px solid {t.BORDER}",
                    border_radius=t.RADIUS_SM,
                    background=t.SURFACE,
                    margin_bottom="16px",
                    width="100%",
                ),
                rx.fragment(),
            ),
            # Lộ trình hướng chuẩn bị trước N ngày
            rx.text(
                "Hướng chuẩn bị chi tiết trước " + State.stockout_prep_days.to_string() + " ngày",
                font_size="14px",
                font_weight="700",
                color=t.INK,
                margin_bottom="12px",
            ),
            rx.vstack(
                rx.foreach(State.stockout_detail_steps, _timeline_step),
                spacing="0",
                width="100%",
            ),
            # Thanh nút cuối hộp thoại
            rx.hstack(
                rx.dialog.close(ui.secondary_button("Đóng")),
                rx.spacer(),
                ui.secondary_button(
                    "Xem biểu đồ 7 ngày",
                    icon="chart-line",
                    on_click=State.jump_to_forecast_chart(d_id),
                )
                if show_chart_jump
                else rx.fragment(),
                rx.cond(
                    d["can_create_proposal"].to(bool),
                    ui.primary_button(
                        rx.cond(busy, "Đang tạo phiếu...", "Tạo phiếu đề xuất (" + d["qty_fmt"].to(str) + ")"),
                        icon="file-plus-2",
                        on_click=State.create_proposal_from_stockout(d_id),
                        disabled=State.creating_proposal_id > 0,
                    ),
                    rx.fragment(),
                ),
                width="100%",
                align="center",
                gap="10px",
                margin_top="14px",
                wrap="wrap",
            ),
            max_width="760px",
            max_height="90vh",
            overflow_y="auto",
        ),
        open=State.stockout_detail_id > 0,
        on_open_change=State.close_stockout_detail,
    )


def _dash_stockout_row(r: rx.Var) -> rx.Component:
    r_tone = r["tone"].to(str)
    r_id = r["id"].to(int)
    date_color = rx.cond(
        r_tone == "danger",
        t.DANGER,
        rx.cond(r_tone == "warning", t.WARNING, t.INK),
    )
    return ui.table_row(
        ui.cell(
            rx.vstack(
                rx.text(r["ten"].to(str), font_size="12.5px", font_weight="600", color=t.INK),
                rx.text(r["avg_line"].to(str), font_size="11px", color=t.MUTED),
                spacing="0",
                gap="2px",
                align_items="start",
            ),
            DASH_STOCKOUT_COLS[0][1],
            padding_right="10px",
        ),
        ui.cell(r["ton_fmt"].to(str), DASH_STOCKOUT_COLS[1][1], font_size="12.5px", font_weight="600", color=t.TEXT),
        ui.cell(
            rx.vstack(
                rx.text(r["ngay_het_fmt"].to(str), font_size="12.5px", font_weight="700", color=date_color),
                rx.text(r["con_lai_fmt"].to(str), font_size="11px", color=date_color),
                spacing="0",
                gap="1px",
                align_items="start",
            ),
            DASH_STOCKOUT_COLS[2][1],
        ),
        ui.cell(
            rx.vstack(
                rx.text(r["ngay_chuan_bi_fmt"].to(str), font_size="12px", font_weight="600", color=t.INK),
                ui.pill(r["status_label"].to(str), tone=r_tone, border_radius="4px", font_size="10.5px", height="21px"),
                spacing="0",
                gap="3px",
                align_items="start",
            ),
            DASH_STOCKOUT_COLS[3][1],
        ),
        ui.cell(
            rx.hstack(
                rx.text(r["summary_guide"].to(str), font_size="11.5px", color=t.TEXT, flex="1", line_height="16px"),
                ui.text_link("Lộ trình →", on_click=State.open_stockout_detail(r_id), font_size="11.5px"),
                align="center",
                gap="8px",
                width="100%",
            ),
            DASH_STOCKOUT_COLS[4][1],
        ),
        height="auto",
        padding_y="10px",
    )


def dashboard_stockout_card() -> rx.Component:
    """Thẻ tóm tắt trên trang Tổng quan: 5 sản phẩm dự đoán hết sớm nhất & mốc chuẩn bị trước 5 ngày."""
    return ui.card(
        rx.hstack(
            rx.hstack(
                rx.icon("calendar-clock", size=17, color=t.PRIMARY),
                rx.text(
                    "Sản phẩm dự đoán hết sớm & Chuẩn bị trước " + State.stockout_prep_days.to_string() + " ngày",
                    font_size="16px",
                    font_weight="600",
                    color=t.INK,
                ),
                rx.cond(
                    State.stockout_action_count > 0,
                    ui.pill(
                        State.stockout_action_count.to_string() + " cần chuẩn bị ngay",
                        tone="warning",
                        border_radius="4px",
                        font_size="11px",
                    ),
                    ui.pill("Chưa có hàng cạn trong 5 ngày", tone="success", border_radius="4px", font_size="11px"),
                ),
                align="center",
                gap="10px",
                spacing="0",
                wrap="wrap",
            ),
            rx.spacer(),
            ui.text_link("Xem đầy đủ kế hoạch 5 ngày  →", href="/forecast", font_size="12px", white_space="pre"),
            width="100%",
            align="center",
            gap="10px",
            wrap="wrap",
            margin_bottom="14px",
        ),
        rx.cond(
            State.dashboard_stockout_rows.length() > 0,
            rx.box(
                rx.box(
                    ui.table_header(DASH_STOCKOUT_COLS, height="37px"),
                    rx.foreach(State.dashboard_stockout_rows, _dash_stockout_row),
                    min_width="760px",
                ),
                overflow_x="auto",
                width="100%",
            ),
            ui.empty_state("Đang tính lịch dự đoán hết hàng cho các sản phẩm...", "calendar-clock"),
        ),
        padding="17px 20px 10px 20px",
        margin_bottom="20px",
    )
