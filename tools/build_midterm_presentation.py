"""Build an editable six-slide PPTX, HTML preview and speaker notes using stdlib.

Run from any directory: python tools/build_midterm_presentation.py
The HTML and PPTX share shape coordinates and content. Screenshots are real demo
artifacts; exported copies are retained alongside the presentation for rebuilding.
"""
import base64
from datetime import datetime, timezone
from html import escape
import json
import re
from pathlib import Path
import shutil
import struct
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'docs/中期交流'
ASSETS = OUT / 'assets'
W, H = 1280, 720
GREEN, INK, MUTED = '245B48', '253F35', '65756D'
BG, LINE, PALE, GOLD = 'F6F7F2', 'DCE5DB', 'E8EFE5', 'B39451'
A = 'http://schemas.openxmlformats.org/drawingml/2006/main'
P = 'http://schemas.openxmlformats.org/presentationml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
REL = 'http://schemas.openxmlformats.org/package/2006/relationships'
for prefix, uri in [('a', A), ('p', P), ('r', R)]:
    ET.register_namespace(prefix, uri)


def el(ns, name, attrs=None, text=None):
    node = ET.Element(f'{{{ns}}}{name}', {k: str(v) for k, v in (attrs or {}).items()})
    node.text = text
    return node


def child(parent, ns, name, attrs=None, text=None):
    node = el(ns, name, attrs, text)
    parent.append(node)
    return node


def xml(node):
    return ET.tostring(node, encoding='utf-8', xml_declaration=True)


def emu(px):
    return round(px * 9525)


def load_members():
    source = ROOT.parent / '成员名单.md'
    lines = source.read_text(encoding='utf-8-sig').splitlines()
    members = []
    for line in lines:
        match = re.fullmatch(r'\s*(\S+)\s+(\d{6,20})\s*(.*?)\s*', line)
        if match:
            members.append({'name': match[1], 'student_id': match[2],
                            'role': '组长' if '组长' in match[3] else '成员'})
    if len(members) != 4 or sum(m['role'] == '组长' for m in members) != 1:
        raise ValueError('成员名单应包含四名成员，并明确一名组长。')
    for line in lines:
        cells = [cell.strip() for cell in line.strip().strip('|').split('|')]
        if len(cells) == 4:
            for member in members:
                if member['name'] == cells[0]:
                    member.update(task_role=cells[1], assignment=cells[2], presentation_role=cells[3])
    return members


class Slide:
    def __init__(self, section, title, subtitle, seconds, notes):
        self.section, self.title = section, title
        self.seconds, self.notes, self.shapes = seconds, notes, []
        self.box(0, 0, W, H, BG)
        self.box(48, 48, 7, 25, GREEN)
        self.text(72, 45, 1100, 28, section, 16, GREEN, True)
        self.text(64, 94, 1160, 58, title, 38, INK, True)
        self.text(66, 158, 1150, 38, subtitle, 20, MUTED)

    def box(self, x, y, w, h, fill, border=None, radius=False):
        self.shapes.append(dict(kind='box', x=x, y=y, w=w, h=h,
                                fill=fill, border=border, radius=radius))

    def text(self, x, y, w, h, text, size=24, color=INK, bold=False, align='left'):
        self.shapes.append(dict(kind='text', x=x, y=y, w=w, h=h,
                                text=text, size=size, color=color, bold=bold, align=align))

    def picture(self, x, y, w, h, name, crop):
        self.shapes.append(dict(kind='picture', x=x, y=y, w=w, h=h, name=name, crop=crop))

    def footer(self, number):
        self.box(64, 670, 1152, 1, LINE)
        self.text(66, 685, 920, 20, '校园失物招领与可信认证平台  /  安全开发模型及安全编程  /  中期交流', 13, MUTED)
        self.text(1120, 680, 95, 25, f'{number:02d} / 06', 15, GREEN, True, 'right')


