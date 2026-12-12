"""Trang Cài đặt (/settings): thông tin quán và danh sách tài khoản nhân viên.

Kèm trình hướng dẫn thiết lập lần đầu (setup_wizard) và thẻ tiến độ thiết lập dùng ở Tổng quan.
"""

import reflex as rx

from frontend import theme as t
from frontend.components import ui
from frontend.components.header import layout
from frontend.state_setup import ROLE_OPTIONS
from frontend.state_setup import SettingsState as S

STAFF_COLS = [("Họ tên", "26%"), ("Email", "30%"), ("Vai trò", "24%"), ("Trạng thái", "20%")]


def store_field(label: str, key: str, placeholder: str = "") -> rx.Component:
    return rx.vstack(
        rx.text(label, font_size="13px", font_weight="500", color=t.INK),
        rx.input(value=S.store_form[key], on_change=lambda v: S.set_store_field(key, v), placeholder=placeholder, width="100%"),
        spacing="1",
        width="100%",
    )


def store_card() -> rx.Component:
    return ui.card(
        rx.hstack(
            rx.text("Thông tin quán", font_size="16px", font_weight="600", color=t.INK),
            rx.spacer(),
            rx.cond(
                S.store_source == "api",
                ui.pill("Lưu trên máy chủ", tone="success", border_radius="4px", font_size="11px"),
                ui.pill("Lưu trên trình duyệt này", tone="warning", border_radius="4px", font_size="11px"),
            ),
            width="100%",
            align="center",
        ),
        rx.text("Tên quán và chi nhánh hiển thị ở thanh bên trái và trên phiếu đề xuất.", font_size="12px", color=t.MUTED, margin_top="4px"),
        rx.vstack(
            store_field("Tên quán", "ten_cua_hang", "VD: Cà phê Mộc"),
            rx.grid(store_field("Chi nhánh", "chi_nhanh", "VD: Chi nhánh 01"), store_field("Địa chỉ", "dia_chi", "VD: 12 Nguyễn Huệ, Q.1"), columns=rx.breakpoints(initial="1", sm="2"), gap="12px", width="100%"),
            spacing="3",
            width="100%",
            margin_top="16px",
        ),
        rx.hstack(
            ui.primary_button(rx.cond(S.store_saving, "Đang lưu…", "Lưu thông tin quán"), on_click=S.save_store, disabled=S.store_saving),
            justify="end",
            width="100%",
            margin_top="18px",
        ),
        padding="18px 20px",
    )


def staff_row(u: rx.Var) -> rx.Component:
    return ui.table_row(
        ui.cell(u["ten"], STAFF_COLS[0][1], font_weight="600", padding_right="8px"),
        ui.cell(u["email"], STAFF_COLS[1][1], font_size="13px", color=t.TEXT, padding_right="8px"),
        ui.cell(
            rx.select.root(
                rx.select.trigger(width="170px"),
                rx.select.content(*[rx.select.item(label, value=k) for k, label in ROLE_OPTIONS]),
                value=u["role"],
                on_change=lambda v: S.change_staff_role(u["id"], v),
                size="1",
            ),
            STAFF_COLS[2][1],
        ),
        ui.cell(
            rx.hstack(
                ui.pill(rx.cond(u["active"] == "1", "Đang dùng", "Đã khóa"), tone=rx.cond(u["active"] == "1", "success", "neutral"), border_radius="4px", font_size="11px"),
                rx.text(
                    rx.cond(u["active"] == "1", "Khóa", "Mở khóa"),
                    font_size="13px",
                    color=rx.cond(u["active"] == "1", t.DANGER, t.PRIMARY),
                    cursor="pointer",
                    on_click=S.toggle_staff_lock(u["id"], u["active"]),
                ),
                align="center",
                gap="10px",
                spacing="0",
            ),
            STAFF_COLS[3][1],
        ),
        height="54px",
    )


