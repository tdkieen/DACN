"""State cho các trang vận hành chính của quán:

- MenuState     : trang Thực đơn & Công thức (/menu).
- SalesState    : trang Bán hàng (/ban-hang) gồm chatbox lập phiếu và nhập nhanh dạng bảng.
- SettingsState : trang Cài đặt (/settings), trình hướng dẫn thiết lập lần đầu, số ly ước lượng cho quán mới.

Tất cả là substate của State nên dùng chung token đăng nhập, client HTTP và phân quyền.
"""

from __future__ import annotations

import re
import typing
from datetime import date, datetime

import reflex as rx

from frontend import sales_parser as sp
from frontend.state import API_BASE, Row, State, _f, _fmt_input_num, fmt_money, fmt_num, fmt_qty

MENU_PATH = "/dinh-muc-bom/thuc-don-bom"
MENU_STATUS_PATH = "/dinh-muc-bom/thuc-don-bom/{ma_mon}/trang-thai"  # PATCH {trang_thai: bool}
SIMULATE_PATH = "/dinh-muc-bom/mo-phong-bom"
POS_PATH = "/dinh-muc-bom/hoa-don-pos"
POS_HISTORY_PATH = "/dinh-muc-bom/lich-su-pos"
POS_WEEK_HISTORY_PATH = "/dinh-muc-bom/lich-su-7-ngay-tu-chu-nhat"
SIM_WEEK_PATH = "/system/sinh-du-lieu-7-ngay-tu-chu-nhat"
CHAT_PATH = "/ban-hang/chat"
STORE_PATH = "/cua-hang"
SETUP_STATUS_PATH = "/cua-hang/trang-thai-thiet-lap"
ESTIMATE_PATH = "/du-bao-ai/so-ly-uoc-luong"  # GET / PUT {danh_sach: [{ma_mon, so_ly_moi_ngay}]}
USERS_PATH = "/auth/users"
CHANGE_PASSWORD_PATH = "/auth/change-password"

MENU_CATEGORIES = [
    "Cà phê truyền thống",
    "Cà phê máy",
    "Trà trái cây",
    "Trà sữa",
    "Trà xanh",
    "Socola & Cacao",
    "Đá xay",
    "Nước ép & Sinh tố",
    "Đồ ăn & Bánh ngọt",
    "Khác",
]
ROLE_OPTIONS = [("QUAN_LY", "Quản lý cửa hàng"), ("NHAN_VIEN_KHO", "Nhân viên kho"), ("ADMIN", "Quản trị hệ thống")]

_BOM_QTY_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*(g|gr|gam|ml|l|lit|lít|kg)?$")


def _num(raw: typing.Any) -> float | None:
    """'2,5' -> 2.5 ; '' / 'abc' -> None."""
    try:
        return float(str(raw).strip().replace(" ", "").replace(",", "."))
    except (TypeError, ValueError):
        return None


def fmt_bom_num(val: typing.Any) -> str:
    """Giữ tối đa 6 chữ số thập phân có nghĩa cho định mức BOM: 0.003 -> '0.003', 0.025 -> '0.025', 1.0 -> '1'."""
    x = round(_f(val), 6)
    if x == int(x):
        return str(int(x))
    return f"{x:.6f}".rstrip("0").rstrip(".")


def parse_bom_qty(raw: typing.Any, unit: str = "") -> float | None:
    """Chuyển ô nhập định lượng BOM sang đơn vị kho, hỗ trợ gõ nhanh '25g' -> 0.025 (kg), '180ml' -> 0.18 (lít/hộp 1L)."""
    s = str(raw or "").strip().lower().replace(",", ".")
    if not s:
        return None
    m = _BOM_QTY_RE.match(s)
    if not m:
        return None
    val = float(m.group(1))
    suffix = m.group(2) or ""
    u = str(unit or "").strip().lower()
    if not suffix:
        return round(val, 6)
    if suffix in ("g", "gr", "gam"):
        if u == "kg":
            return round(val / 1000.0, 6)
        if u in ("g", "gr", "gam"):
            return round(val, 6)
        return None
    if suffix == "ml":
        if u in ("lít", "lit", "l", "hộp"):
            return round(val / 1000.0, 6)
        if u == "ml":
            return round(val, 6)
        return None
    if suffix == "kg":
        return round(val, 6) if u == "kg" else None
    if suffix in ("l", "lit", "lít"):
        return round(val, 6) if u in ("lít", "lit", "l", "hộp") else None
    return None


def bom_equiv_hint(qty: float | None, unit: str = "") -> str:
    """Gợi ý quy đổi trực quan cho chủ quán: 0.025 kg -> '= 25 g', 0.18 hộp -> '≈ 180 ml (hộp 1L)'."""
    if qty is None or qty <= 0:
        return ""
    u = str(unit or "").strip().lower()
    if u == "kg" and qty < 1.0:
        return f"= {fmt_num(qty * 1000.0, 1)} g"
    if u in ("lít", "lit", "l") and qty < 1.0:
        return f"= {fmt_num(qty * 1000.0, 1)} ml"
    if u == "hộp" and qty < 1.0:
        return f"≈ {fmt_num(qty * 1000.0, 0)} ml (hộp 1L)"
    return ""


def _money_in(raw: typing.Any) -> float | None:
    """Ô tiền: '25.000' / '25000' / '25,000' -> 25000."""
    s = str(raw or "").strip().replace(" ", "").replace("₫", "").replace("đ", "")
    s = s.replace(".", "").replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def _detail(res) -> str:
    try:
        d = res.json().get("detail")
        if isinstance(d, list):
            return "; ".join(str(x.get("msg", x)) for x in d)[:240]
        return str(d)[:240] if d else res.text[:240]
    except Exception:
        return res.text[:240]


# =====================================================================
# THỰC ĐƠN & CÔNG THỨC (/menu)
# =====================================================================

