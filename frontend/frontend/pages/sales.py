"""Trang Bán hàng (/ban-hang): chatbox lập phiếu bán hàng + chế độ nhập nhanh dạng bảng.

Nguyên tắc: AI (hoặc bộ tách câu dự phòng) chỉ LẬP PHIẾU XEM TRƯỚC. Kho chỉ bị trừ khi người dùng bấm Xác nhận,
và mỗi phiếu chỉ ghi một lần (mã phiếu cố định + khóa nút sau khi ghi).
"""

import reflex as rx

from frontend import theme as t
from frontend.components import insights, ui
from frontend.components.header import layout
from frontend.sales_parser import SHIFT_LABELS
from frontend.state import State as _AppState
from frontend.state_setup import SalesState as S

SHIFT_ITEMS = [(k, v) for k, v in SHIFT_LABELS.items()]
QUICK_COLS = "minmax(0, 2.4fr) minmax(0, 0.9fr) minmax(0, 1.1fr) minmax(0, 1fr) 32px"
ING_COLS = [("Nguyên liệu", "34%"), ("Bị trừ", "22%"), ("Tồn trước", "20%"), ("Tồn sau", "24%")]
RECENT_COLS = [("Phiếu", "30%"), ("Ngày · Ca", "20%"), ("Món", "26%"), ("Số ly", "10%"), ("Thành tiền", "14%")]


# ---------- Chat ----------

def bubble(m: rx.Var) -> rx.Component:
    is_user = m["role"] == "user"
    return rx.hstack(
        rx.cond(
            is_user,
            rx.fragment(),
            rx.center(rx.icon("bot", size=15, color=t.PRIMARY), width="28px", height="28px", border_radius="999px", background=t.PRIMARY_SOFT, flex_shrink="0"),
        ),
        rx.box(
            rx.markdown(m["text"], font_size="13.5px", color=rx.cond(is_user, "#FFFFFF", t.INK)),
            background=rx.cond(is_user, t.PRIMARY, t.SURFACE_MUTED),
            border_radius="12px",
            padding="2px 12px",
            max_width="85%",
            class_name=rx.cond(is_user, "chat-user", "chat-bot"),
        ),
        justify=rx.cond(is_user, "end", "start"),
        align="start",
        gap="8px",
        spacing="0",
        width="100%",
    )


def chat_panel() -> rx.Component:
    return ui.card(
        rx.hstack(
            ui.eyebrow_pill("CHATBOX TRỢ LÝ & BÁN HÀNG"),
            rx.cond(S.chat_mode_label != "", ui.pill(S.chat_mode_label, tone=rx.cond((S.chat_mode == "gemini") | (S.chat_mode == "server"), "success", "warning"), border_radius="4px", font_size="11px"), rx.fragment()),
            rx.spacer(),
            ui.text_link("Cuộc trò chuyện mới", on_click=S.reset_chat, font_size="12px"),
            width="100%",
            align="center",
            gap="8px",
            wrap="wrap",
        ),
        rx.box(
            rx.vstack(
                rx.foreach(S.chat_messages, bubble),
                rx.cond(
                    S.chat_sending,
                    rx.hstack(rx.spinner(size="1"), rx.text("Đang đọc câu của bạn…", font_size="12px", color=t.MUTED), align="center", gap="8px", spacing="0"),
                    rx.fragment(),
                ),
                spacing="0",
                gap="10px",
                width="100%",
            ),
            id="chat-scroll",
            height=["320px", "380px"],
            overflow_y="auto",
            margin_top="14px",
            padding_right="4px",
            width="100%",
        ),
        rx.hstack(
            rx.foreach(
                S.chat_examples,
                lambda ex: rx.box(
                    rx.text(ex, font_size="12px", color=t.TEXT, white_space="nowrap"),
                    padding="4px 10px",
                    border=f"1px solid {t.BORDER_STRONG}",
                    border_radius="999px",
                    cursor="pointer",
                    _hover={"background": t.PRIMARY_SOFT, "border_color": t.PRIMARY},
                    on_click=S.use_chat_example(ex),
                ),
            ),
            wrap="wrap",
            gap="6px",
            spacing="0",
            margin_top="12px",
            width="100%",
        ),
        rx.form(
            rx.hstack(
                rx.input(
                    value=S.chat_input,
                    on_change=S.set_chat_input,
                    placeholder="Hỏi bất cứ điều gì (pha chế, marketing, tồn kho, thuật ngữ...) hoặc nhập: ca sáng bán 30 bạc xỉu, 12 đen đá",
                    width="100%",
                    height="42px",
                    disabled=S.chat_sending,
                    aria_label="Tin nhắn bán hàng",
                ),
                ui.primary_button("Gửi", icon="send", type="submit", disabled=S.chat_sending, height="42px"),
                width="100%",
                gap="8px",
                spacing="0",
            ),
            on_submit=lambda _: S.send_chat(),
            reset_on_submit=False,
            width="100%",
            margin_top="10px",
        ),
        rx.text(
            "Trợ lý AI Gemini có thể trò chuyện tự do mọi chủ đề, tra cứu dữ liệu quán theo thời gian thực và lập phiếu bán hàng xem trước (chỉ trừ kho khi bạn bấm Xác nhận).",
            font_size="11.5px",
            color=t.MUTED,
            margin_top="8px",
        ),
        padding="18px 20px",
    )


