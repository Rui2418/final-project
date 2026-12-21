# ZAP 动态扫描操作指南（成员C）

本指南用于成员C在**本组授权的本地测试环境**上运行 ZAP（OWASP Zed Attack Proxy）动态扫描。扫描对象为拾光平台本地实例（`http://127.0.0.1:8000`）。

> ⚠️ 法律与授权：ZAP 仅针对本组自建、自授权的本地测试环境运行。不得对任何未经授权的系统扫描。先在可重建的测试数据环境执行，避免污染演示数据；扫描范围与认证覆盖须如实记录，**不得将访客扫描写成全系统扫描**。

---

## 一、目的与范围

- 目的：在源码静态扫描（Bandit）与依赖审计（pip-audit）之外，补充动态层面的 Web 漏洞探测（如注入、XSS、目录遍历、错误配置等），作为安全证据链的一部分。
- 范围：本地 `http://127.0.0.1:8000`；先扫**未认证的公开页面**（失物广场、搜索、详情、登录注册），再视情况配置**登录认证**后扫描登录可见页面。
- 边界：ZAP 自动化发现需**逐条人工研判**，不把工具告警直接当漏洞；误报与未执行项都要在测试报告里说明。

## 二、环境准备

### 方式 A：桌面 GUI（推荐首次使用）

1. 下载 ZAP（官方站 https://www.zaproxy.org/download/ ，选择 Linux/macOS/Windows 对应安装包；Windows 用 `ZAP_2.x.x_Crossplatform.zip` 解压后运行 `zap.bat`，或安装版）。
2. 需要 Java 运行时（JDK 11+）。`java -version` 确认。
3. 启动 ZAP 后选择「不保留会话」即可。

### 方式 B：Docker（有网络环境）

```bash
docker run --rm -v "$(pwd)":/zap/wrk -t ghcr.io/zaproxy/zaproxy:stable \
  zap-baseline.py -t http://宿主IP:8000 -r zap-report.html
```

> 若用 Docker 且被测系统在宿主机，容器内访问宿主机需用 `host.docker.internal`（Windows/macOS）或 `--network host`（Linux）。

### 被测系统准备

在项目根目录启动（首次需 seed 演示数据）：

```powershell
.\start.ps1
# 或已初始化后：
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```

## 三、基础扫描（未认证）

1. 在 ZAP 顶部 URL 栏输入 `http://127.0.0.1:8000`，点「攻击 / Attack」或先「探测 / Explore」。
2. **Spider 爬取**：右键站点 → Attack → Spider，等爬取完成。
3. **Active Scan 主动扫描**：右键站点 → Attack → Active Scan，扫描发现的所有 URL。
4. 等待完成后，进入「警报 / Alerts」查看发现。

命令行（Docker baseline 脚本）等价于：spider + 被动扫描 + 一轮主动扫描。

## 四、认证扫描（登录后）

ZAP 默认只能扫未登录页面。要覆盖登录后功能，需配置认证：

1. 手动登录一次：用 ZAP 的浏览器（Firefox 插件）或手动代理登录，抓取登录请求与会话 Cookie。
2. 或在 ZAP「上下文 / Context」里配置：
   - 认证方式：Form-based Authentication，登录 URL `http://127.0.0.1:8000/login/`，表单字段 `username`、`password`；
   - 用户：填写演示账号（如 `student / <seed 密码>`）；
   - Session 管理：Cookie-based。
3. 用「认证 Spider」和「认证 Active Scan」扫描登录后的 URL（如 `/mine/`、`/workspace/`、`/items/new/`）。

> 演示账号密码在项目根目录 `.demo-accounts.txt`（seed 时生成，随机）。扫描后如需重置数据，重新 seed 或使用 SQLite 备份恢复。

## 五、生成报告

1. ZAP GUI：菜单 → Report → Generate HTML Report（或 Traditional HTML）。
2. 保存为 `test/zap-report.html`，并截图关键警报页面作为证据。

命令行（Docker）：
```bash
docker run --rm -v "$(pwd)":/zap/wrk -t ghcr.io/zaproxy/zaproxy:stable \
  zap-full-scan.py -t http://宿主IP:8000 -r zap-full-report.html
```

## 六、结果研判与闭环

1. 逐条查看警报：区分「真实漏洞 / 误报 / 已由其他措施缓解」。
   - 例如：Django 模板转义、CSRF、CSP 等已在代码中实现，ZAP 的通用告警需结合源码人工确认。
2. 真实问题 → 建缺陷单（编号 D-xx）→ 交 B 修复 → 修复后**复测**再关闭；页面问题交 A、部署问题交组长。
3. 结论与证据写入 `docs/05-测试报告.md`，注明扫描范围（哪些页面、是否含认证）和未执行项。

## 七、注意事项

- 只扫本组授权环境，不扫公网或他人系统。
- 扫描会在数据库里产生测试数据，务必在**可重建的测试数据环境**执行。
- 「访客扫描」与「认证后扫描」结果要分开记录，不要把访客扫描描述成覆盖了全系统。
- 自动化告警不代表漏洞，最终结论以人工研判为准。
