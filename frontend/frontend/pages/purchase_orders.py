"""Tuần 8 + 10 · Trang Đơn mua hàng: theo dõi đơn sau khi duyệt và nhận hàng nhập kho (End-to-End)."""

import reflex as rx

from frontend import orders as od
from frontend import theme as t
from frontend.components import ui
from frontend.components.header import layout
from frontend.state_workflow import OrderState as S

# Tổng các cột % < 100 để chừa chỗ cho cột thao tác rộng cố định
COLS = [("Mã đơn", "9.5%"), ("Phiếu gốc", "10.5%"), ("Nhà cung cấp", "16.5%"), ("Mặt hàng", "15%"), ("Dự kiến giao", "9.5%"), ("Tổng tiền", "10.5%"), ("Trạng thái", "10.5%")]
ACTION_W = "196px"


def filter_tab(value: str, label: str) -> rx.Component:
    active = S.order_filter == value
    return rx.box(
        rx.text(
            label + " (" + S.order_counts[value].to_string() + ")",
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
        on_click=S.set_order_filter(value),
    )


def order_row(r: rx.Var) -> rx.Component:
    return ui.table_row(
        ui.cell(r["code"], COLS[0][1], font_size="13px", font_weight="600", color=t.INK),
        ui.cell(
            rx.cond(
                r["proposal_id"].to(int) > 0,
                rx.link(r["proposal_code"], href="/proposals/" + r["proposal_id"].to_string(), font_size="13px", color=t.PRIMARY, font_weight="500"),
                rx.text("—", color=t.SUBTLE),
            ),
            COLS[1][1],
        ),
        ui.cell(
            rx.vstack(
                rx.text(r["supplier"], font_size="13px", font_weight="500", color=t.INK),
                rx.cond(
                    r["supplier_phone"] != "",
                    rx.text("☎ " + r["supplier_phone"].to(str), font_size="11px", color=t.MUTED),
                    rx.fragment(),
                ),
                spacing="0",
                gap="2px",
                align_items="start",
            ),
            COLS[2][1],
            padding_right="10px",
        ),
        ui.cell(r["items"], COLS[3][1], font_size="12.5px", color=t.TEXT, padding_right="10px"),
        ui.cell(r["due"], COLS[4][1], font_size="12.5px", color=rx.cond(r["status"] == "QUA_HAN", t.DANGER, t.TEXT)),
        ui.cell(r["total_fmt"], COLS[5][1], font_size="13px", font_weight="600"),
        ui.cell(ui.pill(r["status_label"], tone=r["tone"], border_radius="4px", font_size="11px"), COLS[6][1]),
        rx.hstack(
            rx.tooltip(
                rx.icon_button(
                    rx.icon("copy", size=14),
                    variant="soft",
                    color_scheme="gray",
                    size="2",
                    cursor="pointer",
                    on_click=S.copy_order_message(r["id"]),
                    aria_label="Sao chép tin nhắn đặt hàng gửi Zalo/SMS",
                ),
                content="Sao chép tin nhắn đặt hàng (Zalo/SMS)",
            ),
            rx.cond(
                r["can_mark_shipping"].to(bool) & S.can_receive,
                rx.tooltip(
                    rx.icon_button(
                        rx.icon("truck", size=14),
                        variant="soft",
                        color_scheme="blue",
                        size="2",
                        cursor="pointer",
                        on_click=S.mark_order_shipping(r["id"]),
                        aria_label="Đánh dấu đang giao hàng",
                    ),
                    content="Đánh dấu NCC đang giao hàng",
                ),
                rx.fragment(),
            ),
            rx.cond(
                r["can_receive"].to(bool) & S.can_receive,
                rx.button(
                    rx.icon("package-check", size=14),
                    rx.text("Nhận hàng"),
                    on_click=S.open_receive(r["id"]),
                    background=t.PRIMARY,
                    color="#FFFFFF",
                    height="32px",
                    padding="0 10px",
                    border_radius=t.RADIUS_SM,
                    font_size="12px",
                    font_weight="600",
                    cursor="pointer",
                    _hover={"background": t.PRIMARY_HOVER},
                ),
                rx.fragment(),
            ),
            rx.cond(
                r["can_cancel"].to(bool) & S.can_receive,
                rx.tooltip(
                    rx.icon_button(
                        rx.icon("x", size=14),
                        variant="ghost",
                        color_scheme="red",
                        size="2",
                        cursor="pointer",
                        on_click=S.ask_cancel_order(r["id"], r["code"]),
                        aria_label="Hủy đơn mua hàng",
                    ),
                    content="Hủy đơn mua hàng",
                ),
                rx.fragment(),
            ),
            width=ACTION_W,
            flex_shrink="0",
            justify="end",
            align="center",
            gap="6px",
            spacing="0",
        ),
        height="58px",
        background=rx.cond(r["status"] == "QUA_HAN", t.DANGER_SOFT, "transparent"),
    )


def receive_line(l: rx.Var) -> rx.Component:
    return rx.grid(
        rx.vstack(
            rx.text(l["ten"], font_size="13px", font_weight="600", color=t.INK),
            rx.text("Đặt " + l["qty_fmt"].to(str) + " · " + l["price_fmt"].to(str), font_size="11.5px", color=t.MUTED),
            spacing="0",
            gap="3px",
            align_items="start",
        ),
        rx.vstack(
            ui.field_label("Thực nhận (" + l["unit"].to(str) + ")"),
            rx.input(value=l["qty_input"], on_change=lambda v: S.set_receive_qty(l["key"], v), input_mode="decimal", height="36px", width="100%"),
            spacing="0",
            width="100%",
        ),
        rx.vstack(
            ui.field_label("Hạn sử dụng"),
            rx.input(type="date", value=l["exp_input"], on_change=lambda v: S.set_receive_expiry(l["key"], v), height="36px", width="100%"),
            spacing="0",
            width="100%",
        ),
        grid_template_columns=rx.breakpoints(initial="1fr", sm="1.4fr 1fr 1fr"),
        gap="12px",
        align_items="end",
        width="100%",
        padding="12px 0",
        border_bottom=f"1px solid {t.BORDER}",
    )


def receive_dialog() -> rx.Component:
    o = S.receive_order
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Nhận hàng " + o["code"].to(str)),
            rx.dialog.description(
                o["supplier"].to(str) + " · phiếu " + o["proposal_code"].to(str) + ". Kiểm đếm thực tế rồi nhập số lượng nhận và hạn dùng (nếu có).",
                font_size="13px",
                color=t.MUTED,
            ),
            rx.cond(
                S.receive_lines.length() > 0,
                rx.vstack(rx.foreach(S.receive_lines, receive_line), spacing="0", width="100%", margin_top="8px"),
                rx.text("Không tìm thấy dòng hàng của đơn này trong phiếu gốc.", font_size="13px", color=t.DANGER, margin_top="12px"),
            ),
            rx.text(
                "Mỗi dòng sẽ được nhập thành một lô hàng (mã lô " + o["code"].to(str) + "-NL…), tồn kho cộng ngay và ghi giao dịch Nhập kho. Nhập 0 nếu nhà cung cấp chưa giao mặt hàng đó.",
                font_size="12px",
                color=t.TEXT,
                margin_top="14px",
                line_height="17px",
            ),
            rx.hstack(
                rx.dialog.close(ui.secondary_button("Hủy", disabled=S.receiving)),
                ui.primary_button(
                    rx.cond(S.receiving, "Đang nhập kho…", "Xác nhận nhập kho"),
                    icon="package-check",
                    on_click=S.confirm_receive,
                    disabled=S.receiving | (S.receive_lines.length() == 0),
                ),
                justify="end",
                gap="10px",
                margin_top="20px",
            ),
            max_width="640px",
        ),
        open=S.receive_order_id > 0,
        on_open_change=S.close_receive,
    )


