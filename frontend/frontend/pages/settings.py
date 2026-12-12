"""Trang Cài đặt (/settings): thông tin quán và danh sách tài khoản nhân viên.

Kèm trình hướng dẫn thiết lập lần đầu (setup_wizard) và thẻ tiến độ thiết lập dùng ở Tổng quan.
"""

import reflex as rx

from frontend import theme as t
from frontend.components import ui
from frontend.components.header import layout
from frontend.state_setup import ROLE_OPTIONS
from frontend.state_setup import SettingsState as S

STAFF_COLS = [("Họ tên", "22%"), ("Email", "26%"), ("Vai trò", "23%"), ("Trạng thái & Thao tác", "29%")]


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
            rx.text("Thông tin nhà hàng / quán", font_size="16px", font_weight="600", color=t.INK),
            rx.spacer(),
            rx.cond(
                S.store_source == "api",
                ui.pill("Lưu trên máy chủ", tone="success", border_radius="4px", font_size="11px"),
                ui.pill("Lưu trên trình duyệt này", tone="warning", border_radius="4px", font_size="11px"),
            ),
            width="100%",
            align="center",
        ),
        rx.text("Thông tin hiển thị ở thanh điều hướng và đi kèm trên phiếu đề xuất / đơn mua hàng.", font_size="12px", color=t.MUTED, margin_top="4px"),
        rx.vstack(
            store_field("Tên nhà hàng / quán", "ten_cua_hang", "VD: Cà phê Mộc"),
            rx.grid(
                store_field("Khu vực / Chi nhánh (không bắt buộc)", "chi_nhanh", "VD: Cơ sở chính"),
                store_field("Địa chỉ", "dia_chi", "VD: 12 Nguyễn Huệ, Q.1"),
                columns=rx.breakpoints(initial="1", sm="2"),
                gap="12px",
                width="100%",
            ),
            rx.grid(
                store_field("Số điện thoại liên hệ", "so_dien_thoai", "VD: 0909 123 456"),
                store_field("Giờ mở cửa", "gio_mo_cua", "VD: 07:00 - 22:00"),
                columns=rx.breakpoints(initial="1", sm="2"),
                gap="12px",
                width="100%",
            ),
            spacing="3",
            width="100%",
            margin_top="16px",
        ),
        rx.hstack(
            ui.primary_button(rx.cond(S.store_saving, "Đang lưu…", "Lưu thông tin nhà hàng"), on_click=S.save_store, disabled=S.store_saving),
            justify="end",
            width="100%",
            margin_top="18px",
        ),
        padding="18px 20px",
    )


def own_password_card() -> rx.Component:
    return ui.card(
        rx.text("Đổi mật khẩu tài khoản", font_size="16px", font_weight="600", color=t.INK),
        rx.text("Đổi mật khẩu mặc định để bảo vệ tài khoản nhà hàng của bạn.", font_size="12px", color=t.MUTED, margin_top="4px"),
        rx.vstack(
            rx.vstack(
                rx.text("Mật khẩu hiện tại", font_size="13px", font_weight="500", color=t.INK),
                rx.input(
                    type="password",
                    value=S.own_pw_form["mat_khau_cu"],
                    on_change=lambda v: S.set_own_pw_field("mat_khau_cu", v),
                    placeholder="Nhập mật khẩu hiện tại",
                    width="100%",
                ),
                spacing="1",
                width="100%",
            ),
            rx.grid(
                rx.vstack(
                    rx.text("Mật khẩu mới", font_size="13px", font_weight="500", color=t.INK),
                    rx.input(
                        type="password",
                        value=S.own_pw_form["mat_khau_moi"],
                        on_change=lambda v: S.set_own_pw_field("mat_khau_moi", v),
                        placeholder="Ít nhất 6 ký tự",
                        width="100%",
                    ),
                    spacing="1",
                    width="100%",
                ),
                rx.vstack(
                    rx.text("Nhập lại mật khẩu mới", font_size="13px", font_weight="500", color=t.INK),
                    rx.input(
                        type="password",
                        value=S.own_pw_form["xac_nhan"],
                        on_change=lambda v: S.set_own_pw_field("xac_nhan", v),
                        placeholder="Nhập lại mật khẩu mới",
                        width="100%",
                    ),
                    spacing="1",
                    width="100%",
                ),
                columns=rx.breakpoints(initial="1", sm="2"),
                gap="12px",
                width="100%",
            ),
            spacing="3",
            width="100%",
            margin_top="14px",
        ),
        rx.hstack(
            ui.secondary_button(
                rx.cond(S.own_pw_saving, "Đang cập nhật…", "Đổi mật khẩu"),
                icon="key-round",
                on_click=S.change_own_password,
                disabled=S.own_pw_saving,
            ),
            justify="end",
            width="100%",
            margin_top="16px",
        ),
        padding="18px 20px",
    )


