"""Trang Chi tiết đề xuất — Figma frame "07 · Chi tiết đề xuất"."""

import reflex as rx

from frontend import theme as t
from frontend.components import ui
from frontend.components.header import layout
from frontend.state import State

LINE_COLS = [("Nguyên liệu / Nhà cung cấp", "47%"), ("Số lượng", "16%"), ("Đơn giá", "18%"), ("Thành tiền", "19%")]

P = State.current_proposal


def _step(label_done, label_todo, done, current) -> rx.Component:
    """Một bước của vòng đời: xanh khi xong, đậm khi đang ở bước này, xám khi chưa tới."""
    todo_color = rx.cond(current, t.INK, t.MUTED) if isinstance(current, rx.Var) else (t.INK if current else t.MUTED)
    return rx.text(
        rx.cond(done, label_done, label_todo),
        font_size="13px",
        font_weight="600",
        color=rx.cond(done, t.PRIMARY, todo_color),
        white_space="pre",
    )


def workflow_status() -> rx.Component:
    """Vòng đời phiếu: AI lập phiếu -> Quản lý thẩm định -> Tạo đơn mua -> Nhận hàng nhập kho."""
    decided = (P["status"] == "DA_DUYET") | (P["status"] == "TU_CHOI")
    approved = P["status"] == "DA_DUYET"
    arrow = rx.text("→", color=t.SUBTLE)
    return ui.card(
        rx.hstack(
            rx.text("✓  AI đã phân tích", font_size="13px", font_weight="600", color=t.PRIMARY, white_space="pre"),
            arrow,
            _step(
                rx.cond(P["status"] == "TU_CHOI", "✕  Quản lý đã từ chối", "✓  Quản lý đã thẩm định"),
                rx.cond(P["status"] == "DA_SUA", "02  Đã sửa · chờ duyệt lại", "02  Quản lý thẩm định"),
                decided,
                ~decided,
            ),
            arrow,
            _step("✓  Đã tạo " + State.current_orders.length().to_string() + " đơn mua", "03  Tạo đơn mua hàng", approved, False),
            arrow,
            rx.link(
                rx.text("04  Nhận hàng & nhập kho", font_size="13px", font_weight="500", color=rx.cond(approved, t.PRIMARY, t.MUTED), white_space="pre"),
                href="/orders",
                underline="none",
                pointer_events=rx.cond(approved, "auto", "none"),
            ),
            width="100%",
            justify="between",
            align="center",
            wrap="wrap",
            gap="12px",
        ),
        padding="15px 20px",
        margin_bottom="20px",
    )


def ai_explanation() -> rx.Component:
    return ui.card(
        ui.eyebrow_pill("GIẢI TRÌNH CỦA AI"),
        rx.text("Bổ sung " + P["summary"].to(str) + " cho 7 ngày tới", font_size="18px", font_weight="600", color=t.INK, margin_top="14px"),
        rx.text(P["reason"], font_size="13px", color=t.TEXT, margin_top="10px", line_height="17px"),
        rx.vstack(
            rx.foreach(State.current_reasons, lambda r: rx.text("• " + r, font_size="13px", color=t.TEXT, line_height="17px")),
            spacing="0",
            gap="6px",
            align_items="start",
            margin_top="14px",
        ),
        background=t.PRIMARY_TINT,
        padding="17px 20px 20px 20px",
        min_height="207px",
    )


def line_row(l: rx.Var) -> rx.Component:
    return ui.table_row(
        ui.cell(
            rx.vstack(
                rx.text(l["ten"], font_size="14px", font_weight="600", color=t.INK),
                rx.text(l["ncc"], font_size="12px", color=t.MUTED),
                spacing="0",
                gap="6px",
                align_items="start",
            ),
            LINE_COLS[0][1],
            padding_right="12px",
        ),
        ui.cell(l["so_luong"], LINE_COLS[1][1]),
        ui.cell(l["don_gia"], LINE_COLS[2][1]),
        ui.cell(l["thanh_tien"], LINE_COLS[3][1], font_weight="600"),
        height="71px",
        padding_x="0",
        _hover={},
    )


