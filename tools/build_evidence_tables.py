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


# Keep IDs stable when methods are reordered or new scenarios are added.
EXTRA_CASES = {
    'test_search_and_edit': ('M01', '组织检索、更名后保留成员归属'),
    'test_duplicate_name': ('M02', '重名编辑保留原记录'),
    'test_delete_empty': ('M03', '仅 POST 可删除空组织并记录审计'),
    'test_inactive_member_protected': ('M04', '停用成员的组织仍受保护'),
    'test_history_protected': ('M05', '保留历史身份核验关联'),
    'test_department_admin_only': ('M06', '组织维护仅限系统管理员'),
    'test_author_and_admin_edit': ('M07', '公告编辑保留作者与发布时间'),
    'test_other_users_cannot_edit': ('M08', '限制非作者与学生编辑公告'),
    'test_invalid_or_withdrawn': ('M09', '拒绝无效内容，归档编辑后仍不公开'),
    'test_csrf_required': ('M10', '组织和公告写入要求 CSRF 令牌'),
    'test_evidence_scope': ('A01', '凭证可见范围和缓存控制'),
    'test_demotion_applies_to_existing_session': ('A02', '降级后收回旧会话的管理权限'),
    'test_disable_then_reenable_invalidates_old_sessions': ('A03', '重新启用后旧会话仍失效'),
    'test_self_review_excluded_and_denied': ('A04', '工作台排除本人且服务端禁止自审'),
    'test_handover_blocks_new_claims_and_withdrawal': ('A05', '交接中禁止新增申请与撤回'),
    'test_only_applicant_completes_once': ('A06', '本人确认收取且只记一次成功审计'),
    'test_lost_item_cannot_enter_handover': ('A07', '寻物信息不能进入交接'),
    'test_withdrawn_claim_navigation': ('A08', '撤回后申请人返回个人记录，授权人员保留详情入口'),
    'test_busy_rolls_back_and_allows_manual_retry': ('T01', '写锁失败回滚，人工重提不重复写入'),
    'test_completion_failure_restores_other_applications': ('T02', '确认失败恢复主申请、物品和关联申请'),
    'test_unrelated_database_errors_are_not_classified_as_busy': ('T03', '其他数据库异常不误判为锁冲突'),
    'test_second_review_cannot_overwrite_first_decision': ('T04', '重复审批不能覆盖首次决定'),
}
TYPES = {'F': '功能', 'S': '安全', 'M': '组织与公告', 'A': '授权与状态', 'R': '恢复', 'T': '事务与异常'}


def case_rows():
    seen = set()
    for path in sorted((ROOT / 'test').glob('test_*.py')):
        module = ast.parse(path.read_text(encoding='utf-8'))
        for cls in module.body:
            if not isinstance(cls, ast.ClassDef):
                continue
            for node in cls.body:
                if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) or not node.name.startswith('test_'):
                    continue
                legacy = node.name.split('_')[1]
                if legacy in LABELS:
                    key, label = legacy, LABELS[legacy]
                elif node.name in EXTRA_CASES:
                    key, label = EXTRA_CASES[node.name]
                else:
                    raise ValueError(f'缺少场景编号与说明：{path.name} / {node.name}')
                if key in seen:
                    raise ValueError(f'场景编号重复：{key}')
                seen.add(key)
                method = f'test.{path.stem}.{cls.name}.{node.name}'
                yield [key, TYPES[key[0]], label, method, '满足方法内断言', f'python manage.py test {method}']


if __name__ == '__main__':
    rows = sorted(case_rows(), key=lambda row: ('FSMART'.index(row[0][0]), row[0]))
    with (ROOT / 'test/test-cases.csv').open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.writer(handle, lineterminator='\n')
        writer.writerow(['编号', '类型', '场景', '方法路径', '预期', '独立复验命令'])
        writer.writerows(rows)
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
    print('已生成测试用例索引及 STRIDE 威胁表（CSV带UTF-8 BOM）。')
