# 拾光 · 校园失物招领与可信认证平台

《安全开发模型及安全编程》小组项目初版。使用 **Django 5.2 LTS + SQLite + 服务端HTML/CSS**，含实际可运行的业务、三角色权限、安全测试、UML与阶段文档。项目需求依据和题目适配说明见[项目章程](docs/00-项目章程与要求对照.md)。

![桌面首页](docs/img/home-desktop.png)

## 运行

Windows，在`final-project`根目录运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\start.ps1
```

打开 **http://127.0.0.1:8000**。首次初始化生成随机演示密码，保存在根目录[.demo-accounts.txt](.demo-accounts.txt)（本地文件，已忽略入Git）。已初始化环境可直接运行：

```powershell
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

| 账号 | 身份 | 用途 |
|---|---|---|
| student | 已核验学生 | 提交认领、确认领取 |
| student2 | 已核验学生 | 初始物品发布者、发布招领 |
| newcomer | 未核验学生 | 演示校园身份审核 |
| staff | 服务站管理员 | 身份/认领/领取请假审核、公告 |
| admin | 系统管理员 | 以上权限及组织、角色管理和审计 |

已有账号重复seed不会重置密码；需要时用`python manage.py changepassword student`。所有账号与预设认证标记均为教学演示数据。

## 已实现功能

- 失物广场：寻物/招领、关键词检索、分类/状态筛选、分页、详情、本人的发布与撤回。
- 可信业务：人工校园身份审核、数字校园编号唯一、私密认领凭证、管理员非自审、认领状态机、一物最多一个通过认领、线下交接后本人确认归还。
- 课程基础模块：注册/登录/退出/改密、学生/服务站管理员/系统管理员RBAC、组织新增与成员权限维护、公告发布撤回、领取请假审批、只读审计。
- 安全：PBKDF2口令、5次失败锁定10分钟、对象级授权、ORM、模板转义、CSP、CSRF、生产环境密钥与HTTPS相关配置、代理IP信任边界。
- 页面：原创本地SVG分类插画、桌面与手机布局，无外部CDN依赖。插画不是物品照片；初版不含图片上传。

## 验证

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe tools/verify.py
```

实际结果：**27个功能用例 + 19个安全用例通过，Bandit全级别0发现，生产配置check --deploy无警告，模型迁移一致**。原始输出和完整用例矩阵在[test/](test/)，说明见[测试报告](docs/05-测试报告.md)。

启动本地服务后执行`python test/browser_smoke.py`，将使用本机Edge和`.demo-accounts.txt`演示发布→认领→审核→完成归还，生成截图与结果。此命令会新增演示记录；其他系统可将浏览器channel改为已安装的Chromium。浏览器验证已在1440×1100和390×844尺寸通过。

## 文档与目录

| 目录/文件 | 用途 |
|---|---|
| [docs/00-项目章程与要求对照.md](docs/00-项目章程与要求对照.md) | 要求提取、题目适配、小组分工与迭代计划 |
| [docs/01-需求规格说明书.md](docs/01-需求规格说明书.md) | 13组功能、12条安全需求、用例与活动图 |
| [docs/02-设计说明书.md](docs/02-设计说明书.md) | 架构、数据字典、接口、状态与安全设计 |
| [docs/03-威胁建模报告.md](docs/03-威胁建模报告.md) | DFD、12条STRIDE威胁、完整安全证据链 |
| [docs/04-测试计划.md](docs/04-测试计划.md)、[05-测试报告.md](docs/05-测试报告.md) | 测试矩阵、实际结果、缺陷与遗留项 |
| [docs/06-部署与运维手册.md](docs/06-部署与运维手册.md) | 本地运行、Docker HTTPS预案、备份/恢复 |
| [docs/07-安全编码与评审记录.md](docs/07-安全编码与评审记录.md) | 自查与待小组交叉评审项 |
| [docs/08-答辩提纲.md](docs/08-答辩提纲.md) | 11分钟展示+4分钟问答建议 |
| [docs/09-四人小组后续分工.md](docs/09-四人小组后续分工.md) | 组长与三名成员的具体任务、交付物、交叉评审和两周推进安排 |
| docs/uml、docs/img、docs/threat | 9张PlantUML源码及PNG、180条候选与12条定稿威胁 |
| src/config、src/campus、src/templates、src/static | 配置、业务代码、迁移、页面和本地资源 |
| test | 46项Django用例、浏览器脚本和实际报告 |
| release | Dockerfile、Compose、Nginx与环境变量模板 |
| tools | 一键验证、图导出、课程威胁候选生成器、SQLite一致性备份 |

UML优先按课程手册使用本地Java/VS Code PlantUML预览；当前机器无Java，已使用PlantUML HTTPS服务导出源码对应PNG。运行`python tools/render_diagrams.py`会把不含真实个人资料的设计图发送到PlantUML服务；有保密要求时改用本地渲染。课程提供的`gen_threat_ws.py`保留原内容，来源为上层目录的威胁建模实践手册.zip。

## 初版边界与后续工作

当前“可信认证”是**管理员线下人工核验**，尚未接入学校统一认证、短信、邮件或自动身份验证。身份与凭证在数据库中未做字段级加密，审计也不是密码学防篡改日志。SQLite适合本地/单实例教学，未完成高并发与负载验证。

已提供生产部署模板，**尚未执行公网部署、真实TLS链路检查、ZAP扫描、依赖审计或备份恢复演练**。组织增删改查和公告编辑只实现初版子集。小组还需填写成员与学号、交叉评审记录，完成后续部署证据和最终Word/PPT；完整待办在项目章程中。勿将本地测试通过等同于所有阶段考核完成。
