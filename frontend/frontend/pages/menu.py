"""Trang Thực đơn & Công thức (/menu).

Danh sách món với giá bán và giá vốn mỗi ly; form thêm/sửa món, mỗi dòng là một nguyên liệu kèm định lượng;
nút ngừng bán / mở bán lại. Dựng bằng cùng bộ khối giao diện với các màn đã có (thẻ trắng, pill, bảng).
"""

import reflex as rx

from frontend import theme as t
from frontend.components import ui
from frontend.components.header import layout
from frontend.state_setup import MenuState as S

MENU_COLS = [("Món", "28%"), ("Công thức (mỗi ly)", "34%"), ("Giá bán", "11%"), ("term:gia_von", "14%"), ("Thao tác", "13%")]
LINE_COLS = "minmax(0, 2.3fr) minmax(0, 1.15fr) 64px 90px 32px"


def menu_row(r: rx.Var) -> rx.Component:
    margin_color = rx.cond(
        r["lai_tone"] == "success",
        t.SUCCESS,
        rx.cond(r["lai_tone"] == "warning", t.WARNING, t.DANGER),
    )
    return ui.table_row(
        ui.cell(
            rx.vstack(
                rx.hstack(
                    rx.text(r["ten"], font_size="14px", font_weight="600", color=rx.cond(r["active"], t.INK, t.SUBTLE)),
                    rx.cond(r["active"], rx.fragment(), ui.pill("Ngừng bán", tone="neutral", border_radius="4px", font_size="11px", height="21px")),
                    align="center",
                    gap="8px",
                    spacing="0",
                    wrap="wrap",
                ),
                rx.text(r["danh_muc"], font_size="11px", color=t.MUTED),
                spacing="0",
                gap="2px",
                align_items="start",
            ),
            MENU_COLS[0][1],
            padding_right="12px",
        ),
        ui.cell(r["recipe"], MENU_COLS[1][1], font_size="12px", color=t.TEXT, padding_right="12px", line_height="17px"),
        ui.cell(r["gia_ban"], MENU_COLS[2][1], font_weight="600"),
        ui.cell(
            rx.vstack(
                rx.text(r["gia_von"], font_size="14px", font_weight="600", color=rx.cond(r["n_ing"].to(int) > 0, t.INK, t.WARNING)),
                rx.cond(r["lai"] != "", rx.text(r["lai"], font_size="11px", font_weight="600", color=margin_color), rx.fragment()),
                spacing="0",
                gap="2px",
                align_items="start",
            ),
            MENU_COLS[3][1],
        ),
        ui.cell(
            rx.hstack(
                rx.text("Sửa", color=t.PRIMARY, cursor="pointer", on_click=S.open_edit_menu(r["id"])),
                rx.text("·", color=t.SUBTLE),
                rx.text(
                    rx.cond(r["active"], "Ngừng bán", "Bán lại"),
                    color=rx.cond(r["active"], t.DANGER, t.SUCCESS),
                    cursor="pointer",
                    on_click=S.ask_toggle_menu(r["id"], r["ten"], r["active"]),
                ),
                font_size="14px",
                gap="8px",
                spacing="0",
                wrap="wrap",
            ),
            MENU_COLS[4][1],
        ),
        height="64px",
        opacity=rx.cond(r["active"], "1", "0.75"),
    )


def stats_row() -> rx.Component:
    c = S.menu_counts
    return rx.grid(
        ui.kpi_card("Món đang bán", ui.pad2(c["active"].to(int)), c["total"].to_string() + " món trong thực đơn"),
        ui.kpi_card("Chưa có công thức", ui.pad2(c["no_recipe"].to(int)), "Món chưa khai báo nguyên liệu sẽ không trừ kho"),
        ui.kpi_card("Giá vốn trung bình", S.menu_avg_cost, "Tiền nguyên liệu cho một ly"),
        ui.kpi_card("Ngừng bán", ui.pad2(c["inactive"].to(int)), "Ẩn khỏi trang Bán hàng"),
        columns=rx.breakpoints(initial="2", lg="4"),
        gap="20px",
        width="100%",
        margin_bottom="20px",
    )


