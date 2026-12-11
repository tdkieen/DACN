"""Tuần 9 · Trang Trợ lý AI (AI Procurement Agent: LLM + Tool Calling).

Không có frame Figma riêng cho màn này, nên dựng lại bằng đúng bộ khối của các màn đã có
(thẻ trắng, nhãn eyebrow, panel navy, pill trạng thái) để đồng bộ giao diện.
"""

import reflex as rx

from frontend import theme as t
from frontend.components import ui
from frontend.components.header import layout
from frontend.state_workflow import AgentState as S

LOG_COLS = [("Thời gian", "17%"), ("Yêu cầu", "38%"), ("Mô hình", "15%"), ("Bước", "8%"), ("Phiếu tạo ra", "14%"), ("Xử lý", "8%")]


def mock_badge(flag) -> rx.Component:
    return rx.cond(flag, ui.pill("Dữ liệu mẫu", tone="warning", border_radius="4px", font_size="11px"), rx.fragment())


# ---------- Cột trái: yêu cầu + kết quả ----------

def request_card() -> rx.Component:
    return ui.card(
        rx.hstack(
            ui.eyebrow_pill("YÊU CẦU CHO AGENT"),
            rx.spacer(),
            rx.cond(~S.can_run_agent, ui.pill("Chỉ xem", tone="neutral", border_radius="4px", font_size="11px"), rx.fragment()),
            width="100%",
            align="center",
        ),
        rx.hstack(
            rx.foreach(
                S.preset_chips,
                lambda c: rx.box(
                    rx.text(c["label"], font_size="12px", font_weight="500", color=t.TEXT, white_space="nowrap"),
                    padding="5px 10px",
                    border=f"1px solid {t.BORDER_STRONG}",
                    border_radius="999px",
                    cursor="pointer",
                    background=t.SURFACE,
                    _hover={"background": t.PRIMARY_SOFT, "border_color": t.PRIMARY},
                    on_click=S.use_prompt_preset(c["idx"].to(int)),
                ),
            ),
            wrap="wrap",
            gap="8px",
            spacing="0",
            margin_top="14px",
        ),
        rx.text_area(
            value=S.agent_prompt,
            on_change=S.set_agent_prompt,
            placeholder="Ví dụ: Lập đề xuất cho các nguyên liệu sắp hết, ưu tiên nhà cung cấp giao nhanh...",
            width="100%",
            min_height="92px",
            margin_top="12px",
            disabled=S.agent_running,
        ),
        rx.grid(
            rx.vstack(
                ui.field_label("Phạm vi nguyên liệu"),
                rx.select.root(
                    rx.select.trigger(width="100%"),
                    rx.select.content(
                        rx.foreach(S.agent_ingredient_options, lambda o: rx.select.item(o["label"], value=o["value"])),
                    ),
                    value=S.agent_ingredient,
                    on_change=S.set_agent_ingredient,
                    disabled=S.agent_running,
                ),
                spacing="0",
                width="100%",
            ),
            rx.vstack(
                rx.hstack(
                    rx.switch(checked=S.agent_create_proposal, on_change=S.set_agent_create_proposal, disabled=S.agent_running),
                    rx.text("Cho phép tạo phiếu Chờ duyệt", font_size="13px", color=t.TEXT),
                    align="center",
                    gap="8px",
                    spacing="0",
                ),
                rx.hstack(
                    rx.switch(checked=S.agent_deep_model, on_change=S.set_agent_deep_model, disabled=S.agent_running),
                    rx.text("Dùng mô hình suy luận sâu", font_size="13px", color=t.TEXT),
                    align="center",
                    gap="8px",
                    spacing="0",
                ),
                spacing="0",
                gap="10px",
                padding_top="18px",
            ),
            columns=rx.breakpoints(initial="1", md="2"),
            gap="16px",
            width="100%",
            margin_top="14px",
        ),
        rx.hstack(
            rx.text("Agent chỉ đọc dữ liệu và tạo phiếu ở trạng thái Chờ duyệt. Không có tool đặt hàng hay thanh toán.", font_size="12px", color=t.MUTED, flex="1"),
            ui.primary_button(
                rx.cond(S.agent_running, "Agent đang chạy…", "Chạy AI Agent"),
                icon="sparkles",
                on_click=S.run_agent,
                disabled=S.agent_running | ~S.can_run_agent,
                white_space="nowrap",
            ),
            width="100%",
            align="center",
            gap="16px",
            margin_top="18px",
            wrap="wrap",
        ),
        padding="18px 20px 20px 20px",
    )


