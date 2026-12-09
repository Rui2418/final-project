"""Browser smoke test against the local demo, including a complete claim workflow.
Run: .venv/Scripts/python test/browser_smoke.py
Reads local generated accounts. Creates its own item and retains it as demo evidence.
"""
import json
from pathlib import Path
import re
import sys
from datetime import date
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8000'
OUTPUT = ROOT / 'test/browser-artifacts'
ACCOUNTS = dict(re.findall(r'^(student2?|staff|admin) / (\S+)', (ROOT / '.demo-accounts.txt').read_text(encoding='utf-8'), re.M))

def login(page, username):
    page.goto(BASE + '/login/')
    page.locator('#username').fill(username)
    page.locator('#password').fill(ACCOUNTS[username])
    page.get_by_role('button', name='登录拾光').click()
    page.wait_for_url(BASE + '/')

if __name__ == '__main__':
    OUTPUT.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', headless=True)
        context = browser.new_context(viewport={'width': 1440, 'height': 1100}, device_scale_factor=1)
        page = context.new_page()
        errors = []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.goto(BASE)
        page.screenshot(path=str(OUTPUT / 'home-desktop.png'), full_page=True)
        assert page.get_by_role('heading', name=re.compile('失物有归处')).is_visible()
        assert page.locator('body').evaluate('(el) => el.scrollWidth <= window.innerWidth')
        mobile = browser.new_context(viewport={'width': 390, 'height': 844}, is_mobile=True, device_scale_factor=1)
        phone = mobile.new_page()
        phone.goto(BASE)
        phone.screenshot(path=str(OUTPUT / 'home-mobile.png'), full_page=True)
        assert phone.locator('body').evaluate('(el) => el.scrollWidth <= window.innerWidth')
        login(page, 'student2')
        page.goto(BASE + '/items/new/')
        page.locator('#id_title').fill('浏览器验证 · 校园纪念笔')
        page.locator('#id_kind').select_option('found')
        page.locator('#id_category').select_option('book')
        page.locator('#id_location').fill('校园服务站')
        page.locator('#id_happened_on').fill(date.today().isoformat())
        page.locator('#id_description').fill('浏览器测试创建的招领物品，用于验证完整的认领与交接流程。')
        page.get_by_role('button', name='确认发布', exact=True).click()
        page.wait_for_url(re.compile(r'/items/[\w-]+/$'))
        item_url = page.url
        page.get_by_role('button', name='退出', exact=True).click()
        login(page, 'student')
        page.goto(item_url)
        page.locator('#id_evidence').fill('笔帽内侧刻有一颗小星星，笔身贴有校园纪念贴纸。')
        page.get_by_role('button', name='提交认领申请').click()
        page.get_by_role('link', name='查看认领进度').click()
        claim_url = page.url
        page.screenshot(path=str(OUTPUT / 'claim-pending.png'), full_page=True)
        page.get_by_role('button', name='退出', exact=True).click()
        login(page, 'staff')
        page.goto(claim_url)
        page.locator('#id_decision').select_option('approve')
        page.locator('#id_note').fill('浏览器流程测试：凭证核对通过')
        page.get_by_role('button', name='保存审核结果').click()
        assert page.get_by_text('待交接', exact=True).is_visible()
        page.get_by_role('button', name='退出', exact=True).click()
        login(page, 'student')
        page.goto(claim_url)
        page.once('dialog', lambda dialog: dialog.accept())
        page.get_by_role('button', name='我已收到物品，确认完成').click()
        assert page.get_by_text('已完成', exact=True).is_visible()
        page.screenshot(path=str(OUTPUT / 'claim-completed.png'), full_page=True)
        page.goto(item_url)
        assert page.get_by_text('已归还', exact=True).is_visible()
        assert not errors, errors
        result = {'status': 'PASS', 'desktop': '1440x1100', 'mobile': '390x844',
                  'workflow': 'student2 publish -> student claim -> staff approve -> student complete -> returned',
                  'javascript_errors': errors, 'item_url': item_url, 'claim_url': claim_url}
        (ROOT / 'test/browser-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False, indent=2))
        browser.close()
