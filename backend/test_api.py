import sys
import os

os.environ["AUTH_ENABLED"] = "true"  # test này kiểm tra cả 401/403 nên phải bật phân quyền
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
if hasattr(sys.stdout, 'reconfigure'):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

from app.core.database import SessionLocal, Base, engine
from app.api.v1.endpoints import (
    dashboard, ingredients, suppliers, inventory, proposals, auth, dinh_muc_bom, du_bao_ai, bo_sung, system, cua_hang, ban_hang
)
from app.schemas.ban_hang import YeuCauChatBanHang
from app.schemas.cua_hang import CuaHangUpdate
from app.schemas.du_bao_ai import SoLyUocLuongItem, YeuCauCapNhatSoLyUocLuong
from app.schemas.supplier import SupplierQuotationCreate
from app.schemas.inventory import InventoryTransactionCreate
from app.schemas.proposal import (
    ProposalActionRequest,
    ProposalDetailQtyItem,
    ProposalDetailsUpdateRequest,
    PurchaseOrderStatusUpdate,
)
from app.schemas.user import UserLogin
from app.schemas.dinh_muc_bom import (
    YeuCauMoPhongBom,
    MonBanDauVao,
    YeuCauTaoHoaDonPos,
)
from app.schemas.bo_sung import YeuCauTaoDeXuatBoSung, YeuCauChayAiAgent
from app.seed.seed_data import seed_database