def menu_table() -> rx.Component:
    return ui.card(
        rx.hstack(
            rx.input(
                rx.input.slot(rx.icon("search", size=16, color=t.SUBTLE)),
                placeholder="Tìm tên món hoặc nhóm món...",
                value=S.menu_search,
                on_change=S.set_menu_search,
                width=["100%", "280px"],
                height="40px",
            ),
            rx.select.root(
                rx.select.trigger(width="200px", height="40px"),
                rx.select.content(
                    rx.select.item("Tất cả nhóm món", value="ALL"),
                    rx.foreach(S.menu_category_options, lambda c: rx.select.item(c, value=c)),
                ),
                value=S.menu_category_filter,
                on_change=S.set_menu_category_filter,
                size="2",
            ),
            rx.spacer(),
            rx.checkbox("Hiện cả món ngừng bán", checked=S.menu_show_inactive, on_change=S.set_menu_show_inactive, size="2"),
            width="100%",
            align="center",
            gap="14px",
            wrap="wrap",
            margin_bottom="18px",
        ),
        rx.match(
            S.menu_status,
            ("loading", ui.loading_state("Đang tải thực đơn...")),
            ("idle", ui.loading_state("Đang tải thực đơn...")),
            ("error", ui.error_state("Chưa tải được thực đơn", S.menu_error, S.load_menu)),
            rx.cond(
                S.menu_rows.length() > 0,
                rx.box(
                    rx.box(
                        ui.table_header_terms(MENU_COLS),
                        rx.foreach(S.menu_rows, menu_row),
                        min_width="880px",
                    ),
                    overflow_x="auto",
                    width="100%",
                ),
                ui.empty_state("Chưa có món nào. Bấm “+ Thêm món” để tạo món đầu tiên.", icon="coffee"),
            ),
        ),
        padding="19px 20px 14px 20px",
    )


def line_row(ln: rx.Var) -> rx.Component:
    idx = ln["idx"].to(int)
    return rx.grid(
        rx.select.root(
            rx.select.trigger(placeholder="Chọn nguyên liệu", width="100%"),
            rx.select.content(rx.foreach(S.menu_ing_options, lambda o: rx.select.item(o["label"], value=o["value"]))),
            value=ln["ma_nguyen_lieu"],
            on_change=lambda v: S.set_menu_line_field(idx, "ma_nguyen_lieu", v),
        ),
        rx.vstack(
            rx.input(
                value=ln["so_luong"],
                on_change=lambda v: S.set_menu_line_field(idx, "so_luong", v),
                placeholder="VD: 25g hoặc 0,025",
                aria_label="Định lượng",
                width="100%",
                color=rx.cond(ln["invalid"] == "1", t.DANGER, t.INK),
            ),
            rx.cond(
                ln["equiv"] != "",
                rx.text(ln["equiv"], font_size="11px", color=t.PRIMARY, font_weight="500"),
                rx.fragment(),
            ),
            spacing="0",
            gap="2px",
            width="100%",
            align_items="start",
        ),
        rx.text(ln["unit"], font_size="13px", color=t.MUTED),
        rx.text(ln["cost"], font_size="12px", color=t.TEXT, text_align="right"),
        rx.icon_button(rx.icon("x", size=14), variant="ghost", color=t.MUTED, on_click=S.remove_menu_line(idx), aria_label="Xóa dòng nguyên liệu", cursor="pointer"),
        grid_template_columns=LINE_COLS,
        gap="8px",
        width="100%",
        align_items="start",
    )


