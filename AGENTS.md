# 拾光开发交接

适用于本仓库的成员和编程助手。首次运行见 [README](README.md)，职责与评审见[分工表](docs/09-四人小组后续分工.md)。

## 接手前

在仓库根目录执行 `git status -sb`、`git log -1 --oneline` 和 `git diff HEAD --stat`。确认所在分支和已有改动，另查未跟踪文件。保留他人的工作区修改，按本次任务选择文件。说明进度时区分工作区、本地提交和远端分支。

## 从哪里读代码

| 任务 | 入口 | 修改时核对 |
|---|---|---|
| 页面与表单 | [路由](src/campus/urls.py) → [视图](src/campus/views.py) → [模板](src/templates/campus/) | 对照 [表单](src/campus/forms.py) 的字段、报错和 POST 目标。按钮显隐之外，服务端也要校验权限。 |
| 认领与归还 | [模型](src/campus/models.py)、[服务](src/campus/services.py)、视图中的 claim_create、claim_review、claim_complete | 申请人、发布者与审核人分开验证。拒绝自审、重复审批和非法状态迁移，核对业务与审计记录。 |
| 组织与公告 | 视图中的 department_delete、editable_notices、notice_edit | 有关联记录的组织不可删除。核对作者、其他管理员和撤回后的编辑权限。 |
| 部署与恢复 | [配置](src/config/)、[部署模板](release/)、[备份脚本](tools/backup_db.py)、[运维手册](docs/06-部署与运维手册.md) | 在隔离副本验证恢复。不要把本机密码、数据库、密钥或证书提交到仓库。 |

## 后端分支交接重点

- 页面联调时，发布者撤回物品后，申请人仍可看自己的认领记录。检查 [认领详情](src/templates/campus/claim_detail.html) 的 `can_view_item` 和模型的 `can_view_detail`。申请人应能返回个人记录，直接访问已撤回物品应得到 404。发布者及管理员仍可查看。
- 测试分支与后端分支分别维护过 [测试报告](docs/05-测试报告.md)。合并时保留各自的验证版本和环境，核对 [场景索引](test/test-cases.csv) 的方法路径。旧版扫描结果不能证明合并版本已经复验。
- 集成时检查 README 与 docs 的删除差异。后端分支精简了课程材料，合并前由组长确认主线需保留的文件。历史版本可用 `git ls-tree --name-only 6feeb6e:docs` 查阅。

## 本地验证

按 README 初始化后，在仓库根目录运行以下 PowerShell 命令。

```powershell
git diff --check
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py makemigrations --check --dry-run
.\.venv\Scripts\python.exe manage.py test test
```

权限与撤回导航见 [test_access.py](test/test_access.py)，组织和公告见 [test_management.py](test/test_management.py)，事务见 [test_transactions.py](test/test_transactions.py)。修改模型字段时核对迁移文件。修改页面时另用桌面与手机视口走一遍相关流程。

`tools/verify.py` 会写入验证报告，`tools/build_evidence_tables.py` 会重建场景与威胁 CSV，`test/browser_smoke.py` 会写入演示数据。按任务选用，执行后检查差异。交接记录写明场景、预期、实际表现和未验证事项，事件时间用北京时间 YYYY-MM-DD HH:mm。提交信息简短概括功能变化。