# ---------- Nhập nhanh ----------

def quick_row(r: rx.Var) -> rx.Component:
    idx = r["idx"].to(int)
    return rx.grid(
        rx.select.root(
            rx.select.trigger(placeholder="Chọn món", width="100%"),
            rx.select.content(rx.foreach(S.sales_menu_options, lambda o: rx.select.item(o["label"], value=o["value"]))),
            value=r["ma_mon"],
            on_change=lambda v: S.set_quick_field(idx, "ma_mon", v),
        ),
        rx.input(value=r["so_ly"], on_change=lambda v: S.set_quick_field(idx, "so_ly", v), placeholder="Số ly", aria_label="Số ly", width="100%", type="number", min="0"),
        rx.select.root(
            rx.select.trigger(width="100%"),
            rx.select.content(*[rx.select.item(label, value=k) for k, label in SHIFT_ITEMS]),
            value=r["ca"],
            on_change=lambda v: S.set_quick_field(idx, "ca", v),
        ),
        rx.text(r["tien"], font_size="13px", color=t.TEXT, text_align="right"),
        rx.icon_button(rx.icon("x", size=14), variant="ghost", color=t.MUTED, on_click=S.remove_quick_row(idx), aria_label="Xóa dòng", cursor="pointer"),
        grid_template_columns=QUICK_COLS,
        gap="8px",
        width="100%",
        align_items="center",
    )


