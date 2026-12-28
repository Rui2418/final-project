# -*- coding: utf-8 -*-
r"""从 PlantUML 数据流图（DFD）源码自动生成威胁建模工作表候选初稿（CSV）。

语法约定（与课程 EMS 一层图一致）：
  actor "名称" as 别名            -> 外部实体
  usecase "名称" as 别名          -> 加工（过程）
  database "名称" as 别名         -> 数据存储
  A --> B : 标签                  -> 数据流（标签 = 流的数据）
  rectangle "..." <<trust>> {..}  -> 信任边界（解析时不区分内外）

自动填三列：编号（空）、数据流图元素、威胁类型（元素类别 × 易感 STRIDE）。
人工填：场景描述 / 风险等级 / 对策 / 落地位置 / 状态。

用法：python tools\gen_threat_ws.py <输入.puml> [输出.csv]
输出为 UTF-8 带 BOM，Excel 双击直接打开不乱码。
"""
import re, csv, sys
from collections import Counter

THREAT_NAME = {'S': '仿冒', 'T': '篡改', 'R': '抵赖', 'I': '信息泄露', 'D': '拒绝服务', 'E': '权限提升'}
MAP = {
    'entity':  ['S', 'R'],
    'process': ['S', 'T', 'R', 'I', 'D', 'E'],
    'store':   ['T', 'I', 'R'],
    'flow':    ['T', 'I', 'D'],
}
TEMPLATE_SCENE = {
    'S': '伪装成合法交互方与该元素通信（如伪造凭据 / 会话）——具体场景待补',
    'T': '数据或逻辑在该元素处被未授权修改——具体场景待补',
    'R': '操作方事后否认经由该元素的行为——具体场景待补',
    'I': '该元素处的数据被未授权读取——具体场景待补',
    'D': '该元素被高频请求耗尽资源或阻塞——具体场景待补',
    'E': '经由该元素获得超出授权的能力——具体场景待补',
}
TEMPLATE_FIX = {
    'S': '强认证；会话管理（超时 / 轮换 / HttpOnly）——按业务落定',
    'T': '服务端校验；CSRF Token；完整性保护——按业务落定',
    'R': '审计日志（操作者 / 时间 / IP / 前后值）——按业务落定',
    'I': '访问控制过滤；脱敏；加密存储——按业务落定',
    'D': '失败锁定；验证码；限流——按业务落定',
    'E': 'RBAC；最小权限；服务端二次校验——按业务落定',
}

def clean(name):
    return name.replace('\\n', ' ').strip()

def parse(path):
    text = open(path, encoding='utf-8').read()
    actors = [clean(n) for n in re.findall(r'actor\s+"([^"]+)"\s+as\s+\w+', text)]
    procs  = [clean(n) for n in re.findall(r'usecase\s+"([^"]+)"\s+as\s+\w+', text)]
    stores = [clean(n) for n in re.findall(r'database\s+"([^"]+)"\s+as\s+\w+', text)]
    id2name = {}
    for n, i in re.findall(r'(?:actor|usecase|database)\s+"([^"]+)"\s+as\s+(\w+)', text):
        id2name[i] = clean(n)
    flows = []
    for m in re.finditer(r'(\w+)\s*-->\s*(\w+)\s*(?::\s*(.+?))?\s*$', text, re.M):
        src, dst, label = m.group(1), m.group(2), (m.group(3) or '').strip()
        flows.append((id2name.get(src, src), id2name.get(dst, dst), label))
    return actors, procs, stores, flows

def generate(path, out):
    actors, procs, stores, flows = parse(path)
    rows = []
    def add(elem, letter):
        rows.append(['', elem, f'{letter} {THREAT_NAME[letter]}',
                     TEMPLATE_SCENE[letter], '待评', TEMPLATE_FIX[letter], '待填', '候选'])
    for a in actors:
        for l in MAP['entity']:
            add(f'外部实体：{a}', l)
    for p in procs:
        for l in MAP['process']:
            add(f'加工：{p}', l)
    for s in stores:
        for l in MAP['store']:
            add(f'数据存储：{s}', l)
    for src, dst, label in flows:
        for l in MAP['flow']:
            add(f'数据流"{label or "(未标注)"}"：{src} → {dst}', l)
    with open(out, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['编号', '数据流图元素', '威胁类型', '场景描述', '风险等级', '对策', '落地位置', '状态'])
        w.writerows(rows)
    print('元素: 实体%d 加工%d 存储%d 数据流%d | 候选 %d 行 -> %s' % (
        len(actors), len(procs), len(stores), len(flows), len(rows), out))
    print('按类别:', dict(Counter(r[2].split()[0] for r in rows)))

if __name__ == '__main__':
    src = sys.argv[1] if len(sys.argv) > 1 else 'EMS一层数据流图.puml'
    dst = sys.argv[2] if len(sys.argv) > 2 else '威胁建模工作表-候选初稿.csv'
    generate(src, dst)