class MenuState(State):
    menu_items: list[Row] = []
    menu_status: str = "idle"  # idle | loading | ok | error
    menu_error: str = ""
    menu_show_inactive: bool = True
    menu_search: str = ""
    menu_category_filter: str = "ALL"

    menu_dialog_open: bool = False
    menu_edit_id: int = 0
    menu_form: dict[str, str] = {}
    menu_lines: list[dict[str, str]] = []
    menu_saving: bool = False

    menu_stop_id: int = 0
    menu_stop_name: str = ""
    menu_stop_active: bool = True

    async def load_menu(self):
        if not self._allowed("/menu"):
            return
        self.menu_status = "loading"
        yield
        try:
            async with self._client() as client:
                res = await client.get(MENU_PATH)
                self.ingredients = await self._get(client, "/ingredients", {"bao_gom_ngung_dung": "true"}) or self.ingredients
                self.suppliers = await self._get(client, "/suppliers") or self.suppliers
                self.batches = await self._get(client, "/inventory/batches", {"chi_con_ton": "true"}) or self.batches
            if res.status_code == 200:
                self.menu_items = res.json() or []
                self.menu_status = "ok"
                self._mark_updated()
            else:
                self.menu_status = "error"
                self.menu_error = f"Backend trả lỗi {res.status_code}: {_detail(res)}"
        except Exception as e:
            self._offline(e)
            self.menu_status = "error"
            self.menu_error = f"Không kết nối được Backend ({API_BASE}). Chi tiết: {e}"
        if self.session_expired:
            yield self._force_logout()

    def set_menu_search(self, val: str):
        self.menu_search = val

    def set_menu_category_filter(self, val: str):
        self.menu_category_filter = val

    def set_menu_show_inactive(self, val: bool):
        self.menu_show_inactive = val

    @rx.var
    def menu_category_options(self) -> list[str]:
        opts = list(MENU_CATEGORIES)
        for m in self.menu_items:
            cat = str(m.get("danh_muc") or "").strip()
            if cat and cat not in opts:
                opts.append(cat)
        return opts

    @rx.var
    def ingredient_price_map(self) -> dict[str, float]:
        """Đơn giá chuẩn: ưu tiên thấp nhất từ báo giá NCC đang hoạt động, dự phòng từ công thức có sẵn & lô nhập."""
        prices: dict[str, float] = {}
        for s in self.suppliers:
            if not s.get("trang_thai", True):
                continue
            for q in s.get("quotations", []) or []:
                iid = str(q.get("ma_nguyen_lieu") or "")
                p = _f(q.get("don_gia"))
                if iid and p > 0 and (iid not in prices or p < prices[iid]):
                    prices[iid] = p
        for m in self.menu_items:
            for r in m.get("cong_thuc_bom", []) or []:
                iid = str(r.get("ma_nguyen_lieu") or "")
                p = _f(r.get("don_gia_nguyen_lieu_uoc_tinh"))
                if iid and p > 0 and iid not in prices:
                    prices[iid] = p
        for b in self.batches:
            iid = str(b.get("ma_nguyen_lieu") or "")
            p = _f(b.get("don_gia_nhap"))
            if iid and p > 0 and iid not in prices:
                prices[iid] = p
        return prices

    @rx.var
    def menu_rows(self) -> list[Row]:
        q = sp.normalize(self.menu_search)
        rows = []
        for m in self.menu_items:
            active = bool(m.get("trang_thai", True))
            if not active and not self.menu_show_inactive:
                continue
            cat = str(m.get("danh_muc") or "—")
            if self.menu_category_filter != "ALL" and cat != self.menu_category_filter:
                continue
            if q and q not in sp.normalize(m.get("ten_mon", "")) and q not in sp.normalize(cat):
                continue
            recipe = m.get("cong_thuc_bom", []) or []
            parts = [f"{fmt_num(r.get('so_luong_tieu_hao'), 4)} {r.get('don_vi_tinh', '')} {r.get('ten_nguyen_lieu', '')}" for r in recipe]
            price = _f(m.get("don_gia_ban"))
            cost = _f(m.get("gia_von_nguyen_lieu"))
            margin = _f(m.get("ty_suat_loi_nhuan_gop"))
            rows.append({
                "id": int(_f(m.get("ma_mon"))),
                "ten": str(m.get("ten_mon", "")),
                "danh_muc": cat,
                "gia_ban": fmt_money(price),
                "gia_von": fmt_money(cost) if recipe else "Chưa có công thức",
                "lai": f"Lãi gộp {fmt_num(margin, 1)}%" if recipe else "",
                "lai_tone": "success" if margin >= 50 else ("warning" if margin >= 30 else "danger"),
                "recipe": " · ".join(parts) if parts else "Chưa khai báo nguyên liệu",
                "n_ing": len(recipe),
                "active": active,
            })
        rows.sort(key=lambda r: (not r["active"], r["ten"]))
        return rows

    @rx.var
    def menu_counts(self) -> dict[str, int]:
        active = sum(1 for m in self.menu_items if m.get("trang_thai", True))
        no_recipe = sum(1 for m in self.menu_items if not (m.get("cong_thuc_bom") or []))
        return {"total": len(self.menu_items), "active": active, "inactive": len(self.menu_items) - active, "no_recipe": no_recipe}

    @rx.var
    def menu_avg_cost(self) -> str:
        costs = [_f(m.get("gia_von_nguyen_lieu")) for m in self.menu_items if m.get("trang_thai", True) and m.get("cong_thuc_bom")]
        return fmt_money(sum(costs) / len(costs)) if costs else "—"

    @rx.var
    def menu_ing_options(self) -> list[dict[str, str]]:
        selected_ids = {ln.get("ma_nguyen_lieu", "") for ln in self.menu_lines if ln.get("ma_nguyen_lieu")}
        opts: list[dict[str, str]] = []
        for i in sorted(self.ingredients, key=lambda x: str(x.get("ten_nguyen_lieu", ""))):
            iid = str(i.get("ma_nguyen_lieu"))
            active = bool(i.get("trang_thai", True))
            if not active and iid not in selected_ids:
                continue
            suffix = "" if active else " · Ngừng dùng"
            opts.append({
                "value": iid,
                "label": f"{i.get('ten_nguyen_lieu', '')} ({i.get('don_vi_tinh', '')}){suffix}",
            })
        return opts

    # ---------- form thêm / sửa món ----------

    def open_add_menu(self):
        self.menu_edit_id = 0
        self.menu_form = {"ten_mon": "", "danh_muc": MENU_CATEGORIES[0], "don_gia_ban": ""}
        self.menu_lines = [{"ma_nguyen_lieu": "", "so_luong": ""}]
        self.menu_dialog_open = True

    def open_edit_menu(self, ma_mon: int):
        m = next((x for x in self.menu_items if int(_f(x.get("ma_mon"))) == int(ma_mon)), None)
        if not m:
            return
        self.menu_edit_id = int(ma_mon)
        self.menu_form = {
            "ten_mon": str(m.get("ten_mon", "")),
            "danh_muc": str(m.get("danh_muc") or MENU_CATEGORIES[0]),
            "don_gia_ban": fmt_num(m.get("don_gia_ban"), 0),
        }
        self.menu_lines = [
            {"ma_nguyen_lieu": str(r.get("ma_nguyen_lieu")), "so_luong": fmt_bom_num(r.get("so_luong_tieu_hao"))}
            for r in (m.get("cong_thuc_bom") or [])
        ] or [{"ma_nguyen_lieu": "", "so_luong": ""}]
        self.menu_dialog_open = True

    def set_menu_dialog_open(self, val: bool):
        self.menu_dialog_open = val

    def set_menu_field(self, field: str, val: str):
        self.menu_form = {**self.menu_form, field: val}

    def add_menu_line(self):
        self.menu_lines = [*self.menu_lines, {"ma_nguyen_lieu": "", "so_luong": ""}]

    def remove_menu_line(self, idx: int):
        lines = list(self.menu_lines)
        if 0 <= int(idx) < len(lines):
            lines.pop(int(idx))
        self.menu_lines = lines or [{"ma_nguyen_lieu": "", "so_luong": ""}]

    def set_menu_line_field(self, idx: int, field: str, val: str):
        lines = [dict(x) for x in self.menu_lines]
        if 0 <= int(idx) < len(lines):
            lines[int(idx)][field] = val
        self.menu_lines = lines

    @rx.var
    def menu_line_rows(self) -> list[dict[str, str]]:
        units = {str(i.get("ma_nguyen_lieu")): str(i.get("don_vi_tinh", "")) for i in self.ingredients}
        prices = self.ingredient_price_map
        out = []
        for idx, ln in enumerate(self.menu_lines):
            iid = ln.get("ma_nguyen_lieu", "")
            unit = units.get(iid, "")
            raw = ln.get("so_luong", "")
            qty = parse_bom_qty(raw, unit)
            cost = (qty or 0) * prices.get(iid, 0)
            out.append({
                "idx": str(idx),
                "ma_nguyen_lieu": iid,
                "so_luong": raw,
                "unit": unit,
                "equiv": bom_equiv_hint(qty, unit),
                "cost": fmt_money(cost) if cost > 0 else ("—" if iid else ""),
                "invalid": "1" if (str(raw).strip() and (qty is None or qty <= 0)) else "",
            })
        return out

    @rx.var
    def menu_form_cost(self) -> str:
        units = {str(i.get("ma_nguyen_lieu")): str(i.get("don_vi_tinh", "")) for i in self.ingredients}
        prices = self.ingredient_price_map
        total, unknown = 0.0, 0
        for ln in self.menu_lines:
            iid = ln.get("ma_nguyen_lieu", "")
            qty = parse_bom_qty(ln.get("so_luong"), units.get(iid, "")) or 0
            if not iid or qty <= 0:
                continue
            if iid in prices:
                total += qty * prices[iid]
            else:
                unknown += 1
        text = fmt_money(total)
        if unknown:
            text += f" (chưa tính {unknown} nguyên liệu chưa có báo giá)"
        return text

    @rx.var
    def menu_form_margin(self) -> str:
        units = {str(i.get("ma_nguyen_lieu")): str(i.get("don_vi_tinh", "")) for i in self.ingredients}
        price = _money_in(self.menu_form.get("don_gia_ban"))
        prices = self.ingredient_price_map
        cost = sum(
            (parse_bom_qty(ln.get("so_luong"), units.get(ln.get("ma_nguyen_lieu", ""), "")) or 0)
            * prices.get(ln.get("ma_nguyen_lieu", ""), 0)
            for ln in self.menu_lines
        )
        if not price or price <= 0 or cost <= 0:
            return ""
        return f"Lãi gộp dự kiến {fmt_num((price - cost) / price * 100, 1)}% mỗi ly"

    async def save_menu(self):
        f = self.menu_form
        name = f.get("ten_mon", "").strip()
        price = _money_in(f.get("don_gia_ban"))
        if not name:
            yield rx.toast.error("Vui lòng nhập tên món.")
            return
        if not price or price <= 0:
            yield rx.toast.error("Giá bán phải là số lớn hơn 0 (VD: 29000).")
            return
        units = {str(i.get("ma_nguyen_lieu")): str(i.get("don_vi_tinh", "")) for i in self.ingredients}
        valid_ids = set(units.keys())
        lines, seen = [], set()
        for n, ln in enumerate(self.menu_lines, start=1):
            iid, raw_qty = ln.get("ma_nguyen_lieu", ""), ln.get("so_luong", "")
            if not iid and not str(raw_qty).strip():
                continue
            if not iid or iid not in valid_ids:
                yield rx.toast.error(f"Dòng {n}: hãy chọn nguyên liệu có trong kho.")
                return
            unit = units.get(iid, "")
            qty = parse_bom_qty(raw_qty, unit)
            if qty is None or qty <= 0:
                yield rx.toast.error(f"Dòng {n}: định lượng không hợp lệ (nhập số > 0, hoặc 25g cho kg / 180ml cho lít, hộp 1L).")
                return
            if iid in seen:
                yield rx.toast.error(f"Dòng {n}: nguyên liệu bị lặp, hãy gộp thành một dòng.")
                return
            seen.add(iid)
            lines.append({"ma_nguyen_lieu": int(iid), "so_luong_tieu_hao": qty})
        if not lines:
            yield rx.toast.error("Món cần ít nhất một nguyên liệu trong công thức.")
            return
        body: Row = {"ten_mon": name, "danh_muc": f.get("danh_muc") or MENU_CATEGORIES[0], "don_gia_ban": price, "cong_thuc_bom": lines}
        if self.menu_edit_id:
            body["ma_mon"] = self.menu_edit_id
        self.menu_saving = True
        yield
        try:
            async with self._client() as client:
                res = await client.post(MENU_PATH, json=body)
            if res.status_code in (200, 201):
                self.menu_dialog_open = False
                yield rx.toast.success(f"Đã lưu món “{name}”.")
                yield MenuState.load_menu
            else:
                yield rx.toast.error(f"Lưu món thất bại: {_detail(res)}")
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")
        finally:
            self.menu_saving = False

    # ---------- ngừng bán / bán lại ----------

    def ask_toggle_menu(self, ma_mon: int, name: str, active: bool):
        self.menu_stop_id = int(ma_mon)
        self.menu_stop_name = name
        self.menu_stop_active = bool(active)

    def cancel_toggle_menu(self, _open: bool = False):
        self.menu_stop_id = 0

    async def confirm_toggle_menu(self):
        mid, new_status = self.menu_stop_id, not self.menu_stop_active
        self.menu_stop_id = 0
        try:
            async with self._client() as client:
                res = await client.patch(MENU_STATUS_PATH.format(ma_mon=mid), json={"trang_thai": new_status})
            if res.status_code in (200, 204):
                yield rx.toast.success("Đã mở bán lại món." if new_status else "Đã ngừng bán món. Món sẽ không hiện ở trang Bán hàng.")
                yield MenuState.load_menu
            elif self._is_missing_route(res):
                yield rx.toast.warning("Chức năng ngừng bán món hiện chưa sẵn sàng trên máy chủ.")
            else:
                yield rx.toast.error(f"Không đổi được trạng thái: {_detail(res)}")
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")