def staff_card() -> rx.Component:
    return ui.card(
        rx.text("Tài khoản nhân viên", font_size="16px", font_weight="600", color=t.INK),
        rx.text("Đổi vai trò hoặc khóa tài khoản nhân viên đã nghỉ việc.", font_size="12px", color=t.MUTED, margin_top="4px", margin_bottom="16px"),
        rx.match(
            S.staff_status,
            ("loading", ui.loading_state("Đang tải danh sách tài khoản...")),
            ("idle", ui.loading_state("Đang tải danh sách tài khoản...")),
            (
                "forbidden",
                ui.empty_state("Chỉ tài khoản Quản trị hệ thống xem được danh sách nhân viên (theo phân quyền hiện tại của Backend).", icon="lock"),
            ),
            ("error", ui.error_state("Chưa tải được danh sách tài khoản", S.staff_error, S.load_settings)),
            rx.cond(
                S.staff_rows.length() > 0,
                rx.box(rx.box(ui.table_header(STAFF_COLS), rx.foreach(S.staff_rows, staff_row), min_width="720px"), overflow_x="auto", width="100%"),
                ui.empty_state("Chưa có tài khoản nào.", icon="users"),
            ),
        ),
        padding="18px 20px",
    )


def daily_sim_card() -> rx.Component:
    return ui.card(
        rx.hstack(
            rx.text("Sinh dữ liệu bán hàng hằng ngày", font_size="16px", font_weight="600", color=t.INK),
            rx.spacer(),
            rx.cond(
                S.sim_auto_enabled,
                ui.pill("Tự động bật (" + S.sim_auto_hour.to_string() + ":00)", tone="success", border_radius="4px", font_size="11px"),
                ui.pill("Chạy tay (Demo)", tone="neutral", border_radius="4px", font_size="11px"),
            ),
            width="100%",
            align="center",
        ),
        rx.text(
            "Giả lập máy bán hàng đổ đơn 3 ca (sáng/chiều/tối), tự trừ kho theo hạn sử dụng gần nhất và cập nhật dự báo. Chống ghi trùng theo từng ngày.",
            font_size="12px",
            color=t.MUTED,
            margin_top="4px",
        ),
        rx.vstack(
            rx.cond(
                S.sim_latest_date != "",
                rx.text(
                    "Ngày bán gần nhất: " + S.sim_latest_date + "  ·  Dữ liệu: " + S.sim_data_progress,
                    font_size="12px",
                    color=t.TEXT,
                    white_space="pre-wrap",
                ),
                rx.fragment(),
            ),
            rx.hstack(
                rx.input(
                    type="date",
                    value=S.sim_date,
                    on_change=S.set_sim_date,
                    width="170px",
                    aria_label="Ngày cần sinh dữ liệu",
                ),
                ui.primary_button(
                    rx.cond(S.sim_running, "Đang sinh…", "Sinh dữ liệu ngày này"),
                    icon="sparkles",
                    on_click=S.trigger_daily_sim,
                    disabled=S.sim_running,
                ),
                ui.secondary_button(
                    "Sinh đủ 7 ngày (từ Chủ nhật)",
                    icon="calendar-plus",
                    on_click=S.trigger_weekly_sim,
                    disabled=S.sim_running,
                ),
                align="center",
                gap="10px",
                spacing="0",
                wrap="wrap",
                width="100%",
            ),
            rx.cond(
                S.sim_last_message != "",
                rx.text(S.sim_last_message, font_size="12px", color=t.PRIMARY),
                rx.fragment(),
            ),
            rx.text(
                "Muốn tự chạy mỗi ngày: đặt SCHEDULER_ENABLED=true và DAILY_DATA_SIMULATION_ENABLED=true trong backend/.env.",
                font_size="11.5px",
                color=t.MUTED,
            ),
            spacing="2",
            align_items="start",
            width="100%",
            margin_top="14px",
        ),
        padding="18px 20px",
    )