def build_slides():
    members = load_members()
    slides = []
    s = Slide('01  项目题目', '校园失物招领与可信认证平台', '中期交流 · 阶段性成果汇报', 40,
              '我们小组的项目是“校园失物招领与可信认证平台”。'
              '我们关注三个问题：失物信息分散在不同渠道，认领时可能出现冒领，公开联系方式或证件又会暴露隐私。'
              '因此，我们希望把发布、认领、审核和交接串成一条可追踪的流程。'
              '目前已形成可本地运行的初版，这次主要汇报需求、设计、编码测试的阶段成果，以及接下来的安排。')
    s.shapes[3].update(text='校园失物招领\n与可信认证平台', size=48, y=90, h=126, w=550, color=GREEN)
    s.shapes[4].update(size=22, y=222, h=34, w=550)
    s.text(66, 282, 540, 90, '让寻找少一点等待，\n让认领多一份可信。', 32, GREEN, True)
    for x, text in [(66, '信息分散'), (234, '冒领风险'), (402, '隐私暴露')]:
        s.box(x, 390, 144, 48, PALE, radius=True)
        s.text(x, 400, 144, 28, text, 20, GREEN, align='center')
    s.text(66, 482, 530, 55, '阶段状态：本地可运行初版', 25, INK, True)
    s.text(66, 544, 550, 23, '小组成员与分工', 15, MUTED, True)
    roster = '\n'.join(f'{m["name"]}{"（组长）" if m["role"] == "组长" else ""}  {m["student_id"]}'
                       + (f'  |  {m["assignment"]}' if m.get('assignment') else '') for m in members)
    s.text(66, 572, 550, 88, roster, 17, MUTED)
    s.box(630, 224, 586, 398, 'FFFFFF', LINE, True)
    s.picture(642, 236, 562, 374, 'home.png', (230, 90, 1410, 875))
    slides.append(s)

    s = Slide('02  需求分析', '从用户场景界定功能与安全边界',
              '已形成需求规格说明书：13 组功能需求、12 条安全需求。', 70,
              '需求分析围绕学生、服务站管理员和系统管理员三个角色展开。'
              '学生负责发布和申请认领；服务站管理员核验身份、审核认领及请假；系统管理员维护组织、角色和审计。'
              '我们保留认证、权限、组织、公告和请假五类基础模块，再围绕失物招领形成特色业务。'
              '核心流程是校园身份人工核验通过后发布信息，由另一名学生提交私密凭证，管理员审核，线下交接后本人确认归还。'
              '目前已整理13组功能需求、12条可验收安全需求，并形成用例图、滥用用例图和活动图。'
              '这里的可信认证指管理员人工核验，尚未接入学校统一认证。')
    roles = [('学生', '发布寻物 / 招领\n提交私密凭证 · 确认领取'),
             ('服务站管理员', '人工身份核验 · 认领审核\n公告管理 · 领取请假审批'),
             ('系统管理员', '组织与角色维护\n管理范围控制 · 审计查询')]
    for i, (title, body) in enumerate(roles):
        x = 64 + i * 390
        s.box(x, 226, 370, 158, 'FFFFFF', LINE, True)
        s.text(x + 24, 247, 325, 36, title, 26, GREEN, True)
        s.text(x + 24, 299, 326, 68, body, 21)
    s.text(66, 414, 1100, 34, '核心业务链', 23, INK, True)
    for i, label in enumerate(['人工核验', '发布信息', '私密凭证', '管理员审核', '本人确认归还']):
        x = 64 + i * 237
        s.box(x, 466, 206, 62, PALE, radius=True)
        s.text(x + 5, 483, 196, 32, label, 22, GREEN, True, 'center')
        if i < 4:
            s.text(x + 209, 481, 27, 35, '→', 25, MUTED, align='center')
    s.text(66, 563, 1140, 60, '需求产物：SRS + 用例图 / 滥用用例图 / 活动图\n关键约束：凭证不公开、服务端鉴权、禁止本人审核。', 21, MUTED)
    slides.append(s)

    s = Slide('03  设计成果', '把权限检查与状态约束放在服务端',
              '已形成设计说明书、9 张建模图及 12 条 STRIDE 威胁条目。', 70,
              '设计采用Django单体和服务端模板，数据访问统一经过ORM，当前使用SQLite作为本地教学数据库。'
              '这样可以降低前后端联调成本，也便于在服务端统一处理会话、权限和表单校验。'
              '数据模型覆盖用户、组织、物品、认领、身份核验、公告、请假和审计等实体。'
              '认领流程通过状态机和数据库约束限制非法跳转、本人审核及一物多领。'
              '设计材料目前有9张图，威胁建模整理了12条具体威胁，覆盖STRIDE六类，并关联对策、代码位置和验证用例。'
              '当前SQLite适合本地初版，高并发行为还需要后续验证。')
    for y, title, body in [(226, '浏览器与页面', 'HTML / CSS / JavaScript'),
                           (350, 'Django 服务端', '会话 · 角色权限 · 对象授权 · 表单校验'),
                           (474, 'ORM → SQLite', '业务数据 · 状态约束 · 审计记录')]:
        s.box(64, y, 570, 94, 'FFFFFF', LINE, True)
        s.text(88, y + 12, 520, 32, title, 25, GREEN, True)
        s.text(88, y + 53, 520, 30, body, 20, MUTED)
        if y < 474:
            s.text(326, y + 94, 46, 30, '↓', 25, GREEN, align='center')
    for y, title, body in [(226, '数据模型', '用户 / 组织 / 物品 / 认领\n核验 / 公告 / 请假 / 审计'),
                           (411, '关键安全约束', '禁止本人审核 · 一物一认领\n合法状态迁移 · 私密凭证授权')]:
        s.box(664, y, 552, 157, PALE, radius=True)
        s.text(690, y + 18, 500, 36, title, 25, GREEN, True)
        s.text(690, y + 73, 500, 68, body, 22)
    s.text(66, 603, 1140, 33, '设计产物：组件 / 类 / 时序 / 部署等图 + DFD + 威胁工作表', 20, MUTED)
    slides.append(s)

    s = Slide('04  编码成果', '本地业务闭环已经跑通',
              '从发布到归还形成可演示流程，管理功能持续补齐。', 70,
              '编码阶段已完成可运行的Django初版，核心认领业务已在浏览器中走通。'
              '这里展示的是实际测试页面：发布者发布招领，申请人提交私密凭证，管理员审核通过，最后由申请人确认收到物品。'
              '系统随之把认领标记为完成、物品标记为已归还，并记录关键操作。'
              '基础功能还包括注册登录改密、三角色权限、组织、公告和领取请假。'
              '本轮补齐了组织编辑与受保护删除，避免丢失成员和核验历史；公告补充编辑、归档管理及重新发布。'
              '我们也检查了手机端显示，成员表格改为区域内滚动。')
    s.box(64, 224, 610, 380, 'FFFFFF', LINE, True)
    s.picture(78, 238, 582, 352, 'claim.png', (255, 210, 1065, 700))
    s.text(78, 618, 590, 28, '真实本地页面：认领审核 → 确认领取 → 已完成', 16, MUTED)
    cards = [('业务主链', '发布 → 私密凭证 → 审核\n→ 本人确认 → 物品归还'),
             ('基础模块', '认证 / 权限 / 组织 / 公告\n领取请假与审批 / 操作审计'),
             ('本轮补全', '组织编辑与受保护删除\n公告编辑、归档与重新发布')]
    for i, (title, body) in enumerate(cards):
        y = 224 + i * 140
        s.box(706, y, 510, 122, PALE, radius=True)
        s.text(730, y + 10, 460, 34, title, 25, GREEN, True)
        s.text(730, y + 53, 460, 63, body, 21)
    slides.append(s)

    s = Slide('05  测试成果', '66 项自动化检查全部通过',
              '以实际输出记录功能、安全与恢复工具验证结果。', 80,
              '测试方面，当前共有66项自动化检查通过，包括33项功能、30项安全以及3项恢复工具检查。'
              '安全回归覆盖水平和垂直越权、注入、XSS、CSRF、登录锁定以及非法状态迁移等场景。'
              '举一个完整例子：T-03和SEC-03要求防止无关用户读取认领凭证；代码在claim_detail里按申请人、发布者或管理员身份过滤对象；'
              'S01验证第三方请求返回404且不含凭证，S11验证公开物品页不输出私密证据。浏览器也实际验证了第三方404。'
              '此外，Bandit本次扫描零发现，Django生产配置检查零警告，本地数据库副本恢复的结构和数据摘要一致。'
              '这些结果说明已测场景通过；动态扫描、依赖审计和真实部署仍在后续计划里。')
    for i, (num, label, desc) in enumerate([('33', '功能检查', '认证 · 发布 · 认领 · 管理'),
                                          ('30', '安全检查', '越权 · 注入 · XSS · CSRF'),
                                          ('3', '恢复工具检查', '原库保护 · 一致性 · 失败拒绝')]):
        x = 64 + i * 390
        s.box(x, 222, 370, 164, 'FFFFFF', LINE, True)
        s.text(x + 24, 232, 130, 82, num, 58, GREEN, True)
        s.text(x + 160, 259, 190, 38, label, 23, INK, True)
        s.text(x + 24, 338, 335, 31, desc, 18, MUTED)
    s.text(66, 414, 1140, 34, '一条可追溯的安全验证：私密凭证越权访问', 24, INK, True)
    steps = [('T-03 / SEC-03', '识别越权威胁'), ('对象权限过滤', 'claim_detail 服务端校验'),
             ('S01 / S11', '第三方 404 · 公开页无凭证')]
    for i, (title, body) in enumerate(steps):
        x = 64 + i * 405
        s.box(x, 469, 342, 101, PALE, radius=True)
        s.text(x + 15, 481, 312, 34, title, 25, GREEN, True, 'center')
        s.text(x + 10, 530, 322, 29, body, 18, MUTED, align='center')
        if i < 2:
            s.text(x + 350, 491, 46, 48, '→', 35, GREEN, align='center')
    s.text(66, 608, 1140, 33, 'Bandit：0 发现   ·   生产配置检查：0 警告   ·   本地副本恢复：通过', 20, MUTED)
    slides.append(s)

    s = Slide('06  后续规划', '按可验证的交付物推进下一阶段',
              '先复核需求与实现，再完成扫描整改和真实部署验证。', 60,
              '后续分三步推进。第一步是需求与质量复核：请老师确认领取请假的适配范围，由组员独立复验并开展交叉评审，补齐体验问题。'
              '第二步是安全扫描与整改：开展授权范围内的ZAP动态扫描和依赖审计，把发现的问题形成记录，修复后再次验证。'
              '第三步是部署与运维验证：配置真实HTTPS环境，检查代理IP和Cookie行为，进行生产恢复流程与并发验证，并整理最终材料。'
              '目前我们的成果是本地可运行、关键业务可演示、已有自动化验证的阶段性初版。'
              '学校统一认证尚未接入，公网部署也尚未完成；这些边界会在后续工作中继续评估。')
    rows = [('01', '需求与质量复核', '确认“领取请假”适配范围，独立复验与交叉评审。', '交付：确认记录 + 评审问题清单'),
            ('02', '安全扫描与整改', '执行 ZAP 动态扫描、依赖审计，修复后复测。', '交付：原始报告 + 整改复测记录'),
            ('03', '部署与运维验证', '真实 HTTPS 部署，验证代理、Cookie、恢复与并发。', '交付：访问截图 + 部署与验证记录')]
    for i, (num, title, body, deliverable) in enumerate(rows):
        y = 220 + i * 132
        s.box(64, y, 1152, 116, 'FFFFFF', LINE, True)
        s.text(88, y + 21, 100, 58, num, 44, GOLD, True)
        s.text(201, y + 14, 960, 34, title, 26, GREEN, True)
        s.text(201, y + 55, 960, 29, body, 21)
        s.text(201, y + 86, 960, 25, deliverable, 16, MUTED)
    s.text(66, 625, 1140, 29, '当前边界：本地演示环境 · 管理员人工身份核验 · 公网部署与动态扫描待完成', 18, MUTED)
    slides.append(s)
    for i, slide in enumerate(slides, 1):
        slide.footer(i)
    return slides


