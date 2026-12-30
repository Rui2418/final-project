# -*- coding: utf-8 -*-
"""生成成员 A 的答辩 PPT 页（3 页，版式对齐中期汇报风格）。
用法：python tools/make_a_ppt.py
产出：A部分-答辩页.pptx（发给组长合并，或自行排练使用）
"""
from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "A部分-答辩页-v2.pptx"
IMG = BASE / 'docs/img'
WK = BASE / 'walkthrough'

# 从组长的中期 PPT 取色（保持一致风格）
mid = Presentation(str(BASE / 'docs/中期交流/中期交流汇报.pptx'))
ACCENT = RGBColor(0x1F, 0x4E, 0x79)   # 深蓝（默认，下面尝试从原稿提取）
DARK = RGBColor(0x1A, 0x1A, 0x1A)
GRAY = RGBColor(0x59, 0x59, 0x59)
try:
    s2 = mid.slides[1]
    for sh in s2.shapes:
        if sh.has_text_frame and sh.text_frame.text.strip():
            for r in sh.text_frame.paragraphs[0].runs:
                if r.font.color and r.font.color.type is not None:
                    ACCENT = r.font.color.rgb
                    break
            break
except Exception:
    pass

prs = Presentation()
prs.slide_width = Emu(12192000)
prs.slide_height = Emu(6858000)
BLANK = prs.slide_layouts[6]

FONT = '微软雅黑'


def add_text(slide, x, y, w, h, lines, size=18, color=DARK, bold=False):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    first = True
    for text, opts in lines:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        p.text = text
        p.level = opts.get('level', 0)
        run = p.runs[0]
        run.font.name = FONT
        run.font.size = Pt(opts.get('size', size))
        run.font.bold = opts.get('bold', bold)
        run.font.color.rgb = opts.get('color', color)
        p.space_after = Pt(opts.get('after', 6))
    return tb


def add_tag_title(slide, tag, title, subtitle):
    add_text(slide, 0.55, 0.38, 1.6, 0.6, [(tag, {'size': 15, 'bold': True, 'color': ACCENT})])
    add_text(slide, 0.55, 0.92, 8.5, 0.9, [(title, {'size': 33, 'bold': True, 'color': DARK})])
    add_text(slide, 0.55, 1.62, 9.5, 0.5, [(subtitle, {'size': 15, 'color': GRAY})])


def add_pic(slide, path, x, y, w=None, h=None):
    """在 (w,h) 盒子内等比缩放放置图片。"""
    if not Path(path).exists():
        return
    from PIL import Image
    iw, ih = Image.open(path).size
    if w and h:
        scale = min(w / iw, h / ih)
        w, h = iw * scale, ih * scale
    kw = {}
    if w: kw['width'] = Inches(w)
    if h: kw['height'] = Inches(h)
    slide.shapes.add_picture(str(path), Inches(x), Inches(y), **kw)


def bullet(lines):
    return [(('▸ ' + t) if i == 0 else t, {'size': 15.5 if i == 0 else 14.5,
            'bold': i == 0, 'color': DARK if i == 0 else RGBColor(0x33, 0x33, 0x33),
            'level': 1 if i == 0 else 2, 'after': 3})
            for i, t in enumerate(lines)]


# ============ 第 1 页：需求与角色 ============
s1 = prs.slides.add_slide(BLANK)
add_tag_title(s1, '02', '需求与角色', '从用户场景界定功能与安全边界 · 成员 A')
body1 = [
    '三个真实痛点', '信息分散在各群 / 冒领难以甄别 / 凭证涉及隐私',
    '三类角色，权限逐层递进', '学生 → 服务站管理员 → 系统管理员',
    '13 组功能需求 + 12 条安全需求（SRS 1.0 终稿）',
    '核心业务链',
    '校园身份人工核验 → 发布失物/招领 → 提交私密凭证 → 管理员审核 → 线下交接 → 确认归还',
    '边界声明：人工核验 ≠ 学校 SSO，不夸大能力',
]
add_text(s1, 0.55, 2.15, 6.1, 4.4, bullet(body1))
add_pic(s1, IMG / 'use-case.png', 6.9, 1.95, w=6.3, h=5.2)

# ============ 第 2 页：架构与数据 ============
s2 = prs.slides.add_slide(BLANK)
add_tag_title(s2, '03', '架构与数据', '把权限检查与状态约束放在服务端 · 成员 A')
body2 = [
    '技术选型', 'Django 5.2 单体 + 服务端模板渲染 + SQLite（教学规模）',
    '请求链路', '浏览器 → 会话 / CSRF / 鉴权 / 安全头中间件 → 视图 → ORM → SQLite',
    '9 张数据表，关键约束由数据库兜底',
    '同一物品最多一条通过认领 · 已核验校园编号全局唯一 · 禁止自审 · 审核写审计',
    '服务端原则', '前端 JS 只做确认框，不承载权限判定；隐藏按钮 ≠ 权限控制',
]
add_text(s2, 0.55, 2.15, 6.3, 4.4, bullet(body2))
add_pic(s2, IMG / 'components.png', 7.0, 1.95, w=6.1, h=5.2)

# ============ 第 3 页：需求到测试的追踪 + 页面走查证据 ============
s3 = prs.slides.add_slide(BLANK)
add_tag_title(s3, '证据', '从需求到测试的完整追踪', '文档与实现逐项核对一致，页面全量走查零缺陷 · 成员 A')
body3 = [
    '文档链（1.0 终稿）', 'SRS / SDD / 威胁建模报告 · 9 张 UML · MU→SEC→T→代码→测试 追踪表',
    '页面全量走查', '5 角色 × 桌面 / 手机双尺寸，空态、错误提示、越权拦截、小屏适配全部验证',
    '页面整改交付', '403/404 品牌化错误页（模板 + 响应式样式 + handler404），7 处 403 场景全部升级',
    '66 项自动化检查全部通过', '功能 33 + 安全 30 + 恢复 3；Bandit 0 发现',
]
add_text(s3, 0.55, 2.15, 6.3, 4.4, bullet(body3))
# 2×2 走查截图
add_pic(s3, WK / 'mobile_home.png', 7.0, 1.95, w=3.0, h=2.0)
add_pic(s3, WK / 'staff_workspace.png', 10.15, 1.95, w=3.0, h=2.0)
add_pic(s3, WK / '403_desktop.png', 7.0, 4.05, w=3.0, h=2.0)
add_pic(s3, WK / 'admin_organization.png', 10.15, 4.05, w=3.0, h=2.0)

prs.save(str(OUT))
print('PPT 已生成:', OUT)
