// Tuần 12 · Kịch bản kiểm thử End-to-End bằng Playwright (chạy với Backend + Frontend đang bật).
// Luồng: đăng nhập Quản lý -> chạy AI Agent -> mở phiếu -> sửa số lượng -> từ chối không lý do (phải bị chặn)
//        -> duyệt -> trang Đơn mua hàng -> nhận hàng nhập kho -> lịch sử duyệt -> giao diện điện thoại.
// Cài:  npm i -D playwright && npx playwright install chromium
// Chạy: node tests/e2e_smoke.js      (BASE_URL, SHOT_DIR tùy chọn)
// Lưu ý: kịch bản tạo phiếu và nhập kho thật trong CSDL, nên chạy trên CSDL thử nghiệm.
const { chromium } = require('playwright');
const fs = require('fs');
const S = process.env.SHOT_DIR || './e2e_shots/';
const BASE = process.env.BASE_URL || 'http://localhost:3000';
fs.mkdirSync(S, { recursive: true });
(async () => {
  const b = await chromium.launch();
  const p = await b.newPage({ viewport: { width: 1440, height: 1000 } });
  const errs = [];
  p.on('pageerror', e => errs.push('pageerror ' + e.message));
  p.on('console', m => { if (m.type() === 'error') errs.push('console ' + m.text()); });
  const step = async (name, fn) => { try { await fn(); console.log('OK', name); } catch (e) { console.log('FAIL', name, e.message.split('\n')[0]); await p.screenshot({ path: S + 'fail_' + name + '.png', fullPage: true }); } };
  await step('login', async () => {
    await p.goto(BASE + '/login');
    await p.waitForTimeout(2500);
    await p.locator('input').first().fill('quanly@coffee.vn');
    await p.locator('input[type=password]').fill('admin123');
    await p.keyboard.press('Enter');
    await p.waitForURL('**/dashboard', { timeout: 20000 });
    await p.waitForTimeout(3000);
    await p.screenshot({ path: S + '01_dashboard.png', fullPage: true });
  });
  await step('agent', async () => {
    await p.goto(BASE + '/ai-agent'); await p.waitForTimeout(4000);
    await p.screenshot({ path: S + '02_agent_before.png', fullPage: true });
    await p.getByRole('button', { name: 'Chạy AI Agent' }).click();
    await p.getByText('KẾT QUẢ LẦN CHẠY').waitFor({ timeout: 90000 });
    await p.waitForTimeout(1500);
    await p.screenshot({ path: S + '03_agent_result.png', fullPage: true });
  });
  await step('open-proposal', async () => {
    const btn = p.getByRole('button', { name: /Mở phiếu/ });
    if (await btn.count()) { await btn.click(); } else { await p.goto(BASE + '/proposals'); await p.waitForTimeout(2500); await p.locator('a[href^="/proposals/"]').first().click(); }
    await p.waitForURL('**/proposals/*', { timeout: 20000 }); await p.waitForTimeout(3000);
    await p.screenshot({ path: S + '04_detail.png', fullPage: true });
  });
  await step('edit-modify', async () => {
    await p.getByRole('button', { name: 'Chỉnh sửa số lượng' }).click(); await p.waitForTimeout(800);
    const inp = p.locator('input[aria-label="Số lượng mới"]').first();
    await inp.fill('3'); await p.waitForTimeout(800);
    await p.screenshot({ path: S + '05_edit.png', fullPage: true });
    await p.getByRole('button', { name: /Gửi điều chỉnh/ }).click(); await p.waitForTimeout(800);
    await p.screenshot({ path: S + '06_confirm_modify.png' });
    await p.getByRole('button', { name: 'Xác nhận gửi' }).click(); await p.waitForTimeout(3000);
    await p.screenshot({ path: S + '07_after_modify.png', fullPage: true });
  });
  await step('reject-needs-reason', async () => {
    await p.getByRole('button', { name: 'Từ chối' }).click(); await p.waitForTimeout(1000);
    const dlg = await p.getByRole('alertdialog').count();
    console.log('  reject dialog opened without reason?', dlg > 0);
  });
  await step('approve', async () => {
    await p.getByRole('button', { name: /Duyệt đề xuất/ }).click(); await p.waitForTimeout(800);
    await p.screenshot({ path: S + '08_confirm_approve.png' });
    await p.getByRole('button', { name: 'Xác nhận duyệt' }).click(); await p.waitForTimeout(3500);
    await p.screenshot({ path: S + '09_approved.png', fullPage: true });
  });
  await step('orders', async () => {
    await p.goto(BASE + '/orders'); await p.waitForTimeout(4000);
    await p.screenshot({ path: S + '10_orders.png', fullPage: true });
    await p.getByRole('button', { name: /Nhận hàng/ }).first().click(); await p.waitForTimeout(1000);
    await p.screenshot({ path: S + '11_receive.png' });
    await p.getByRole('button', { name: /Xác nhận nhập kho/ }).click(); await p.waitForTimeout(4000);
    await p.screenshot({ path: S + '12_received.png', fullPage: true });
  });
  await step('history', async () => {
    await p.goto(BASE + '/history'); await p.waitForTimeout(3000);
    await p.screenshot({ path: S + '13_history.png', fullPage: true });
  });
  await step('mobile-orders', async () => {
    await p.setViewportSize({ width: 390, height: 844 });
    await p.goto(BASE + '/orders'); await p.waitForTimeout(3500);
    await p.screenshot({ path: S + '14_mobile_orders.png', fullPage: true });
    await p.goto(BASE + '/ai-agent'); await p.waitForTimeout(3500);
    await p.screenshot({ path: S + '15_mobile_agent.png', fullPage: true });
  });
  console.log('ERRORS', JSON.stringify(errs.slice(0, 10)));
  await b.close();
})();