def tree(parent):
    sp = child(parent, P, 'spTree')
    nv = child(sp, P, 'nvGrpSpPr')
    child(nv, P, 'cNvPr', {'id': 1, 'name': ''})
    child(nv, P, 'cNvGrpSpPr')
    child(nv, P, 'nvPr')
    transform = child(child(sp, P, 'grpSpPr'), A, 'xfrm')
    for name in ['off', 'chOff']:
        child(transform, A, name, {'x': 0, 'y': 0})
    for name in ['ext', 'chExt']:
        child(transform, A, name, {'cx': 0, 'cy': 0})
    return sp


def color(parent, fill):
    child(child(parent, A, 'solidFill'), A, 'srgbClr', {'val': fill})


def add_shape(parent, spec, number, media):
    pic = spec['kind'] == 'picture'
    node = child(parent, P, 'pic' if pic else 'sp')
    nv = child(node, P, 'nvPicPr' if pic else 'nvSpPr')
    child(nv, P, 'cNvPr', {'id': number, 'name': f'{spec["kind"]} {number}'})
    prop = child(nv, P, 'cNvPicPr' if pic else 'cNvSpPr')
    if not pic and spec['kind'] == 'text':
        prop.set('txBox', '1')
    child(nv, P, 'nvPr')
    if pic:
        fill = child(node, P, 'blipFill')
        child(fill, A, 'blip', {f'{{{R}}}embed': media[spec['name']]})
        width, height = png_size(ASSETS / spec['name'])
        left, top, right, bottom = spec['crop']
        child(fill, A, 'srcRect', {'l': round(left / width * 100000), 't': round(top / height * 100000),
                                   'r': round((width - right) / width * 100000), 'b': round((height - bottom) / height * 100000)})
        child(child(fill, A, 'stretch'), A, 'fillRect')
    props = child(node, P, 'spPr')
    transform = child(props, A, 'xfrm')
    child(transform, A, 'off', {'x': emu(spec['x']), 'y': emu(spec['y'])})
    child(transform, A, 'ext', {'cx': emu(spec['w']), 'cy': emu(spec['h'])})
    child(child(props, A, 'prstGeom', {'prst': 'roundRect' if spec.get('radius') else 'rect'}), A, 'avLst')
    if spec['kind'] == 'box':
        color(props, spec['fill'])
    elif not pic:
        child(props, A, 'noFill')
    line = child(props, A, 'ln', {'w': 9525})
    if spec.get('border'):
        color(line, spec['border'])
    else:
        child(line, A, 'noFill')
    if spec['kind'] != 'text':
        return
    body = child(node, P, 'txBody')
    child(body, A, 'bodyPr', {'wrap': 'square', 'lIns': 0, 'tIns': 0, 'rIns': 0, 'bIns': 0, 'anchor': 't'})
    child(body, A, 'lstStyle')
    for text in spec['text'].split('\n'):
        paragraph = child(body, A, 'p')
        pp = child(paragraph, A, 'pPr', {'algn': {'left': 'l', 'center': 'ctr', 'right': 'r'}[spec['align']]})
        child(child(pp, A, 'lnSpc'), A, 'spcPct', {'val': 125000})
        child(child(pp, A, 'spcAft'), A, 'spcPts', {'val': 0})
        run = child(paragraph, A, 'r')
        rp = child(run, A, 'rPr', {'lang': 'zh-CN', 'sz': round(spec['size'] * 75), 'b': int(spec['bold'])})
        color(rp, spec['color'])
        child(rp, A, 'latin', {'typeface': 'Microsoft YaHei'})
        child(rp, A, 'ea', {'typeface': 'Microsoft YaHei'})
        child(run, A, 't', text=text)