def running_card() -> rx.Component:
    """Trong lúc chờ: hiển thị các bước Agent sẽ đi qua để người dùng biết hệ thống đang làm gì."""
    steps = [
        "Đọc cảnh báo tồn kho (mức cần đặt thêm, lô sắp hết hạn)",
        "Đọc dự báo nhu cầu 7 ngày từ mô hình ML",
        "Chấm điểm tổng hợp cho nhà cung cấp",
        "Tổng hợp lý do và tạo phiếu Chờ duyệt",
    ]
    return ui.card(
        rx.hstack(rx.spinner(size="2"), rx.text("Agent đang suy luận và gọi tool…", font_size="15px", font_weight="600", color=t.INK), align="center", gap="10px", spacing="0"),
        rx.vstack(
            *[
                rx.hstack(
                    rx.center(rx.text(f"{i + 1:02d}", font_size="11px", font_weight="600", color=t.MUTED), width="28px", height="28px", border_radius="999px", background=t.SURFACE_MUTED),
                    rx.text(txt, font_size="13px", color=t.TEXT),
                    align="center",
                    gap="10px",
                    spacing="0",
                    opacity=str(1 - i * 0.15),
                )
                for i, txt in enumerate(steps)
            ],
            spacing="0",
            gap="10px",
            margin_top="16px",
            align_items="start",
        ),
        rx.text("Thường mất 2 đến 20 giây tùy chế độ chạy.", font_size="12px", color=t.MUTED, margin_top="14px"),
        padding="18px 20px",
    )


def step_item(s: rx.Var) -> rx.Component:
    return rx.hstack(
        rx.vstack(
            rx.center(
                rx.text(s["buoc"].to_string(), font_size="12px", font_weight="700", color=rx.cond(s["is_write"], "#FFFFFF", t.PRIMARY)),
                width="28px",
                height="28px",
                border_radius="999px",
                background=rx.cond(s["is_write"], t.PRIMARY, t.PRIMARY_SOFT),
                flex_shrink="0",
            ),
            rx.box(width="2px", flex="1", min_height="14px", background=t.BORDER),
            spacing="0",
            align="center",
            align_self="stretch",
        ),
        rx.vstack(
            rx.hstack(
                rx.text(s["title"], font_size="13.5px", font_weight="600", color=t.INK),
                ui.pill(s["model"], tone="navy", border_radius="4px", font_size="10.5px", height="21px"),
                align="center",
                gap="8px",
                spacing="0",
                wrap="wrap",
            ),
            rx.text(s["summary"], font_size="13px", color=t.TEXT, line_height="18px"),
            spacing="0",
            gap="4px",
            align_items="start",
            padding_bottom="12px",
            width="100%",
            min_width="0",
        ),
        align="start",
        gap="12px",
        spacing="0",
        width="100%",
    )