def quick_panel() -> rx.Component:
    return ui.card(
        rx.hstack(
            ui.eyebrow_pill("NHẬP NHANH THEO BẢNG"),
            rx.spacer(),
            rx.hstack(
                rx.text("Ngày bán", font_size="13px", color=t.TEXT),
                rx.input(type="date", value=S.quick_date, on_change=S.set_quick_date, width="160px", aria_label="Ngày bán"),
                rx.text("Ca", font_size="13px", color=t.TEXT),
                rx.select.root(
                    rx.select.trigger(width="120px"),
                    rx.select.content(*[rx.select.item(label, value=k) for k, label in SHIFT_ITEMS]),
                    value=S.quick_shift,
                    on_change=S.set_quick_shift,
                ),
                align="center",
                gap="8px",
                spacing="0",
                wrap="wrap",
            ),
            width="100%",
            align="center",
            gap="10px",
            wrap="wrap",
        ),
        rx.grid(
            rx.text("Món", font_size="11px", font_weight="600", color=t.SUBTLE),
            rx.text("Số ly", font_size="11px", font_weight="600", color=t.SUBTLE),
            rx.text("Ca", font_size="11px", font_weight="600", color=t.SUBTLE),
            rx.text("Thành tiền", font_size="11px", font_weight="600", color=t.SUBTLE, text_align="right"),
            rx.box(),
            grid_template_columns=QUICK_COLS,
            gap="8px",
            width="100%",
            margin_top="16px",
        ),
        rx.vstack(rx.foreach(S.quick_row_views, quick_row), spacing="0", gap="8px", width="100%", margin_top="8px"),
        rx.cond(
            S.sales_menu_options.length() == 0,
            rx.text("Chưa có món đang bán. Vào trang Thực đơn để thêm món và công thức.", font_size="12px", color=t.WARNING, margin_top="8px"),
            rx.fragment(),
        ),
        rx.hstack(
            ui.text_link("+ Thêm món", on_click=S.add_quick_row, font_size="13px"),
            rx.spacer(),
            rx.text("Tổng: " + S.quick_total, font_size="13px", font_weight="600", color=t.INK),
            ui.primary_button("Xem trước phiếu", icon="eye", on_click=S.preview_quick),
            width="100%",
            align="center",
            gap="12px",
            margin_top="16px",
            wrap="wrap",
        ),
        padding="18px 20px",
    )


# ---------- Thẻ xem trước ----------

def preview_line(ln: rx.Var) -> rx.Component:
    return rx.hstack(
        rx.text(ln["ten_mon"], font_size="13.5px", font_weight="600", color=t.INK, flex="1", min_width="0"),
        ui.pill(ln["ca_label"], tone="neutral", border_radius="4px", font_size="11px", height="21px"),
        rx.text(ln["so_ly_fmt"].to(str) + " ly", font_size="13.5px", color=t.TEXT, width="56px", text_align="right"),
        rx.text(ln["thanh_tien"], font_size="13.5px", font_weight="600", color=t.INK, width="96px", text_align="right"),
        width="100%",
        align="center",
        gap="8px",
        padding="8px 0",
        border_bottom=f"1px solid {t.BORDER}",
    )


def ing_row(r: rx.Var) -> rx.Component:
    color = rx.cond(r["tone"] == "danger", t.DANGER, rx.cond(r["tone"] == "warning", t.WARNING, t.INK))
    return ui.table_row(
        ui.cell(
            rx.vstack(
                rx.text(r["ten"], font_size="13px", font_weight="600", color=t.INK),
                rx.cond(r["note"] != "", rx.text(r["note"], font_size="11px", color=color), rx.fragment()),
                spacing="0",
                gap="1px",
                align_items="start",
            ),
            ING_COLS[0][1],
            padding_right="8px",
        ),
        ui.cell(r["used"], ING_COLS[1][1], font_size="13px", color=t.TEXT),
        ui.cell(r["before"], ING_COLS[2][1], font_size="13px", color=t.MUTED),
        ui.cell(r["after"], ING_COLS[3][1], font_size="13px", font_weight="600", color=color),
        height="46px",
        padding_x="10px",
    )


