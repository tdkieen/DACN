"""State cho các tuần 9 và 10 (tách khỏi state.py cho gọn).

- AgentState  (Tuần 9): chạy AI Procurement Agent, xem các bước gọi tool, kiến trúc và nhật ký.
- OrderState  (Tuần 8 + 10): đơn mua hàng sinh ra sau khi duyệt, nhận hàng và nhập kho (End-to-End).

Cả hai là substate của State nên dùng chung token đăng nhập, client HTTP và phân quyền.
"""

from __future__ import annotations

import math

import reflex as rx

from frontend import agent as ag
from frontend import glossary as gl
from frontend import orders as od
from frontend.state import API_BASE, Row, State, _fmt_input_num, fmt_money

PAGE_SIZE_ORDERS = 8
PAGE_SIZE_LOGS = 6


class AgentState(State):
    """Tuần 9 · AI Procurement Agent (LLM + Tool Calling, Human-in-the-loop)."""

    agent_prompt: str = ag.DEFAULT_PROMPT
    agent_ingredient: str = "ALL"
    agent_create_proposal: bool = True
    agent_deep_model: bool = False
    agent_ingredients: list[Row] = []

    agent_running: bool = False
    agent_result: Row = {}
    agent_error: str = ""
    agent_is_mock: bool = False

    arch: Row = {}
    arch_status: str = "idle"  # idle | loading | ok | error
    arch_is_mock: bool = False

    logs: list[Row] = []
    logs_status: str = "idle"
    logs_error: str = ""
    log_page: int = 1
    log_open_id: int = 0

    show_tool_steps: bool = False
    show_tech_arch: bool = False

    # ---------- tải dữ liệu ----------

    async def load_agent_page(self):
        if not self._allowed("/ai-agent"):
            return
        if ag.FORCE_MOCK:
            self.use_agent_mock()
            return
        self.arch_status = "loading"
        self.logs_status = "loading"
        self.logs_error = ""
        yield
        try:
            async with self._client() as client:
                res = await client.get(ag.ARCH_PATH)
                if res.status_code == 200:
                    self.arch = ag.normalize_arch(res.json())
                    self.arch_is_mock = False
                else:
                    self.arch = ag.normalize_arch(ag.MOCK_ARCH)
                    self.arch_is_mock = True
                self.arch_status = "ok"

                res = await client.get(ag.LOG_PATH, params={"gioi_han": 50})
                if res.status_code == 200:
                    self.logs = [ag.normalize_log(r) for r in res.json() or []]
                    self.logs.sort(key=lambda r: r["time_raw"], reverse=True)
                    self.logs_status = "ok"
                elif self._is_missing_route(res):
                    self.logs = []
                    self.logs_status = "ok"
                else:
                    self.logs_status = "error"
                    self.logs_error = f"Backend trả lỗi {res.status_code}: {res.text[:160]}"

                ings = await self._get(client, "/ingredients") or []
                self.agent_ingredients = [
                    {"value": str(i.get("ma_nguyen_lieu")), "label": str(i.get("ten_nguyen_lieu", ""))} for i in ings
                ]
            self._mark_updated()
        except Exception as e:
            self._offline(e)
            self.arch = ag.normalize_arch(ag.MOCK_ARCH)
            self.arch_is_mock = True
            self.arch_status = "ok"
            self.logs_status = "error"
            self.logs_error = f"Không kết nối được Backend ({API_BASE}). Chi tiết: {e}"
        if self.session_expired:
            yield self._force_logout()

    def use_agent_mock(self):
        self.arch = ag.normalize_arch(ag.MOCK_ARCH)
        self.arch_is_mock = True
        self.arch_status = "ok"
        self.agent_result = ag.normalize_result(ag.MOCK_RESULT)
        self.agent_is_mock = True
        self.agent_error = ""
        self.logs = [ag.normalize_log({**ag.MOCK_RESULT, "yeu_cau_dau_vao": ag.DEFAULT_PROMPT, "cac_mo_hinh_ket_hop": "Ensemble_HW_Ridge, ROP + MCDM"})]
        self.logs_status = "ok"

    # ---------- form ----------

    def set_agent_prompt(self, val: str):
        self.agent_prompt = val

    def use_prompt_preset(self, idx: int):
        label, text = ag.PROMPT_PRESETS[int(idx)]
        self.agent_prompt = text
        if "không tạo phiếu" in label.lower():
            self.agent_create_proposal = False

    def set_agent_ingredient(self, val: str):
        self.agent_ingredient = val

    def set_agent_create_proposal(self, val: bool):
        self.agent_create_proposal = val

    def set_agent_deep_model(self, val: bool):
        self.agent_deep_model = val

    @rx.var
    def agent_ingredient_options(self) -> list[dict[str, str]]:
        return [{"value": "ALL", "label": "Tất cả nguyên liệu"}, *self.agent_ingredients]

    @rx.var
    def preset_chips(self) -> list[dict[str, str]]:
        return [{"idx": str(i), "label": label} for i, (label, _) in enumerate(ag.PROMPT_PRESETS)]

    # ---------- chạy Agent ----------

    async def run_agent(self):
        if not self.can_run_agent:
            yield rx.toast.error("Chỉ Quản lý cửa hàng được chạy AI Agent (Agent có thể tạo phiếu đề xuất).")
            return
        prompt = self.agent_prompt.strip()
        if len(prompt) < 10:
            yield rx.toast.warning("Hãy mô tả yêu cầu cho Agent rõ hơn (ít nhất 10 ký tự).")
            return
        self.agent_running = True
        self.agent_error = ""
        self.agent_result = {}
        self.agent_is_mock = False
        self.show_tool_steps = False
        yield
        body: Row = {
            "yeu_cau": prompt,
            "tao_phieu_de_xuat": self.agent_create_proposal,
            "su_dung_mo_hinh_suy_luan_sau": self.agent_deep_model,
        }
        if self.agent_ingredient not in ("", "ALL"):
            body["ma_nguyen_lieu"] = int(self.agent_ingredient)
        try:
            async with self._client() as client:
                res = await client.post(ag.RUN_PATH, json=body, timeout=120.0)
                if res.status_code == 200:
                    self.agent_result = ag.normalize_result(res.json())
                    logs = await client.get(ag.LOG_PATH, params={"gioi_han": 50})
                    if logs.status_code == 200:
                        self.logs = sorted((ag.normalize_log(r) for r in logs.json() or []), key=lambda r: r["time_raw"], reverse=True)
                        self.logs_status = "ok"
                        self.log_page = 1
                    pid = self.agent_result.get("proposal_id")
                    if pid:
                        yield rx.toast.success(f"Agent đã tạo phiếu {self.agent_result.get('proposal_code')} ở trạng thái Chờ duyệt.")
                    else:
                        yield rx.toast.success("Agent đã chạy xong.")
                elif self._is_missing_route(res):
                    self.agent_error = "Backend chưa có API chạy AI Agent (POST /bo-sung/ai-agent/chay)."
                else:
                    detail = res.text[:240]
                    try:
                        detail = res.json().get("detail", detail)
                    except Exception:
                        pass
                    self.agent_error = f"Agent gặp lỗi ({res.status_code}): {detail}"
            self._mark_updated()
        except Exception as e:
            self.agent_error = f"Không kết nối được Backend ({API_BASE}) hoặc Agent chạy quá lâu. Chi tiết: {e}"
        finally:
            self.agent_running = False
        if self.session_expired:
            yield self._force_logout()

    def show_mock_result(self):
        self.agent_result = ag.normalize_result(ag.MOCK_RESULT)
        self.agent_is_mock = True
        self.agent_error = ""

    @rx.var
    def has_result(self) -> bool:
        return bool(self.agent_result)

    @rx.var
    def result_steps(self) -> list[Row]:
        return self.agent_result.get("steps", []) or []

    @rx.var
    def result_models(self) -> list[str]:
        return self.agent_result.get("models", []) or []

    @rx.var
    def arch_layers(self) -> list[Row]:
        return self.arch.get("layers", []) or []

    @rx.var
    def arch_tools(self) -> list[Row]:
        return self.arch.get("tools", []) or []

    # ---------- nhật ký ----------

    def prev_log_page(self):
        self.log_page = max(1, self.log_page - 1)

    def next_log_page(self):
        self.log_page = min(self.log_total_pages, self.log_page + 1)

    def toggle_log(self, log_id: int):
        self.log_open_id = 0 if self.log_open_id == int(log_id) else int(log_id)

    def toggle_tool_steps(self):
        self.show_tool_steps = not self.show_tool_steps

    def toggle_tech_arch(self):
        self.show_tech_arch = not self.show_tech_arch

    @rx.var
    def log_total_pages(self) -> int:
        return max(1, math.ceil(len(self.logs) / PAGE_SIZE_LOGS))

    @rx.var
    def log_page_rows(self) -> list[Row]:
        start = (self.log_page - 1) * PAGE_SIZE_LOGS
        return self.logs[start:start + PAGE_SIZE_LOGS]

    @rx.var
    def log_page_label(self) -> str:
        n = len(self.logs)
        return f"Hiển thị {len(self.log_page_rows)} / {n} lần chạy" if n else "Chưa có lần chạy nào"

    @rx.var
    def agent_runs_with_proposal(self) -> int:
        return sum(1 for r in self.logs if r.get("proposal_id"))