def result_card() -> rx.Component:
    r = S.agent_result
    return ui.card(
        rx.hstack(
            ui.eyebrow_pill("KẾT QUẢ LẦN CHẠY"),
            mock_badge(S.agent_is_mock),
            rx.spacer(),
            ui.pill(r["mode_label"].to(str), tone=r["mode_tone"].to(str), border_radius="4px", font_size="11px"),
            width="100%",
            align="center",
            gap="8px",
            wrap="wrap",
        ),
        rx.grid(
            rx.vstack(ui.eyebrow("Mô hình LLM"), rx.text(r["llm"].to(str), font_size="14px", font_weight="600", color=t.INK), spacing="1", align_items="start"),
            rx.vstack(ui.eyebrow("Số bước"), rx.text(r["n_steps"].to_string() + " bước", font_size="14px", font_weight="600", color=t.INK), spacing="1", align_items="start"),
            rx.vstack(ui.eyebrow("Thời gian xử lý"), rx.text(r["duration"].to(str), font_size="14px", font_weight="600", color=t.INK), spacing="1", align_items="start"),
            rx.vstack(ui.eyebrow("Đề xuất"), rx.text(r["n_items"].to_string() + " mặt hàng · " + r["total_fmt"].to(str), font_size="14px", font_weight="600", color=t.INK), spacing="1", align_items="start"),
            columns=rx.breakpoints(initial="2", md="4"),
            gap="14px",
            width="100%",
            margin_top="16px",
        ),
        rx.box(
            rx.text("Danh sách nguyên liệu đề xuất", font_size="12px", font_weight="600", color=t.PRIMARY, margin_bottom="4px"),
            rx.markdown(r["answer"].to(str), font_size="13px", color=t.TEXT),
            background=t.PRIMARY_TINT,
            border_radius=t.RADIUS_SM,
            padding="12px 14px",
            margin_top="16px",
            width="100%",
        ),
        rx.cond(
            r["proposal_id"].to(int) > 0,
            rx.hstack(
                rx.icon("file-check-2", size=18, color=t.PRIMARY),
                rx.text("Đã tạo phiếu " + r["proposal_code"].to(str) + " ở trạng thái Chờ duyệt. Quản lý cần xem và quyết định.", font_size="13px", color=t.INK, flex="1"),
                ui.primary_button("Mở phiếu  →", white_space="pre", on_click=rx.redirect("/proposals/" + r["proposal_id"].to_string())),
                width="100%",
                align="center",
                gap="10px",
                margin_top="14px",
                padding="12px 14px",
                border=f"1px solid {t.INFO_BORDER}",
                background=t.INFO_SOFT,
                border_radius=t.RADIUS_SM,
                wrap="wrap",
            ),
            rx.fragment(),
        ),
        ui.divider(margin="16px 0 12px 0"),
        rx.hstack(
            rx.hstack(
                rx.icon("workflow", size=15, color=t.MUTED),
                rx.text(
                    "Quá trình suy luận (" + r["n_steps"].to_string() + " bước gọi tool)",
                    font_size="13.5px",
                    font_weight="600",
                    color=t.INK,
                ),
                align="center",
                gap="8px",
                spacing="0",
            ),
            rx.spacer(),
            rx.cond(
                S.show_tool_steps,
                ui.secondary_button("Thu gọn", icon="chevron-up", on_click=S.toggle_tool_steps, height="32px", font_size="12px"),
                ui.secondary_button("Xem chi tiết", icon="chevron-down", on_click=S.toggle_tool_steps, height="32px", font_size="12px"),
            ),
            width="100%",
            align="center",
            gap="10px",
            wrap="wrap",
        ),
        rx.cond(
            S.show_tool_steps,
            rx.box(
                rx.cond(
                    S.result_steps.length() > 0,
                    rx.vstack(rx.foreach(S.result_steps, step_item), spacing="0", width="100%"),
                    rx.text("Agent không gọi tool nào trong lần chạy này.", font_size="13px", color=t.MUTED),
                ),
                margin_top="14px",
                width="100%",
            ),
            rx.fragment(),
        ),
        padding="18px 20px 20px 20px",
    )


