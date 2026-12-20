"""Giao diện cho Cải thiện số 4 (độ chính xác dự báo) và số 7 (nhập / xuất Excel)."""

import reflex as rx

from frontend import insights as ins
from frontend import theme as t
from frontend.components import ui
from frontend.state_insights import AccuracyState, ExcelState

A = AccuracyState.acc


# ==============================================================================
# CẢI THIỆN SỐ 4: ĐỘ CHÍNH XÁC DỰ BÁO
# ==============================================================================

def _metric(label: str, value, hint, color=t.INK) -> rx.Component:
    return rx.vstack(
        rx.text(label, font_size="12px", font_weight="500", color=t.MUTED),
        rx.text(value, font_size="26px", font_weight="700", color=color, line_height="32px"),
        rx.text(hint, font_size="11.5px", color=t.MUTED),
        spacing="0",
        gap="2px",
        align_items="start",
        padding="12px 14px",
        border_radius=t.RADIUS_SM,
        background=t.SURFACE_MUTED,
        width="100%",
    )


def _source_badge() -> rx.Component:
    return rx.tooltip(
        ui.pill(A["source_label"].to(str), tone="neutral", border_radius="4px", font_size="11px", cursor="help"),
        content=A["source_note"].to(str),
        max_width="320px",
    )


def _daily_chart(height: int = 170) -> rx.Component:
    return rx.recharts.line_chart(
        rx.recharts.cartesian_grid(vertical=False, stroke=t.BORDER),
        rx.recharts.x_axis(data_key="t", axis_line=False, tick_line=False, tick={"fontSize": 10, "fill": t.MUTED}, interval="preserveStartEnd"),
        rx.recharts.y_axis(axis_line=False, tick_line=False, tick={"fontSize": 10, "fill": t.MUTED}, width=34, unit="%"),
        rx.recharts.graphing_tooltip(),
        rx.recharts.legend(icon_size=10, wrapper_style={"fontSize": 12}),
        rx.recharts.line(data_key="ai", name="Sai số AI", stroke=t.PRIMARY, stroke_width=2, dot=False, type_="monotone"),
        rx.recharts.line(
            data_key="cu", name="Sai số cách TB 7 ngày (Excel)", stroke=t.SUBTLE, stroke_width=2,
            stroke_dasharray="4 4", dot=False, type_="monotone",
        ),
        data=A["daily"].to(list[dict]),
        height=height,
        width="100%",
        margin={"top": 10, "right": 8, "left": 0, "bottom": 0},
    )


def accuracy_dashboard_card() -> rx.Component:
    """Thẻ trên Tổng quan: AI dự báo đúng bao nhiêu % so với số bán thật, so với cách tính kiểu Excel."""
    body = rx.grid(
        rx.vstack(
            rx.hstack(
                rx.text(A["accuracy_fmt"].to(str), font_size="40px", font_weight="700", color=t.INK, line_height="46px"),
                ui.pill(A["grade"].to(str), tone=A["tone"].to(str), border_radius="4px", font_size="11px"),
                align="center",
                gap="10px",
            ),
            rx.text("Độ chính xác của dự báo AI so với số bán thực tế", font_size="12px", color=t.MUTED),
            rx.grid(
                _metric("Sai số AI (MAPE)", A["mape_fmt"].to(str), "Lệch trung bình mỗi ngày", t.PRIMARY),
                _metric("Nếu tự tính bằng Excel", A["old_fmt"].to(str), "Trung bình 7 ngày gần nhất"),
                columns="2",
                gap="10px",
                width="100%",
                margin_top="12px",
            ),
            rx.cond(
                A["ai_better"].to(bool),
                rx.hstack(
                    rx.icon("trending-down", size=16, color=t.SUCCESS),
                    rx.text("AI giảm ", A["gain_fmt"].to(str), " sai số so với cách làm thủ công", font_size="12.5px", font_weight="600", color=t.SUCCESS),
                    align="center",
                    gap="6px",
                    margin_top="10px",
                ),
                rx.fragment(),
            ),
            spacing="0",
            align_items="start",
            width="100%",
        ),
        rx.box(_daily_chart(), width="100%"),
        grid_template_columns=rx.breakpoints(initial="1fr", md="5fr 7fr"),
        gap="20px",
        width="100%",
        margin_top="14px",
    )
    return ui.card(
        rx.hstack(
            rx.vstack(
                rx.hstack(
                    rx.text("Độ chính xác dự báo", font_size="16px", font_weight="600", color=t.INK),
                    ui.info_tip("mape"),
                    align="center",
                    gap="6px",
                ),
                rx.text(A["period"].to(str), " · ", A["days"].to(str), " ngày đối chiếu", font_size="12px", color=t.MUTED),
                spacing="0",
                gap="4px",
                align_items="start",
            ),
            rx.spacer(),
            _source_badge(),
            ui.text_link("Xem từng nguyên liệu  →", href="/forecast#do-chinh-xac", font_size="12px", white_space="pre"),
            width="100%",
            align="center",
            gap="10px",
            wrap="wrap",
        ),
        rx.match(
            AccuracyState.acc_status,
            ("error", ui.error_state("Chưa tải được độ chính xác dự báo", AccuracyState.acc_error, AccuracyState.load_accuracy)),
            ("ok", rx.cond(A["has_data"].to(bool), body, ui.empty_state(A["source_note"].to(str), "chart-no-axes-combined"))),
            ui.loading_state("Đang đối chiếu dự báo với số bán thực tế..."),
        ),
        rx.cond(
            (AccuracyState.acc_status == "ok") & A["has_data"].to(bool),
            rx.text(A["summary"].to(str), font_size="12px", color=t.TEXT, margin_top="12px", line_height="18px"),
            rx.fragment(),
        ),
        padding="16px 20px 18px 20px",
        margin_bottom="20px",
    )


