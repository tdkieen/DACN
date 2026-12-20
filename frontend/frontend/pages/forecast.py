"""Trang Dự báo nhu cầu — Figma frame "03 · Dự báo nhu cầu"."""

import reflex as rx

from frontend import theme as t
from frontend.components import insights, stockout, ui
from frontend.components.header import layout
from frontend.state import State
from frontend.state_setup import SettingsState


def forecast_ingredient_select(width: str = "272px") -> rx.Component:
    """Ô chọn nguyên liệu hiển thị TÊN (dùng chung cho Dashboard và trang Dự báo)."""
    return rx.select.root(
        rx.select.trigger(placeholder="Chọn nguyên liệu", width=width, height="40px"),
        rx.select.content(
            rx.foreach(
                State.forecast_options,
                lambda opt: rx.select.item(opt["label"], value=opt["value"]),
            ),
        ),
        value=State.selected_forecast_id,
        on_change=State.set_selected_forecast,
        size="2",
    )


def filters() -> rx.Component:
    return ui.card(
        rx.hstack(
            rx.vstack(ui.field_label("NGUYÊN LIỆU"), forecast_ingredient_select(), spacing="0", gap="4px", align_items="start"),
            rx.vstack(
                ui.field_label("KỲ DỰ BÁO"),
                rx.box(
                    rx.text(State.forecast_period, font_size="14px", color=t.INK),
                    height="40px",
                    width="280px",
                    padding="0 14px",
                    display="flex",
                    align_items="center",
                    border=f"1px solid {t.BORDER_STRONG}",
                    border_radius=t.RADIUS_SM,
                    background=t.SURFACE,
                ),
                spacing="0",
                gap="4px",
                align_items="start",
            ),
            rx.spacer(),
            ui.pill("Cập nhật " + State.today_short, tone="primary", border_radius="4px", font_size="11px", align_self="center"),
            width="100%",
            align="end",
            gap="28px",
            wrap="wrap",
        ),
        padding="12px 20px",
        margin_bottom="20px",
    )