def result_area() -> rx.Component:
    return rx.cond(
        S.agent_running,
        running_card(),
        rx.cond(
            S.agent_error != "",
            ui.card(
                ui.error_state(
                    "Agent chưa chạy được",
                    S.agent_error,
                    S.run_agent,
                    ui.secondary_button("Xem kết quả mẫu", icon="eye", on_click=S.show_mock_result),
                ),
                padding="0",
            ),
            rx.cond(
                S.has_result,
                result_card(),
                ui.card(
                    ui.empty_state("Chưa chạy Agent trong phiên này. Chọn một yêu cầu mẫu rồi bấm Chạy AI Agent.", icon="bot"),
                    padding="10px",
                ),
            ),
        ),
    )


# ---------- Cột phải: kiến trúc ----------

def layer_item(l: rx.Var) -> rx.Component:
    return rx.vstack(
        rx.hstack(
            rx.text(l["layer"], font_size="10.5px", font_weight="600", color="#B3CFEB", letter_spacing="0.04em", text_transform="uppercase"),
            rx.spacer(),
            rx.box(width="7px", height="7px", border_radius="999px", background=rx.cond(l["tone"] == "success", "#12B76A", t.NAVY_MUTED)),
            width="100%",
            align="center",
        ),
        rx.text(l["name"], font_size="13px", font_weight="600", color="#FFFFFF"),
        rx.text(l["role"], font_size="11.5px", color=t.NAVY_TEXT, line_height="16px"),
        rx.text(l["status"], font_size="11px", color=t.NAVY_MUTED),
        spacing="0",
        gap="4px",
        align_items="start",
        padding="12px",
        border_radius="10px",
        background=t.NAVY_2,
        border=f"1px solid {t.NAVY_3}",
        width="100%",
    )


def architecture_panel() -> rx.Component:
    a = S.arch
    return rx.box(
        rx.hstack(
            ui.eyebrow_pill("KIẾN TRÚC ĐA MÔ HÌNH", dark=True),
            mock_badge(S.arch_is_mock),
            rx.spacer(),
            width="100%",
            align="center",
            gap="8px",
        ),
        rx.text(a["name"].to(str), font_size="16px", font_weight="600", color="#FFFFFF", margin_top="14px", line_height="22px"),
        rx.text(a["overview"].to(str), font_size="12px", color=t.NAVY_TEXT, margin_top="8px", line_height="17px"),
        rx.hstack(
            rx.box(width="8px", height="8px", border_radius="999px", background=rx.cond(a["has_key"].to(bool), "#12B76A", "#F79009")),
            rx.text(
                rx.cond(a["has_key"].to(bool), "Đã cấu hình Gemini API key: " + a["model_default"].to(str), "Chưa có Gemini API key: Agent chạy bộ điều phối cục bộ"),
                font_size="12px",
                color="#FFFFFF",
            ),
            align="center",
            gap="8px",
            spacing="0",
            margin_top="14px",
        ),
        rx.vstack(rx.foreach(S.arch_layers, layer_item), spacing="0", gap="10px", width="100%", margin_top="16px"),
        background=t.NAVY,
        border_radius=t.RADIUS,
        padding="18px",
        width="100%",
    )


def tools_card() -> rx.Component:
    return ui.card(
        rx.text("4 tool an toàn của Agent", font_size="15px", font_weight="600", color=t.INK),
        rx.vstack(
            rx.foreach(
                S.arch_tools,
                lambda tl: rx.hstack(
                    rx.icon(rx.cond(tl["name"] == "tao_phieu_de_xuat_mua", "file-plus-2", "book-open"), size=16, color=t.PRIMARY, flex_shrink="0", margin_top="2px"),
                    rx.vstack(
                        rx.text(tl["title"], font_size="13px", font_weight="600", color=t.INK),
                        rx.code(tl["name"], font_size="11px", variant="ghost"),
                        rx.text(tl["desc"], font_size="12px", color=t.MUTED, line_height="16px"),
                        spacing="0",
                        gap="2px",
                        align_items="start",
                        min_width="0",
                    ),
                    align="start",
                    gap="10px",
                    spacing="0",
                    width="100%",
                ),
            ),
            spacing="0",
            gap="14px",
            margin_top="14px",
            width="100%",
        ),
        rx.box(
            rx.text("✕  Không có tool đặt hàng, gửi đơn hay thanh toán.", font_size="12px", font_weight="600", color=t.DANGER, white_space="pre-wrap"),
            rx.text(S.arch["hitl"].to(str), font_size="11.5px", color=t.TEXT, margin_top="6px", line_height="16px"),
            background="#FFF8E6",
            border="1px solid #F6E3B5",
            border_radius=t.RADIUS_SM,
            padding="10px 12px",
            margin_top="16px",
        ),
        padding="18px 20px",
    )