ACC_COLS = [("Nguyên liệu", "30%"), ("Mô hình", "16%"), ("Sai số AI", "11%"), ("Cách TB 7 ngày", "13%"), ("Độ chính xác", "15%"), ("Nhận xét", "15%")]


def _acc_row(r: rx.Var) -> rx.Component:
    selected = AccuracyState.acc_detail_id == r["id"].to(str)
    return ui.table_row(
        ui.cell(
            rx.vstack(
                rx.text(r["ten"], font_size="13px", font_weight="600", color=t.INK),
                rx.text("Thực tế ", r["tong_tt"], " · Dự báo ", r["tong_db"], font_size="11px", color=t.MUTED),
                spacing="0",
                gap="2px",
                align_items="start",
            ),
            ACC_COLS[0][1],
            padding_right="10px",
        ),
        ui.cell(r["mo_hinh"], ACC_COLS[1][1], font_size="11.5px", color=t.TEXT),
        ui.cell(r["mape_fmt"], ACC_COLS[2][1], font_size="13px", font_weight="600", color=t.PRIMARY),
        ui.cell(r["cu_fmt"], ACC_COLS[3][1], font_size="13px", color=t.MUTED),
        ui.cell(
            rx.vstack(
                ui.pill(r["chinh_xac_fmt"], tone=r["tone"], border_radius="4px", font_size="11px"),
                rx.box(
                    rx.box(height="4px", width=r["bar"].to(str) + "%", background=t.PRIMARY, border_radius="999px"),
                    height="4px", width="90%", background=t.BORDER, border_radius="999px",
                ),
                spacing="0",
                gap="4px",
                align_items="start",
            ),
            ACC_COLS[4][1],
        ),
        ui.cell(r["nhan_xet"], ACC_COLS[5][1], font_size="11.5px", color=t.TEXT),
        height="58px",
        cursor="pointer",
        background=rx.cond(selected, t.PRIMARY_TINT, "transparent"),
        on_click=AccuracyState.select_acc_ingredient(r["id"].to(str)),
        _hover={"background": t.PRIMARY_TINT},
    )