def rels(items):
    root = el(REL, 'Relationships')
    for rid, kind, target in items:
        child(root, REL, 'Relationship', {'Id': rid, 'Type': R + '/' + kind, 'Target': target})
    return xml(root)


def png_size(path):
    return struct.unpack('>II', path.read_bytes()[16:24])


def build_pptx(slides):
    parts = {}
    pres = el(P, 'presentation')
    child(child(pres, P, 'sldMasterIdLst'), P, 'sldMasterId', {'id': 2147483648, f'{{{R}}}id': 'rId1'})
    child(child(pres, P, 'notesMasterIdLst'), P, 'notesMasterId', {f'{{{R}}}id': 'rId2'})
    ids = child(pres, P, 'sldIdLst')
    links = [('rId1', 'slideMaster', 'slideMasters/slideMaster1.xml'), ('rId2', 'notesMaster', 'notesMasters/notesMaster1.xml')]
    for i in range(1, len(slides) + 1):
        child(ids, P, 'sldId', {'id': 255 + i, f'{{{R}}}id': f'rId{i + 2}'})
        links.append((f'rId{i + 2}', 'slide', f'slides/slide{i}.xml'))
    child(pres, P, 'sldSz', {'cx': emu(W), 'cy': emu(H), 'type': 'screen16x9'})
    child(pres, P, 'notesSz', {'cx': 6858000, 'cy': 9144000})
    child(pres, P, 'defaultTextStyle')
    parts['ppt/presentation.xml'] = xml(pres)
    parts['ppt/_rels/presentation.xml.rels'] = rels(links)

    master = el(P, 'sldMaster')
    tree(child(master, P, 'cSld'))
    mapping = {'bg1': 'lt1', 'tx1': 'dk1', 'bg2': 'lt2', 'tx2': 'dk2',
               **{f'accent{i}': f'accent{i}' for i in range(1, 7)}, 'hlink': 'hlink', 'folHlink': 'folHlink'}
    child(master, P, 'clrMap', mapping)
    child(child(master, P, 'sldLayoutIdLst'), P, 'sldLayoutId', {'id': 2147483649, f'{{{R}}}id': 'rId1'})
    styles = child(master, P, 'txStyles')
    for name in ['titleStyle', 'bodyStyle', 'otherStyle']:
        child(styles, P, name)
    parts['ppt/slideMasters/slideMaster1.xml'] = xml(master)
    parts['ppt/slideMasters/_rels/slideMaster1.xml.rels'] = rels([
        ('rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml'), ('rId2', 'theme', '../theme/theme1.xml')])
    layout = el(P, 'sldLayout', {'type': 'blank', 'preserve': 1})
    tree(child(layout, P, 'cSld', {'name': 'Blank'}))
    child(child(layout, P, 'clrMapOvr'), A, 'masterClrMapping')
    parts['ppt/slideLayouts/slideLayout1.xml'] = xml(layout)
    parts['ppt/slideLayouts/_rels/slideLayout1.xml.rels'] = rels([('rId1', 'slideMaster', '../slideMasters/slideMaster1.xml')])
    notes_master = el(P, 'notesMaster')
    tree(child(notes_master, P, 'cSld'))
    child(notes_master, P, 'clrMap', mapping)
    child(notes_master, P, 'notesStyle')
    parts['ppt/notesMasters/notesMaster1.xml'] = xml(notes_master)
    parts['ppt/notesMasters/_rels/notesMaster1.xml.rels'] = rels([('rId1', 'theme', '../theme/theme1.xml')])

    # Reuse the course deck's valid Office theme, without any source slides.
    template = ROOT.parent / '安全开发模型与安全编程.pptx'
    with ZipFile(template) as source:
        parts['ppt/theme/theme1.xml'] = source.read('ppt/theme/theme1.xml')
    for i, slide in enumerate(slides, 1):
        node = el(P, 'sld')
        shapes = tree(child(node, P, 'cSld'))
        links = [('rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml'),
                 ('rId2', 'notesSlide', f'../notesSlides/notesSlide{i}.xml')]
        media = {}
        for shape in slide.shapes:
            if shape['kind'] == 'picture' and shape['name'] not in media:
                media[shape['name']] = f'rId{len(media) + 3}'
                links.append((media[shape['name']], 'image', '../media/' + shape['name']))
                parts['ppt/media/' + shape['name']] = (ASSETS / shape['name']).read_bytes()
        for number, shape in enumerate(slide.shapes, 2):
            add_shape(shapes, shape, number, media)
        child(child(node, P, 'clrMapOvr'), A, 'masterClrMapping')
        parts[f'ppt/slides/slide{i}.xml'] = xml(node)
        parts[f'ppt/slides/_rels/slide{i}.xml.rels'] = rels(links)
        notes = el(P, 'notes')
        shapes = tree(child(notes, P, 'cSld'))
        spec = dict(kind='text', x=65, y=80, w=560, h=850, text=f'建议用时：{slide.seconds}秒\n{slide.notes}',
                    size=16, color=INK, bold=False, align='left')
        add_shape(shapes, spec, 2, {})
        placeholder = shapes[-1].find(f'{{{P}}}nvSpPr/{{{P}}}nvPr')
        child(placeholder, P, 'ph', {'type': 'body', 'idx': 1})
        child(child(notes, P, 'clrMapOvr'), A, 'masterClrMapping')
        parts[f'ppt/notesSlides/notesSlide{i}.xml'] = xml(notes)
        parts[f'ppt/notesSlides/_rels/notesSlide{i}.xml.rels'] = rels([
            ('rId1', 'notesMaster', '../notesMasters/notesMaster1.xml'), ('rId2', 'slide', f'../slides/slide{i}.xml')])

    core_ns = 'http://schemas.openxmlformats.org/package/2006/metadata/core-properties'
    dc = 'http://purl.org/dc/elements/1.1/'
    core = el(core_ns, 'coreProperties')
    child(core, dc, 'title', text='校园失物招领与可信认证平台 · 中期交流（5—8分钟）')
    child(core, dc, 'subject', text='项目题目、需求分析、设计、编码测试成果与后续规划')
    parts['docProps/core.xml'] = xml(core)
    parts['_rels/.rels'] = rels([('rId1', 'officeDocument', 'ppt/presentation.xml')])
    # Core properties use a package relationship rather than an Office one.
    rel_root = ET.fromstring(parts['_rels/.rels'])
    child(rel_root, REL, 'Relationship', {'Id': 'rId2', 'Type': 'http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties', 'Target': 'docProps/core.xml'})
    parts['_rels/.rels'] = xml(rel_root)
    types_ns = 'http://schemas.openxmlformats.org/package/2006/content-types'
    types = el(types_ns, 'Types')
    for extension, content in [('rels', 'application/vnd.openxmlformats-package.relationships+xml'),
                               ('xml', 'application/xml'), ('png', 'image/png')]:
        child(types, types_ns, 'Default', {'Extension': extension, 'ContentType': content})
    for path in parts:
        if not path.endswith('.xml'):
            continue
        if path == 'docProps/core.xml':
            content = 'application/vnd.openxmlformats-package.core-properties+xml'
        else:
            kind = {'presentation.xml': 'presentation.main', 'slideMasters': 'slideMaster',
                    'slideLayouts': 'slideLayout', 'slides': 'slide', 'theme': 'theme',
                    'notesMasters': 'notesMaster', 'notesSlides': 'notesSlide'}[
                        'presentation.xml' if path == 'ppt/presentation.xml' else path.split('/')[1]]
            content = f'application/vnd.openxmlformats-officedocument.presentationml.{kind}+xml' if kind != 'theme' else 'application/vnd.openxmlformats-officedocument.theme+xml'
        child(types, types_ns, 'Override', {'PartName': '/' + path, 'ContentType': content})
    parts['[Content_Types].xml'] = xml(types)
    target = OUT / '中期交流汇报.pptx'
    with ZipFile(target, 'w', ZIP_DEFLATED) as package:
        for name, value in parts.items():
            package.writestr(name, value)
    return target


