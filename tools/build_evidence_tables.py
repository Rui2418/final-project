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
    'F28': '编辑组织保留成员关联与审计', 'F29': '删除空组织并审计',
    'F30': '编辑已发布公告保留作者', 'F31': '归档编辑与重新发布及幂等审计',
    'F32': '公告管理分页保留管理参数', 'F33': '系统管理员管理其他作者公告',
    'S20': '非系统管理员禁止编辑删除组织', 'S21': '成员引用阻止组织删除且模型级保护',
    'S22': '各状态核验历史阻止组织删除', 'S23': '重复组织名编辑拒绝且不写审计',
    'S24': '其他作者公告禁止越权改写发布撤回', 'S25': '归档公告不泄漏给访客学生及其他作者',
    'S26': '公告脚本转义且作者发布状态白名单', 'S27': '管理接口CSRF及GET不修改数据',
    'S28': '学生无公告写权限即使曾为作者', 'S29': '公告无效编辑不写入部分数据',
    'S30': '编辑期间交错撤回不被旧发布状态覆盖',
    'R01': '副本恢复一致且原库不变并识别数据变化',
    'R02': '拒绝缺失原库和覆盖已有输出', 'R03': '外键损坏时恢复验证失败',
}

if __name__ == '__main__':
    total = 0
    with (ROOT / 'test/test-cases.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(['编号', '类型', '场景', '自动化方法', '预期', '实际结果依据'])
        for path in sorted((ROOT / 'test').glob('test_*.py')):
            module = ast.parse(path.read_text(encoding='utf-8'))
            for node in ast.walk(module):
                if isinstance(node, ast.FunctionDef) and node.name.startswith('test_'):
                    key = node.name.split('_')[1]
                    category = {'F': '功能', 'S': '安全', 'R': '恢复'}[key[0]]
                    writer.writerow([key, category, LABELS[key],
                                     node.name, '通过方法内业务/状态/权限断言', '见django-tests.txt对应方法结果'])
                    total += 1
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
    print(f'已生成{total}条测试用例索引与STRIDE定稿威胁（CSV带UTF-8 BOM）。')