def e2e_strip() -> rx.Component:
    """Dải quy trình End-to-End (Tuần 10) để người xem hiểu đơn này nằm ở đâu trong cả chuỗi."""
    def stepx(num: str, text: str, href: str) -> rx.Component:
        return rx.link(
            rx.hstack(
                rx.text(num, font_size="22px", font_weight="600", color="#B3CFEB"),
                rx.text(text, font_size="12.5px", font_weight="500", color="#FFFFFF"),
                align="center",
                gap="14px",
                spacing="0",
            ),
            href=href,
            underline="none",
        )

    return rx.box(
        rx.text("Từ cảnh báo thiếu hàng tới kệ kho, mỗi bước đều có người chịu trách nhiệm.", font_size="17px", font_weight="600", color="#FFFFFF"),
        rx.grid(
            stepx("01", "Phát hiện dưới mức cần đặt", "/inventory"),
            stepx("02", "AI lập phiếu", "/ai-agent"),
            stepx("03", "Quản lý duyệt", "/proposals"),
            stepx("04", "Đơn gửi NCC", "/orders"),
            stepx("05", "Nhận hàng, nhập kho", "/orders"),
            columns=rx.breakpoints(initial="1", sm="2", md="5"),
            gap="16px",
            width="100%",
            margin_top="20px",
        ),
        background=t.NAVY,
        border_radius=t.RADIUS,
        padding="18px 22px 24px 22px",
        width="100%",
    )


