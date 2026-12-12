"""Trang Đề xuất mua hàng — Figma frame "06 · Đề xuất mua hàng"."""

import reflex as rx

from frontend import theme as t
from frontend.components import ui
from frontend.components.header import layout
from frontend.state import State

COLS = [("Mã phiếu", "15.5%"), ("Ngày tạo", "15.3%"), ("Nội dung đề xuất", "29%"), ("Tổng tiền dự kiến", "17.3%"), ("Trạng thái", "15.4%"), ("", "7.5%")]

FILTERS = [("ALL", "Tất cả"), ("CHO_DUYET", "Chờ duyệt"), ("DA_DUYET", "Đã duyệt"), ("DA_SUA", "Đã sửa"), ("TU_CHOI", "Từ chối")]


def filter_tab(value: str, label: str) -> rx.Component:
    active = State.proposal_filter == value
    return rx.box(
        rx.text(
            label + " (" + State.proposal_counts[value].to_string() + ")",
            font_size="13px",
            font_weight=rx.cond(active, "600", "500"),
            color=rx.cond(active, t.PRIMARY, t.MUTED),
            white_space="nowrap",
        ),
        padding="0 2px 14px 2px",
        border_bottom="3px solid",
        border_color=rx.cond(active, t.PRIMARY, "transparent"),
        margin_bottom="-1px",
        cursor="pointer",
        on_click=State.set_proposal_filter(value),
    )


def proposal_row(p: rx.Var) -> rx.Component:
    return rx.link(
        ui.table_row(
            ui.cell(p["code"], COLS[0][1], font_size="13px", font_weight="600", color=t.PRIMARY),
            ui.cell(p["created"], COLS[1][1], font_size="12px", color=t.TEXT),
            ui.cell(p["summary"], COLS[2][1], font_size="13px", padding_right="12px"),
            ui.cell(p["total_fmt"], COLS[3][1], font_size="13px", color=t.TEXT),
            ui.cell(ui.pill(p["status_label"], tone=p["tone"], border_radius="4px", font_size="11px"), COLS[4][1]),
            ui.cell(rx.icon("arrow-right", size=16, color=t.MUTED), COLS[5][1], display="flex", justify_content="flex-end"),
            height="50px",
            background=rx.cond(p["status"] == "CHO_DUYET", t.PRIMARY_TINT, "transparent"),
        ),
        href="/proposals/" + p["id"].to_string(),
        underline="none",
        color="inherit",
        display="block",
    )


def workflow_card() -> rx.Component:
    def stepx(num: str, text: str) -> rx.Component:
        return rx.hstack(
            rx.text(num, font_size="24px", font_weight="600", color="#B3CFEB"),
            rx.text(text, font_size="13px", font_weight="500", color="#FFFFFF"),
            align="center",
            gap="20px",
            spacing="0",
        )

    return rx.box(
        rx.text("Một quy trình rõ ràng. Mỗi quyết định đều có người chịu trách nhiệm.", font_size="18px", font_weight="600", color="#FFFFFF"),
        rx.grid(
            stepx("01", "AI phát hiện & đề xuất"),
            stepx("02", "Quản lý xem xét / điều chỉnh"),
            stepx("03", "Duyệt để tạo đơn mua hàng"),
            columns=rx.breakpoints(initial="1", md="3"),
            gap="20px",
            width="100%",
            margin_top="22px",
        ),
        background=t.NAVY,
        border_radius=t.RADIUS,
        padding="18px 22px 26px 22px",
        width="100%",
    )


MANUAL_COLS = "minmax(0, 1.8fr) minmax(0, 2fr) minmax(0, 0.9fr) 90px 30px"