def edit_row(l: rx.Var) -> rx.Component:
    """Dòng ở chế độ sửa: cho đổi cả số lượng lẫn nhà cung cấp, đơn giá và thành tiền tính lại ngay."""
    return ui.table_row(
        ui.cell(
            rx.vstack(
                rx.text(l["ten"], font_size="14px", font_weight="600", color=t.INK),
                rx.select.root(
                    rx.select.trigger(width="100%", height="30px"),
                    rx.select.content(
                        rx.foreach(
                            l["sup_options"].to(list[dict[str, str]]),
                            lambda o: rx.select.item(o["label"], value=o["value"]),
                        )
                    ),
                    value=l["sup_id"],
                    on_change=lambda v: State.set_edit_sup(l["key"], v),
                    size="1",
                ),
                rx.cond(l["changed"], rx.text("Gốc: " + l["so_luong"].to(str) + " · " + l["ncc"].to(str), font_size="11px", color=t.WARNING), rx.fragment()),
                spacing="0",
                gap="4px",
                align_items="start",
                width="100%",
            ),
            LINE_COLS[0][1],
            padding_right="12px",
        ),
        ui.cell(
            rx.hstack(
                rx.input(
                    value=l["input"],
                    on_change=lambda v: State.set_edit_qty(l["key"], v),
                    type="text",
                    input_mode="decimal",
                    width="78px",
                    height="34px",
                    aria_label="Số lượng mới",
                    color_scheme=rx.cond(l["valid"], "blue", "red"),
                    border_color=rx.cond(l["valid"], rx.cond(l["changed"], t.WARNING, t.BORDER_STRONG), t.DANGER),
                ),
                rx.text(l["unit"], font_size="12px", color=t.MUTED),
                align="center",
                gap="6px",
                spacing="0",
            ),
            LINE_COLS[1][1],
        ),
        ui.cell(l["eff_price_fmt"], LINE_COLS[2][1], color=rx.cond(l["sup_changed"], t.WARNING, t.INK)),
        ui.cell(l["new_total_fmt"], LINE_COLS[3][1], font_weight="600", color=rx.cond(l["changed"], t.WARNING, t.INK)),
        height="88px",
        padding_x="0",
        _hover={},
        background=rx.cond(l["changed"], t.WARNING_SOFT, "transparent"),
    )


def line_items() -> rx.Component:
    return ui.card(
        rx.hstack(
            rx.text("Chi tiết nguyên liệu", font_size="16px", font_weight="600", color=t.INK),
            rx.cond(State.edit_mode, ui.pill("Đang chỉnh sửa", tone="warning", border_radius="4px", font_size="11px"), rx.fragment()),
            rx.spacer(),
            rx.cond(
                State.current_is_pending & State.can_approve,
                rx.cond(
                    State.edit_mode,
                    ui.text_link("Hủy chỉnh sửa", on_click=State.cancel_edit, font_size="12px", color=t.MUTED),
                    ui.text_link("Sửa số lượng / NCC", on_click=State.start_edit, font_size="12px"),
                ),
                rx.fragment(),
            ),
            width="100%",
            align="center",
            gap="10px",
        ),
        rx.box(
            rx.box(
                rx.hstack(
                    *[rx.text(n, width=w, font_size="12px", font_weight="500", color=t.MUTED) for n, w in LINE_COLS],
                    width="100%",
                    padding_bottom="12px",
                    border_bottom=f"1px solid {t.BORDER}",
                    spacing="0",
                ),
                rx.cond(
                    State.current_lines.length() > 0,
                    rx.cond(State.edit_mode, rx.foreach(State.edit_lines, edit_row), rx.foreach(State.current_lines, line_row)),
                    ui.empty_state("Phiếu chưa có dòng nguyên liệu nào."),
                ),
                min_width="560px",
            ),
            overflow_x="auto",
            width="100%",
            margin_top="19px",
        ),
        rx.cond(
            State.edit_mode,
            rx.text(
                "Số lượng mới sẽ được ghi vào lịch sử duyệt. Phiếu chuyển sang trạng thái Đã sửa và cần duyệt lại.",
                font_size="12px",
                color=t.MUTED,
                margin_top="12px",
            ),
            rx.fragment(),
        ),
        padding="17px 20px 10px 20px",
        min_height="235px",
    )