def preview_card() -> rx.Component:
    sm = S.preview_summary
    return ui.card(
        rx.hstack(
            ui.eyebrow_pill("PHIẾU XEM TRƯỚC"),
            rx.spacer(),
            rx.cond(
                S.preview_confirmed,
                ui.pill("Đã ghi vào kho", tone="success", border_radius="4px", font_size="11px"),
                ui.pill("Chưa trừ kho", tone="warning", border_radius="4px", font_size="11px"),
            ),
            width="100%",
            align="center",
        ),
        rx.hstack(
            rx.text(sm["code"], font_size="12px", color=t.MUTED),
            rx.spacer(),
            rx.hstack(
                rx.text("Ngày bán:", font_size="12px", color=t.MUTED),
                rx.input(
                    type="date",
                    value=S.preview_date,
                    on_change=S.set_preview_date,
                    disabled=S.preview_confirmed,
                    size="1",
                    width="142px",
                    aria_label="Ngày ghi phiếu bán hàng",
                ),
                align="center",
                gap="6px",
                spacing="0",
            ),
            width="100%",
            align="center",
            wrap="wrap",
            gap="8px",
            margin_top="8px",
        ),
        rx.vstack(rx.foreach(S.preview_lines, preview_line), spacing="0", width="100%", margin_top="8px"),
        rx.grid(
            rx.vstack(ui.eyebrow("Số ly"), rx.text(sm["cups"], font_size="18px", font_weight="700", color=t.INK), spacing="1", align_items="start"),
            rx.vstack(ui.eyebrow("Doanh thu"), rx.text(sm["revenue"], font_size="18px", font_weight="700", color=t.PRIMARY), spacing="1", align_items="start"),
            rx.vstack(ui.eyebrow("Tiền nguyên liệu"), rx.text(sm["cost"], font_size="15px", font_weight="600", color=t.INK), spacing="1", align_items="start"),
            rx.vstack(ui.eyebrow("Lãi gộp"), rx.text(sm["profit"], font_size="15px", font_weight="600", color=t.SUCCESS), spacing="1", align_items="start"),
            columns="2",
            gap="12px",
            width="100%",
            margin_top="14px",
        ),
        rx.text("Nguyên liệu sẽ bị trừ", font_size="13.5px", font_weight="600", color=t.INK, margin_top="16px", margin_bottom="8px"),
        rx.box(
            ui.table_header(ING_COLS, padding_x="10px", height="34px"),
            rx.foreach(S.preview_ing_rows, ing_row),
            width="100%",
            overflow_x="auto",
        ),
        rx.cond(
            S.preview_warning != "",
            rx.hstack(
                rx.icon("triangle-alert", size=16, color=t.DANGER, flex_shrink="0"),
                rx.text(S.preview_warning, font_size="12.5px", color=t.DANGER),
                align="start",
                gap="8px",
                spacing="0",
                padding="10px 12px",
                margin_top="12px",
                border=f"1px solid {t.DANGER_BORDER}",
                background=t.DANGER_SOFT,
                border_radius=t.RADIUS_SM,
                width="100%",
            ),
            rx.fragment(),
        ),
        rx.cond(
            S.preview_confirmed,
            rx.hstack(
                rx.icon("circle-check", size=18, color=t.SUCCESS),
                rx.text("Đã ghi phiếu và trừ kho. Bấm Xác nhận lần nữa cũng không trừ thêm.", font_size="13px", color=t.INK, flex="1"),
                ui.secondary_button("Phiếu mới", icon="plus", on_click=S.new_sale, height="36px"),
                width="100%",
                align="center",
                gap="10px",
                margin_top="16px",
                wrap="wrap",
            ),
            rx.hstack(
                ui.secondary_button("Sửa", icon="pencil", on_click=S.edit_preview, disabled=S.confirming),
                ui.primary_button(
                    rx.cond(S.confirming, "Đang ghi…", "Xác nhận"),
                    icon="check",
                    on_click=S.confirm_sale,
                    disabled=S.confirming,
                ),
                justify="end",
                width="100%",
                gap="10px",
                margin_top="16px",
            ),
        ),
        padding="18px 20px",
    )


def preview_area() -> rx.Component:
    return rx.cond(
        S.has_preview,
        preview_card(),
        ui.card(
            rx.vstack(
                rx.icon("receipt-text", size=28, color=t.SUBTLE),
                rx.text("Chưa có phiếu xem trước", font_size="15px", font_weight="600", color=t.INK),
                rx.text(
                    "Gõ vào chatbox hoặc dùng bảng nhập nhanh. Phiếu sẽ hiện ở đây với số ly, doanh thu, nguyên liệu bị trừ và cảnh báo thiếu kho.",
                    font_size="13px",
                    color=t.MUTED,
                    text_align="center",
                ),
                align="center",
                spacing="2",
                padding="36px 16px",
            ),
        ),
    )