def test_endpoints():
    print("[TEST] Bat dau kiem tra toan bo endpoints Backend API, BOM (Tuan 5) & Du bao AI (Tuan 6)...")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    seed_database(db)

    try:
        # Đảm bảo có ít nhất 1 phiếu CHO_DUYET để test
        from app.models.proposal import PurchaseProposal
        p1 = db.query(PurchaseProposal).filter(PurchaseProposal.ma_phieu_de_xuat == 1).first()
        if p1 and p1.trang_thai != "CHO_DUYET":
            p1.trang_thai = "CHO_DUYET"
            db.commit()

        # 1. Dashboard Stats & Alerts & Trends
        stats = dashboard.read_dashboard_stats(db)
        print(f"  [OK] read_dashboard_stats: {stats.tong_nguyen_lieu_dang_dung} nguyen lieu, thieu: {stats.nguy_co_thieu_hang}, cho duyet: {stats.phieu_cho_duyet}")
        assert stats.tong_nguyen_lieu_dang_dung == 15
        assert stats.nguy_co_thieu_hang >= 2
        assert stats.phieu_cho_duyet >= 1

        alerts = dashboard.read_dashboard_alerts(db)
        print(f"  [OK] read_dashboard_alerts: {len(alerts)} alerts (Nguy co thieu / Ton du / Het han)")
        assert len(alerts) > 0

        trends = dashboard.read_dashboard_trends(db)
        print(f"  [OK] read_dashboard_trends: {len(trends)} thang tieu thu")
        assert len(trends) == 12

        forecast = dashboard.read_forecast_summary(db)
        print(f"  [OK] read_forecast_summary: {len(forecast)} nguyen lieu co du lieu du bao 7 ngay")
        assert len(forecast) > 0

        # 2. Ingredients
        all_ings = ingredients.read_ingredients(None, None, None, db)
        print(f"  [OK] read_ingredients (all): {len(all_ings)} items")
        assert len(all_ings) == 15

        danger_ings = ingredients.read_ingredients(None, None, "NGUY_CO_THIEU", db)
        print(f"  [OK] read_ingredients (NGUY_CO_THIEU): {len(danger_ings)} items cham ROP")
        assert len(danger_ings) >= 2

        detail = ingredients.read_ingredient_detail(1, db)
        print(f"  [OK] read_ingredient_detail(1): {detail.ten_nguyen_lieu}, ROP: {detail.diem_dat_hang_lai_rop}, Tinh trang: {detail.tinh_trang}, Batches: {len(detail.batches)}")
        assert detail.diem_dat_hang_lai_rop > 0

        # 3. Suppliers & MCDM Algorithm
        all_sups = suppliers.read_suppliers(None, db)
        print(f"  [OK] read_suppliers: {len(all_sups)} nha cung cap")
        assert len(all_sups) == 5

        s1 = suppliers.read_supplier(1, db)
        print(f"  [OK] read_supplier(1): {s1.ten_nha_cung_cap}, {len(s1.quotations)} bao gia")
        assert len(s1.quotations) > 0

        mcdm = suppliers.compare_suppliers(1, db)
        opt = mcdm.nha_cung_cap_toi_uu
        print(f"  [OK] compare_suppliers(1) MCDM: Toi uu la '{opt.ten_nha_cung_cap}' voi Score={opt.diem_tong_hop_mcdm}/100")
        assert opt is not None
        assert opt.diem_tong_hop_mcdm > 0

        # 4. Inventory Batches & Transactions
        batches = inventory.read_batches(None, False, db)
        print(f"  [OK] read_batches: {len(batches)} lo hang")
        assert len(batches) > 0

        txs = inventory.read_transactions(None, None, 50, db)
        print(f"  [OK] read_transactions: {len(txs)} giao dich kho")
        assert len(txs) > 0

        # Ghi nhận giao dịch kiểm kê mới
        new_tx = inventory.create_transaction(
            InventoryTransactionCreate(
                ma_nguyen_lieu=1,
                loai_giao_dich="KIEM_KE",
                so_luong=12.5,
                ma_tham_chieu="TEST-KK-01",
                ghi_chu="Kiem ke cuoi ngay tu dong test"
            ),
            db
        )
        print(f"  [OK] create_transaction: Giao dich #{new_tx.ma_giao_dich} thanh cong")

        # 5. Proposals (AI Human-in-the-loop)
        props = proposals.read_proposals(None, db)
        print(f"  [OK] read_proposals: {len(props)} phieu de xuat")
        assert len(props) >= 2

        p_detail = proposals.read_proposal_detail(1, db)
        print(f"  [OK] read_proposal_detail(1): {p_detail.nguoi_tao}, Tong tien: {p_detail.tong_tien_du_kien:,.0f}d, Details: {len(p_detail.details)} mon")
        assert len(p_detail.details) >= 3

        # Phân quyền: chỉ QUAN_LY được duyệt phiếu
        from fastapi import HTTPException
        from app.api.deps import get_current_user, require_roles
        from app.models.user import User
        quan_ly = db.query(User).filter(User.email == "quanly@coffee.vn").first()
        thu_kho = db.query(User).filter(User.email == "kho@coffee.vn").first()
        admin = db.query(User).filter(User.email == "admin@coffee.vn").first()
        only_manager = require_roles("QUAN_LY")
        assert only_manager(quan_ly).vai_tro == "QUAN_LY"
        for banned in (thu_kho, admin):
            try:
                only_manager(banned)
                raise AssertionError("Vai tro khong duoc phep ma van qua duoc")
            except HTTPException as e:
                assert e.status_code == 403
        print("  [OK] require_roles(QUAN_LY): NHAN_VIEN_KHO va ADMIN bi chan 403")

        # Thực hiện duyệt phiếu (bằng tài khoản Quản lý)
        updated_p = proposals.action_proposal(
            1,
            ProposalActionRequest(
                hanh_dong="APPROVE",
                nguoi_duyet="Nguyen Van Quan Ly",
                y_kien="Duyet don hang de kip chuan bi cho cuoi tuan."
            ),
            db,
            quan_ly,
        )
        print(f"  [OK] action_proposal(1): Trang thai moi -> {updated_p.trang_thai}, Lich su duyet: {len(updated_p.approval_history)} logs")
        assert updated_p.trang_thai == "DA_DUYET"

        # Kiểm tra tự động sinh Đơn mua hàng (DON_MUA_HANG / PurchaseOrder) khi duyệt phiếu đề xuất
        orders_p1 = proposals.read_proposal_orders(1, db)
        print(f"  [OK] read_proposal_orders(1): Tu dong sinh {len(orders_p1)} don mua hang (DON_MUA_HANG) gui NCC")
        assert len(orders_p1) > 0
        all_orders = proposals.read_purchase_orders(None, None, None, db)
        print(f"  [OK] read_purchase_orders (all): {len(all_orders)} don mua hang trong he thong")
        assert len(all_orders) >= len(orders_p1)

        # Tuần 8: Chặn duyệt lại phiếu đã chốt (DA_DUYET)
        try:
            proposals.action_proposal(
                1,
                ProposalActionRequest(hanh_dong="APPROVE", y_kien="Thu duyet lai"),
                db,
                quan_ly,
            )
            raise AssertionError("Phieu DA_DUYET khong duoc phep duyet lai")
        except HTTPException as e:
            assert e.status_code == 400
        print("  [OK] Tuan 8 guard: Chan duyet lai phieu da chot (400)")

        # Test AI tự động quét kho & lập đề xuất
        ai_prop = proposals.trigger_ai_proposal(db, quan_ly)
        print(
            f"  [OK] trigger_ai_proposal: Phieu #{ai_prop.ma_phieu_de_xuat}, "
            f"Tong tien: {ai_prop.tong_tien_du_kien:,.0f}d, Details: {len(ai_prop.details)} mat hang"
        )
        assert ai_prop.tong_tien_du_kien > 0
        assert len(ai_prop.details) > 0

        # Tuần 8: Sửa số lượng dòng chi tiết (PUT /proposals/{id}/details) -> tính lại tổng tiền -> MODIFY -> APPROVE
        first_det = ai_prop.details[0]
        edited_prop = proposals.edit_proposal_details(
            ai_prop.ma_phieu_de_xuat,
            ProposalDetailsUpdateRequest(
                details=[ProposalDetailQtyItem(ma_chi_tiet=first_det.ma_chi_tiet, so_luong_de_xuat=3.0)]
            ),
            db,
            quan_ly,
        )
        assert edited_prop.details[0].so_luong_de_xuat == 3.0
        proposals.action_proposal(
            ai_prop.ma_phieu_de_xuat,
            ProposalActionRequest(hanh_dong="MODIFY", y_kien="Dieu chinh so luong test Tuan 8"),
            db,
            quan_ly,
        )
        approved_ai = proposals.action_proposal(
            ai_prop.ma_phieu_de_xuat,
            ProposalActionRequest(hanh_dong="APPROVE", y_kien="Duyet sau khi chinh sua"),
            db,
            quan_ly,
        )
        assert approved_ai.trang_thai == "DA_DUYET"
        ai_orders = proposals.read_proposal_orders(ai_prop.ma_phieu_de_xuat, db)
        assert round(sum(o.tong_tien for o in ai_orders), 2) == approved_ai.tong_tien_du_kien
        print(f"  [OK] Tuan 8 edit & approve: Tong tien don mua ({approved_ai.tong_tien_du_kien:,.0f}d) khop so luong da sua")

        # Tuần 10: Cập nhật trạng thái đơn mua hàng & nhận hàng nhập kho nguyên tử
        order_to_receive = ai_orders[0]
        patched_order = proposals.patch_purchase_order_status(
            order_to_receive.ma_don_mua,
            PurchaseOrderStatusUpdate(trang_thai="DANG_GIAO"),
            db,
            thu_kho,
        )
        assert patched_order.trang_thai == "DANG_GIAO"
        received_order = proposals.receive_order_to_inventory(
            order_to_receive.ma_don_mua,
            None,
            db,
            thu_kho,
        )
        assert received_order.trang_thai == "HOAN_THANH"
        assert received_order.da_nhap_kho is True
        print(f"  [OK] Tuan 10 E2E order receive: Don #{received_order.ma_don_mua} -> HOAN_THANH ({received_order.so_lo_da_nhap} lo da nhap)")

        # 6. Auth
        token = auth.login(UserLogin(email="quanly@coffee.vn", mat_khau="admin123"), db)
        print(f"  [OK] auth.login: Dang nhap thanh cong, Token: {token.access_token[:20]}...")
        assert token.access_token is not None

        from fastapi.security import HTTPAuthorizationCredentials
        creds = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token.access_token)
        me = auth.get_me(get_current_user(creds, db))
        assert me.email == "quanly@coffee.vn" and me.vai_tro == "QUAN_LY"
        try:
            get_current_user(None, db)
            raise AssertionError("Khong co token ma van qua duoc")
        except HTTPException as e:
            assert e.status_code == 401
        print("  [OK] get_current_user: khong token -> 401, token hop le -> dung nguoi dung")
        print(f"  [OK] auth.get_me: User '{me.ten_nguoi_dung}', Vai tro: {me.vai_tro}")

        # 7. Tuần 5: Bóc tách định mức BOM & Làm sạch dữ liệu bán hàng
        menus_bom = dinh_muc_bom.doc_thuc_don_kem_dinh_muc_bom(db)
        total_bom_lines = sum(len(m.cong_thuc_bom) for m in menus_bom)
        covered_ings = {r.ma_nguyen_lieu for m in menus_bom for r in m.cong_thuc_bom}
        print(f"  [OK] dinh_muc_bom.doc_thuc_don_kem_dinh_muc_bom: {len(menus_bom)} mon do uong, {total_bom_lines} dinh muc BOM, phu {len(covered_ings)}/15 nguyen lieu")
        assert len(menus_bom) == 12
        assert len(covered_ings) == 15

        sim_res = dinh_muc_bom.mo_phong_boc_tach_dinh_muc(
            YeuCauMoPhongBom(
                danh_sach_mon_ban=[
                    MonBanDauVao(ma_mon=1, so_luong_ly=100),  # 100 ly Cà phê Đen: 2.5kg Robusta
                    MonBanDauVao(ma_mon=4, so_luong_ly=50),   # 50 ly Cà phê Sữa Tươi Pha Máy: 1.0kg Arabica, 9.0 hộp Sữa Barista
                ],
                cap_nhat_xuat_kho=False
            ),
            db
        )
        robusta_sim = next(x for x in sim_res.danh_sach_nguyen_lieu_tieu_hao if x.ma_nguyen_lieu == 1)
        arabica_sim = next(x for x in sim_res.danh_sach_nguyen_lieu_tieu_hao if x.ma_nguyen_lieu == 2)
        print(
            f"  [OK] dinh_muc_bom.mo_phong_boc_tach_dinh_muc: {sim_res.tong_so_ly_ban} ly -> "
            f"Robusta={robusta_sim.tong_luong_tieu_hao}kg, Arabica={arabica_sim.tong_luong_tieu_hao}kg, "
            f"Doanh thu={sim_res.tong_doanh_thu_du_kien:,.0f}d, Loi nhuan gop={sim_res.loi_nhuan_gop_du_kien:,.0f}d"
        )
        assert robusta_sim.tong_luong_tieu_hao == 2.5
        assert arabica_sim.tong_luong_tieu_hao == 1.0

        etl_report = dinh_muc_bom.kich_hoat_quy_trinh_du_lieu_bom(so_ngay=365, db=db)
        print(
            f"  [OK] dinh_muc_bom.kich_hoat_quy_trinh_du_lieu_bom: Tho={etl_report.tong_dong_tho}, "
            f"Sach={etl_report.tong_dong_sach} ({etl_report.ty_le_du_lieu_sach}%), "
            f"Trung={etl_report.so_dong_trung_lap}, Thieu={etl_report.so_dong_thieu_du_lieu}, "
            f"Am/Loi={etl_report.so_dong_am_hoac_loi}, Ngoai lai(IQR)={etl_report.so_dong_ngoai_lai_da_xu_ly}, "
            f"Chuoi thoi gian={etl_report.tong_ban_ghi_tieu_hao_sinh_ra}"
        )
        assert etl_report.tong_dong_tho > etl_report.tong_dong_sach
        assert etl_report.so_dong_trung_lap > 0
        assert etl_report.so_dong_ngoai_lai_da_xu_ly > 0
        assert etl_report.tong_ban_ghi_tieu_hao_sinh_ra == 365 * 15

        ts_robusta = dinh_muc_bom.doc_chuoi_thoi_gian_nguyen_lieu(ma_nguyen_lieu=1, so_ngay=90, db=db)
        print(
            f"  [OK] dinh_muc_bom.doc_chuoi_thoi_gian_nguyen_lieu(1): {ts_robusta.so_ngay_du_lieu} ngay, "
            f"TB ngay thuong={ts_robusta.tieu_hao_ngay_thuong_tb}kg, "
            f"TB cuoi tuan={ts_robusta.tieu_hao_cuoi_tuan_tb}kg (+{ts_robusta.ty_le_tang_cuoi_tuan_pct}%)"
        )
        assert ts_robusta.so_ngay_du_lieu >= 90
        assert ts_robusta.tieu_hao_cuoi_tuan_tb > ts_robusta.tieu_hao_ngay_thuong_tb

        pos_order_res = dinh_muc_bom.tao_hoa_don_ban_hang_pos(
            YeuCauTaoHoaDonPos(
                ma_hoa_don_pos="POS-TEST-FEFO-01",
                ca_ban="SANG",
                danh_sach_mon_ban=[
                    MonBanDauVao(ma_mon=7, so_luong_ly=10),  # 10 ly Trà Đào Cam Sả
                ],
            ),
            db=db,
        )
        assert pos_order_res.da_cap_nhat_kho is True
        pos_hist = dinh_muc_bom.doc_lich_su_ban_hang_pos(ma_mon=7, ca_ban="SANG", gioi_han=10, db=db)
        print(
            f"  [OK] dinh_muc_bom.tao_hoa_don_ban_hang_pos & doc_lich_su_ban_hang_pos: Ghi nhan don POS ({pos_order_res.tong_so_ly_ban} ly), "
            f"lich su truy xuat={len(pos_hist)} dong"
        )
        assert len(pos_hist) > 0

        # 8. Tuần 6: Huấn luyện, Đánh giá Mô hình ML & Dự báo Nhu cầu 7 ngày cho 15/15 Nguyên liệu
        ml_report = du_bao_ai.kich_hoat_huan_luyen_mo_hinh(chan_troi_du_bao=7, db=db)
        ml_run = ml_report.lan_huan_luyen
        print(
            f"  [OK] du_bao_ai.kich_hoat_huan_luyen_mo_hinh: {ml_run.so_nguyen_lieu}/15 nguyen lieu, "
            f"Baseline MAPE={ml_run.baseline_mape_tb}% -> ML MAPE={ml_run.ml_mape_tb}% "
            f"(-{ml_run.muc_giam_sai_so_mape_pct}%), thang nhieu nhat={ml_run.mo_hinh_tot_nhat_pho_bien}"
        )
        assert ml_run.so_nguyen_lieu == 15
        assert ml_run.ml_mape_tb < ml_run.baseline_mape_tb
        assert ml_run.ml_mape_tb < 10.0
        assert ml_run.muc_giam_sai_so_mape_pct > 40.0
        assert len(ml_report.bang_xep_hang_mo_hinh) == 5
        assert len(ml_report.danh_sach_du_bao_7_ngay) == 15

        tong_quan_ai = du_bao_ai.doc_tong_quan_du_bao_ai(db=db)
        assert tong_quan_ai.lan_huan_luyen.ma_lan_huan_luyen == ml_run.ma_lan_huan_luyen

        so_sanh_all = du_bao_ai.doc_bang_so_sanh_mo_hinh(ma_nguyen_lieu=None, chi_lay_tot_nhat=False, db=db)
        so_sanh_best = du_bao_ai.doc_bang_so_sanh_mo_hinh(ma_nguyen_lieu=None, chi_lay_tot_nhat=True, db=db)
        print(
            f"  [OK] du_bao_ai.doc_bang_so_sanh_mo_hinh: {len(so_sanh_all)} dong (15 NL x 5 mo hinh), "
            f"{len(so_sanh_best)} mo hinh thang cuoc"
        )
        assert len(so_sanh_all) == 75
        assert len(so_sanh_best) == 15

        du_bao_all = du_bao_ai.doc_du_bao_7_ngay_tat_ca(danh_muc=None, db=db)
        assert len(du_bao_all) == 15
        assert all(len(x.du_bao_chi_tiet) == 7 for x in du_bao_all)

        ct_robusta = du_bao_ai.doc_chi_tiet_du_bao_nguyen_lieu(ma_nguyen_lieu=1, db=db)
        print(
            f"  [OK] du_bao_ai.doc_chi_tiet_du_bao_nguyen_lieu(1): Mo hinh={ct_robusta.mo_hinh_duoc_chon}, "
            f"ACF7={ct_robusta.chan_doan_chuoi.tu_tuong_quan_lag_7}, "
            f"Test points={len(ct_robusta.kiem_thu_thuc_te_vs_du_bao)}, Tong 7N={ct_robusta.tong_du_bao_7_ngay}kg"
        )
        assert len(ct_robusta.kiem_thu_thuc_te_vs_du_bao) >= 40
        assert len(ct_robusta.du_bao_7_ngay_toi) == 7

        # Kiểm tra Dashboard forecast không còn rơi về 'Ước tính tạm' sau khi huấn luyện Tuần 6
        dash_forecast = dashboard.read_forecast_summary(db)
        assert len(dash_forecast) > 0
        assert all(not f.la_du_lieu_uoc_tinh for f in dash_forecast)
        print(
            f"  [OK] dashboard.read_forecast_summary (sau Tuan 6): 100% dung du bao AI that "
            f"({len(dash_forecast)} nguyen lieu hien thi, khong con uoc tinh tam)"
        )

        lich_su_ml = du_bao_ai.doc_lich_su_huan_luyen(gioi_han=5, db=db)
        assert len(lich_su_ml) >= 1

        # 9. Tuần 7: Kế hoạch Bổ sung Tồn kho (ROP, Safety Stock, MCDM, MOQ) & Hybrid Multi-Model AI Agent
        kien_truc_mm = bo_sung.doc_kien_truc_multi_model()
        assert len(kien_truc_mm.danh_sach_4_tools_an_toan) == 4
        assert len(kien_truc_mm.cac_mo_hinh_ket_hop) >= 4
        print(
            f"  [OK] bo_sung.doc_kien_truc_multi_model: {len(kien_truc_mm.cac_mo_hinh_ket_hop)} mo hinh ket hop, "
            f"4 Tools an toan ({kien_truc_mm.mo_hinh_agent_mac_dinh})"
        )

        ke_hoach_all = bo_sung.doc_ke_hoach_bo_sung(chi_lay_can_dat=False, db=db)
        ke_hoach_need = bo_sung.doc_ke_hoach_bo_sung(chi_lay_can_dat=True, db=db)
        assert len(ke_hoach_all) == 15
        assert len(ke_hoach_need) >= 2
        for kh in ke_hoach_all:
            assert kh.diem_dat_hang_lai_rop > 0
            assert kh.nha_cung_cap_chon is not None
            assert kh.nha_cung_cap_chon.diem_tong_hop_mcdm > 0
            if kh.can_dat_hang:
                assert kh.so_luong_can_dat >= kh.nha_cung_cap_chon.so_luong_dat_toi_thieu
                assert kh.thanh_tien_du_kien > 0
                assert "MCDM" in kh.ly_do_chon_ncc
        print(
            f"  [OK] bo_sung.doc_ke_hoach_bo_sung: {len(ke_hoach_all)}/15 nguyen lieu co ROP & NCC MCDM, "
            f"{len(ke_hoach_need)} nguyen lieu can dat hang (da lam tron MOQ & don vi roi rac)"
        )

        # Kiểm thử tạo đề xuất bổ sung cho 1 nguyên liệu từ bảng ROP (POST /api/v1/bo-sung/tao-de-xuat)
        target_item = ke_hoach_need[0]
        single_prop = bo_sung.tao_de_xuat_bo_sung(
            YeuCauTaoDeXuatBoSung(
                ma_nguyen_lieu=target_item.ma_nguyen_lieu,
                so_luong=target_item.so_luong_can_dat,
                ma_nha_cung_cap=target_item.nha_cung_cap_chon.ma_nha_cung_cap if target_item.nha_cung_cap_chon else None,
            ),
            db=db,
        )
        assert single_prop.trang_thai == "CHO_DUYET"
        assert len(single_prop.details) == 1
        assert single_prop.details[0].ma_nguyen_lieu == target_item.ma_nguyen_lieu
        assert single_prop.tong_tien_du_kien > 0
        print(
            f"  [OK] bo_sung.tao_de_xuat_bo_sung: Phieu #{single_prop.ma_phieu_de_xuat} ({single_prop.trang_thai}) "
            f"cho '{target_item.ten_nguyen_lieu}', SL={single_prop.details[0].so_luong_de_xuat} {target_item.don_vi_tinh}, "
            f"Tong tien={single_prop.tong_tien_du_kien:,.0f}d"
        )

        # Kiểm thử thực thi Hybrid Multi-Model AI Agent (Function Calling 4 Tools)
        agent_res = bo_sung.kich_hoat_hybrid_ai_agent(
            YeuCauChayAiAgent(
                yeu_cau="Quet kho Tuan 7, ket hop du bao ML 7 ngay va MCDM de lap phieu de xuat cho duyet.",
                tao_phieu_de_xuat=True,
            ),
            db=db,
        )
        assert agent_res.so_buoc_suy_luan >= 4
        called_tool_names = {t.ten_tool for t in agent_res.danh_sach_tool_da_goi}
        assert "lay_danh_sach_canh_bao_ton_kho" in called_tool_names
        assert "lay_du_bao_nhu_cau" in called_tool_names
        assert "lay_bao_gia_nha_cung_cap" in called_tool_names
        assert "tao_phieu_de_xuat_mua" in called_tool_names
        assert agent_res.ma_phieu_de_xuat is not None
        print(
            f"  [OK] bo_sung.kich_hoat_hybrid_ai_agent: {agent_res.so_buoc_suy_luan} buoc goi Tool "
            f"({', '.join(sorted(called_tool_names))}) -> Phieu #{agent_res.ma_phieu_de_xuat} (CHO_DUYET)"
        )

        nhat_ky_agent = bo_sung.doc_nhat_ky_ai_agent(gioi_han=10, db=db)
        assert len(nhat_ky_agent) >= 1
        chi_tiet_nk = bo_sung.doc_chi_tiet_nhat_ky_ai_agent(ma_nhat_ky=nhat_ky_agent[0].ma_nhat_ky, db=db)
        assert len(chi_tiet_nk.danh_sach_tool_da_goi) >= 4
        print(f"  [OK] bo_sung.doc_nhat_ky_ai_agent: Luu vet {len(nhat_ky_agent)} phien suy luan cua AI Agent")

        # 10. Tuần 11: Trạng thái hệ thống & Tác vụ bảo trì định kỳ
        sys_status = system.read_system_status(db=db)
        assert sys_status["status"] == "healthy"
        maint = system.trigger_maintenance(db=db, current_user=admin)
        assert maint["status"] == "completed"
        print(f"  [OK] system.read_system_status & trigger_maintenance: status={sys_status['status']}, dialect={sys_status['database']['dialect']}")

        # 11. Đợt bổ sung: Thông tin quán, tiến độ thiết lập 4 bước, Chatbox bán hàng & Số ly ước lượng
        store_info = cua_hang.doc_thong_tin_cua_hang(db=db)
        assert store_info.ten_cua_hang == store_info.ten_quan
        updated_store = cua_hang.sua_thong_tin_cua_hang(
            CuaHangUpdate(ten_cua_hang=store_info.ten_cua_hang, chi_nhanh="Chi nhánh 01"),
            db=db,
            current_user=quan_ly,
        )
        assert updated_store.da_cau_hinh is True
        setup_st = cua_hang.doc_trang_thai_thiet_lap(db=db)
        assert setup_st.hoan_tat is True and setup_st.so_buoc_hoan_thanh == 4

        chat_res = ban_hang.chat_lap_phieu_ban_hang(
            YeuCauChatBanHang(tin_nhan="ca sáng bán 30 bạc xỉu, 12 đen đá"),
            db=db,
            current_user=thu_kho,
        )
        assert chat_res.phieu_xem_truoc is not None
        assert chat_res.phieu_xem_truoc.da_cap_nhat_kho is False
        assert chat_res.phieu_xem_truoc.tong_so_ly_ban == 42.0

        est_res = du_bao_ai.luu_so_ly_uoc_luong(
            YeuCauCapNhatSoLyUocLuong(danh_sach=[SoLyUocLuongItem(ma_mon=1, so_ly_moi_ngay=45.0)]),
            db=db,
            current_user=quan_ly,
        )
        assert est_res.tong_so_ly_moi_ngay == 45.0
        print(f"  [OK] cua_hang, ban_hang.chat & du_bao_ai.so_ly_uoc_luong: 4/4 setup, chat={chat_res.phieu_xem_truoc.tong_so_ly_ban} ly (khong tru kho)")

        print("\n[SUCCESS] TOAN BO 100% CAC ENDPOINT VA QUY TRINH DU LIEU - AI (TUAN 1 - TUAN 12 + BO SUNG) DA PASS HOAN HAO!\n")

    finally:
        db.close()

if __name__ == "__main__":
    test_endpoints()