def manager_feedback() -> rx.Component:
    return ui.card(
        rx.text("Ý kiến của quản lý", font_size="14px", font_weight="600", color=t.INK),
        rx.cond(
            State.current_is_pending & State.can_approve,
            rx.text_area(
                id="manager-comment",
                placeholder="Nhập ghi chú hoặc lý do điều chỉnh / từ chối...",
                value=State.proposal_comment,
                on_change=State.set_proposal_comment,
                width="100%",
                min_height="61px",
                margin_top="12px",
            ),
            rx.vstack(
                rx.cond(
                    State.current_history.length() > 0,
                    rx.foreach(
                        State.current_history,
                        lambda h: rx.hstack(
                            ui.pill(h["label"], tone=h["tone"], border_radius="4px", font_size="11px"),
                            rx.vstack(
                                rx.text(h["comment"], font_size="13px", color=t.INK),
                                rx.text(h["who"].to(str) + " · " + h["time"].to(str), font_size="11px", color=t.MUTED),
                                spacing="0",
                                gap="2px",
                                align_items="start",
                            ),
                            align="start",
                            gap="10px",
                        ),
                    ),
                    rx.text(
                        rx.cond(State.can_approve, "Chưa có ý kiến.", "Phiếu đang chờ Quản lý cửa hàng phê duyệt. Tài khoản của bạn chỉ có quyền xem."),
                        font_size="13px",
                        color=t.MUTED,
                    ),
                ),
                spacing="3",
                width="100%",
                margin_top="12px",
            ),
        ),
        padding="14px 20px 18px 20px",
        min_height="124px",
    )


def order_summary() -> rx.Component:
    return ui.card(
        rx.text("Tổng quan đề xuất", font_size="16px", font_weight="600", color=t.INK),
        rx.box(ui.info_row("Tạm tính · " + P["n_items"].to_string() + " nguyên liệu", P["total_fmt"]), width="100%", margin_top="25px"),
        ui.divider(margin="20px 0 22px 0"),
        ui.eyebrow("TỔNG TIỀN DỰ KIẾN"),
        rx.text(rx.cond(State.edit_mode, State.edit_total_fmt, P["total_fmt"]), font_size="34px", font_weight="600", color=rx.cond(State.edit_mode, t.WARNING, t.INK), line_height="45px", margin_top="10px"),
        rx.cond(State.edit_mode, rx.text("Trước khi sửa: " + P["total_fmt"].to(str), font_size="12px", color=t.MUTED, margin_top="4px"), rx.fragment()),
        rx.text("Giá theo báo giá mới nhất của nhà cung cấp.", font_size="12px", color=t.MUTED, margin_top="10px"),
        rx.text("Chưa bao gồm phí phát sinh (nếu có).", font_size="12px", color=t.MUTED, margin_top="6px"),
        padding="19px 22px",
        min_height="278px",
    )


def checks() -> rx.Component:
    return ui.card(
        rx.text("Kiểm tra trước phê duyệt", font_size="16px", font_weight="600", color=t.INK),
        rx.vstack(
            rx.foreach(
                State.proposal_prechecks,
                lambda c: rx.text(
                    c["text"],
                    font_size="13px",
                    color=rx.cond(c["ok"] == "1", t.PRIMARY, t.WARNING),
                    font_weight=rx.cond(c["ok"] == "1", "400", "600"),
                    white_space="pre-wrap",
                ),
            ),
            spacing="0",
            gap="12px",
            align_items="start",
            margin_top="18px",
        ),
        padding="18px 22px",
        min_height="158px",
    )