def menu_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title(rx.cond(S.menu_edit_id > 0, "Sửa món", "Thêm món mới")),
            rx.dialog.description(
                "Khai báo lượng nguyên liệu cho MỘT ly. Khi bán, hệ thống nhân với số ly để trừ kho.",
                font_size="13px",
                color=t.MUTED,
                margin_bottom="12px",
            ),
            rx.vstack(
                rx.vstack(
                    rx.text("Tên món", font_size="13px", font_weight="500", color=t.INK),
                    rx.input(value=S.menu_form["ten_mon"], on_change=lambda v: S.set_menu_field("ten_mon", v), placeholder="VD: Bạc xỉu", width="100%"),
                    spacing="1",
                    width="100%",
                ),
                rx.grid(
                    rx.vstack(
                        rx.text("Nhóm món", font_size="13px", font_weight="500", color=t.INK),
                        rx.select.root(
                            rx.select.trigger(width="100%"),
                            rx.select.content(rx.foreach(S.menu_category_options, lambda c: rx.select.item(c, value=c))),
                            value=S.menu_form["danh_muc"],
                            on_change=lambda v: S.set_menu_field("danh_muc", v),
                        ),
                        spacing="1",
                        width="100%",
                    ),
                    rx.vstack(
                        rx.text("Giá bán (₫)", font_size="13px", font_weight="500", color=t.INK),
                        rx.input(value=S.menu_form["don_gia_ban"], on_change=lambda v: S.set_menu_field("don_gia_ban", v), placeholder="VD: 29000", width="100%"),
                        spacing="1",
                        width="100%",
                    ),
                    columns="2",
                    gap="12px",
                    width="100%",
                ),
                ui.divider(margin="4px 0"),
                rx.hstack(
                    rx.text("Công thức", font_size="15px", font_weight="600", color=t.INK),
                    rx.spacer(),
                    ui.text_link("+ Thêm nguyên liệu", on_click=S.add_menu_line, font_size="13px"),
                    width="100%",
                    align="center",
                ),
                rx.hstack(
                    rx.icon("lightbulb", size=14, color=t.PRIMARY, flex_shrink="0"),
                    rx.text(
                        "Mẹo: với nguyên liệu tính theo kg hoặc lít/hộp 1L, bạn có thể nhập trực tiếp 25g hoặc 180ml — hệ thống tự quy đổi sang đơn vị kho.",
                        font_size="11.5px",
                        color=t.TEXT,
                    ),
                    align="start",
                    gap="6px",
                    spacing="0",
                    padding="7px 10px",
                    border_radius=t.RADIUS_SM,
                    background=t.SURFACE_MUTED,
                    width="100%",
                ),
                rx.grid(
                    rx.text("Nguyên liệu", font_size="11px", font_weight="600", color=t.SUBTLE),
                    rx.text("Định lượng / ly", font_size="11px", font_weight="600", color=t.SUBTLE),
                    rx.text("Đơn vị", font_size="11px", font_weight="600", color=t.SUBTLE),
                    rx.text("Thành tiền", font_size="11px", font_weight="600", color=t.SUBTLE, text_align="right"),
                    rx.box(),
                    grid_template_columns=LINE_COLS,
                    gap="8px",
                    width="100%",
                ),
                rx.vstack(rx.foreach(S.menu_line_rows, line_row), spacing="0", gap="8px", width="100%"),
                rx.cond(
                    S.menu_ing_options.length() == 0,
                    rx.text("Kho chưa có nguyên liệu nào. Hãy thêm nguyên liệu ở trang Quản lý kho trước.", font_size="12px", color=t.WARNING),
                    rx.fragment(),
                ),
                rx.box(
                    rx.hstack(
                        rx.text("Giá vốn ước tính mỗi ly", font_size="13px", color=t.TEXT),
                        ui.info_tip("gia_von"),
                        rx.spacer(),
                        rx.text(S.menu_form_cost, font_size="14px", font_weight="700", color=t.INK, text_align="right"),
                        width="100%",
                        align="center",
                        gap="6px",
                    ),
                    rx.cond(S.menu_form_margin != "", rx.text(S.menu_form_margin, font_size="12px", color=t.SUCCESS, margin_top="4px"), rx.fragment()),
                    background=t.PRIMARY_TINT,
                    border_radius=t.RADIUS_SM,
                    padding="10px 12px",
                    width="100%",
                ),
                spacing="3",
                width="100%",
            ),
            rx.hstack(
                rx.dialog.close(ui.secondary_button("Hủy")),
                ui.primary_button(rx.cond(S.menu_saving, "Đang lưu…", "Lưu món"), on_click=S.save_menu, disabled=S.menu_saving),
                justify="end",
                width="100%",
                margin_top="20px",
                gap="10px",
            ),
            max_width="680px",
        ),
        open=S.menu_dialog_open,
        on_open_change=S.set_menu_dialog_open,
    )


def toggle_dialog() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title(rx.cond(S.menu_stop_active, "Ngừng bán món này?", "Mở bán lại món này?")),
            rx.alert_dialog.description(
                rx.cond(
                    S.menu_stop_active,
                    "“" + S.menu_stop_name + "” sẽ ẩn khỏi trang Bán hàng và không còn tính vào dự báo. Công thức và lịch sử bán vẫn được giữ.",
                    "“" + S.menu_stop_name + "” sẽ hiện lại ở trang Bán hàng.",
                ),
                font_size="14px",
            ),
            rx.hstack(
                rx.alert_dialog.cancel(ui.secondary_button("Hủy")),
                rx.alert_dialog.action(
                    ui.primary_button(
                        rx.cond(S.menu_stop_active, "Ngừng bán", "Mở bán lại"),
                        background=rx.cond(S.menu_stop_active, t.DANGER, t.PRIMARY),
                        on_click=S.confirm_toggle_menu,
                    )
                ),
                justify="end",
                gap="10px",
                margin_top="20px",
            ),
        ),
        open=S.menu_stop_id > 0,
        on_open_change=S.cancel_toggle_menu,
    )


def menu_page() -> rx.Component:
    return layout(
        rx.vstack(
            ui.page_title(
                "Thực đơn & Công thức",
                "Món bán, giá bán và lượng nguyên liệu cho mỗi ly. Bán hàng sẽ trừ kho đúng theo công thức này.",
                ui.primary_button("+  Thêm món", on_click=S.open_add_menu, width="150px", justify_content="flex-start", white_space="pre"),
            ),
            stats_row(),
            menu_table(),
            menu_dialog(),
            toggle_dialog(),
            spacing="0",
            width="100%",
        ),
        active_page="menu",
    )