def _manual_line(ln: rx.Var) -> rx.Component:
    idx = ln["idx"].to(int)
    return rx.grid(
        rx.select.root(
            rx.select.trigger(placeholder="Chọn nguyên liệu", width="100%"),
            rx.select.content(rx.foreach(State.ingredient_options, lambda o: rx.select.item(o["label"], value=o["value"]))),
            value=ln["ma_nguyen_lieu"],
            on_change=lambda v: State.set_manual_prop_field(idx, "ma_nguyen_lieu", v),
        ),
        rx.cond(
            ln["has_sup"].to(bool),
            rx.select.root(
                rx.select.trigger(placeholder="Chọn NCC", width="100%"),
                rx.select.content(
                    rx.foreach(
                        ln["sup_options"].to(list[dict[str, str]]),
                        lambda o: rx.select.item(o["label"], value=o["value"]),
                    )
                ),
                value=ln["ma_nha_cung_cap"],
                on_change=lambda v: State.set_manual_prop_field(idx, "ma_nha_cung_cap", v),
            ),
            rx.text("Chưa có báo giá NCC", font_size="12px", color=t.WARNING),
        ),
        rx.input(
            rx.input.slot(rx.text(ln["unit"], font_size="11px", color=t.SUBTLE), side="right"),
            value=ln["so_luong"],
            on_change=lambda v: State.set_manual_prop_field(idx, "so_luong", v),
            placeholder="SL",
            width="100%",
        ),
        rx.text(ln["subtotal_fmt"], font_size="12.5px", font_weight="600", color=t.INK, text_align="right"),
        rx.icon_button(rx.icon("x", size=14), variant="ghost", color=t.MUTED, on_click=State.remove_manual_prop_line(idx), aria_label="Xóa dòng", cursor="pointer"),
        grid_template_columns=MANUAL_COLS,
        gap="8px",
        width="100%",
        align_items="center",
    )


def manual_proposal_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Tạo phiếu đề xuất mua hàng thủ công"),
            rx.dialog.description(
                "Dùng khi quán muốn chủ động nhập thêm hàng (VD: chuẩn bị lễ, cuối tuần) dù tồn kho chưa xuống dưới mức cần đặt thêm. Phiếu tạo ra ở trạng thái Chờ duyệt.",
                font_size="13px",
                color=t.MUTED,
                margin_bottom="12px",
            ),
            rx.vstack(
                rx.hstack(
                    rx.text("Danh sách nguyên liệu cần đặt", font_size="14px", font_weight="600", color=t.INK),
                    rx.spacer(),
                    ui.text_link("+ Thêm dòng", on_click=State.add_manual_prop_line, font_size="13px"),
                    width="100%",
                    align="center",
                ),
                rx.grid(
                    rx.text("Nguyên liệu", font_size="11px", font_weight="600", color=t.SUBTLE),
                    rx.text("Nhà cung cấp & báo giá", font_size="11px", font_weight="600", color=t.SUBTLE),
                    rx.text("Số lượng", font_size="11px", font_weight="600", color=t.SUBTLE),
                    rx.text("Thành tiền", font_size="11px", font_weight="600", color=t.SUBTLE, text_align="right"),
                    rx.box(),
                    grid_template_columns=MANUAL_COLS,
                    gap="8px",
                    width="100%",
                ),
                rx.vstack(rx.foreach(State.manual_prop_rows, _manual_line), spacing="0", gap="8px", width="100%"),
                rx.vstack(
                    rx.text("Lý do / ghi chú đề xuất", font_size="13px", font_weight="500", color=t.INK),
                    rx.input(
                        value=State.manual_prop_note,
                        on_change=State.set_manual_prop_note,
                        placeholder="VD: Nhập dự phòng cho đợt khuyến mãi cuối tuần...",
                        width="100%",
                    ),
                    spacing="1",
                    width="100%",
                ),
                rx.hstack(
                    rx.text("Tổng tiền dự kiến:", font_size="13px", color=t.TEXT),
                    rx.spacer(),
                    rx.text(State.manual_prop_total_fmt, font_size="16px", font_weight="700", color=t.PRIMARY),
                    width="100%",
                    align="center",
                    padding="10px 12px",
                    background=t.PRIMARY_TINT,
                    border_radius=t.RADIUS_SM,
                ),
                spacing="3",
                width="100%",
            ),
            rx.hstack(
                rx.dialog.close(ui.secondary_button("Hủy", disabled=State.manual_prop_saving)),
                ui.primary_button(
                    rx.cond(State.manual_prop_saving, "Đang tạo…", "Tạo phiếu chờ duyệt"),
                    icon="file-plus",
                    on_click=State.save_manual_proposal,
                    disabled=State.manual_prop_saving,
                ),
                justify="end",
                gap="10px",
                margin_top="20px",
            ),
            max_width="720px",
        ),
        open=State.manual_prop_open,
        on_open_change=State.set_manual_prop_open,
    )