def orders_card() -> rx.Component:
    """Sau khi duyệt: các đơn mua hàng Backend đã sinh cho từng nhà cung cấp."""
    return rx.cond(
        P["status"] == "DA_DUYET",
        ui.card(
            rx.hstack(
                rx.text("Đơn mua hàng đã tạo", font_size="16px", font_weight="600", color=t.INK),
                rx.spacer(),
                ui.text_link("Xem tất cả  →", href="/orders", font_size="12px", white_space="pre"),
                width="100%",
                align="center",
            ),
            rx.cond(
                State.current_orders.length() > 0,
                rx.vstack(
                    rx.foreach(
                        State.current_orders,
                        lambda o: rx.hstack(
                            rx.vstack(
                                rx.text(o["code"].to(str) + " · " + o["supplier"].to(str), font_size="13px", font_weight="600", color=t.INK),
                                rx.text("Dự kiến giao " + o["due"].to(str) + " · " + o["total_fmt"].to(str), font_size="12px", color=t.MUTED),
                                spacing="0",
                                gap="3px",
                                align_items="start",
                            ),
                            rx.spacer(),
                            ui.pill(o["status_label"], tone=o["tone"], border_radius="4px", font_size="11px"),
                            width="100%",
                            align="center",
                            padding="10px 0",
                            border_bottom=f"1px solid {t.BORDER}",
                        ),
                    ),
                    spacing="0",
                    width="100%",
                    margin_top="10px",
                ),
                rx.text("Chưa thấy đơn mua hàng. Hãy tải lại trang sau ít phút.", font_size="13px", color=t.MUTED, margin_top="12px"),
            ),
            padding="18px 22px",
        ),
        rx.fragment(),
    )


def hitl_notice() -> rx.Component:
    return rx.box(
        rx.text(
            rx.match(
                P["status"],
                ("CHO_DUYET", "Đang chờ quyết định của bạn"),
                ("DA_DUYET", "Đề xuất đã được phê duyệt"),
                ("TU_CHOI", "Đề xuất đã bị từ chối"),
                ("DA_SUA", "Đã điều chỉnh, chờ duyệt lại"),
                "Trạng thái đề xuất",
            ),
            font_size="15px",
            font_weight="600",
            color=t.INK,
        ),
        rx.text(
            "AI không tự gửi đơn hàng. Duyệt sẽ tạo đơn mua hàng và lưu lịch sử phê duyệt. Tồn kho cập nhật khi ghi nhận nhập hàng.",
            font_size="12px",
            color=t.TEXT,
            line_height="16px",
            margin_top="14px",
        ),
        background="#FFF8E6",
        border="1px solid #F6E3B5",
        border_radius=t.RADIUS,
        padding="17px 20px",
        min_height="130px",
        width="100%",
    )


def approval_actions() -> rx.Component:
    buttons = rx.cond(
        State.edit_mode,
        rx.hstack(
            ui.secondary_button("Hủy chỉnh sửa", width="150px", on_click=State.cancel_edit, disabled=State.acting),
            ui.primary_button("Gửi điều chỉnh  →", width="190px", white_space="pre", background=t.WARNING, _hover={"background": "#93370D"}, on_click=State.open_confirm("MODIFY"), disabled=State.acting),
            gap="12px",
            wrap="wrap",
        ),
        rx.hstack(
            ui.secondary_button("Từ chối", color=t.DANGER, width="120px", justify_content="flex-start", on_click=State.open_confirm("REJECT"), disabled=State.acting),
            ui.secondary_button("Sửa số lượng / NCC", width="190px", justify_content="flex-start", on_click=State.start_edit, disabled=State.acting),
            ui.primary_button(
                rx.cond(State.acting, "Đang xử lý…", "Duyệt đề xuất  →"),
                width="192px",
                justify_content="flex-start",
                white_space="pre",
                on_click=State.open_confirm("APPROVE"),
                disabled=State.acting,
            ),
            gap="12px",
            wrap="wrap",
        ),
    )
    return ui.card(
        rx.hstack(
            rx.vstack(
                rx.text("Quyết định thuộc về quản lý", font_size="15px", font_weight="600", color=t.INK),
                rx.text("Mọi thao tác đều được lưu vết. Từ chối cần ghi lý do.", font_size="12px", color=t.MUTED),
                spacing="0",
                gap="9px",
                align_items="start",
            ),
            rx.spacer(),
            rx.cond(
                State.current_is_pending & State.can_approve,
                buttons,
                ui.pill(P["status_label"].to(str), tone=P["tone"], border_radius="4px"),
            ),
            width="100%",
            align="center",
            wrap="wrap",
            gap="12px",
        ),
        padding="15px 20px",
    )