class OrderState(State):
    """Tuần 8 + 10 · Đơn mua hàng và nhận hàng nhập kho."""

    raw_orders: list[Row] = []
    order_proposals: list[Row] = []
    received_ids: list[int] = []
    orders_status: str = "idle"  # idle | loading | ok | error
    orders_error: str = ""
    orders_is_mock: bool = False

    order_filter: str = "ALL"
    order_search: str = ""
    order_page: int = 1

    receive_order_id: int = 0
    receive_qty: dict[str, str] = {}
    receive_expiry: dict[str, str] = {}
    receiving: bool = False
    cancel_order_id: int = 0
    cancel_order_code: str = ""

    async def load_orders(self):
        if not self._allowed("/orders"):
            return
        if od.FORCE_MOCK:
            self.use_orders_mock()
            return
        self.orders_status = "loading"
        self.orders_error = ""
        yield
        try:
            async with self._client() as client:
                res = await client.get(od.ORDERS_PATH)
                if res.status_code == 200:
                    self.raw_orders = res.json() or []
                    self.orders_is_mock = False
                elif self._is_missing_route(res):
                    self.orders_status = "error"
                    self.orders_error = "Backend chưa có API đơn mua hàng (GET /proposals/orders)."
                    return
                else:
                    self.orders_status = "error"
                    self.orders_error = f"Backend trả lỗi {res.status_code}: {res.text[:160]}"
                    return
                self.order_proposals = await self._get(client, "/proposals") or []
                self.ingredients = await self._get(client, "/ingredients") or self.ingredients
                batches = await self._get(client, od.BATCH_PATH) or []
                self.received_ids = sorted(od.received_order_ids(batches))
            self.orders_status = "ok"
            self._mark_updated()
        except Exception as e:
            self._offline(e)
            self.orders_status = "error"
            self.orders_error = f"Không kết nối được Backend ({API_BASE}). Chi tiết: {e}"
        if self.session_expired:
            yield self._force_logout()

    def use_orders_mock(self):
        self.raw_orders = list(od.MOCK_ORDERS)
        self.order_proposals = list(od.MOCK_PROPOSALS)
        self.received_ids = []
        self.orders_is_mock = True
        self.orders_status = "ok"
        self.orders_error = ""

    # ---------- bộ lọc ----------

    def set_order_filter(self, val: str):
        self.order_filter = val
        self.order_page = 1

    def set_order_search(self, val: str):
        self.order_search = val
        self.order_page = 1

    def prev_order_page(self):
        self.order_page = max(1, self.order_page - 1)

    def next_order_page(self):
        self.order_page = min(self.order_total_pages, self.order_page + 1)

    @rx.var
    def order_rows(self) -> list[Row]:
        received = set(self.received_ids)
        rows = [od.enrich_order(o, self.order_proposals, received) for o in self.raw_orders]
        # Đơn chưa nhận lên trước, trong mỗi nhóm đơn mới nhất trước
        pending = sorted([r for r in rows if r["status"] != "HOAN_THANH"], key=lambda r: r["created_raw"], reverse=True)
        done = sorted([r for r in rows if r["status"] == "HOAN_THANH"], key=lambda r: r["created_raw"], reverse=True)
        return pending + done

    @rx.var
    def filtered_orders(self) -> list[Row]:
        q = self.order_search.strip().lower()
        return [
            r for r in self.order_rows
            if od.matches_filter(r, self.order_filter)
            and (not q or q in r["code"].lower() or q in r["supplier"].lower() or q in r["proposal_code"].lower() or q in r["items"].lower())
        ]

    @rx.var
    def order_total_pages(self) -> int:
        return max(1, math.ceil(len(self.filtered_orders) / PAGE_SIZE_ORDERS))

    @rx.var
    def order_page_rows(self) -> list[Row]:
        start = (self.order_page - 1) * PAGE_SIZE_ORDERS
        return self.filtered_orders[start:start + PAGE_SIZE_ORDERS]

    @rx.var
    def order_page_label(self) -> str:
        n = len(self.filtered_orders)
        return f"Hiển thị {len(self.order_page_rows)} / {n} đơn" if n else "Không có đơn phù hợp"

    @rx.var
    def order_counts(self) -> dict[str, int]:
        c = {"ALL": 0, "CHO_GIAO": 0, "QUA_HAN": 0, "HOAN_THANH": 0, "HUY": 0}
        for r in self.order_rows:
            c["ALL"] += 1
            for k in ("CHO_GIAO", "QUA_HAN", "HOAN_THANH", "HUY"):
                if od.matches_filter(r, k):
                    c[k] += 1
        return c

    @rx.var
    def open_order_value_fmt(self) -> str:
        return fmt_money(sum(r["total"] for r in self.order_rows if r["can_receive"]))

    @rx.var
    def received_value_fmt(self) -> str:
        return fmt_money(sum(r["total"] for r in self.order_rows if r["status"] == "HOAN_THANH"))

    # ---------- nhận hàng ----------

    @rx.var
    def receive_order(self) -> Row:
        return next((r for r in self.order_rows if r["id"] == self.receive_order_id), {})

    @rx.var
    def receive_lines(self) -> list[Row]:
        rows = []
        for l in self.receive_order.get("lines", []) or []:
            key = str(l["ing_id"])
            default = _fmt_input_num(l["qty"])
            rows.append({
                **l,
                "key": key,
                "qty_input": self.receive_qty.get(key, default),
                "exp_input": self.receive_expiry.get(key, ""),
            })
        return rows

    def open_receive(self, order_id: int):
        if not self.can_receive:
            return rx.toast.error("Chỉ Quản lý hoặc Nhân viên kho được ghi nhận nhận hàng.")
        self.receive_order_id = int(order_id)
        self.receive_qty = {}
        # Gợi ý sẵn hạn sử dụng theo danh mục từng nguyên liệu để nhân viên kho chỉ cần đối chiếu bao bì
        cats = {int(i.get("ma_nguyen_lieu", 0)): i.get("danh_muc") for i in self.ingredients}
        order = next((r for r in self.order_rows if r["id"] == int(order_id)), {})
        self.receive_expiry = {
            str(l["ing_id"]): gl.suggest_expiry(cats.get(int(l["ing_id"])))
            for l in (order.get("lines") or [])
        }

    def close_receive(self, _open: bool = False):
        if not self.receiving:
            self.receive_order_id = 0

    def set_receive_qty(self, key: str, val: str):
        self.receive_qty = {**self.receive_qty, str(key): val}

    def set_receive_expiry(self, key: str, val: str):
        self.receive_expiry = {**self.receive_expiry, str(key): val}

    def copy_order_message(self, order_id: int):
        order = next((r for r in self.order_rows if r["id"] == int(order_id)), None)
        if not order:
            return
        msg = od.build_order_message(order, self.store_name, self.store_phone, self.store_address)
        return [
            rx.set_clipboard(msg),
            rx.toast.success(f"Đã sao chép tin nhắn đặt hàng {order['code']} — dán vào Zalo/SMS cho NCC."),
        ]

    async def mark_order_shipping(self, order_id: int):
        if not self.can_receive:
            return rx.toast.error("Chỉ Quản lý hoặc Nhân viên kho được cập nhật trạng thái đơn.")
        try:
            async with self._client() as client:
                res = await client.patch(od.ORDER_STATUS_PATH.format(id=int(order_id)), json={"trang_thai": "DANG_GIAO"})
            if res.status_code == 200:
                return [rx.toast.success("Đã cập nhật trạng thái: Đang giao hàng."), OrderState.load_orders]
            return rx.toast.error(f"Cập nhật thất bại: {res.text[:200]}")
        except Exception as e:
            return rx.toast.error(f"Lỗi kết nối: {e}")

    def ask_cancel_order(self, order_id: int, code: str):
        if not self.can_receive:
            return rx.toast.error("Chỉ Quản lý hoặc Nhân viên kho được hủy đơn.")
        self.cancel_order_id = int(order_id)
        self.cancel_order_code = code

    def close_cancel_order(self, _open: bool = False):
        self.cancel_order_id = 0

    async def confirm_cancel_order(self):
        oid = self.cancel_order_id
        code = self.cancel_order_code
        self.cancel_order_id = 0
        try:
            async with self._client() as client:
                res = await client.patch(od.ORDER_STATUS_PATH.format(id=oid), json={"trang_thai": "HUY"})
            if res.status_code == 200:
                return [rx.toast.success(f"Đã hủy đơn {code}."), OrderState.load_orders]
            return rx.toast.error(f"Hủy đơn thất bại: {res.text[:200]}")
        except Exception as e:
            return rx.toast.error(f"Lỗi kết nối: {e}")

    async def confirm_receive(self):
        order = self.receive_order
        if not order:
            return
        if self.orders_is_mock:
            self.received_ids = sorted({*self.received_ids, int(order["id"])})
            self.receive_order_id = 0
            yield rx.toast.info(f"Dữ liệu mẫu: đánh dấu {order['code']} đã nhận, không ghi vào kho thật.")
            return
        lines = order.get("lines", []) or []
        if not lines:
            yield rx.toast.warning("Không tìm thấy dòng hàng của đơn này trong phiếu gốc.")
            return
        qty_inputs = {r["key"]: r["qty_input"] for r in self.receive_lines}
        payloads, errors = od.receive_payloads(int(order["id"]), lines, qty_inputs, self.receive_expiry, check_expired=True)
        if errors:
            yield rx.toast.warning(errors[0])
            return
        self.receiving = True
        yield
        ok, failed = 0, []
        atomic_items = [
            {
                "ma_nguyen_lieu": p["ma_nguyen_lieu"],
                "so_luong_thuc_nhan": p["so_luong_nhap"],
                "han_su_dung": p["han_su_dung"],
                "don_gia_nhap": p["don_gia_nhap"],
            }
            for p in payloads
        ]
        try:
            async with self._client() as client:
                res = await client.post(
                    od.ORDER_RECEIVE_PATH.format(id=order["id"]),
                    json={"items": atomic_items, "ghi_chu": "Nhập kho kiểm đếm thực tế tại quán"},
                )
                if res.status_code in (200, 201):
                    ok = len(payloads)
                elif self._is_missing_route(res):
                    # Dự phòng cho backend cũ chưa có /receive nguyên tử
                    for body in payloads:
                        r = await client.post(od.BATCH_PATH, json=body)
                        if r.status_code in (200, 201):
                            ok += 1
                        else:
                            failed.append(f"NL #{body['ma_nguyen_lieu']}: {r.text[:120]}")
                    if ok and not failed:
                        try:
                            await client.patch(od.ORDER_STATUS_PATH.format(id=order["id"]), json={"trang_thai": "HOAN_THANH"})
                        except Exception:
                            pass
                else:
                    detail = res.text[:200]
                    try:
                        detail = res.json().get("detail", detail)
                    except Exception:
                        pass
                    failed.append(str(detail))
        except Exception as e:
            failed.append(str(e))
        finally:
            self.receiving = False
        if ok and not failed:
            self.received_ids = sorted({*self.received_ids, int(order["id"])})
        self.receive_order_id = 0
        if failed:
            yield rx.toast.error(f"Nhận hàng thất bại: {failed[0]}")
        else:
            yield rx.toast.success(f"Đã nhận hàng {order['code']}: nhập {ok} lô vào kho (nguyên tử), tồn kho đã được cộng.")
        yield OrderState.load_orders
        if self.session_expired:
            yield self._force_logout()