def accuracy_section() -> rx.Component:
    """Khối đầy đủ trên trang Dự báo: chọn số ngày, biểu đồ thực tế / AI / cách cũ và bảng từng nguyên liệu."""
    detail_chart = rx.recharts.line_chart(
        rx.recharts.cartesian_grid(vertical=False, stroke=t.BORDER),
        rx.recharts.x_axis(data_key="t", axis_line=False, tick_line=False, tick={"fontSize": 10, "fill": t.MUTED}, interval="preserveStartEnd"),
        rx.recharts.y_axis(axis_line=False, tick_line=False, tick={"fontSize": 10, "fill": t.MUTED}, width=40),
        rx.recharts.graphing_tooltip(),
        rx.recharts.legend(icon_size=10, wrapper_style={"fontSize": 12}),
        rx.recharts.line(data_key="thuc_te", name="Thực tế", stroke=t.INK, stroke_width=2, dot={"r": 2}, type_="monotone"),
        rx.recharts.line(data_key="ai", name="AI dự báo", stroke=t.PRIMARY, stroke_width=2, dot=False, type_="monotone"),
        rx.recharts.line(data_key="cu", name="Cách TB 7 ngày", stroke=t.SUBTLE, stroke_width=2, stroke_dasharray="4 4", dot=False, type_="monotone"),
        data=A["detail"].to(list[dict]),
        height=240,
        width="100%",
        margin={"top": 10, "right": 8, "left": 0, "bottom": 0},
    )
    content = rx.vstack(
        rx.grid(
            _metric("Độ chính xác AI", A["accuracy_fmt"].to(str), A["grade"].to(str), t.SUCCESS),
            _metric("Sai số AI (MAPE)", A["mape_fmt"].to(str), "Càng thấp càng tốt", t.PRIMARY),
            _metric("Sai số nếu tính bằng Excel", A["old_fmt"].to(str), "Trung bình 7 ngày gần nhất"),
            _metric("AI giảm sai số", A["gain_fmt"].to(str), "So với cách làm thủ công", t.SUCCESS),
            columns=rx.breakpoints(initial="2", md="4"),
            gap="12px",
            width="100%",
        ),
        rx.text(A["summary"].to(str), font_size="13px", color=t.TEXT, line_height="19px"),
        rx.grid(
            rx.box(
                rx.text("Sai số mỗi ngày (trung bình các nguyên liệu)", font_size="13px", font_weight="600", color=t.INK, margin_bottom="6px"),
                _daily_chart(240),
                width="100%",
            ),
            rx.box(
                rx.text("Thực tế so với dự báo: ", AccuracyState.acc_detail_name, font_size="13px", font_weight="600", color=t.INK, margin_bottom="6px"),
                detail_chart,
                width="100%",
            ),
            grid_template_columns=rx.breakpoints(initial="1fr", lg="1fr 1fr"),
            gap="20px",
            width="100%",
        ),
        rx.text("Bấm vào một nguyên liệu để xem biểu đồ thực tế và dự báo từng ngày.", font_size="12px", color=t.MUTED),
        rx.box(
            ui.table_header(ACC_COLS),
            rx.foreach(A["rows"].to(list[dict]), _acc_row),
            overflow_x="auto",
            width="100%",
        ),
        width="100%",
        spacing="0",
        gap="16px",
    )
    return ui.card(
        rx.hstack(
            rx.vstack(
                rx.hstack(
                    rx.text("Độ chính xác dự báo so với thực tế", font_size="18px", font_weight="700", color=t.INK),
                    ui.info_tip("mape"),
                    align="center",
                    gap="6px",
                ),
                rx.text(
                    "Hôm trước AI dự báo bao nhiêu, thực tế quán dùng bao nhiêu. ",
                    A["period"].to(str),
                    font_size="13px",
                    color=t.MUTED,
                ),
                spacing="0",
                gap="4px",
                align_items="start",
            ),
            rx.spacer(),
            _source_badge(),
            rx.select(
                ["14", "28", "56", "90"],
                value=AccuracyState.acc_days,
                on_change=AccuracyState.set_acc_days,
                size="2",
            ),
            rx.text("ngày", font_size="13px", color=t.MUTED),
            excel_button("do-chinh-xac", "Xuất Excel"),
            width="100%",
            align="center",
            gap="10px",
            wrap="wrap",
            margin_bottom="16px",
        ),
        rx.match(
            AccuracyState.acc_status,
            ("error", ui.error_state("Chưa tải được độ chính xác dự báo", AccuracyState.acc_error, AccuracyState.load_accuracy)),
            ("ok", rx.cond(A["has_data"].to(bool), content, ui.empty_state(A["source_note"].to(str), "chart-no-axes-combined"))),
            ui.loading_state("Đang đối chiếu dự báo với số bán thực tế..."),
        ),
        id="do-chinh-xac",
        margin_bottom="20px",
    )


# ==============================================================================
# CẢI THIỆN SỐ 7: NHẬP / XUẤT EXCEL
# ==============================================================================

def excel_button(loai: str, label: str = "Xuất Excel") -> rx.Component:
    """Nút xuất nhanh 1 loại báo cáo."""
    return ui.secondary_button(
        rx.cond(ExcelState.exporting == loai, "Đang xuất…", label),
        icon="file-spreadsheet",
        on_click=ExcelState.export_excel(loai),
        disabled=ExcelState.exporting != "",
        height="36px",
        font_size="13px",
        gap="6px",
    )