def staff_row(u: rx.Var) -> rx.Component:
    return ui.table_row(
        ui.cell(u["ten"], STAFF_COLS[0][1], font_weight="600", padding_right="8px"),
        ui.cell(u["email"], STAFF_COLS[1][1], font_size="13px", color=t.TEXT, padding_right="8px"),
        ui.cell(
            rx.select.root(
                rx.select.trigger(width="165px"),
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
                    "Đổi MK",
                    font_size="12.5px",
                    color=t.PRIMARY,
                    cursor="pointer",
                    on_click=S.open_reset_pw(u["id"], u["ten"]),
                ),
                rx.text("·", color=t.SUBTLE),
                rx.text(
                    rx.cond(u["active"] == "1", "Khóa", "Mở khóa"),
                    font_size="12.5px",
                    color=rx.cond(u["active"] == "1", t.DANGER, t.SUCCESS),
                    cursor="pointer",
                    on_click=S.toggle_staff_lock(u["id"], u["active"]),
                ),
                align="center",
                gap="8px",
                spacing="0",
                wrap="wrap",
            ),
            STAFF_COLS[3][1],
        ),
        height="56px",
    )


def staff_card() -> rx.Component:
    return ui.card(
        rx.hstack(
            rx.vstack(
                rx.text("Tài khoản nhân viên", font_size="16px", font_weight="600", color=t.INK),
                rx.text("Tạo tài khoản mới, phân vai trò, đặt lại mật khẩu hoặc khóa tài khoản nhân viên nghỉ việc.", font_size="12px", color=t.MUTED),
                spacing="0",
                gap="4px",
                align_items="start",
                flex="1",
            ),
            rx.cond(
                S.staff_status == "ok",
                ui.primary_button("+ Thêm nhân viên", on_click=S.open_add_staff, height="36px", font_size="13px"),
                rx.fragment(),
            ),
            width="100%",
            align="center",
            gap="12px",
            wrap="wrap",
            margin_bottom="16px",
        ),
        rx.match(
            S.staff_status,
            ("loading", ui.loading_state("Đang tải danh sách tài khoản...")),
            ("idle", ui.loading_state("Đang tải danh sách tài khoản...")),
            (
                "forbidden",
                ui.empty_state("Chỉ tài khoản Quản trị hệ thống mới quản lý danh sách nhân viên. Bạn vẫn có thể đổi mật khẩu cá nhân ở khung bên cạnh.", icon="lock"),
            ),
            ("error", ui.error_state("Chưa tải được danh sách tài khoản", S.staff_error, S.load_settings)),
            rx.cond(
                S.staff_rows.length() > 0,
                rx.box(rx.box(ui.table_header(STAFF_COLS), rx.foreach(S.staff_rows, staff_row), min_width="760px"), overflow_x="auto", width="100%"),
                ui.empty_state("Chưa có tài khoản nào.", icon="users"),
            ),
        ),
        padding="18px 20px",
    )


def add_staff_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Thêm tài khoản nhân viên"),
            rx.dialog.description(
                "Tạo tài khoản riêng cho nhân viên trong nhà hàng với vai trò phù hợp.",
                font_size="13px",
                color=t.MUTED,
                margin_bottom="12px",
            ),
            rx.vstack(
                rx.vstack(
                    rx.text("Họ tên nhân viên", font_size="13px", font_weight="500", color=t.INK),
                    rx.input(value=S.staff_form["ten_nguoi_dung"], on_change=lambda v: S.set_staff_field("ten_nguoi_dung", v), placeholder="VD: Lê Minh Anh", width="100%"),
                    spacing="1",
                    width="100%",
                ),
                rx.vstack(
                    rx.text("Email đăng nhập", font_size="13px", font_weight="500", color=t.INK),
                    rx.input(type="email", value=S.staff_form["email"], on_change=lambda v: S.set_staff_field("email", v), placeholder="VD: kho2@nhahang.vn", width="100%"),
                    spacing="1",
                    width="100%",
                ),
                rx.grid(
                    rx.vstack(
                        rx.text("Mật khẩu ban đầu", font_size="13px", font_weight="500", color=t.INK),
                        rx.input(type="password", value=S.staff_form["mat_khau"], on_change=lambda v: S.set_staff_field("mat_khau", v), placeholder="Ít nhất 6 ký tự", width="100%"),
                        spacing="1",
                        width="100%",
                    ),
                    rx.vstack(
                        rx.text("Vai trò", font_size="13px", font_weight="500", color=t.INK),
                        rx.select.root(
                            rx.select.trigger(width="100%"),
                            rx.select.content(*[rx.select.item(label, value=k) for k, label in ROLE_OPTIONS]),
                            value=S.staff_form["vai_tro"],
                            on_change=lambda v: S.set_staff_field("vai_tro", v),
                        ),
                        spacing="1",
                        width="100%",
                    ),
                    columns="2",
                    gap="12px",
                    width="100%",
                ),
                spacing="3",
                width="100%",
            ),
            rx.hstack(
                rx.dialog.close(ui.secondary_button("Hủy", disabled=S.staff_saving)),
                ui.primary_button(rx.cond(S.staff_saving, "Đang tạo…", "Tạo tài khoản"), on_click=S.create_staff, disabled=S.staff_saving),
                justify="end",
                gap="10px",
                margin_top="20px",
                width="100%",
            ),
            max_width="500px",
        ),
        open=S.staff_dialog_open,
        on_open_change=S.set_staff_dialog_open,
    )


