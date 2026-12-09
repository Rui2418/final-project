"""Build reviewable CSV indexes from test methods and the finalized threat report."""
import ast
import csv
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
LABELS = {
    'F01': '访客浏览首页', 'F02': '关键词搜索命中与空结果', 'F03': '寻物/招领类型筛选',
    'F04': '物品分类筛选', 'F05': '公开物品详情', 'F06': '登录与审计',
    'F07': '退出并销毁会话', 'F08': '注册默认学生且未认证', 'F09': '已认证学生发布物品',
    'F10': '拒绝未来发生日期', 'F11': '本人撤回物品', 'F12': '提交私密认领申请',
    'F13': '拒绝重复申请', 'F14': '管理员通过认领', 'F15': '驳回必须说明原因',
    'F16': '本人确认后物品归还', 'F17': '校园身份申请提交', 'F18': '校园身份审核通过',
    'F19': '发布公告', 'F20': '撤回公告后不可见', 'F21': '新增组织',
    'F22': '角色变更及审计', 'F23': '提交领取请假', 'F24': '管理员审批请假',
    'F25': '修改密码', 'F26': '我的发布按本人过滤', 'F27': '管理页面可渲染',
    'S01': '第三方访问凭证404', 'S02': '学生管理入口403', 'S03': 'SQL注入搜索与登录回归',
    'S04': '存储型XSS转义及CSP', 'S05': '缺CSRF请求403', 'S06': '5次失败锁定10分钟',
    'S07': '禁止pending直接完成', 'S08': '禁止审核本人认领', 'S09': '禁止同物品第二次通过',
    'S10': '注册字段不能伪造角色/认证', 'S11': '公开页不泄漏认领凭证', 'S12': '未认证者禁止发布',
    'S13': '他人撤回返回404', 'S14': 'GET退出不改状态', 'S15': '拒绝同校园编号重复认证',
    'S16': '请假隐私与自审保护', 'S17': '日志不包含私密凭证',
    'S18': '默认忽略伪造转发IP', 'S19': '可信代理模式记录实际IP',
}

if __name__ == '__main__':
    module = ast.parse((ROOT / 'test/test_platform.py').read_text(encoding='utf-8'))
    with (ROOT / 'test/test-cases.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['编号', '类型', '场景', '自动化方法', '预期', '实际结果依据'])
        for node in ast.walk(module):
            if isinstance(node, ast.FunctionDef) and node.name.startswith('test_'):
                key = node.name.split('_')[1]
                writer.writerow([key, '功能' if key.startswith('F') else '安全', LABELS[key],
                                 node.name, '通过方法内业务/状态/权限断言', '见django-tests.txt对应方法结果'])
    report = (ROOT / 'docs/03-威胁建模报告.md').read_text(encoding='utf-8')
    with (ROOT / 'docs/threat/threats.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['编号', '数据流图元素', '威胁类型', '场景描述', '风险等级', '对策', '落地位置', '状态', '验证用例'])
        for line in report.splitlines():
            if not re.match(r'^\| T-\d\d \|', line):
                continue
            key, element, stride, scenario, counter, verify, state = [v.strip() for v in line.strip('|').split('|')]
            scene, risk = scenario.rsplit('，', 1)
            fix, location = counter.split('；', 1) if '；' in counter else (counter, '见设计说明书及对策')
            writer.writerow([key, element, stride, scene, risk, fix, location, state, verify])
    print('已生成46条测试用例索引与12条STRIDE定稿威胁（CSV带UTF-8 BOM）。')