def table_body() -> rx.Component:
    return rx.match(
        S.orders_status,
        ("loading", ui.loading_state("Đang tải đơn mua hàng...")),
        ("idle", ui.loading_state("Đang tải đơn mua hàng...")),
        ("error", ui.error_state("Chưa tải được đơn mua hàng", S.orders_error, S.load_orders, ui.secondary_button("Xem dữ liệu mẫu", icon="eye", on_click=S.use_orders_mock))),
        rx.vstack(
            rx.box(
                rx.box(
                    ui.table_header([*COLS, ("", ACTION_W)], height="38px"),
                    rx.cond(
                        S.order_page_rows.length() > 0,
                        rx.foreach(S.order_page_rows, order_row),
                        ui.empty_state(
                            rx.cond(S.order_counts["ALL"] > 0, "Không có đơn phù hợp bộ lọc.", "Chưa có đơn mua hàng. Đơn được tạo tự động khi Quản lý duyệt một phiếu đề xuất."),
                            icon="shopping-cart",
                        ),
                    ),
                    min_width="980px",
                ),
                overflow_x="auto",
                width="100%",
            ),
            ui.pagination(S.order_page_label, S.order_page, S.order_total_pages, S.prev_order_page, S.next_order_page),
            spacing="0",
            width="100%",
        ),
    )


def cancel_order_dialog() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Hủy đơn mua hàng " + S.cancel_order_code + "?"),
            rx.alert_dialog.description(
                "Đơn đã hủy không thể nhập kho hoặc mở lại. Nếu vẫn cần nhập hàng, bạn sẽ tạo phiếu đề xuất mới.",
                font_size="14px",
            ),
            rx.hstack(
                rx.alert_dialog.cancel(ui.secondary_button("Quay lại")),
                rx.alert_dialog.action(
                    ui.primary_button(
                        "Xác nhận hủy đơn",
                        background=t.DANGER,
                        _hover={"background": "#912018"},
                        on_click=S.confirm_cancel_order,
                    )
                ),
                justify="end",
                gap="10px",
                margin_top="20px",
            ),
        ),
        open=S.cancel_order_id > 0,
        on_open_change=S.close_cancel_order,
    )


def purchase_orders_page() -> rx.Component:
    return layout(
        rx.vstack(
            ui.page_title(
                "Đơn mua hàng",
                "Đơn được tạo sau khi Quản lý duyệt phiếu. Nhân viên kho kiểm đếm và nhập kho khi hàng về.",
                rx.hstack(
                    rx.cond(S.orders_is_mock, ui.pill("Dữ liệu mẫu, không phải số thật", tone="warning", border_radius="4px", font_size="11px"), rx.fragment()),
                    ui.secondary_button("Tải lại", icon="rotate-cw", on_click=S.load_orders),
                    align="center",
                    gap="10px",
                ),
            ),
            rx.grid(
                ui.kpi_card("Chờ giao", ui.pad2(S.order_counts["CHO_GIAO"].to(int)), S.open_order_value_fmt + " đang chờ về", inline_hint=True),
                ui.kpi_card("Trễ hẹn giao", ui.pad2(S.order_counts["QUA_HAN"].to(int)), "Cần gọi nhà cung cấp", inline_hint=True, tone="danger"),
                ui.kpi_card("Đã nhập kho", ui.pad2(S.order_counts["HOAN_THANH"].to(int)), S.received_value_fmt, inline_hint=True),
                columns=rx.breakpoints(initial="1", md="3"),
                gap="22px",
                width="100%",
                margin_bottom="20px",
            ),
            ui.card(
                rx.text("Tất cả đơn mua hàng", font_size="16px", font_weight="600", color=t.INK),
                rx.hstack(
                    rx.hstack(*[filter_tab(v, label) for v, label in od.FILTERS], gap="36px", spacing="0", overflow_x="auto", align="end"),
                    rx.spacer(),
                    rx.input(
                        rx.input.slot(rx.icon("search", size=15, color=t.SUBTLE)),
                        placeholder="Tìm mã đơn, NCC, mặt hàng...",
                        value=S.order_search,
                        on_change=S.set_order_search,
                        width="240px",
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
                table_body(),
                padding="18px 20px 14px 20px",
                margin_bottom="20px",
            ),
            e2e_strip(),
            receive_dialog(),
            cancel_order_dialog(),
            spacing="0",
            width="100%",
        ),
        active_page="orders",
    )