def export_menu(label: str = "Xuất Excel") -> rx.Component:
    """Menu chọn loại báo cáo cần xuất ra Excel."""
    return rx.menu.root(
        rx.menu.trigger(
            ui.secondary_button(
                rx.cond(ExcelState.exporting != "", "Đang xuất…", label),
                icon="file-spreadsheet",
                disabled=ExcelState.exporting != "",
                gap="6px",
            ),
        ),
        rx.menu.content(
            *[
                rx.menu.item(
                    rx.hstack(rx.icon("file-down", size=15), rx.text(text), align="center", gap="8px"),
                    on_click=ExcelState.export_excel(loai),
                )
                for loai, text in ins.EXPORT_OPTIONS
            ],
        ),
    )


def import_button(kind: str = "nguyen-lieu", label: str = "Nhập từ Excel") -> rx.Component:
    return ui.secondary_button(label, icon="file-up", on_click=ExcelState.open_import(kind), gap="6px")


def _kind_option(kind: str, text: str) -> rx.Component:
    active = ExcelState.imp_kind == kind
    disabled = (kind == "ban-hang") & ~ExcelState.imp_can_import_sales
    return rx.box(
        rx.text(text, font_size="13px", font_weight="600"),
        padding="8px 14px",
        border_radius=t.RADIUS_SM,
        border="1px solid",
        border_color=rx.cond(active, t.PRIMARY, t.BORDER_STRONG),
        background=rx.cond(active, t.PRIMARY_SOFT, t.SURFACE),
        color=rx.cond(active, t.PRIMARY, t.INK),
        opacity=rx.cond(disabled, "0.5", "1"),
        cursor=rx.cond(disabled, "not-allowed", "pointer"),
        on_click=rx.cond(disabled, rx.toast.info("Chỉ Quản lý hoặc Quản trị được nhập lịch sử bán hàng."), ExcelState.set_imp_kind(kind)),
    )


def _error_row(e: rx.Var) -> rx.Component:
    return rx.hstack(
        rx.text("Dòng " + e["dong"].to(str), font_size="12px", font_weight="600", color=t.DANGER, width="70px", flex_shrink="0"),
        rx.text(e["cot"], font_size="12px", color=t.TEXT, width="120px", flex_shrink="0"),
        rx.text(e["noi_dung"], font_size="12px", color=t.TEXT),
        width="100%",
        align="start",
        padding="6px 0",
        border_bottom=f"1px solid {t.BORDER}",
    )


def _preview_row(p: rx.Var) -> rx.Component:
    return rx.hstack(
        rx.text(p["dong"].to(str), font_size="11px", color=t.SUBTLE, width="28px", flex_shrink="0"),
        ui.pill(p["hanh_dong"], tone=p["tone"], border_radius="4px", font_size="10.5px", height="22px"),
        rx.vstack(
            rx.text(p["ten"], font_size="12.5px", font_weight="600", color=t.INK),
            rx.text(p["info"], font_size="11.5px", color=t.MUTED),
            spacing="0",
            align_items="start",
        ),
        width="100%",
        align="center",
        gap="8px",
        padding="6px 0",
        border_bottom=f"1px solid {t.BORDER}",
    )


def _import_result() -> rx.Component:
    R = ExcelState.imp_result
    return rx.cond(
        R.contains("message"),
        rx.vstack(
            rx.box(
                rx.text(R["message"].to(str), font_size="13px", font_weight="600",
                        color=rx.cond(R["ok"].to(bool), t.SUCCESS, t.DANGER)),
                rx.text("Cột nhận diện được: ", R["columns"].to(str), font_size="11.5px", color=t.MUTED, margin_top="4px"),
                padding="10px 12px",
                border_radius=t.RADIUS_SM,
                background=rx.cond(R["ok"].to(bool), t.SUCCESS_SOFT, t.DANGER_SOFT),
                border="1px solid",
                border_color=rx.cond(R["ok"].to(bool), t.SUCCESS_BORDER, t.DANGER_BORDER),
                width="100%",
            ),
            rx.grid(
                *[
                    rx.vstack(
                        rx.text(lbl, font_size="11px", color=t.MUTED),
                        rx.text(R[key].to(str), font_size="18px", font_weight="700", color=color),
                        spacing="0",
                        align_items="start",
                        padding="8px 10px",
                        background=t.SURFACE_MUTED,
                        border_radius=t.RADIUS_SM,
                    )
                    for lbl, key, color in [
                        ("Tổng dòng", "total", t.INK),
                        ("Thêm mới", "added", t.SUCCESS),
                        ("Cập nhật", "updated", t.PRIMARY),
                        ("Bỏ qua", "skipped", t.MUTED),
                        ("Dòng lỗi", "errors_count", t.DANGER),
                    ]
                ],
                columns="5",
                gap="8px",
                width="100%",
            ),
            rx.cond(
                R["errors_count"].to(int) > 0,
                rx.box(
                    rx.text("Cần sửa trong file Excel:", font_size="12.5px", font_weight="600", color=t.INK, margin_bottom="4px"),
                    rx.foreach(R["errors"].to(list[dict]), _error_row),
                    max_height="220px",
                    overflow_y="auto",
                    width="100%",
                ),
                rx.box(
                    rx.text("Xem trước (tối đa 20 dòng):", font_size="12.5px", font_weight="600", color=t.INK, margin_bottom="4px"),
                    rx.foreach(R["preview"].to(list[dict]), _preview_row),
                    max_height="220px",
                    overflow_y="auto",
                    width="100%",
                ),
            ),
            width="100%",
            spacing="0",
            gap="12px",
        ),
        rx.fragment(),
    )


