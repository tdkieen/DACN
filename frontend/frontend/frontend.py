import reflex as rx

from frontend import theme as t
from frontend.pages.ai_agent import ai_agent_page
from frontend.pages.dashboard import dashboard_page
from frontend.pages.forecast import forecast_page
from frontend.pages.history import history_page
from frontend.pages.inventory import inventory_page
from frontend.pages.login import login_page
from frontend.pages.menu import menu_page
from frontend.pages.proposal_detail import proposal_detail_page
from frontend.pages.proposals import proposals_page
from frontend.pages.purchase_orders import purchase_orders_page
from frontend.pages.sales import sales_page
from frontend.pages.settings import settings_page
from frontend.pages.suppliers import suppliers_page
from frontend.state import State
from frontend.state_insights import AccuracyState, ExcelState  # noqa: F401
from frontend.state_setup import MenuState, SalesState, SettingsState
from frontend.state_workflow import AgentState, OrderState

# Reflex App: font Be Vietnam Pro (Radix Theme sáng cấu hình trong rxconfig.py, màu chi tiết ở frontend/theme.py)
app = rx.App(
    stylesheets=[t.FONT_URL],
    style={
        "font_family": t.FONT_FAMILY,
        "::selection": {"background": t.PRIMARY_SOFT},
    },
    head_components=[
        rx.el.meta(name="description", content="Hệ thống AI Procurement Agent & Quản lý tồn kho quán cà phê - HUTECH"),
    ],
)

# Trang đăng nhập (công khai)
app.add_page(login_page, route="/login", title="Đăng nhập | AI Procurement", on_load=State.redirect_if_logged_in)

# Các trang nội bộ: luôn chạy State.require_access trước để kiểm tra đăng nhập và vai trò
PAGES = [
    (dashboard_page, "/", "Tổng quan tồn kho", [State.load_dashboard, State.load_stockout_plan, OrderState.load_orders, SettingsState.load_setup_status, AccuracyState.load_accuracy]),
    (dashboard_page, "/dashboard", "Tổng quan tồn kho", [State.load_dashboard, State.load_stockout_plan, OrderState.load_orders, SettingsState.load_setup_status, AccuracyState.load_accuracy]),
    (inventory_page, "/inventory", "Quản lý kho", [State.load_inventory, State.load_rop_plan, State.load_stockout_plan]),
    (forecast_page, "/forecast", "Dự báo nhu cầu", [State.load_forecast, State.load_stockout_plan, SettingsState.load_estimates, AccuracyState.load_accuracy]),
    (suppliers_page, "/suppliers", "Nhà cung cấp và báo giá", [State.load_suppliers, State.load_rop_plan]),
    (proposals_page, "/proposals", "Đề xuất mua hàng", State.load_proposals),
    (proposal_detail_page, "/proposals/[ma_phieu]", "Chi tiết đề xuất", State.load_proposal_detail),
    (history_page, "/history", "Lịch sử duyệt", State.load_history),
    # Tuần 9: AI Procurement Agent
    (ai_agent_page, "/ai-agent", "Trợ lý AI mua hàng", AgentState.load_agent_page),
    # Tuần 8 + 10: Đơn mua hàng & nhận hàng nhập kho (End-to-End)
    (purchase_orders_page, "/orders", "Đơn mua hàng", OrderState.load_orders),
    # Đợt bổ sung: quán mới mở dùng được ngay
    (menu_page, "/menu", "Thực đơn & Công thức", MenuState.load_menu),
    (sales_page, "/ban-hang", "Bán hàng", SalesState.load_sales_page),
    (settings_page, "/settings", "Cài đặt", [SettingsState.load_settings, SettingsState.load_setup_status]),
]

for component, route, title, loader in PAGES:
    app.add_page(
        component,
        route=route,
        title=f"{title} | AI Procurement",
        on_load=[State.require_access, State.load_store_info, *(loader if isinstance(loader, list) else [loader])],
    )