def _week_day_tile(d: rx.Var) -> rx.Component:
    is_sel = d["selected"] == "1"
    has_data = d["has_data"] == "1"
    return rx.box(
        rx.hstack(
            rx.text(d["thu"], font_size="12px", font_weight="700", color=rx.cond(is_sel, "#FFFFFF", t.INK)),
            rx.spacer(),
            rx.text(d["ngay"], font_size="11px", color=rx.cond(is_sel, "#DCE8F5", t.MUTED)),
            width="100%",
            align="center",
        ),
        rx.text(d["ly"], font_size="14px", font_weight="700", color=rx.cond(is_sel, "#FFFFFF", rx.cond(has_data, t.PRIMARY, t.SUBTLE)), margin_top="6px"),
        rx.text(d["doanh_thu"], font_size="11px", color=rx.cond(is_sel, "#DCE8F5", t.MUTED), margin_top="2px"),
        padding="10px 12px",
        border_radius=t.RADIUS_SM,
        border=rx.cond(is_sel, f"1.5px solid {t.PRIMARY}", f"1px solid {t.BORDER}"),
        background=rx.cond(is_sel, t.PRIMARY, rx.cond(has_data, t.SURFACE, t.SURFACE_MUTED)),
        cursor="pointer",
        on_click=S.select_sales_week_day(d["iso"]),
        _hover={"border_color": t.PRIMARY},
    )


def recent_card() -> rx.Component:
    def row(r: rx.Var) -> rx.Component:
        return ui.table_row(
            ui.cell(r["code"], RECENT_COLS[0][1], font_size="12px", color=t.TEXT),
            ui.cell(r["date"] + " · " + r["ca"], RECENT_COLS[1][1], font_size="12px", color=t.TEXT),
            ui.cell(r["mon"], RECENT_COLS[2][1], font_size="13px"),
            ui.cell(r["ly"], RECENT_COLS[3][1], font_size="13px"),
            ui.cell(r["tien"], RECENT_COLS[4][1], font_size="13px", font_weight="600"),
            height="42px",
        )

    return ui.card(
        rx.hstack(
            rx.vstack(
                rx.hstack(
                    rx.text("Lịch sử bán hàng 7 ngày (từ Chủ nhật)", font_size="16px", font_weight="600", color=t.INK),
                    rx.cond(S.sales_week_range != "", ui.pill(S.sales_week_range, tone="primary", border_radius="4px", font_size="11px"), rx.fragment()),
                    ui.pill(S.sales_week_summary["so_ngay"], tone="neutral", border_radius="4px", font_size="11px"),
                    align="center",
                    gap="8px",
                    wrap="wrap",
                ),
                rx.text(
                    "Tổng 7 ngày: " + S.sales_week_summary["phieu"] + " phiếu · "
                    + S.sales_week_summary["ly"] + " ly · Doanh thu " + S.sales_week_summary["doanh_thu"]
                    + " (bấm vào từng ngày CN → T7 để lọc).",
                    font_size="12.5px",
                    color=t.MUTED,
                ),
                spacing="0",
                gap="4px",
                align_items="start",
            ),
            rx.spacer(),
            rx.hstack(
                rx.cond(
                    S.sales_week_selected_day != "",
                    ui.text_link("Xem tất cả 7 ngày", on_click=S.select_sales_week_day(""), font_size="12px"),
                    rx.fragment(),
                ),
                rx.cond(
                    S.can_manage_store,
                    ui.secondary_button(
                        rx.cond(S.sales_week_generating, "Đang sinh…", "Mô phỏng 7 ngày (mẫu)"),
                        icon="flask-conical",
                        on_click=S.set_sales_week_confirm_open(True),
                        disabled=S.sales_week_generating,
                        height="34px",
                        font_size="12.5px",
                    ),
                    rx.fragment(),
                ),
                ui.secondary_button("Tải lại", icon="rotate-cw", on_click=S.load_sales_page, height="34px", font_size="12.5px"),
                align="center",
                gap="8px",
                wrap="wrap",
            ),
            width="100%",
            align="center",
            gap="12px",
            wrap="wrap",
            margin_bottom="14px",
        ),
        rx.cond(
            S.sales_week_day_cards.length() > 0,
            rx.grid(
                rx.foreach(S.sales_week_day_cards, _week_day_tile),
                columns=rx.breakpoints(initial="2", sm="4", lg="7"),
                gap="10px",
                width="100%",
                margin_bottom="16px",
            ),
            rx.fragment(),
        ),
        rx.cond(
            S.recent_sale_rows.length() > 0,
            rx.box(rx.box(ui.table_header(RECENT_COLS), rx.foreach(S.recent_sale_rows, row), min_width="640px"), overflow_x="auto", width="100%"),
            ui.empty_state("Chưa có phiếu bán hàng nào trong khoảng ngày đã chọn.", icon="receipt"),
        ),
        padding="17px 20px 12px 20px",
    )