def settings_page() -> rx.Component:
    return layout(
        rx.vstack(
            ui.page_title("Cài đặt", "Thông tin quán, tài khoản nhân viên và trình hướng dẫn thiết lập."),
            rx.grid(
                rx.vstack(store_card(), daily_sim_card(), setup_progress_card(compact=False), spacing="0", gap="20px", width="100%"),
                staff_card(),
                grid_template_columns=rx.breakpoints(initial="1fr", lg="440fr 690fr"),
                gap="20px",
                width="100%",
            ),
            setup_wizard(),
            spacing="0",
            width="100%",
        ),
        active_page="settings",
    )


# =====================================================================
# THIẾT LẬP LẦN ĐẦU (dùng ở Tổng quan và Cài đặt)
# =====================================================================

def step_item(s: rx.Var) -> rx.Component:
    done = s["done"] == "1"
    return rx.hstack(
        rx.center(
            rx.cond(done, rx.icon("check", size=14, color="#FFFFFF"), rx.text(s["no"], font_size="12px", font_weight="700", color=t.PRIMARY)),
            width="26px",
            height="26px",
            border_radius="999px",
            background=rx.cond(done, t.SUCCESS, t.PRIMARY_SOFT),
            flex_shrink="0",
        ),
        rx.vstack(
            rx.text(s["title"], font_size="13.5px", font_weight="600", color=t.INK),
            rx.text(s["desc"], font_size="12px", color=t.MUTED),
            spacing="0",
            gap="2px",
            align_items="start",
            flex="1",
            min_width="0",
        ),
        rx.cond(done, rx.text("Xong", font_size="12px", color=t.SUCCESS, font_weight="600"), rx.link("Làm ngay  →", href=s["href"].to(str), underline="none", white_space="pre", font_size="12px", font_weight="600", color=t.PRIMARY)),
        width="100%",
        align="center",
        gap="10px",
        padding="8px 0",
    )


def setup_progress_card(compact: bool = True) -> rx.Component:
    """Thẻ 'Đã thiết lập x/4' (Tổng quan). Ẩn khi đã xong cả 4 bước, trừ ở trang Cài đặt."""
    body = ui.card(
        rx.hstack(
            rx.vstack(
                rx.text("Thiết lập quán lần đầu", font_size="16px", font_weight="600", color=t.INK),
                rx.text(S.setup_label, font_size="13px", color=t.MUTED),
                spacing="0",
                gap="4px",
                align_items="start",
            ),
            rx.spacer(),
            ui.secondary_button("Mở trình hướng dẫn", icon="wand-sparkles", on_click=S.open_wizard, height="36px", font_size="13px"),
            width="100%",
            align="center",
            gap="10px",
            wrap="wrap",
        ),
        rx.progress(value=S.setup_pct, max=100, width="100%", margin_top="12px", color_scheme="green"),
        rx.vstack(rx.foreach(S.setup_steps, step_item), spacing="0", width="100%", margin_top="8px"),
        padding="16px 20px",
        margin_bottom="20px" if compact else "0",
    )
    if not compact:
        return body
    return rx.cond(S.setup_loaded & (S.setup_done < 4), body, rx.fragment())


def _wizard_header() -> rx.Component:
    return rx.hstack(
        *[
            rx.hstack(
                rx.center(
                    rx.text(str(i), font_size="12px", font_weight="700", color=rx.cond(S.wizard_step == i, "#FFFFFF", t.PRIMARY)),
                    width="24px",
                    height="24px",
                    border_radius="999px",
                    background=rx.cond(S.wizard_step == i, t.PRIMARY, t.PRIMARY_SOFT),
                ),
                rx.text(label, font_size="12px", font_weight=rx.cond(S.wizard_step == i, "600", "400"), color=t.INK, display=["none", "inline"]),
                align="center",
                gap="6px",
                spacing="0",
                cursor="pointer",
                on_click=S.wizard_go(i),
            )
            for i, label in enumerate(["Thông tin quán", "Nguyên liệu", "Thực đơn", "Nhà cung cấp"], start=1)
        ],
        justify="between",
        width="100%",
        gap="8px",
        padding_bottom="14px",
        border_bottom=f"1px solid {t.BORDER}",
    )