def build_html(slides):
    css = """*{box-sizing:border-box}body{margin:0;background:#dfe5de;font-family:'Microsoft YaHei',sans-serif}
    .slide{position:relative;width:1280px;height:720px;margin:24px auto;overflow:hidden;background:#F6F7F2;break-after:page}
    .shape{position:absolute}.txt{white-space:pre-wrap;line-height:1.25;overflow:visible}
    @page{size:1280px 720px;margin:0}@media print{body{background:white}.slide{margin:0;break-inside:avoid}.slide:last-child{break-after:auto}}"""
    pages = []
    for i, slide in enumerate(slides, 1):
        content = []
        for shape in slide.shapes:
            style = ';'.join(f'{k}:{shape[v]}px' for k, v in [('left', 'x'), ('top', 'y'), ('width', 'w'), ('height', 'h')])
            if shape['kind'] == 'box':
                style += ';background:#' + shape['fill']
                if shape.get('border'):
                    style += ';border:1px solid #' + shape['border']
                if shape.get('radius'):
                    style += ';border-radius:16px'
                content.append(f'<div class="shape" style="{style}"></div>')
            elif shape['kind'] == 'text':
                style += f';font-size:{shape["size"]}px;color:#{shape["color"]};font-weight:{700 if shape["bold"] else 400};text-align:{shape["align"]}'
                content.append(f'<div class="shape txt" style="{style}">{escape(shape["text"])}</div>')
            else:
                width, height = png_size(ASSETS / shape['name'])
                left, top, right, bottom = shape['crop']
                sx, sy = shape['w'] / (right - left), shape['h'] / (bottom - top)
                img_style = f'position:absolute;left:{-left*sx}px;top:{-top*sy}px;width:{width*sx}px;height:{height*sy}px;max-width:none'
                data = base64.b64encode((ASSETS / shape['name']).read_bytes()).decode('ascii')
                content.append(f'<div class="shape" style="{style};overflow:hidden"><img alt="实际系统页面" style="{img_style}" src="data:image/png;base64,{data}"></div>')
        pages.append(f'<section class="slide" id="slide-{i}" aria-label="{escape(slide.title)}">' + ''.join(content) + '</section>')
    (OUT / '逐页预览.html').write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>校园失物招领与可信认证平台 · 中期交流</title><style>' + css + '</style><body>' + ''.join(pages) + '</body></html>', encoding='utf-8')


