"""State cho Cải thiện số 4 và số 7 (tách khỏi state.py cho gọn).

- AccuracyState: độ chính xác dự báo so với số bán thực tế (MAPE) trên Tổng quan và trang Dự báo.
- ExcelState:    xuất báo cáo Excel, tải file mẫu và nhập dữ liệu từ Excel (có bước xem trước).

Cả hai là substate của State nên dùng chung token đăng nhập và client HTTP.
"""

from __future__ import annotations

import reflex as rx

from frontend import insights as ins
from frontend.state import Row, State


class AccuracyState(State):
    """Cải thiện số 4 · Đo độ chính xác dự báo so với thực tế."""

    acc: Row = ins.normalize_accuracy(None)
    acc_status: str = "idle"  # idle | loading | ok | error
    acc_error: str = ""
    acc_days: str = "28"
    acc_detail_id: str = ""

    async def load_accuracy(self):
        if not self.is_logged_in and self.auth_enabled:
            return
        self.acc_status = "loading"
        self.acc_error = ""
        yield
        params: dict[str, str] = {"so_ngay": self.acc_days}
        if self.acc_detail_id:
            params["ma_nguyen_lieu"] = self.acc_detail_id
        try:
            async with self._client() as client:
                res = await client.get(ins.ACCURACY_PATH, params=params)
            if res.status_code == 200:
                self.acc = ins.normalize_accuracy(res.json())
                self.acc_detail_id = self.acc.get("detail_id", "")
                self.acc_status = "ok"
            else:
                self.acc_status = "error"
                self.acc_error = f"Không tải được độ chính xác dự báo (mã {res.status_code}): {ins.api_error_detail(res)}"
        except Exception as e:  # noqa: BLE001
            self.acc_status = "error"
            self.acc_error = f"Không kết nối được Backend: {e}"
        if self.session_expired:
            yield self._force_logout()

    def set_acc_days(self, value: str):
        self.acc_days = value
        return AccuracyState.load_accuracy

    def select_acc_ingredient(self, ingredient_id: str):
        self.acc_detail_id = str(ingredient_id)
        return AccuracyState.load_accuracy

    @rx.var
    def acc_detail_name(self) -> str:
        for r in self.acc.get("rows", []):
            if r.get("id") == self.acc_detail_id:
                return f"{r.get('ten')} ({r.get('don_vi')})"
        return ""

    @rx.var
    def acc_worst_rows(self) -> list[Row]:
        """3 nguyên liệu dự báo lệch nhiều nhất (hiện trên Tổng quan)."""
        return list(self.acc.get("rows", []))[:3]


class ExcelState(State):
    """Cải thiện số 7 · Nhập / xuất Excel."""

    exporting: str = ""

    imp_open: bool = False
    imp_kind: str = "nguyen-lieu"
    imp_file_name: str = ""
    imp_busy: bool = False
    imp_error: str = ""
    imp_result: Row = {}
    _imp_bytes: bytes = b""

    # ---------- xuất ----------

    async def _download(self, path: str, params: dict | None, default_name: str):
        try:
            async with self._client() as client:
                res = await client.get(path, params=params, timeout=90.0)
        except Exception as e:  # noqa: BLE001
            return rx.toast.error(f"Không kết nối được Backend: {e}")
        if self.session_expired:
            return self._force_logout()
        if res.status_code != 200:
            return rx.toast.error(f"Xuất Excel thất bại: {ins.api_error_detail(res)}")
        name = ins.filename_from_disposition(res.headers.get("content-disposition"), default_name)
        return rx.download(data=res.content, filename=name, mime_type=ins.XLSX_MIME)

    async def export_excel(self, loai: str):
        if self.exporting:
            return
        self.exporting = loai
        yield
        try:
            yield await self._download(ins.EXCEL_EXPORT_PATH.format(loai=loai), None, f"{loai}.xlsx")
        finally:
            self.exporting = ""

    async def download_template(self):
        yield await self._download(
            ins.EXCEL_TEMPLATE_PATH.format(loai=self.imp_kind), None, f"mau_nhap_{self.imp_kind}.xlsx"
        )

    # ---------- nhập ----------

    def open_import(self, kind: str):
        self.imp_kind = kind if kind in ins.IMPORT_KINDS else "nguyen-lieu"
        self._reset_import()
        self.imp_open = True

    def set_imp_open(self, value: bool):
        self.imp_open = value
        if not value:
            self._reset_import()

    def set_imp_kind(self, value: str):
        if value in ins.IMPORT_KINDS and value != self.imp_kind:
            self.imp_kind = value
            self._reset_import()

    def _reset_import(self):
        self.imp_file_name = ""
        self.imp_error = ""
        self.imp_result = {}
        self._imp_bytes = b""

    async def _send_import(self, preview: bool):
        try:
            async with self._client() as client:
                res = await client.post(
                    ins.EXCEL_IMPORT_PATH.format(loai=self.imp_kind),
                    params={"xem_truoc": "true" if preview else "false"},
                    files={"file": (self.imp_file_name, self._imp_bytes, ins.XLSX_MIME)},
                    timeout=120.0,
                )
        except Exception as e:  # noqa: BLE001
            self.imp_error = f"Không kết nối được Backend: {e}"
            return False
        if res.status_code == 200:
            self.imp_result = ins.normalize_import_result(res.json())
            self.imp_error = ""
            return True
        self.imp_result = {}
        self.imp_error = ins.api_error_detail(res)
        return False

    async def handle_upload(self, files: list[rx.UploadFile]):
        if not files:
            return
        f = files[0]
        self._imp_bytes = await f.read()
        self.imp_file_name = f.name or getattr(f, "filename", "") or "du_lieu.xlsx"
        self.imp_busy = True
        self.imp_result = {}
        self.imp_error = ""
        yield
        await self._send_import(preview=True)
        self.imp_busy = False
        if self.session_expired:
            yield self._force_logout()

    async def confirm_import(self):
        if not self._imp_bytes or self.imp_busy:
            return
        self.imp_busy = True
        yield
        ok = await self._send_import(preview=False)
        self.imp_busy = False
        if ok and self.imp_result.get("saved"):
            yield rx.toast.success(self.imp_result.get("message", "Đã nhập dữ liệu từ Excel."))
            self._imp_bytes = b""
            if self.imp_kind == "nguyen-lieu":
                yield State.load_inventory
            else:
                from frontend.state_insights import AccuracyState  # noqa: PLC0415

                yield AccuracyState.load_accuracy

    @rx.var
    def imp_kind_label(self) -> str:
        return ins.IMPORT_KINDS.get(self.imp_kind, "")

    @rx.var
    def imp_hint(self) -> str:
        return ins.IMPORT_HINTS.get(self.imp_kind, "")

    @rx.var
    def imp_can_import_sales(self) -> bool:
        return (not self.auth_enabled) or self.user_role in {"QUAN_LY", "ADMIN"}