def _goto_step(title: str, body: str, bullets: list[str], button: str, href: str, flag: str) -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.text(title, font_size="16px", font_weight="600", color=t.INK),
            rx.cond(S.setup_flags[flag], ui.pill("Đã xong", tone="success", border_radius="4px", font_size="11px"), rx.fragment()),
            align="center",
            gap="8px",
        ),
        rx.text(body, font_size="13px", color=t.TEXT),
        rx.vstack(*[rx.text("•  " + b, font_size="13px", color=t.TEXT, white_space="pre-wrap") for b in bullets], spacing="1", align_items="start"),
        ui.primary_button(button, icon="arrow-right", on_click=S.wizard_goto_page(href), margin_top="6px"),
        spacing="3",
        align_items="start",
        width="100%",
    )


def setup_wizard() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Chào mừng! Thiết lập quán trong 4 bước"),
            rx.dialog.description("Làm lần lượt từng bước. Có thể đóng và quay lại bất cứ lúc nào từ trang Tổng quan.", font_size="13px", color=t.MUTED, margin_bottom="14px"),
            _wizard_header(),
            rx.box(
                rx.match(
                    S.wizard_step,
                    (
                        1,
                        rx.vstack(
                            rx.text("Thông tin quán", font_size="16px", font_weight="600", color=t.INK),
                            store_field("Tên quán", "ten_cua_hang", "VD: Cà phê Mộc"),
                            rx.grid(store_field("Chi nhánh", "chi_nhanh", "VD: Chi nhánh 01"), store_field("Địa chỉ", "dia_chi"), columns="2", gap="12px", width="100%"),
                            ui.primary_button("Lưu và tiếp tục", on_click=S.wizard_save_store, disabled=S.store_saving, margin_top="6px"),
                            spacing="3",
                            align_items="start",
                            width="100%",
                        ),
                    ),
                    (2, _goto_step("Nguyên liệu", "Thêm những nguyên liệu quán đang dùng. Mỗi nguyên liệu cần đơn vị tính và lượng dự phòng.", ["Ví dụ: Cà phê hạt (kg), Sữa đặc (hộp), Đường (kg), Ly nhựa (cái).", "Có sẵn danh sách mẫu để chọn nhanh trong hộp thoại Thêm nguyên liệu."], "Đến trang Quản lý kho", "/inventory", "ingredients")),
                    (3, _goto_step("Thực đơn & công thức", "Khai báo món bán, giá bán và lượng nguyên liệu cho một ly.", ["Ví dụ: Bạc xỉu = 18 g cà phê + 40 ml sữa đặc + 1 ly nhựa.", "Bán hàng sẽ trừ kho đúng theo công thức này."], "Đến trang Thực đơn", "/menu", "menu")),
                    (4, _goto_step("Nhà cung cấp & báo giá", "Thêm nhà cung cấp và giá của từng nguyên liệu để AI so sánh và đề xuất mua.", ["Mỗi báo giá gồm đơn giá và số lượng mua tối thiểu.", "Nhà cung cấp chưa có báo giá sẽ không được đưa vào so sánh."], "Đến trang Nhà cung cấp", "/suppliers", "suppliers")),
                    rx.fragment(),
                ),
                padding_top="16px",
                width="100%",
                min_height="220px",
            ),
            rx.hstack(
                ui.secondary_button("Quay lại", on_click=S.wizard_prev, disabled=S.wizard_step <= 1),
                rx.spacer(),
                rx.dialog.close(ui.text_link("Để sau", font_size="13px")),
                ui.secondary_button("Bước tiếp", icon="chevron-right", on_click=S.wizard_next, disabled=S.wizard_step >= 4),
                width="100%",
                align="center",
                gap="12px",
                margin_top="16px",
            ),
            max_width="620px",
        ),
        open=S.wizard_open,
        on_open_change=S.set_wizard_open,
    )