# =====================================================================
# BÁN HÀNG (/ban-hang): CHATBOX + NHẬP NHANH
# =====================================================================

GREETING = (
    "Chào bạn! Mình là **Trợ lý AI Gemini** — bạn có thể hỏi mình **bất cứ điều gì** như một AI thực thụ:\n"
    "• **Trò chuyện & hỏi đáp tự do**: công thức pha chế mới, viết caption bán hàng, mẹo quản lý quán, kiến thức chung…\n"
    "• **Tra cứu số liệu thật của quán**: thực đơn/giá vốn, tồn kho/lô sắp hết hạn, dự báo 7 ngày, nhà cung cấp, thuật ngữ.\n"
    "• **Lập phiếu bán hàng**: *“ca sáng bán 30 bạc xỉu, 12 đen đá”* (chỉ xem trước, bấm **Xác nhận** mới trừ kho)."
)


class SalesState(State):
    sales_tab: str = "chat"  # chat | nhanh
    sales_menu: list[Row] = []
    sales_menu_status: str = "idle"
    sales_recent: list[Row] = []
    sales_week_days: list[Row] = []
    sales_week_range: str = ""
    sales_week_summary: dict[str, str] = {"phieu": "0", "ly": "0", "doanh_thu": "0 ₫", "so_ngay": "0/7 ngày"}
    sales_week_selected_day: str = ""  # "" = tất cả 7 ngày; hoặc "YYYY-MM-DD"
    sales_week_generating: bool = False
    sales_week_confirm_open: bool = False

    chat_messages: list[dict[str, str]] = [{"role": "assistant", "text": GREETING}]
    chat_input: str = ""
    chat_sending: bool = False
    chat_interaction_id: str = ""
    chat_mode: str = ""  # server | fallback

    preview_lines: list[Row] = []
    preview_result: Row = {}
    preview_code: str = ""
    preview_date: str = ""
    preview_confirmed: bool = False
    preview_sent: list[str] = []
    confirming: bool = False

    quick_rows: list[dict[str, str]] = []
    quick_shift: str = "SANG"
    quick_date: str = ""

    async def load_sales_page(self):
        if not self._allowed("/ban-hang"):
            return
        self.sales_menu_status = "loading"
        if not self.quick_date:
            self.quick_date = date.today().isoformat()
            self.quick_shift = sp.shift_now()
        if not self.quick_rows:
            self.quick_rows = [{"ma_mon": "", "so_ly": "", "ca": self.quick_shift}]
        yield
        try:
            async with self._client() as client:
                res = await client.get(MENU_PATH)
                if res.status_code == 200:
                    self.sales_menu = [m for m in (res.json() or []) if m.get("trang_thai", True)]
                    self.sales_menu_status = "ok"
                else:
                    self.sales_menu_status = "error"
                await self._load_sales_week(client)
            self._mark_updated()
        except Exception as e:
            self._offline(e)
            self.sales_menu_status = "error"
        if self.session_expired:
            yield self._force_logout()

    def set_sales_tab(self, tab: str):
        self.sales_tab = tab

    def set_chat_input(self, val: str):
        self.chat_input = val

    def use_chat_example(self, text: str):
        self.chat_input = text

    def reset_chat(self):
        self.chat_messages = [{"role": "assistant", "text": GREETING}]
        self.chat_interaction_id = ""
        self.chat_mode = ""
        self._clear_preview()

    def _clear_preview(self):
        self.preview_lines = []
        self.preview_result = {}
        self.preview_code = ""
        self.preview_confirmed = False
        self.preview_sent = []

    def _say(self, text: str):
        self.chat_messages = [*self.chat_messages, {"role": "assistant", "text": text}]

    @rx.var
    def chat_examples(self) -> list[str]:
        names = [str(m.get("ten_mon", "")) for m in self.sales_menu[:4]]
        if len(names) >= 2:
            first = f"ca sáng bán 30 {names[0].lower()}, 12 {names[1].lower()}"
        else:
            first = "ca sáng bán 30 bạc xỉu, 12 đen đá"
        if len(names) >= 4:
            second = f"chiều bán 8 {names[2].lower()}, tối 10 {names[3].lower()}"
        elif len(names) == 3:
            second = f"chiều bán 8 {names[2].lower()}"
        else:
            second = "chiều bán 8 trà đào, tối 15 cà phê sữa đá"
        return [
            first,
            second,
            "nguyên liệu nào sắp hết hàng?",
            "doanh thu 7 ngày gần đây?",
            "ROP là gì?",
        ]

    @rx.var
    def sales_menu_options(self) -> list[dict[str, str]]:
        return [
            {"value": str(m.get("ma_mon")), "label": f"{m.get('ten_mon', '')} · {fmt_money(m.get('don_gia_ban'))}"}
            for m in sorted(self.sales_menu, key=lambda x: str(x.get("ten_mon", "")))
        ]

    @rx.var
    def chat_mode_label(self) -> str:
        return {
            "gemini": "Trợ lý AI (Gemini)",
            "local": "Trợ lý cục bộ (Dự phòng)",
            "server": "Trợ lý AI (Gemini)",
            "fallback": "Bộ tách câu dự phòng",
        }.get(self.chat_mode, "")

    # ---------- chat ----------

    async def send_chat(self):
        text = self.chat_input.strip()
        if not text or self.chat_sending:
            return
        self.chat_messages = [*self.chat_messages, {"role": "user", "text": text}]
        self.chat_input = ""
        self.chat_sending = True
        yield
        try:
            async with self._client() as client:
                handled = False
                try:
                    res = await client.post(CHAT_PATH, json={"tin_nhan": text, "interaction_id": self.chat_interaction_id or None}, timeout=60.0)
                    if res.status_code == 200:
                        payload = res.json() or {}
                        await self._handle_server_reply(client, payload)
                        mode_code = str(payload.get("che_do_xu_ly") or "").upper()
                        self.chat_mode = "gemini" if mode_code == "GEMINI_CLOUD" else "local"
                        handled = True
                    elif res.status_code in (401, 403):
                        self._say("Tài khoản của bạn chưa được dùng chatbox bán hàng. Hãy nhờ Quản lý cấp quyền.")
                        handled = True
                except Exception:
                    handled = False
                if not handled:
                    # Backend chưa có chatbox (hoặc lỗi Gemini): tách câu ngay trên giao diện, không đoán bừa
                    self.chat_mode = "fallback"
                    await self._handle_fallback(client, text)
            self._mark_updated()
        except Exception as e:
            self._say(f"Mình không kết nối được máy chủ ({API_BASE}). Bạn bật Backend rồi thử lại nhé. Chi tiết: {e}")
        finally:
            self.chat_sending = False
        if self.session_expired:
            yield self._force_logout()

    async def _handle_server_reply(self, client, data: Row):
        self.chat_interaction_id = str(data.get("interaction_id") or self.chat_interaction_id or "")
        reply = str(data.get("tra_loi") or "").strip()
        if reply:
            self._say(reply)
        if data.get("cau_hoi"):
            self._say(str(data.get("cau_hoi")))
        phieu = data.get("phieu_xem_truoc")
        if isinstance(phieu, dict) and phieu:
            raw = phieu.get("danh_sach_mon_ban") or phieu.get("mon_ban") or []
            shift = str(phieu.get("ca_ban") or sp.shift_now())
            items = [
                {"ma_mon": int(_f(x.get("ma_mon"))), "so_ly": _f(x.get("so_luong_ly") or x.get("so_ly")), "ca": str(x.get("ca_ban") or shift)}
                for x in raw
                if _f(x.get("ma_mon")) > 0 and _f(x.get("so_luong_ly") or x.get("so_ly")) > 0
            ]
            if items:
                sim = phieu if phieu.get("danh_sach_nguyen_lieu_tieu_hao") is not None else None
                await self._build_preview(client, items, sim=sim)
        elif phieu is None and "đã xóa phiếu xem trước" in reply.lower():
            self._clear_preview()
        if not reply and not data.get("cau_hoi") and not phieu:
            self._say("Mình chưa hiểu ý bạn. Bạn gõ theo mẫu “ca sáng bán 30 bạc xỉu, 12 đen đá” nhé.")

    async def _handle_fallback(self, client, text: str):
        if not self.sales_menu:
            res = await client.get(MENU_PATH)
            if res.status_code == 200:
                self.sales_menu = [m for m in (res.json() or []) if m.get("trang_thai", True)]
        if not self.sales_menu:
            self._say("Quán chưa có món nào trong thực đơn. Vào trang **Thực đơn** để thêm món và công thức trước nhé.")
            return
        parsed = sp.parse_sales_text(text, self.sales_menu)
        items = parsed["items"]
        if items:
            ok = await self._build_preview(client, items)
            if ok:
                groups: dict[str, list[str]] = {}
                for it in items:
                    groups.setdefault(it["ca"], []).append(f"{fmt_num(it['so_ly'])} {it['ten_mon']}")
                summary = "; ".join(f"{sp.SHIFT_LABELS.get(k, k)}: {', '.join(v)}" for k, v in groups.items())
                self._say(f"Mình hiểu là **{summary}**. Phiếu xem trước ở bên cạnh, bạn kiểm tra rồi bấm **Xác nhận** nhé.")
        for q in parsed["questions"]:
            self._say(q)

    async def _build_preview(self, client, items: list[Row], sim: Row | None = None) -> bool:
        """Gộp món, gọi mô phỏng bóc tách BOM (không trừ kho) và dựng thẻ xem trước."""
        prices = {int(_f(m.get("ma_mon"))): m for m in self.sales_menu}
        merged: dict[tuple[int, str], float] = {}
        for it in items:
            key = (int(it["ma_mon"]), str(it.get("ca") or "SANG"))
            merged[key] = merged.get(key, 0.0) + _f(it.get("so_ly"))
        totals: dict[int, float] = {}
        for (mid, _ca), q in merged.items():
            totals[mid] = totals.get(mid, 0.0) + q
        if sim is None:
            res = await client.post(SIMULATE_PATH, json={
                "danh_sach_mon_ban": [{"ma_mon": mid, "so_luong_ly": q} for mid, q in totals.items()],
                "cap_nhat_xuat_kho": False,
            })
            if res.status_code != 200:
                self._say(f"Mình chưa lập được phiếu xem trước: {_detail(res)}")
                return False
            sim = res.json() or {}
        lines = []
        for (mid, ca), q in merged.items():
            m = prices.get(mid, {})
            price = _f(m.get("don_gia_ban"))
            lines.append({
                "ma_mon": mid,
                "ten_mon": str(m.get("ten_mon") or f"Món #{mid}"),
                "so_ly": q,
                "so_ly_fmt": fmt_num(q),
                "ca": ca,
                "ca_label": sp.SHIFT_LABELS.get(ca, ca),
                "thanh_tien": fmt_money(q * price),
            })
        lines.sort(key=lambda r: (["SANG", "CHIEU", "TOI"].index(r["ca"]) if r["ca"] in ("SANG", "CHIEU", "TOI") else 9, r["ten_mon"]))
        self.preview_lines = lines
        self.preview_result = sim
        self.preview_code = f"BH-{datetime.now():%Y%m%d-%H%M%S}"
        self.preview_date = self.quick_date or date.today().isoformat()
        self.preview_confirmed = False
        self.preview_sent = []
        return True

    # ---------- thẻ xem trước ----------

    @rx.var
    def has_preview(self) -> bool:
        return bool(self.preview_lines)

    @rx.var
    def preview_summary(self) -> dict[str, str]:
        r = self.preview_result
        return {
            "cups": fmt_num(r.get("tong_so_ly_ban"), 1),
            "revenue": fmt_money(r.get("tong_doanh_thu_du_kien")),
            "cost": fmt_money(r.get("tong_chi_phi_nguyen_lieu")),
            "profit": fmt_money(r.get("loi_nhuan_gop_du_kien")),
            "code": self.preview_code,
            "date": datetime.fromisoformat(self.preview_date).strftime("%d/%m/%Y") if self.preview_date else "",
        }

    @rx.var
    def preview_ing_rows(self) -> list[Row]:
        rows = []
        for x in self.preview_result.get("danh_sach_nguyen_lieu_tieu_hao", []) or []:
            unit = str(x.get("don_vi_tinh", ""))
            used = _f(x.get("tong_luong_tieu_hao"))
            before = _f(x.get("ton_kho_hien_tai"))
            after = before - used
            safety = _f(x.get("muc_ton_an_toan"))
            short = before < used
            low = (not short) and after <= safety
            # Giữ số thập phân chính xác khi bóc tách BOM (tránh 0,36 hộp bị làm tròn thành − 0 hộp)
            rows.append({
                "ten": str(x.get("ten_nguyen_lieu", "")),
                "used": f"− {fmt_num(used, 3)} {unit}",
                "before": f"{fmt_num(before, 2)} {unit}",
                "after": f"{fmt_num(after, 2)} {unit}" if not short else f"Thiếu {fmt_num(used - before, 3)} {unit}",
                "tone": "danger" if short else ("warning" if low else "neutral"),
                "note": "Không đủ hàng" if short else ("Dưới lượng dự phòng" if low else ""),
            })
        return rows

    @rx.var
    def preview_warning(self) -> str:
        short = [r["ten"] for r in self.preview_ing_rows if r["tone"] == "danger"]
        if short:
            return "Kho không đủ: " + ", ".join(short[:3]) + (f" và {len(short) - 3} nguyên liệu khác" if len(short) > 3 else "") + ". Xác nhận thì tồn kho sẽ về 0, nên nhập hàng hoặc kiểm tra lại số ly."
        low = [r["ten"] for r in self.preview_ing_rows if r["tone"] == "warning"]
        if low:
            return "Sau phiếu này, " + ", ".join(low[:3]) + " sẽ xuống dưới lượng dự phòng."
        return ""

    async def confirm_sale(self):
        if self.preview_confirmed:
            yield rx.toast.info("Phiếu này đã được ghi rồi, kho không bị trừ thêm.")
            return
        if self.confirming or not self.preview_lines:
            return
        self.confirming = True
        yield
        groups: dict[str, list[Row]] = {}
        for ln in self.preview_lines:
            groups.setdefault(ln["ca"], []).append({"ma_mon": ln["ma_mon"], "so_luong_ly": ln["so_ly"]})
        sent = list(self.preview_sent)
        failed = ""
        try:
            async with self._client() as client:
                for ca, mon in groups.items():
                    code = f"{self.preview_code}-{ca}"
                    if code in sent:
                        continue  # đã ghi ở lần bấm trước (chống ghi trùng phía giao diện)
                    res = await client.post(POS_PATH, json={
                        "ma_hoa_don_pos": code,
                        "ngay_ban": self.preview_date or date.today().isoformat(),
                        "ca_ban": ca,
                        "danh_sach_mon_ban": mon,
                    })
                    if res.status_code in (200, 201, 409):
                        sent.append(code)  # 409: Backend báo phiếu đã tồn tại -> coi như đã ghi
                    else:
                        failed = _detail(res)
                        break
                self.preview_sent = sent
                if not failed:
                    await self._load_sales_week(client)
        except Exception as e:
            failed = str(e)
        finally:
            self.confirming = False
        if failed:
            yield rx.toast.error(f"Ghi phiếu chưa xong: {failed}. Bấm Xác nhận lại để ghi tiếp phần còn thiếu (phần đã ghi không bị trừ lại).")
            return
        self.preview_confirmed = True
        self._say(f"Đã ghi phiếu **{self.preview_code}**: {self.preview_summary['cups']} ly, doanh thu {self.preview_summary['revenue']}. Tồn kho đã trừ theo công thức.")
        if self.preview_warning:
            yield rx.toast.warning(self.preview_warning)
        yield rx.toast.success("Đã ghi phiếu bán hàng và trừ kho.")

    def set_preview_date(self, val: str):
        if val and not self.preview_confirmed:
            self.preview_date = val
            self.quick_date = val

    def edit_preview(self):
        """Chuyển phiếu đang xem sang bảng nhập nhanh để sửa từng dòng."""
        if self.preview_date:
            self.quick_date = self.preview_date
        self.quick_rows = [
            {"ma_mon": str(ln["ma_mon"]), "so_ly": _fmt_input_num(ln["so_ly"]), "ca": ln["ca"]} for ln in self.preview_lines
        ] or [{"ma_mon": "", "so_ly": "", "ca": self.quick_shift}]
        self._clear_preview()
        self.sales_tab = "nhanh"

    def new_sale(self):
        self._clear_preview()

    # ---------- nhập nhanh dạng bảng ----------

    def set_quick_shift(self, val: str):
        self.quick_shift = val
        self.quick_rows = [{**r, "ca": val} for r in self.quick_rows]

    def set_quick_date(self, val: str):
        self.quick_date = val

    def add_quick_row(self):
        self.quick_rows = [*self.quick_rows, {"ma_mon": "", "so_ly": "", "ca": self.quick_shift}]

    def remove_quick_row(self, idx: int):
        rows = list(self.quick_rows)
        if 0 <= int(idx) < len(rows):
            rows.pop(int(idx))
        self.quick_rows = rows or [{"ma_mon": "", "so_ly": "", "ca": self.quick_shift}]

    def set_quick_field(self, idx: int, field: str, val: str):
        rows = [dict(r) for r in self.quick_rows]
        if 0 <= int(idx) < len(rows):
            rows[int(idx)][field] = val
        self.quick_rows = rows

    @rx.var
    def quick_row_views(self) -> list[dict[str, str]]:
        prices = {str(m.get("ma_mon")): _f(m.get("don_gia_ban")) for m in self.sales_menu}
        out = []
        for i, r in enumerate(self.quick_rows):
            q = _num(r.get("so_ly")) or 0
            out.append({
                "idx": str(i),
                "ma_mon": r.get("ma_mon", ""),
                "so_ly": r.get("so_ly", ""),
                "ca": r.get("ca", "SANG"),
                "tien": fmt_money(q * prices.get(r.get("ma_mon", ""), 0)) if r.get("ma_mon") and q > 0 else "",
            })
        return out

    @rx.var
    def quick_total(self) -> str:
        prices = {str(m.get("ma_mon")): _f(m.get("don_gia_ban")) for m in self.sales_menu}
        cups = sum(_num(r.get("so_ly")) or 0 for r in self.quick_rows if r.get("ma_mon"))
        money = sum((_num(r.get("so_ly")) or 0) * prices.get(r.get("ma_mon", ""), 0) for r in self.quick_rows)
        return f"{fmt_num(cups)} ly · {fmt_money(money)}"

    async def preview_quick(self):
        items = []
        for n, r in enumerate(self.quick_rows, start=1):
            if not r.get("ma_mon") and not str(r.get("so_ly", "")).strip():
                continue
            q = _num(r.get("so_ly"))
            if not r.get("ma_mon"):
                yield rx.toast.error(f"Dòng {n}: chọn món.")
                return
            if q is None or q <= 0:
                yield rx.toast.error(f"Dòng {n}: số ly phải lớn hơn 0.")
                return
            items.append({"ma_mon": int(r["ma_mon"]), "so_ly": q, "ca": r.get("ca") or self.quick_shift})
        if not items:
            yield rx.toast.error("Thêm ít nhất một món và số ly.")
            return
        try:
            async with self._client() as client:
                ok = await self._build_preview(client, items)
            if not ok:
                yield rx.toast.error(self.chat_messages[-1]["text"])
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")

    async def _load_sales_week(self, client):
        wk = await self._get(client, POS_WEEK_HISTORY_PATH, {"gioi_han_chi_tiet": 200})
        if isinstance(wk, dict) and "theo_ngay" in wk:
            tu = str(wk.get("tu_ngay") or "")
            den = str(wk.get("den_ngay") or "")
            try:
                tu_fmt = datetime.fromisoformat(tu).strftime("%d/%m")
                den_fmt = datetime.fromisoformat(den).strftime("%d/%m/%Y")
                self.sales_week_range = f"CN {tu_fmt} → T7 {den_fmt}"
            except Exception:
                self.sales_week_range = f"{tu} → {den}"
            self.sales_week_days = wk.get("theo_ngay") or []
            self.sales_recent = wk.get("chi_tiet_phieu") or []
            self.sales_week_summary = {
                "phieu": str(int(_f(wk.get("tong_so_phieu")))),
                "ly": fmt_num(wk.get("tong_so_ly"), 0),
                "doanh_thu": fmt_money(wk.get("tong_doanh_thu")),
                "so_ngay": f"{int(_f(wk.get('so_ngay_co_du_lieu')))}/7 ngày",
            }
        else:
            recent = await self._get(client, POS_HISTORY_PATH, {"gioi_han": 30})
            self.sales_recent = recent or []

    def select_sales_week_day(self, iso_day: str):
        self.sales_week_selected_day = "" if self.sales_week_selected_day == iso_day else iso_day

    def set_sales_week_confirm_open(self, val: bool):
        self.sales_week_confirm_open = bool(val)

    async def generate_sales_week_from_sunday(self):
        if self.sales_week_generating:
            return
        self.sales_week_confirm_open = False
        self.sales_week_generating = True
        yield
        try:
            async with self._client() as client:
                res = await client.post(SIM_WEEK_PATH, json={"bo_qua_neu_da_co": True, "lam_moi_du_bao": True}, timeout=60.0)
                if res.status_code == 200:
                    data = res.json() or {}
                    await self._load_sales_week(client)
                    msg = str(data.get("thong_bao") or "Đã sinh đủ 7 ngày dữ liệu từ Chủ nhật.")
                    yield rx.toast.success(msg) if data.get("so_ngay_sinh_moi") else rx.toast.info(msg)
                elif res.status_code == 403:
                    yield rx.toast.error("Chỉ Quản lý hoặc Quản trị được sinh dữ liệu bán hàng.")
                else:
                    yield rx.toast.error(f"Không sinh được dữ liệu 7 ngày: {_detail(res)}")
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")
        finally:
            self.sales_week_generating = False

    @rx.var
    def sales_week_day_cards(self) -> list[dict[str, str]]:
        out = []
        for d in self.sales_week_days:
            iso = str(d.get("ngay") or "")
            try:
                short_d = datetime.fromisoformat(iso).strftime("%d/%m")
            except Exception:
                short_d = iso
            out.append({
                "iso": iso,
                "thu": str(d.get("nhan_thu") or ""),
                "ngay": short_d,
                "ly": fmt_num(d.get("tong_so_ly"), 0) + " ly",
                "doanh_thu": fmt_money(d.get("tong_doanh_thu")),
                "phieu": str(int(_f(d.get("so_phieu")))) + " phiếu",
                "has_data": "1" if d.get("co_du_lieu") else "",
                "selected": "1" if self.sales_week_selected_day == iso else "",
            })
        return out

    @rx.var
    def recent_sale_rows(self) -> list[dict[str, str]]:
        selected = self.sales_week_selected_day
        filtered = [
            r for r in self.sales_recent
            if (not selected) or str(r.get("ngay_ban", ""))[:10] == selected
        ]
        return [
            {
                "code": str(r.get("ma_hoa_don_pos", "")),
                "date": datetime.fromisoformat(str(r.get("ngay_ban"))[:10]).strftime("%d/%m") if r.get("ngay_ban") else "",
                "ca": sp.SHIFT_LABELS.get(str(r.get("ca_ban", "")), str(r.get("ca_ban", ""))),
                "mon": str(r.get("ten_mon") or f"Món #{r.get('ma_mon')}"),
                "ly": fmt_num(r.get("so_luong_ly")),
                "tien": fmt_money(r.get("thanh_tien")),
            }
            for r in filtered[:40]
        ]