# ---------- Nhật ký ----------

def log_row(r: rx.Var) -> rx.Component:
    opened = S.log_open_id == r["id"]
    return rx.box(
        ui.table_row(
            ui.cell(r["time"], LOG_COLS[0][1], font_size="12px", color=t.TEXT),
            ui.cell(r["request"], LOG_COLS[1][1], font_size="13px", padding_right="12px"),
            ui.cell(r["llm"], LOG_COLS[2][1], font_size="12px", color=t.TEXT),
            ui.cell(r["n_steps"].to_string(), LOG_COLS[3][1], font_size="13px"),
            ui.cell(
                rx.cond(
                    r["proposal_id"].to(int) > 0,
                    rx.link(r["proposal_code"], href="/proposals/" + r["proposal_id"].to_string(), font_size="13px", font_weight="600", color=t.PRIMARY, on_click=rx.stop_propagation),
                    rx.text("Không tạo", font_size="12px", color=t.SUBTLE),
                ),
                LOG_COLS[4][1],
            ),
            ui.cell(r["duration"], LOG_COLS[5][1], font_size="12px", color=t.MUTED),
            height="50px",
            cursor="pointer",
            on_click=S.toggle_log(r["id"]),
        ),
        rx.cond(
            opened,
            rx.box(
                rx.text("Phản hồi của Agent", font_size="11px", font_weight="600", color=t.SUBTLE),
                rx.markdown(r["answer"].to(str), font_size="13px", color=t.TEXT),
                padding="10px 15px 14px 15px",
                background=t.PRIMARY_TINT,
                border_bottom=f"1px solid {t.BORDER}",
            ),
            rx.fragment(),
        ),
        width="100%",
    )


def logs_card() -> rx.Component:
    return ui.card(
        rx.hstack(
            rx.vstack(
                rx.text("Nhật ký AI Agent", font_size="16px", font_weight="600", color=t.INK),
                rx.text("Mọi lần chạy đều được lưu: yêu cầu, tool đã gọi, phiếu tạo ra. Bấm một dòng để xem phản hồi.", font_size="12px", color=t.MUTED),
                spacing="0",
                gap="4px",
                align_items="start",
            ),
            rx.spacer(),
            ui.secondary_button("Tải lại", icon="rotate-cw", on_click=S.load_agent_page, height="36px"),
            width="100%",
            align="center",
            wrap="wrap",
            gap="10px",
            margin_bottom="16px",
        ),
        rx.match(
            S.logs_status,
            ("loading", ui.loading_state("Đang tải nhật ký Agent...")),
            ("idle", ui.loading_state("Đang tải nhật ký Agent...")),
            ("error", ui.error_state("Chưa tải được nhật ký", S.logs_error, S.load_agent_page, ui.secondary_button("Xem dữ liệu mẫu", icon="eye", on_click=S.use_agent_mock))),
            rx.cond(
                S.logs.length() > 0,
                rx.vstack(
                    rx.box(
                        rx.box(
                            ui.table_header(LOG_COLS, height="38px"),
                            rx.foreach(S.log_page_rows, log_row),
                            min_width="860px",
                        ),
                        overflow_x="auto",
                        width="100%",
                    ),
                    ui.pagination(S.log_page_label, S.log_page, S.log_total_pages, S.prev_log_page, S.next_log_page),
                    spacing="0",
                    width="100%",
                ),
                ui.empty_state("Chưa có lần chạy nào được ghi nhật ký.", icon="scroll-text"),
            ),
        ),
        padding="18px 20px 14px 20px",
    )