def write_notes(slides):
    lines = ['# 中期交流讲稿（6页，目标6分30秒）', '',
             '按本次中期通知准备：介绍项目题目、需求分析、设计、编码测试阶段成果和后续规划；每组5—8分钟。', '',
             '封面已根据根目录《成员名单.md》填写四位成员姓名、学号和分工。钟睿担任组长及中期主讲，汪启瑞负责需求设计/UML/页面，王麒鸿负责后端/权限/安全编码，葛庆晔负责测试/扫描/复验；其余三位准备对应材料并支持问答。以上为任务安排，实际贡献以提交和验证记录为准。', '',
             '正常语速建议6分30秒；5分钟版压缩背景与编码补全细节，保留需求/设计/测试结果和后续规划；8分钟版可增加不超过1分钟的页面演示。', '']
    elapsed = 0
    for i, slide in enumerate(slides, 1):
        start, end = elapsed, elapsed + slide.seconds
        lines += [f'## 第{i}页：{slide.title}（{start//60}:{start%60:02d}—{end//60}:{end%60:02d}）', '', slide.notes, '']
        elapsed = end
    lines += ['## 汇报前核对', '',
              '- 测试数字来自2026-12-12的本地实际结果：33功能+30安全+3恢复，共66项；重测后若有变化须同步PPT。',
              '- “可信认证”表述为管理员线下人工核验，不能表述为已接入学校统一认证。',
              '- 公网HTTPS、ZAP、依赖审计、生产恢复流程仍待完成；本地恢复校验已完成。',
              '- 6页主讲稿无需现场切换多个账号。若增加演示，使用已有截图或只演示一个短步骤。',
              '- 背景、截图和安全测试均使用教学演示数据；不在PPT中写演示账号口令。', '']
    (OUT / '逐页讲稿.md').write_text('\n'.join(lines), encoding='utf-8')


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    for name, source in [('home.png', ROOT / 'test/browser-artifacts/home-desktop.png'),
                          ('claim.png', ROOT / 'test/browser-artifacts/claim-completed.png')]:
        if source.exists():
            shutil.copyfile(source, ASSETS / name)
        elif not (ASSETS / name).exists():
            raise SystemExit('Missing demo screenshot: ' + str(source))
    slides = build_slides()
    for slide in slides:
        for shape in slide.shapes:
            assert shape['x'] >= 0 and shape['y'] >= 0
            assert shape['x'] + shape['w'] <= W and shape['y'] + shape['h'] <= H
    target = build_pptx(slides)
    build_html(slides)
    write_notes(slides)
    (OUT / '制作记录.json').write_text(json.dumps({
        'created_at': datetime.now(timezone.utc).isoformat(), 'slides': 6,
        'target_seconds': sum(s.seconds for s in slides), 'requirement_minutes': '5–8',
        'editable_text_and_shapes': True, 'screenshots': 'real local demo artifacts',
        'members': load_members(), 'member_source': '成员名单.md',
        'topics': [s.section for s in slides],
    }, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Created:', target)
    print('Slides: 6; speaker schedule: 6 minutes 30 seconds.')


if __name__ == '__main__':
    main()