# =====================================================================
# CÀI ĐẶT, THIẾT LẬP LẦN ĐẦU, SỐ LY ƯỚC LƯỢNG
# =====================================================================

class SettingsState(State):
    store_form: dict[str, str] = {}
    store_saving: bool = False

    staff: list[Row] = []
    staff_status: str = "idle"  # idle | loading | ok | forbidden | error
    staff_error: str = ""
    staff_dialog_open: bool = False
    staff_form: dict[str, str] = {"ten_nguoi_dung": "", "email": "", "mat_khau": "", "vai_tro": "NHAN_VIEN_KHO"}
    staff_saving: bool = False

    reset_pw_user_id: str = ""
    reset_pw_user_name: str = ""
    reset_pw_value: str = ""
    reset_pw_saving: bool = False

    own_pw_form: dict[str, str] = {"mat_khau_cu": "", "mat_khau_moi": "", "xac_nhan": ""}
    own_pw_saving: bool = False

    setup_flags: dict[str, bool] = {"store": False, "ingredients": False, "menu": False, "suppliers": False}
    setup_source: str = ""  # api | derived
    setup_loaded: bool = False
    wizard_open: bool = False
    wizard_step: int = 1
    wizard_dismissed: str = rx.LocalStorage("", name="dacn_setup_dismissed")

    est_rows: list[dict[str, str]] = []
    est_status: str = "idle"
    est_saving: bool = False
    est_source: str = ""  # api | local

    # Sinh dữ liệu bán hàng mô phỏng hằng ngày (thu gọn mặc định để tránh bấm nhầm khi vận hành thật)
    show_sim_tools: bool = False
    sim_date: str = ""
    sim_running: bool = False
    sim_auto_enabled: bool = False
    sim_auto_hour: int = 22
    sim_latest_date: str = ""
    sim_data_progress: str = ""
    sim_last_message: str = ""

    def _sync_store_form(self):
        self.store_form = {
            "ten_cua_hang": self.store_name,
            "chi_nhanh": self.store_branch,
            "dia_chi": self.store_address,
            "so_dien_thoai": self.store_phone,
            "gio_mo_cua": self.store_hours,
        }

    def toggle_sim_tools(self):
        self.show_sim_tools = not self.show_sim_tools

    # ---------- thông tin nhà hàng / quán ----------

    async def load_settings(self):
        if not self._allowed("/settings"):
            return
        if not self.sim_date:
            self.sim_date = date.today().isoformat()
        self._sync_store_form()
        self.staff_status = "loading"
        yield
        try:
            async with self._client() as client:
                await self._fetch_store(client)
                self._sync_store_form()
                await self._fetch_sim_status(client)
                res = await client.get(USERS_PATH)
                if res.status_code == 200:
                    self.staff = res.json() or []
                    self.staff_status = "ok"
                elif res.status_code == 403:
                    self.staff_status = "forbidden"
                else:
                    self.staff_status = "error"
                    self.staff_error = f"Backend trả lỗi {res.status_code}: {_detail(res)}"
            self._mark_updated()
        except Exception as e:
            self._offline(e)
            self.staff_status = "error"
            self.staff_error = str(e)
        if self.session_expired:
            yield self._force_logout()

    def set_store_field(self, field: str, val: str):
        self.store_form = {**self.store_form, field: val}

    def set_sim_date(self, val: str):
        self.sim_date = val

    async def _fetch_sim_status(self, client):
        try:
            res = await client.get("/system/trang-thai-sinh-du-lieu")
            if res.status_code == 200:
                d = res.json() or {}
                self.sim_auto_enabled = bool(d.get("tu_dong_bat") and d.get("scheduler_bat"))
                self.sim_auto_hour = int(d.get("gio_chay_hang_ngay") or 22)
                self.sim_latest_date = str(d.get("ngay_ban_gan_nhat") or "Chưa có")
                self.sim_data_progress = f"{int(d.get('so_ngay_du_lieu') or 0)}/{int(d.get('so_ngay_can') or 42)} ngày ({d.get('che_do_du_bao') or 'UOC_LUONG'})"
        except Exception:
            pass

    async def trigger_daily_sim(self):
        if self.sim_running:
            return
        self.sim_running = True
        yield
        try:
            payload: Row = {"bo_qua_neu_da_co": True, "lam_moi_du_bao": True}
            if self.sim_date:
                payload["ngay"] = self.sim_date
            async with self._client() as client:
                res = await client.post("/system/sinh-du-lieu-ngay", json=payload, timeout=60.0)
                if res.status_code == 200:
                    data = res.json() or {}
                    msg = str(data.get("thong_bao") or "Đã xử lý sinh dữ liệu ngày.")
                    self.sim_last_message = msg
                    await self._fetch_sim_status(client)
                    if data.get("da_sinh_moi"):
                        yield rx.toast.success(msg)
                    else:
                        yield rx.toast.info(msg)
                elif res.status_code == 403:
                    yield rx.toast.error("Chỉ Quản lý hoặc Quản trị được sinh dữ liệu bán hàng.")
                else:
                    yield rx.toast.error(f"Không sinh được dữ liệu: {_detail(res)}")
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")
        finally:
            self.sim_running = False

    async def trigger_weekly_sim(self):
        if self.sim_running:
            return
        self.sim_running = True
        yield
        try:
            payload: Row = {"bo_qua_neu_da_co": True, "lam_moi_du_bao": True}
            if self.sim_date:
                payload["ngay"] = self.sim_date
            async with self._client() as client:
                res = await client.post(SIM_WEEK_PATH, json=payload, timeout=60.0)
                if res.status_code == 200:
                    data = res.json() or {}
                    msg = str(data.get("thong_bao") or "Đã sinh dữ liệu 7 ngày tính từ Chủ nhật.")
                    self.sim_last_message = msg
                    await self._fetch_sim_status(client)
                    yield rx.toast.success(msg) if data.get("so_ngay_sinh_moi") else rx.toast.info(msg)
                elif res.status_code == 403:
                    yield rx.toast.error("Chỉ Quản lý hoặc Quản trị được sinh dữ liệu bán hàng.")
                else:
                    yield rx.toast.error(f"Không sinh được dữ liệu 7 ngày: {_detail(res)}")
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")
        finally:
            self.sim_running = False

    async def _save_store_request(self) -> tuple[bool, str, str]:
        """Gửi PUT /cua-hang và chỉ cập nhật state khi máy chủ lưu thành công (hoặc chưa có route)."""
        f = self.store_form
        name = f.get("ten_cua_hang", "").strip()
        if not name:
            return False, "error", "Vui lòng nhập tên nhà hàng / quán."
        body = {
            "ten_cua_hang": name,
            "chi_nhanh": f.get("chi_nhanh", "").strip(),
            "dia_chi": f.get("dia_chi", "").strip(),
            "so_dien_thoai": f.get("so_dien_thoai", "").strip(),
            "gio_mo_cua": f.get("gio_mo_cua", "").strip(),
        }
        try:
            async with self._client() as client:
                res = await client.put(STORE_PATH, json=body)
            if res.status_code in (200, 201):
                self.store_name = body["ten_cua_hang"]
                self.store_branch = body["chi_nhanh"]
                self.store_address = body["dia_chi"]
                self.store_phone = body["so_dien_thoai"]
                self.store_hours = body["gio_mo_cua"]
                self.store_configured = "1"
                self.store_source = "api"
                self.setup_flags = {**self.setup_flags, "store": True}
                return True, "success", "Đã lưu thông tin nhà hàng."
            if self._is_missing_route(res):
                self.store_name = body["ten_cua_hang"]
                self.store_branch = body["chi_nhanh"]
                self.store_address = body["dia_chi"]
                self.store_phone = body["so_dien_thoai"]
                self.store_hours = body["gio_mo_cua"]
                self.store_configured = "1"
                self.store_source = "local"
                self.setup_flags = {**self.setup_flags, "store": True}
                return True, "info", "Đã lưu tạm trên trình duyệt này."
            if res.status_code == 403:
                return False, "error", "Chỉ Quản lý hoặc Quản trị được sửa thông tin nhà hàng."
            return False, "error", f"Lưu thất bại: {_detail(res)}"
        except Exception as e:
            return False, "error", f"Lỗi kết nối: {e}"

    async def save_store(self):
        self.store_saving = True
        yield
        try:
            _ok, level, msg = await self._save_store_request()
        finally:
            self.store_saving = False
        if level == "success":
            yield rx.toast.success(msg)
        elif level == "info":
            yield rx.toast.info(msg)
        else:
            yield rx.toast.error(msg)
        if self.session_expired:
            yield self._force_logout()

    # ---------- quản lý nhân viên (ADMIN) ----------

    def open_add_staff(self):
        self.staff_form = {"ten_nguoi_dung": "", "email": "", "mat_khau": "", "vai_tro": "NHAN_VIEN_KHO"}
        self.staff_dialog_open = True

    def set_staff_dialog_open(self, val: bool):
        self.staff_dialog_open = val

    def set_staff_field(self, field: str, val: str):
        self.staff_form = {**self.staff_form, field: val}

    async def create_staff(self):
        f = self.staff_form
        name = f.get("ten_nguoi_dung", "").strip()
        email = f.get("email", "").strip().lower()
        pw = f.get("mat_khau", "").strip()
        role = f.get("vai_tro", "NHAN_VIEN_KHO").strip().upper()
        if not name:
            yield rx.toast.error("Vui lòng nhập họ tên nhân viên.")
            return
        if "@" not in email or "." not in email.split("@", 1)[-1]:
            yield rx.toast.error("Email chưa đúng định dạng (VD: kho2@nhahang.vn).")
            return
        if len(pw) < 6:
            yield rx.toast.error("Mật khẩu phải có ít nhất 6 ký tự.")
            return
        self.staff_saving = True
        yield
        try:
            async with self._client() as client:
                res = await client.post(
                    USERS_PATH,
                    json={"ten_nguoi_dung": name, "email": email, "mat_khau": pw, "vai_tro": role, "trang_thai": True},
                )
                if res.status_code in (200, 201):
                    users_res = await client.get(USERS_PATH)
                    if users_res.status_code == 200:
                        self.staff = users_res.json() or []
                    self.staff_dialog_open = False
                    yield rx.toast.success(f"Đã tạo tài khoản cho “{name}”.")
                elif res.status_code == 403:
                    yield rx.toast.error("Chỉ tài khoản Quản trị hệ thống mới được thêm nhân viên.")
                else:
                    yield rx.toast.error(f"Không tạo được tài khoản: {_detail(res)}")
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")
        finally:
            self.staff_saving = False
        if self.session_expired:
            yield self._force_logout()

    def open_reset_pw(self, user_id: str, user_name: str):
        self.reset_pw_user_id = str(user_id)
        self.reset_pw_user_name = str(user_name)
        self.reset_pw_value = ""

    def close_reset_pw(self, _open: bool = False):
        if not self.reset_pw_saving:
            self.reset_pw_user_id = ""
            self.reset_pw_value = ""

    def set_reset_pw_value(self, val: str):
        self.reset_pw_value = val

    async def submit_reset_pw(self):
        uid = self.reset_pw_user_id
        pw = self.reset_pw_value.strip()
        if not uid:
            return
        if len(pw) < 6:
            yield rx.toast.error("Mật khẩu mới phải có ít nhất 6 ký tự.")
            return
        self.reset_pw_saving = True
        yield
        try:
            async with self._client() as client:
                res = await client.patch(f"{USERS_PATH}/{uid}", json={"mat_khau": pw})
            if res.status_code == 200:
                name = self.reset_pw_user_name
                self.reset_pw_user_id = ""
                self.reset_pw_value = ""
                yield rx.toast.success(f"Đã đặt lại mật khẩu cho “{name}”.")
            else:
                yield rx.toast.error(f"Không đặt lại được mật khẩu: {_detail(res)}")
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")
        finally:
            self.reset_pw_saving = False
        if self.session_expired:
            yield self._force_logout()

    # ---------- tự đổi mật khẩu của người đang đăng nhập ----------

    def set_own_pw_field(self, field: str, val: str):
        self.own_pw_form = {**self.own_pw_form, field: val}

    async def change_own_password(self):
        f = self.own_pw_form
        old_pw = f.get("mat_khau_cu", "")
        new_pw = f.get("mat_khau_moi", "").strip()
        confirm = f.get("xac_nhan", "").strip()
        if not old_pw or not new_pw:
            yield rx.toast.error("Vui lòng nhập đầy đủ mật khẩu hiện tại và mật khẩu mới.")
            return
        if len(new_pw) < 6:
            yield rx.toast.error("Mật khẩu mới phải có ít nhất 6 ký tự.")
            return
        if new_pw != confirm:
            yield rx.toast.error("Xác nhận mật khẩu mới không khớp.")
            return
        self.own_pw_saving = True
        yield
        try:
            async with self._client() as client:
                res = await client.post(CHANGE_PASSWORD_PATH, json={"mat_khau_cu": old_pw, "mat_khau_moi": new_pw})
            if res.status_code == 200:
                self.own_pw_form = {"mat_khau_cu": "", "mat_khau_moi": "", "xac_nhan": ""}
                yield rx.toast.success("Đã đổi mật khẩu thành công.")
            else:
                yield rx.toast.error(_detail(res))
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")
        finally:
            self.own_pw_saving = False
        if self.session_expired:
            yield self._force_logout()

    @rx.var
    def staff_rows(self) -> list[dict[str, str]]:
        labels = dict(ROLE_OPTIONS)
        return [
            {
                "id": str(u.get("ma_nguoi_dung", "")),
                "ten": str(u.get("ten_nguoi_dung", "")),
                "email": str(u.get("email", "")),
                "role": str(u.get("vai_tro", "")),
                "role_label": labels.get(str(u.get("vai_tro", "")), str(u.get("vai_tro", ""))),
                "active": "1" if u.get("trang_thai", True) else "",
            }
            for u in self.staff
        ]

    async def change_staff_role(self, user_id: str, role: str):
        try:
            async with self._client() as client:
                res = await client.patch(f"{USERS_PATH}/{user_id}", json={"vai_tro": role})
            if res.status_code == 200:
                self.staff = [({**u, "vai_tro": role} if str(u.get("ma_nguoi_dung")) == str(user_id) else u) for u in self.staff]
                yield rx.toast.success("Đã đổi vai trò.")
            elif self._is_missing_route(res):
                yield rx.toast.warning("Chức năng đổi vai trò hiện chưa sẵn sàng trên máy chủ.")
            else:
                yield rx.toast.error(f"Không đổi được vai trò: {_detail(res)}")
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")

    async def toggle_staff_lock(self, user_id: str, active: str):
        new_status = not bool(active)
        try:
            async with self._client() as client:
                res = await client.patch(f"{USERS_PATH}/{user_id}", json={"trang_thai": new_status})
            if res.status_code == 200:
                self.staff = [({**u, "trang_thai": new_status} if str(u.get("ma_nguoi_dung")) == str(user_id) else u) for u in self.staff]
                yield rx.toast.success("Đã mở khóa tài khoản." if new_status else "Đã khóa tài khoản.")
            elif self._is_missing_route(res):
                yield rx.toast.warning("Chức năng khóa tài khoản hiện chưa sẵn sàng trên máy chủ.")
            else:
                yield rx.toast.error(f"Không đổi được trạng thái: {_detail(res)}")
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")

    # ---------- trạng thái thiết lập & trình hướng dẫn ----------

    async def load_setup_status(self):
        if not (self._allowed("/dashboard") or self._allowed("/settings")):
            return
        try:
            async with self._client() as client:
                res = await client.get(SETUP_STATUS_PATH)
                if res.status_code == 200:
                    d = res.json() or {}
                    self.setup_flags = {
                        "store": bool(d.get("co_thong_tin_quan", d.get("da_co_thong_tin_quan", False))),
                        "ingredients": bool(d.get("co_nguyen_lieu", d.get("da_co_nguyen_lieu", False))),
                        "menu": bool(d.get("co_thuc_don", d.get("da_co_thuc_don", False))),
                        "suppliers": bool(d.get("co_nha_cung_cap_bao_gia", d.get("da_co_nha_cung_cap_bao_gia", False))),
                    }
                    self.setup_source = "api"
                else:
                    # Chưa có API: tự suy ra từ dữ liệu đang có
                    ings = await self._get(client, "/ingredients") or []
                    menu = await self._get(client, MENU_PATH) or []
                    sups = await self._get(client, "/suppliers") or []
                    await self._fetch_store(client)
                    self.setup_flags = {
                        "store": self.store_source == "api" or bool(self.store_configured),
                        "ingredients": len(ings) > 0,
                        "menu": any(m.get("cong_thuc_bom") for m in menu),
                        "suppliers": any(s.get("quotations") for s in sups),
                    }
                    self.setup_source = "derived"
            self.setup_loaded = True
            if not self.setup_flags.get("ingredients") and not self.wizard_dismissed:
                self.wizard_open = True
                self.wizard_step = 1 if not self.setup_flags.get("store") else 2
                self._sync_store_form()
        except Exception:
            self.setup_loaded = False

    @rx.var
    def setup_done(self) -> int:
        return sum(1 for v in self.setup_flags.values() if v)

    @rx.var
    def setup_label(self) -> str:
        return f"Đã thiết lập {self.setup_done}/4"

    @rx.var
    def setup_pct(self) -> int:
        return self.setup_done * 25

    @rx.var
    def setup_steps(self) -> list[dict[str, str]]:
        f = self.setup_flags
        steps = [
            ("1", "store", "Thông tin nhà hàng", "Tên quán, địa chỉ, số điện thoại và giờ mở cửa", "/settings"),
            ("2", "ingredients", "Nguyên liệu", "Cà phê, sữa, đường, ly… đang có trong kho", "/inventory"),
            ("3", "menu", "Thực đơn & công thức", "Món bán, giá bán và lượng nguyên liệu mỗi ly", "/menu"),
            ("4", "suppliers", "Nhà cung cấp & báo giá", "Ít nhất một nhà cung cấp có báo giá", "/suppliers"),
        ]
        return [
            {"no": no, "key": key, "title": title, "desc": desc, "href": href, "done": "1" if f.get(key) else ""}
            for no, key, title, desc, href in steps
        ]

    def open_wizard(self):
        self.wizard_open = True
        first = next((i for i, k in enumerate(["store", "ingredients", "menu", "suppliers"], start=1) if not self.setup_flags.get(k)), 1)
        self.wizard_step = first
        self._sync_store_form()

    def set_wizard_open(self, val: bool):
        self.wizard_open = val
        if not val:
            self.wizard_dismissed = "1"

    def wizard_go(self, step: int):
        self.wizard_step = max(1, min(4, int(step)))

    def wizard_next(self):
        self.wizard_step = min(4, self.wizard_step + 1)

    def wizard_prev(self):
        self.wizard_step = max(1, self.wizard_step - 1)

    async def wizard_save_store(self):
        self.store_saving = True
        yield
        try:
            ok, level, msg = await self._save_store_request()
        finally:
            self.store_saving = False
        if ok:
            self.wizard_step = 2
            yield rx.toast.success(msg) if level == "success" else rx.toast.info(msg)
        else:
            yield rx.toast.error(msg)
        if self.session_expired:
            yield self._force_logout()

    def wizard_goto_page(self, href: str):
        self.wizard_open = False
        return rx.redirect(href)

    # ---------- số ly ước lượng mỗi ngày (quán mới chưa đủ 42 ngày) ----------

    async def load_estimates(self):
        if not self._allowed("/forecast"):
            return
        self.est_status = "loading"
        yield
        try:
            async with self._client() as client:
                menu = [m for m in (await self._get(client, MENU_PATH) or []) if m.get("trang_thai", True)]
                saved: dict[str, float] = {}
                res = await client.get(ESTIMATE_PATH)
                if res.status_code == 200:
                    data = res.json() or []
                    data = data.get("danh_sach", []) if isinstance(data, dict) else data
                    saved = {str(x.get("ma_mon")): _f(x.get("so_ly_moi_ngay")) for x in data}
                    self.est_source = "api"
                else:
                    saved = {r["ma_mon"]: _f(r["so_ly"]) for r in self.est_rows if r.get("so_ly")}
                    self.est_source = "local"
            self.est_rows = [
                {"ma_mon": str(m.get("ma_mon")), "ten_mon": str(m.get("ten_mon", "")), "so_ly": _fmt_input_num(saved[str(m.get("ma_mon"))]) if saved.get(str(m.get("ma_mon"))) else ""}
                for m in sorted(menu, key=lambda x: str(x.get("ten_mon", "")))
            ]
            self.est_status = "ok"
        except Exception:
            self.est_status = "error"

    def set_est_value(self, ma_mon: str, val: str):
        self.est_rows = [({**r, "so_ly": val} if r["ma_mon"] == ma_mon else r) for r in self.est_rows]

    @rx.var
    def est_total(self) -> str:
        return fmt_num(sum(_num(r.get("so_ly")) or 0 for r in self.est_rows)) + " ly / ngày"

    async def save_estimates(self):
        rows = []
        for r in self.est_rows:
            if not str(r.get("so_ly", "")).strip():
                continue
            q = _num(r.get("so_ly"))
            if q is None or q < 0:
                yield rx.toast.error(f"Số ly của “{r['ten_mon']}” phải là số không âm.")
                return
            rows.append({"ma_mon": int(r["ma_mon"]), "so_ly_moi_ngay": q})
        if not rows:
            yield rx.toast.error("Nhập số ly ước tính cho ít nhất một món.")
            return
        self.est_saving = True
        yield
        try:
            async with self._client() as client:
                res = await client.put(ESTIMATE_PATH, json={"danh_sach": rows})
            if res.status_code in (200, 201):
                self.est_source = "api"
                yield rx.toast.success("Đã lưu số ly ước lượng. Dự báo sẽ dùng số này cho tới khi đủ 42 ngày bán hàng.")
                yield State.load_forecast
            elif self._is_missing_route(res):
                self.est_source = "local"
                yield rx.toast.info("Đã giữ số ly tạm thời trên giao diện (máy chủ chưa hỗ trợ lưu số ly ước lượng).")
            else:
                yield rx.toast.error(f"Lưu thất bại: {_detail(res)}")
        except Exception as e:
            yield rx.toast.error(f"Lỗi kết nối: {e}")
        finally:
            self.est_saving = False