def reset_pw_dialog() -> rx.Component:
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Đặt lại mật khẩu"),
            rx.dialog.description(
                "Cấp mật khẩu mới cho tài khoản “" + S.reset_pw_user_name + "”.",
                font_size="13px",
                color=t.MUTED,
                margin_bottom="12px",
            ),
            rx.vstack(
                rx.text("Mật khẩu mới", font_size="13px", font_weight="500", color=t.INK),
                rx.input(
                    type="password",
                    value=S.reset_pw_value,
                    on_change=S.set_reset_pw_value,
                    placeholder="Ít nhất 6 ký tự",
                    width="100%",
                ),
                spacing="1",
                width="100%",
            ),
            rx.hstack(
                rx.dialog.close(ui.secondary_button("Hủy", disabled=S.reset_pw_saving)),
                ui.primary_button(rx.cond(S.reset_pw_saving, "Đang lưu…", "Lưu mật khẩu mới"), on_click=S.submit_reset_pw, disabled=S.reset_pw_saving),
                justify="end",
                gap="10px",
                margin_top="20px",
                width="100%",
            ),
            max_width="440px",
        ),
        open=S.reset_pw_user_id != "",
        on_open_change=S.close_reset_pw,
    )


def daily_sim_card() -> rx.Component:
    return ui.card(
        rx.hstack(
            rx.vstack(
                rx.hstack(
                    rx.text("Công cụ giả lập dữ liệu bán hàng", font_size="15px", font_weight="600", color=t.INK),
                    ui.pill("Chỉ dùng thử nghiệm", tone="warning", border_radius="4px", font_size="11px"),
                    align="center",
                    gap="8px",
                    wrap="wrap",
                ),
                rx.text(
                    "Thu gọn mặc định để tránh ảnh hưởng kho thật của nhà hàng.",
                    font_size="12px",
                    color=t.MUTED,
                ),
                spacing="0",
                gap="3px",
                align_items="start",
                flex="1",
            ),
            rx.cond(
                S.show_sim_tools,
                ui.secondary_button("Thu gọn", icon="chevron-up", on_click=S.toggle_sim_tools, height="34px", font_size="12.5px"),
                ui.secondary_button("Mở công cụ", icon="chevron-down", on_click=S.toggle_sim_tools, height="34px", font_size="12.5px"),
            ),
            width="100%",
            align="center",
            gap="10px",
            wrap="wrap",
        ),
        rx.cond(
            S.show_sim_tools,
            rx.vstack(
                rx.box(
                    rx.text(
                        "Lưu ý: Sinh dữ liệu bán hàng mô phỏng sẽ ghi phiếu bán 3 ca và TRỪ TRỰC TIẾP vào tồn kho hiện tại. Không sử dụng khi đang vận hành dữ liệu thật.",
                        font_size="12px",
                        color=t.WARNING,
                    ),
                    background=t.WARNING_SOFT,
                    border=f"1px solid {t.WARNING_BORDER}",
                    border_radius=t.RADIUS_SM,
                    padding="8px 10px",
                    width="100%",
                ),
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
                        "Sinh đủ 7 ngày (CN → T7)",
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
                spacing="3",
                align_items="start",
                width="100%",
                margin_top="14px",
            ),
            rx.fragment(),
        ),
        padding="16px 20px",
    )


def settings_page() -> rx.Component:
    return layout(
        rx.vstack(
            ui.page_title("Cài đặt nhà hàng", "Thông tin nhà hàng, mật khẩu cá nhân, tài khoản nhân viên và tiến độ thiết lập."),
            rx.grid(
                rx.vstack(store_card(), own_password_card(), setup_progress_card(compact=False), daily_sim_card(), spacing="0", gap="20px", width="100%"),
                staff_card(),
                grid_template_columns=rx.breakpoints(initial="1fr", lg="460fr 670fr"),
                gap="20px",
                width="100%",
            ),
            setup_wizard(),
            add_staff_dialog(),
            reset_pw_dialog(),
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
                            rx.text("Thông tin nhà hàng / quán", font_size="16px", font_weight="600", color=t.INK),
                            store_field("Tên nhà hàng / quán", "ten_cua_hang", "VD: Cà phê Mộc"),
                            rx.grid(
                                store_field("Khu vực / Chi nhánh", "chi_nhanh", "VD: Cơ sở chính"),
                                store_field("Địa chỉ", "dia_chi", "VD: 12 Nguyễn Huệ, Q.1"),
                                columns="2",
                                gap="12px",
                                width="100%",
                            ),
                            rx.grid(
                                store_field("Số điện thoại", "so_dien_thoai", "VD: 0909 123 456"),
                                store_field("Giờ mở cửa", "gio_mo_cua", "VD: 07:00 - 22:00"),
                                columns="2",
                                gap="12px",
                                width="100%",
                            ),
                            ui.primary_button(
                                rx.cond(S.store_saving, "Đang lưu…", "Lưu và tiếp tục"),
                                on_click=S.wizard_save_store,
                                disabled=S.store_saving,
                                margin_top="6px",
                            ),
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