def proposals_page() -> rx.Component:
    return layout(
        rx.vstack(
            ui.page_title(
                "Đề xuất mua hàng",
                "Xem xét các đề xuất do AI tạo hoặc tự lập thủ công trước khi chuyển thành đơn mua hàng.",
                rx.hstack(
                    ui.secondary_button("+ Tạo phiếu thủ công", icon="file-plus", on_click=State.open_manual_proposal),
                    rx.cond(
                        State.can_run_agent,
                        ui.primary_button(
                            rx.cond(State.generating, "AI đang phân tích…", "+  Tạo đề xuất với AI"),
                            on_click=State.generate_ai_proposal,
                            disabled=State.generating,
                            width="200px",
                            justify_content="flex-start",
                            white_space="pre",
                        ),
                        rx.tooltip(
                            ui.secondary_button(
                                "+  Tạo đề xuất với AI",
                                disabled=True,
                                width="200px",
                                justify_content="flex-start",
                                white_space="pre",
                            ),
                            content="Chỉ tài khoản Quản lý cửa hàng được kích hoạt AI lập phiếu đề xuất.",
                        ),
                    ),
                    gap="10px",
                    wrap="wrap",
                ),
            ),
            rx.grid(
                ui.kpi_card("Chờ phê duyệt", State.kpi_pending, State.pending_total_fmt + " dự kiến", inline_hint=True),
                ui.kpi_card("Đã duyệt tháng này", ui.pad2(State.approved_this_month), "Đã được quản lý xác nhận", inline_hint=True),
                ui.kpi_card("Cần điều chỉnh", ui.pad2(State.proposal_counts["DA_SUA"].to(int)), "Chờ xem xét lại số lượng", inline_hint=True),
                columns=rx.breakpoints(initial="1", md="3"),
                gap="22px",
                width="100%",
                margin_bottom="20px",
            ),
            ui.card(
                rx.text("Tất cả đề xuất", font_size="16px", font_weight="600", color=t.INK),
                rx.hstack(
                    rx.hstack(*[filter_tab(v, label) for v, label in FILTERS], gap="40px", spacing="0", overflow_x="auto", align="end"),
                    rx.spacer(),
                    rx.input(
                        rx.input.slot(rx.icon("search", size=15, color=t.SUBTLE)),
                        placeholder="Tìm mã phiếu...",
                        value=State.proposal_search,
                        on_change=State.set_proposal_search,
                        width="200px",
                        height="40px",
                        margin_bottom="6px",
                    ),
                    width="100%",
                    align="end",
                    wrap="wrap",
                    gap="12px",
                    border_bottom=f"1px solid {t.BORDER}",
                    margin_top="6px",
                    margin_bottom="18px",
                ),
                rx.box(
                    rx.box(
                        ui.table_header(COLS, height="38px"),
                        rx.cond(
                            State.proposal_page_rows.length() > 0,
                            rx.foreach(State.proposal_page_rows, proposal_row),
                            ui.empty_state("Chưa có phiếu đề xuất phù hợp."),
                        ),
                        min_width="820px",
                    ),
                    overflow_x="auto",
                    width="100%",
                ),
                ui.pagination(State.proposal_page_label, State.proposal_page, State.proposal_total_pages, State.prev_proposal_page, State.next_proposal_page),
                padding="18px 20px 14px 20px",
                margin_bottom="20px",
            ),
            workflow_card(),
            manual_proposal_dialog(),
            spacing="0",
            width="100%",
        ),
        active_page="proposals",
    )