def confirm_dialog() -> rx.Component:
    """Hộp xác nhận trước khi ghi quyết định (không hoàn tác được)."""
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(State.confirm_title),
            rx.alert_dialog.description(State.confirm_body, font_size="14px", color=t.TEXT, line_height="20px"),
            rx.cond(
                State.proposal_comment != "",
                rx.box(
                    rx.text("Ý kiến của bạn", font_size="11px", font_weight="600", color=t.SUBTLE),
                    rx.text(State.proposal_comment, font_size="13px", color=t.INK, margin_top="4px"),
                    background=t.SURFACE_MUTED,
                    border_radius=t.RADIUS_SM,
                    padding="10px 12px",
                    margin_top="12px",
                ),
                rx.fragment(),
            ),
            rx.hstack(
                rx.alert_dialog.cancel(ui.secondary_button("Quay lại", on_click=State.close_confirm)),
                rx.alert_dialog.action(
                    ui.primary_button(
                        rx.match(State.confirm_action, ("APPROVE", "Xác nhận duyệt"), ("REJECT", "Xác nhận từ chối"), "Xác nhận gửi"),
                        background=rx.match(State.confirm_action, ("REJECT", t.DANGER), ("MODIFY", t.WARNING), t.PRIMARY),
                        on_click=State.confirm_proposal_action,
                    )
                ),
                justify="end",
                gap="10px",
                margin_top="20px",
            ),
            max_width="480px",
        ),
        open=State.confirm_action != "",
        on_open_change=lambda _open: State.close_confirm(),
    )


def proposal_detail_page() -> rx.Component:
    return layout(
        rx.cond(
            P.contains("id"),
            rx.vstack(
                ui.text_link("←  Đề xuất mua hàng", href="/proposals", color=t.MUTED, font_size="12px", font_weight="500", white_space="pre"),
                rx.hstack(
                    rx.hstack(
                        rx.text("Phiếu " + P["code"].to(str), font_size="30px", font_weight="600", color=t.INK, line_height="39px"),
                        ui.pill(P["status_label"].to(str), tone=P["tone"], border_radius="4px", font_size="11px"),
                        align="center",
                        gap="16px",
                        spacing="0",
                    ),
                    rx.spacer(),
                    ui.secondary_button("Xuất phiếu", on_click=State.export_current_proposal, width="130px", justify_content="flex-start"),
                    width="100%",
                    align="center",
                    margin_top="14px",
                    wrap="wrap",
                ),
                rx.text(State.current_meta, font_size="12px", color=t.MUTED, margin_top="6px", margin_bottom="19px", white_space="pre-wrap"),
                workflow_status(),
                rx.grid(
                    rx.vstack(ai_explanation(), line_items(), manager_feedback(), spacing="0", gap="20px", width="100%"),
                    rx.vstack(order_summary(), orders_card(), checks(), hitl_notice(), spacing="0", gap="20px", width="100%"),
                    grid_template_columns=rx.breakpoints(initial="1fr", lg="744fr 384fr"),
                    gap="20px",
                    width="100%",
                    margin_bottom="20px",
                ),
                approval_actions(),
                confirm_dialog(),
                spacing="0",
                width="100%",
                align_items="start",
            ),
            rx.center(rx.spinner(size="3"), width="100%", padding="80px"),
        ),
        active_page="proposals",
    )