def chart_card() -> rx.Component:
    return ui.card(
        rx.hstack(
            rx.vstack(
                rx.text("Nhu cầu tiêu thụ dự kiến", font_size="16px", font_weight="600", color=t.INK),
                rx.text("Đơn vị: " + State.active_forecast_unit + "  ·  Mô hình " + State.forecast_method, font_size="12px", color=t.MUTED, white_space="pre"),
                spacing="0",
                gap="8px",
                align_items="start",
            ),
            rx.spacer(),
            ui.pill("Dự báo 7 ngày", tone="primary", border_radius="4px", font_size="11px"),
            width="100%",
            align="start",
        ),
        rx.cond(
            State.active_forecast_data.length() > 0,
            rx.recharts.area_chart(
                rx.recharts.cartesian_grid(vertical=False, stroke=t.BORDER),
                rx.recharts.x_axis(data_key="ngay", axis_line=False, tick_line=False, tick={"fontSize": 11, "fill": t.MUTED}),
                rx.recharts.y_axis(axis_line=False, tick_line=False, tick={"fontSize": 11, "fill": t.MUTED}, width=34),
                rx.recharts.graphing_tooltip(),
                rx.recharts.area(
                    rx.recharts.label_list(data_key="nhan", position="top", offset=10, fill=t.PRIMARY, custom_attrs={"fontSize": 11, "fontWeight": 600}),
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
                height=300,
                width="100%",
                margin={"top": 30, "right": 16, "left": 0, "bottom": 0},
            ),
            ui.empty_state("Chưa có dữ liệu dự báo cho nguyên liệu này.", "chart-line"),
        ),
        rx.cond(
            State.forecast_is_estimate,
            rx.text(
                rx.cond(
                    State.forecast_method == "Chưa có dữ liệu",
                    "Nguyên liệu mới chưa có lịch sử bán hàng và chưa gắn số ly ước lượng ở mục bên dưới.",
                    rx.cond(
                        State.forecast_mode == "KET_HOP",
                        "Đang kết hợp dữ liệu bán hàng thật gần đây với số ly ước lượng của quán.",
                        "Đang dự báo từ số ly ước lượng mỗi ngày (sẽ tự chuyển sang học máy khi đủ dữ liệu).",
                    ),
                ),
                font_size="12px",
                color=t.WARNING,
                margin_top="4px",
            ),
            rx.fragment(),
        ),
        padding="19px 22px",
        min_height="397px",
    )


def summary_card() -> rx.Component:
    s = State.active_forecast_stockout
    s_tone = s["tone"].to(str)
    s_date_color = rx.cond(
        s_tone == "danger",
        t.DANGER,
        rx.cond(s_tone == "warning", t.WARNING, t.PRIMARY),
    )
    return ui.card(
        rx.text("Tóm tắt dự báo", font_size="16px", font_weight="600", color=t.INK),
        ui.eyebrow("TỔNG NHU CẦU 7 NGÀY", margin_top="22px"),
        rx.text(State.forecast_total_fmt, font_size="36px", font_weight="600", color=t.INK, line_height="50px", margin_top="6px"),
        ui.divider(margin="14px 0 16px 0"),
        rx.vstack(
            ui.info_row("Trung bình mỗi ngày", State.forecast_avg_fmt),
            ui.info_row("Khoảng tin cậy", State.forecast_confidence, color=t.PRIMARY),
            ui.info_row("Ngày tiêu thụ cao nhất", State.forecast_peak_day),
            ui.info_row("Dự đoán hết ngày", s["ngay_het_fmt"].to(str), color=s_date_color),
            ui.info_row(
                "Chuẩn bị trước " + State.stockout_prep_days.to_string() + " ngày",
                s["ngay_chuan_bi_fmt"].to(str),
            ),
            spacing="0",
            gap="14px",
            width="100%",
        ),
        rx.vstack(
            rx.hstack(
                rx.text(State.forecast_note, font_size="13px", font_weight="600", color=t.PRIMARY, flex="1"),
                rx.cond(
                    s["id"].to(int) > 0,
                    ui.text_link(
                        "Lộ trình " + State.stockout_prep_days.to_string() + " ngày →",
                        on_click=State.open_stockout_detail(s["id"].to(int)),
                        font_size="12px",
                    ),
                    rx.fragment(),
                ),
                width="100%",
                align="center",
                gap="8px",
                wrap="wrap",
            ),
            rx.text(
                rx.cond(
                    s["summary_guide"].to(str) != "",
                    s["summary_guide"].to(str),
                    "Cân nhắc thời gian giao của nhà cung cấp khi đặt hàng.",
                ),
                font_size="12px",
                color=t.MUTED,
                line_height="17px",
            ),
            spacing="0",
            gap="8px",
            align_items="start",
            width="100%",
            margin_top="18px",
            padding="12px 13px",
            border_radius=t.RADIUS_SM,
            background=t.PRIMARY_SOFT,
        ),
        padding="19px 22px",
        min_height="397px",
    )


def step(value, label, highlight: bool = False) -> rx.Component:
    return rx.vstack(
        rx.text(value, font_size="24px", font_weight="600", color=t.PRIMARY if highlight else t.INK, line_height="35px", white_space="nowrap"),
        rx.text(label, font_size="12px", color=t.MUTED),
        spacing="0",
        gap="5px",
        align_items="start",
    )


def replenishment() -> rx.Component:
    r = State.replenishment
    return ui.card(
        rx.text("Từ dự báo đến lượng cần mua", font_size="16px", font_weight="600", color=t.INK),
        rx.grid(
            step(r["demand"], "Nhu cầu 7 ngày"),
            step(r["safety"], "Lượng dự phòng"),
            step(r["current"], "Tồn hiện tại"),
            step(r["incoming"], "Hàng đang về"),
            step(r["need"], "Đề xuất bổ sung", highlight=True),
            columns=rx.breakpoints(initial="2", md="5"),
            gap="20px",
            width="100%",
            margin_top="20px",
        ),
        background=t.PRIMARY_TINT,
        padding="18px 22px 26px 22px",
        margin_bottom="20px",
    )


def mode_card() -> rx.Component:
    """Cho biết dự báo đang dùng mô hình học máy hay số ly ước lượng (quán mới chưa đủ dữ liệu)."""
    return ui.card(
        rx.hstack(
            rx.vstack(
                rx.hstack(
                    rx.text("Chế độ dự báo", font_size="14px", font_weight="600", color=t.INK),
                    ui.info_tip("uoc_luong"),
                    ui.pill(State.forecast_mode_label, tone=State.forecast_mode_tone, border_radius="4px", font_size="11px"),
                    align="center",
                    gap="8px",
                ),
                rx.text(
                    "Dữ liệu bán hàng: " + State.forecast_data_progress,
                    font_size="12px",
                    color=t.MUTED,
                ),
                spacing="0",
                gap="6px",
                align_items="start",
            ),
            rx.spacer(),
            rx.box(
                rx.progress(value=State.forecast_data_pct, max=100, width="100%"),
                width=rx.breakpoints(initial="100%", md="280px"),
            ),
            width="100%",
            align="center",
            wrap="wrap",
            gap="14px",
        ),
        padding="14px 20px",
        margin_bottom="20px",
    )


def estimate_row(r) -> rx.Component:
    return rx.hstack(
        rx.text(r["ten_mon"], font_size="13px", color=t.INK, flex="1", min_width="0"),
        rx.input(
            value=r["so_ly"],
            on_change=lambda v: SettingsState.set_est_value(r["ma_mon"], v),
            placeholder="0",
            input_mode="decimal",
            width="110px",
            text_align="right",
        ),
        rx.text("ly/ngày", font_size="12px", color=t.MUTED, width="56px"),
        width="100%",
        align="center",
        padding_y="6px",
        border_bottom=f"1px solid {t.BORDER}",
    )


def estimate_card() -> rx.Component:
    S = SettingsState
    return ui.card(
        rx.hstack(
            rx.vstack(
                rx.text("Số ly ước lượng mỗi ngày", font_size="16px", font_weight="600", color=t.INK),
                rx.text(
                    "Quán mới chưa đủ dữ liệu bán hàng thì nhập số ly bạn đoán bán được mỗi ngày. "
                    "Hệ thống dùng số này để tính nguyên liệu cần mua cho tới khi đủ dữ liệu thật.",
                    font_size="12px",
                    color=t.MUTED,
                ),
                spacing="0",
                gap="6px",
                align_items="start",
                flex="1",
            ),
            rx.cond(S.est_source == "local", ui.pill("Chỉ lưu trên giao diện", tone="warning", border_radius="4px", font_size="11px"), rx.fragment()),
            width="100%",
            align="start",
            gap="12px",
        ),
        rx.cond(
            S.est_rows.length() > 0,
            rx.vstack(
                rx.foreach(S.est_rows, estimate_row),
                spacing="0",
                width="100%",
                margin_top="12px",
                max_height="320px",
                overflow_y="auto",
            ),
            ui.empty_state("Chưa có món nào trong thực đơn. Thêm món ở trang Thực đơn trước.", "coffee"),
        ),
        rx.hstack(
            rx.text("Tổng: " + S.est_total, font_size="13px", font_weight="600", color=t.INK),
            rx.spacer(),
            ui.primary_button(
                rx.cond(S.est_saving, "Đang lưu…", "Lưu số ly ước lượng"),
                on_click=S.save_estimates,
                disabled=S.est_saving,
            ),
            width="100%",
            align="center",
            margin_top="14px",
        ),
        padding="18px 22px",
        margin_bottom="20px",
    )


def forecast_page() -> rx.Component:
    return layout(
        rx.vstack(
            ui.page_title(
                "Dự báo nhu cầu & Ngày hết hàng",
                "Xem sản phẩm dự đoán hết vào ngày nào, hướng chuẩn bị trước 5 ngày và nhu cầu 7 ngày tiếp theo.",
                rx.hstack(
                    rx.cond(
                        State.can_manage_store,
                        ui.secondary_button(
                            rx.cond(State.forecast_training, "Đang huấn luyện…", "Cập nhật dự báo AI"),
                            icon="refresh-cw",
                            on_click=State.retrain_forecast,
                            disabled=State.forecast_training,
                        ),
                        rx.fragment(),
                    ),
                    ui.primary_button("Xuất báo cáo", icon="download", on_click=State.export_forecast),
                    gap="10px",
                    wrap="wrap",
                ),
            ),
            mode_card(),
            stockout.stockout_panel(),
            filters(),
            rx.grid(
                chart_card(),
                summary_card(),
                grid_template_columns=rx.breakpoints(initial="1fr", lg="782fr 346fr"),
                gap="20px",
                width="100%",
                margin_bottom="20px",
            ),
            replenishment(),
            insights.accuracy_section(),
            estimate_card(),
            ui.guardrail(
                "Dự báo hỗ trợ quyết định, không thay thế phê duyệt.",
                "AI sử dụng nhu cầu dự báo, tồn kho và báo giá để soạn đề xuất. Quản lý kiểm tra số lượng trước khi duyệt.",
                rx.link(ui.primary_button("Xem đề xuất mua hàng  →", white_space="pre"), href="/proposals"),
                background=t.SURFACE,
                border=f"1px solid {t.BORDER}",
            ),
            stockout.stockout_detail_dialog(show_chart_jump=True),
            spacing="0",
            width="100%",
        ),
        active_page="forecast",
    )
