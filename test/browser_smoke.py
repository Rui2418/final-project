"""Browser smoke test against the local demo, including a complete claim workflow.
Run: .venv/Scripts/python test/browser_smoke.py
Reads local generated accounts. Creates its own item and retains it as demo evidence.
"""
import json
from pathlib import Path
import re
import sys
from datetime import date
from datetime import datetime, timezone
from uuid import uuid4
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8000'
OUTPUT = ROOT / 'test/browser-artifacts'
ACCOUNTS = dict(re.findall(r'^(student2?|staff|admin|newcomer) / (\S+)', (ROOT / '.demo-accounts.txt').read_text(encoding='utf-8'), re.M))

def login(page, username):
    page.goto(BASE + '/login/')
    page.locator('#username').fill(username)
    page.locator('#password').fill(ACCOUNTS[username])
    page.get_by_role('button', name='登录平台').click()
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
        phone.on('pageerror', lambda e: errors.append(str(e)))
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

        # Exercise only records created by this run; retain the archived notice.
        token = uuid4().hex[:8]
        page.get_by_role('button', name='退出', exact=True).click()
        login(page, 'newcomer')
        forbidden = page.goto(claim_url)
        assert forbidden.status == 404
        assert '笔帽内侧刻有一颗小星星' not in page.content()
        page.screenshot(path=str(OUTPUT / 'claim-forbidden.png'), full_page=True)
        page.goto(BASE + '/')
        if page.get_by_role('button', name='退出', exact=True).count():
            page.get_by_role('button', name='退出', exact=True).click()
        login(page, 'staff')
        page.goto(BASE + '/notices/new/')
        page.locator('#id_title').fill('浏览器验证公告 ' + token)
        page.locator('#id_content').fill('本条公告用于验证编辑、撤回和重新发布流程。')
        page.get_by_role('button', name='发布公告', exact=True).click()
        article = page.locator('article').filter(has=page.get_by_role('heading', name='浏览器验证公告 ' + token))
        notice_id = article.get_attribute('id').removeprefix('notice-')
        article.get_by_role('link', name='编辑公告').click()
        page.locator('#id_title').fill('修订领取指引 ' + token)
        page.locator('#id_content').fill('安全展示：<script>alert(42)</script> 应作为纯文本显示。')
        page.get_by_role('button', name='保存', exact=True).click()
        article = page.locator('#notice-' + notice_id)
        assert article.get_by_role('heading', name='修订领取指引 ' + token).is_visible()
        assert article.locator('script').count() == 0
        page.once('dialog', lambda dialog: dialog.accept())
        article.get_by_role('button', name='撤回公告').click()
        assert page.locator('#notice-' + notice_id).count() == 0
        page.get_by_role('link', name='公告管理 →').click()
        article = page.locator('#notice-' + notice_id)
        assert article.get_by_text('已撤回', exact=True).is_visible()
        page.screenshot(path=str(OUTPUT / 'notice-management.png'), full_page=True)
        page.once('dialog', lambda dialog: dialog.accept())
        article.get_by_role('button', name='重新发布').click()
        page.goto(BASE + '/notices/')
        article = page.locator('#notice-' + notice_id)
        assert article.is_visible()
        page.once('dialog', lambda dialog: dialog.accept())
        article.get_by_role('button', name='撤回公告').click()
        login(phone, 'staff')
        phone.goto(BASE + '/notices/?manage=1')
        assert phone.locator('body').evaluate('(el) => el.scrollWidth <= window.innerWidth')
        phone.screenshot(path=str(OUTPUT / 'notice-management-mobile.png'), full_page=True)

        page.get_by_role('button', name='退出', exact=True).click()
        login(page, 'admin')
        page.goto(BASE + '/organization/')
        page.locator('#id_name').fill('浏览器验证空组织 ' + token)
        page.locator('#id_location').fill('测试服务点')
        page.get_by_role('button', name='新增组织', exact=True).click()
        row = page.locator('.organization-row').filter(has_text='浏览器验证空组织 ' + token)
        row.get_by_role('link', name='编辑', exact=True).click()
        page.locator('#id_name').fill('已修订测试组织 ' + token)
        page.locator('#id_location').fill('新服务点')
        page.get_by_role('button', name='保存', exact=True).click()
        row = page.locator('.organization-row').filter(has_text='已修订测试组织 ' + token)
        assert row.get_by_text('新服务点', exact=True).is_visible()
        page.screenshot(path=str(OUTPUT / 'organization-management.png'), full_page=True)
        row.get_by_role('link', name='删除', exact=True).click()
        assert page.get_by_role('heading', name='删除组织', exact=True).is_visible()
        page.once('dialog', lambda dialog: dialog.accept())
        page.get_by_role('button', name='确认删除空组织').click()
        assert page.locator('.organization-row').filter(has_text='已修订测试组织 ' + token).count() == 0
        phone.get_by_role('button', name='退出', exact=True).click()
        login(phone, 'admin')
        phone.goto(BASE + '/organization/')
        assert phone.locator('body').evaluate('(el) => el.scrollWidth <= window.innerWidth')
        assert phone.locator('.table-scroll').evaluate('(el) => el.scrollWidth > el.clientWidth')
        phone.screenshot(path=str(OUTPUT / 'organization-management-mobile.png'), full_page=True)
        assert not errors, errors
        result = {'status': 'PASS', 'desktop': '1440x1100', 'mobile': '390x844',
                  'executed_at': datetime.now(timezone.utc).isoformat(),
                  'workflow': 'student2 publish -> student claim -> staff approve -> student complete -> returned',
                  'notice_workflow': 'publish -> edit (escaped script) -> withdraw -> republish -> archive',
                  'organization_workflow': 'create own empty organization -> edit -> confirm -> delete',
                  'unrelated_user_claim_access': 404,
                  'management_mobile_overflow': False,
                  'mobile_member_table_scrolls_inside_panel': True,
                  'javascript_errors': errors, 'item_url': item_url, 'claim_url': claim_url}
        (ROOT / 'test/browser-result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps(result, ensure_ascii=False, indent=2))
        browser.close()
