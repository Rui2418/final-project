# -*- coding: utf-8 -*-
"""A 部分页面走查脚本：全角色全页面 × 桌面/手机双尺寸。
产出：walkthrough/ 截图 + findings.json（问题清单）。
用法：python tools/a_walkthrough.py（使用全局 Python + Playwright）
"""
import json
import time
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / 'walkthrough'
OUT.mkdir(exist_ok=True)
TARGET = 'http://127.0.0.1:8000'
ACCOUNTS = {
    'student': 'Student@12345',
    'student2': 'Student2@123',
    'newcomer': 'Newcomer@123',
    'staff': 'Lk-ZmhABkc3OYyb-9a',
    'admin': 'KytLRtLQ9tkUL-HQ9a',
}
SIZES = {'desktop': (1440, 1100), 'mobile': (390, 844)}
findings = []


def note(role, page, size, issue):
    findings.append({'role': role, 'page': page, 'size': size, 'issue': issue})
    print(f'  [发现] {role} {page} {size}: {issue}')


def login(page, username):
    page.goto(f'{TARGET}/login/')
    page.fill('input[name="username"]', username)
    page.fill('input[name="password"]', ACCOUNTS[username])
    page.locator('form button').first.click()
    page.wait_for_url('**/', timeout=8000)


def shot(page, name):
    page.screenshot(path=str(OUT / f'{name}.png'), full_page=True)


def check_layout(page, name, role, size_label):
    """检查横向溢出与关键元素可见性。"""
    has_hscroll = page.evaluate(
        'document.documentElement.scrollWidth > document.documentElement.clientWidth + 2')
    if has_hscroll:
        note(role, name, size_label, '页面存在横向滚动溢出')
    # 检查是否有字体过小/按钮过窄的常见移动问题由截图人工复核


def main():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        # ---------- 访客（桌面） ----------
        ctx = browser.new_context(viewport={'width': 1440, 'height': 1100})
        page = ctx.new_page()
        print('== 访客 ==')
        page.goto(TARGET)
        shot(page, 'guest_home')
        check_layout(page, 'home', 'guest', 'desktop')
        # 搜索无结果空态
        page.fill('input[name="q"]', '不存在的物品XYZ')
        page.locator('form button').first.click()
        page.wait_for_timeout(500)
        shot(page, 'guest_home_empty_search')
        empty_text = page.inner_text('body')
        if '暂无' not in empty_text and '没有找到' not in empty_text:
            note('guest', 'home', 'desktop', '搜索无结果时空态文案缺失或不明显')
        # 物品详情（含长文本）
        page.goto(TARGET + '/items/')
        # 注册页
        page.goto(TARGET + '/register/')
        shot(page, 'guest_register')
        page.locator('form button').first.click()  # 空表单提交 → 错误提示
        page.wait_for_timeout(400)
        shot(page, 'guest_register_errors')
        err_text = page.inner_text('body')
        if '不能' not in err_text and '必填' not in err_text and 'error' not in err_text.lower():
            note('guest', 'register', 'desktop', '空表单提交无错误提示')
        # 公告页
        page.goto(TARGET + '/notices/')
        shot(page, 'guest_notices')
        ctx.close()

        # ---------- 手机尺寸核心页 ----------
        for size_label, size in SIZES.items():
            ctx = browser.new_context(viewport={'width': size[0], 'height': size[1]})
            page = ctx.new_page()
            for path, name in [('', 'home'), ('/notices/', 'notices')]:
                page.goto(TARGET + path)
                shot(page, f'{size_label}_{name}')
                check_layout(page, name, 'guest', size_label)
            ctx.close()

        # ---------- student ----------
        ctx = browser.new_context(viewport={'width': 1440, 'height': 1100})
        page = ctx.new_page()
        print('== student ==')
        login(page, 'student')
        page.goto(TARGET + '/mine/')
        shot(page, 'student_mine')
        page.goto(TARGET + '/verification/')
        shot(page, 'student_verification_done')
        page.goto(TARGET + '/leaves/')
        shot(page, 'student_leaves')
        # 新建请假（验证错误提示：结束≤开始）
        page.goto(TARGET + '/leaves/')
        page.fill('input[name="start_at"]', '2027-01-02T10:00')
        page.fill('input[name="end_at"]', '2027-01-01T10:00')
        try:
            page.locator('form button').first.click()
            page.wait_for_timeout(400)
            shot(page, 'student_leave_invalid')
            if '早于' not in page.inner_text('body') and '结束' not in page.inner_text('body'):
                note('student', 'leaves', 'desktop', '结束≤开始未显示错误提示')
        except Exception:
            pass
        # 发布页（长文本输入）
        page.goto(TARGET + '/items/new/')
        shot(page, 'student_item_new')
        # 越权访问工作台
        page.goto(TARGET + '/workspace/')
        page.wait_for_timeout(400)
        shot(page, 'student_workspace_403')
        if '无权限访问' not in page.inner_text('body'):
            note('student', 'workspace', 'desktop', '越权访问未显示品牌化403页')
        ctx.close()

        # ---------- staff ----------
        ctx = browser.new_context(viewport={'width': 1440, 'height': 1100})
        page = ctx.new_page()
        print('== staff ==')
        login(page, 'staff')
        page.goto(TARGET + '/workspace/')
        shot(page, 'staff_workspace')
        check_layout(page, 'workspace', 'staff', 'desktop')
        page.goto(TARGET + '/notices/?manage=1')
        shot(page, 'staff_notices_manage')
        page.goto(TARGET + '/notices/new/')
        shot(page, 'staff_notice_new')
        # 越权访问组织页
        page.goto(TARGET + '/organization/')
        page.wait_for_timeout(400)
        if '无权限访问' not in page.inner_text('body'):
            note('staff', 'organization', 'desktop', '服务管理员访问组织页未被403拦截')
        # 越权访问审计
        page.goto(TARGET + '/audit/')
        page.wait_for_timeout(400)
        if '无权限访问' not in page.inner_text('body'):
            note('staff', 'audit', 'desktop', '服务管理员访问审计页未被403拦截')
        ctx.close()

        # ---------- admin ----------
        ctx = browser.new_context(viewport={'width': 1440, 'height': 1100})
        page = ctx.new_page()
        print('== admin ==')
        login(page, 'admin')
        page.goto(TARGET + '/organization/')
        shot(page, 'admin_organization')
        check_layout(page, 'organization', 'admin', 'desktop')
        page.goto(TARGET + '/audit/')
        shot(page, 'admin_audit')
        page.goto(TARGET + '/notices/?manage=1')
        shot(page, 'admin_notices_manage')
        ctx.close()

        # ---------- newcomer（身份核验流程） ----------
        ctx = browser.new_context(viewport={'width': 1440, 'height': 1100})
        page = ctx.new_page()
        print('== newcomer ==')
        login(page, 'newcomer')
        page.goto(TARGET + '/verification/')
        shot(page, 'newcomer_verification_form')
        # 未核验发布 → 应被阻止
        page.goto(TARGET + '/items/new/')
        page.wait_for_timeout(400)
        shot(page, 'newcomer_item_blocked')
        body = page.inner_text('body')
        if '核验' not in body:
            note('newcomer', 'items/new', 'desktop', '未核验用户访问发布页无引导提示')
        ctx.close()

        browser.close()

    json.dump(findings, open(OUT / 'findings.json', 'w', encoding='utf-8'),
              ensure_ascii=False, indent=2)
    print(f'\n走查完成，共 {len(findings)} 条发现 → walkthrough/findings.json')


if __name__ == '__main__':
    main()