def safety_summary_card() -> rx.Component:
    """Thẻ tóm tắt gọn kiến trúc & nguyên tắc an toàn; chi tiết chỉ mở khi người dùng bấm xem."""
    a = S.arch
    return ui.card(
        rx.hstack(
            ui.eyebrow_pill("AN TOÀN & KIẾN TRÚC AI"),
            mock_badge(S.arch_is_mock),
            rx.spacer(),
            width="100%",
            align="center",
            gap="8px",
        ),
        rx.hstack(
            rx.box(
                width="8px",
                height="8px",
                border_radius="999px",
                background=rx.cond(a["has_key"].to(bool), "#12B76A", "#F79009"),
                flex_shrink="0",
            ),
            rx.text(
                rx.cond(
                    a["has_key"].to(bool),
                    "Gemini Cloud sẵn sàng (" + a["model_default"].to(str) + ")",
                    "Chế độ điều phối cục bộ (không cần API key)",
                ),
                font_size="13px",
                font_weight="600",
                color=t.INK,
            ),
            align="center",
            gap="8px",
            spacing="0",
            margin_top="12px",
        ),
        rx.vstack(
            rx.text("• 3 tầng AI: Dự báo ML → Mức cần đặt thêm & điểm tổng hợp NCC → Gemini Agent", font_size="12.5px", color=t.TEXT),
            rx.text("• 4 tool an toàn: đọc tồn kho, dự báo, báo giá, lập phiếu", font_size="12.5px", color=t.TEXT),
            rx.text("✕ Không có tool tự đặt hàng, gửi đơn hay thanh toán", font_size="12.5px", font_weight="600", color=t.DANGER),
            spacing="0",
            gap="6px",
            align_items="start",
            margin_top="10px",
            width="100%",
        ),
        rx.cond(
            S.show_tech_arch,
            ui.secondary_button("Thu gọn kiến trúc & 4 tool", icon="chevron-up", on_click=S.toggle_tech_arch, width="100%", height="34px", font_size="12.5px", margin_top="14px"),
            ui.secondary_button("Xem chi tiết kiến trúc & 4 tool", icon="chevron-down", on_click=S.toggle_tech_arch, width="100%", height="34px", font_size="12.5px", margin_top="14px"),
        ),
        padding="16px 18px",
    )


def ai_agent_page() -> rx.Component:
    return layout(
        rx.vstack(
            ui.page_title(
                "Trợ lý AI mua hàng",
                "AI Agent đọc tồn kho, dự báo và báo giá qua 4 tool an toàn, rồi lập phiếu chờ bạn duyệt.",
                ui.pill(S.logs.length().to_string() + " lần chạy · " + S.agent_runs_with_proposal.to_string() + " phiếu đã tạo", tone="primary", border_radius="4px"),
            ),
            rx.grid(
                rx.vstack(request_card(), result_area(), spacing="0", gap="20px", width="100%", min_width="0"),
                rx.vstack(
                    safety_summary_card(),
                    rx.cond(
                        S.show_tech_arch,
                        rx.vstack(
                            rx.cond(S.arch_status == "ok", architecture_panel(), ui.card(ui.loading_state("Đang tải kiến trúc..."))),
                            tools_card(),
                            spacing="0",
                            gap="16px",
                            width="100%",
                        ),
                        rx.fragment(),
                    ),
                    spacing="0",
                    gap="16px",
                    width="100%",
                ),
                grid_template_columns=rx.breakpoints(initial="1fr", lg="744fr 384fr"),
                gap="20px",
                width="100%",
                margin_bottom="20px",
            ),
            logs_card(),
            spacing="0",
            width="100%",
        ),
        active_page="ai-agent",
    )