def sim_week_confirm_dialog() -> rx.Component:
    return rx.alert_dialog.root(
        rx.alert_dialog.content(
            rx.alert_dialog.title("Sinh dữ liệu bán hàng mẫu 7 ngày?"),
            rx.alert_dialog.description(
                "Đây là công cụ thử nghiệm dành cho Quản lý: hệ thống sẽ tạo phiếu bán hàng giả lập cho các ngày còn trống trong tuần (CN → T7) và trừ tồn kho tương ứng. "
                "Không nên bấm khi quán đang vận hành bán hàng thật.",
                font_size="13.5px",
            ),
            rx.hstack(
                rx.alert_dialog.cancel(ui.secondary_button("Hủy")),
                rx.alert_dialog.action(
                    ui.primary_button(
                        "Xác nhận tạo dữ liệu mẫu",
                        background=t.WARNING,
                        on_click=S.generate_sales_week_from_sunday,
                    )
                ),
                justify="end",
                gap="10px",
                margin_top="20px",
            ),
        ),
        open=S.sales_week_confirm_open,
        on_open_change=S.set_sales_week_confirm_open,
    )


def sales_page() -> rx.Component:
    return layout(
        rx.vstack(
            ui.page_title(
                "Bán hàng",
                "Ghi số ly bán mỗi ca bằng chatbox hoặc bảng nhập nhanh. Xác nhận thì kho tự trừ theo công thức.",
                rx.hstack(
                    rx.cond(
                        _AppState.can_manage_store,
                        insights.import_button("ban-hang", "Nhập lịch sử bán từ Excel"),
                        rx.fragment(),
                    ),
                    insights.excel_button("ban-hang", "Xuất Excel"),
                    gap="10px",
                    wrap="wrap",
                ),
            ),
            ui.underline_tabs([("chat", "Chatbox"), ("nhanh", "Nhập nhanh")], S.sales_tab, S.set_sales_tab, gap="48px", margin_bottom="21px"),
            rx.grid(
                rx.box(rx.cond(S.sales_tab == "chat", chat_panel(), quick_panel()), width="100%", min_width="0"),
                rx.box(preview_area(), width="100%", min_width="0"),
                grid_template_columns=rx.breakpoints(initial="1fr", lg="1fr 1fr"),
                gap="20px",
                width="100%",
                margin_bottom="20px",
            ),
            recent_card(),
            sim_week_confirm_dialog(),
            insights.import_dialog(),
            rx.script(
                "(()=>{if(window.__chatScrollObs){window.__chatScrollObs.disconnect();}"
                "const bind=()=>{const b=document.getElementById('chat-scroll');if(!b)return false;"
                "const obs=new MutationObserver(()=>{b.scrollTop=b.scrollHeight;});"
                "obs.observe(b,{childList:true,subtree:true});window.__chatScrollObs=obs;b.scrollTop=b.scrollHeight;return true;};"
                "if(!bind()){setTimeout(bind,300);}})();"
            ),
            spacing="0",
            width="100%",
        ),
        active_page="ban-hang",
    )
