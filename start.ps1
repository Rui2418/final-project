$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8 = '1'
if (!(Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw '创建虚拟环境失败，请安装 Python 3.11 或更新版本。' }
}
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw '安装依赖失败。' }
& .\.venv\Scripts\python.exe manage.py migrate
if ($LASTEXITCODE -ne 0) { throw '数据库迁移失败。' }
& .\.venv\Scripts\python.exe manage.py seed_demo | Tee-Object -FilePath '.demo-accounts.txt' -Append
if ($LASTEXITCODE -ne 0) { throw '演示数据初始化失败。' }
Write-Host '打开 http://127.0.0.1:8000；首次生成的账号密码已保存在 .demo-accounts.txt。按 Ctrl+C 停止。'
& .\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