def import_dialog() -> rx.Component:
    R = ExcelState.imp_result
    return rx.dialog.root(
        rx.dialog.content(
            rx.dialog.title("Nhập dữ liệu từ Excel"),
            rx.dialog.description(
                "Hệ thống kiểm tra toàn bộ file trước. Còn dòng lỗi thì không ghi dòng nào và chỉ rõ dòng, cột cần sửa.",
                font_size="13px",
                color=t.MUTED,
                margin_bottom="12px",
            ),
            rx.vstack(
                rx.hstack(*[_kind_option(k, v) for k, v in ins.IMPORT_KINDS.items()], gap="8px", wrap="wrap"),
                rx.hstack(
                    rx.text(ExcelState.imp_hint, font_size="12px", color=t.TEXT, flex="1"),
                    ui.text_link("Tải file mẫu", on_click=ExcelState.download_template, font_size="12px", white_space="nowrap"),
                    width="100%",
                    align="start",
                    gap="12px",
                ),
                rx.upload(
                    rx.vstack(
                        rx.icon("file-spreadsheet", size=26, color=t.PRIMARY),
                        rx.cond(
                            ExcelState.imp_file_name != "",
                            rx.text(ExcelState.imp_file_name, font_size="13px", font_weight="600", color=t.INK),
                            rx.text("Kéo thả file .xlsx / .csv vào đây hoặc bấm để chọn", font_size="13px", color=t.TEXT),
                        ),
                        rx.text("Tối đa 5 MB · đọc sheet đầu tiên", font_size="11px", color=t.MUTED),
                        align="center",
                        spacing="1",
                    ),
                    id="excel_upload",
                    accept={
                        ins.XLSX_MIME: [".xlsx"],
                        "text/csv": [".csv"],
                    },
                    max_files=1,
                    multiple=False,
                    on_drop=ExcelState.handle_upload(rx.upload_files(upload_id="excel_upload")),
                    border=f"1.5px dashed {t.BORDER_STRONG}",
                    border_radius=t.RADIUS,
                    padding="22px",
                    width="100%",
                    cursor="pointer",
                    background=t.SURFACE_MUTED,
                ),
                rx.cond(
                    ExcelState.imp_busy,
                    rx.hstack(rx.spinner(size="2"), rx.text("Đang kiểm tra file...", font_size="13px", color=t.MUTED), align="center", gap="8px"),
                    rx.fragment(),
                ),
                rx.cond(
                    ExcelState.imp_error != "",
                    rx.text(ExcelState.imp_error, font_size="13px", color=t.DANGER),
                    rx.fragment(),
                ),
                _import_result(),
                rx.hstack(
                    rx.spacer(),
                    rx.dialog.close(ui.secondary_button("Đóng")),
                    ui.primary_button(
                        rx.cond(ExcelState.imp_busy, "Đang ghi…", "Xác nhận nhập"),
                        on_click=ExcelState.confirm_import,
                        disabled=~R["can_confirm"].to(bool) | ExcelState.imp_busy,
                        opacity=rx.cond(R["can_confirm"].to(bool) & ~ExcelState.imp_busy, "1", "0.45"),
                        cursor=rx.cond(R["can_confirm"].to(bool), "pointer", "not-allowed"),
                    ),
                    width="100%",
                    gap="10px",
                    margin_top="4px",
                ),
                width="100%",
                spacing="0",
                gap="14px",
            ),
            max_width="680px",
        ),
        open=ExcelState.imp_open,
        on_open_change=ExcelState.set_imp_open,
    )
