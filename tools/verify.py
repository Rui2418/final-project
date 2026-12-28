"""Run local checks and save actual output; failed checks return a nonzero exit code."""
import os
from pathlib import Path
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]

def run(args, name, env=None):
    result = subprocess.run([sys.executable, *args], cwd=ROOT, env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
    (ROOT / 'test' / name).write_text(result.stdout + result.stderr, encoding='utf-8')
    print(f'{name}: {"PASS" if result.returncode == 0 else "FAIL"}')
    if result.returncode:
        print(result.stdout + result.stderr)
    return result.returncode

if __name__ == '__main__':
    os.environ['PYTHONUTF8'] = '1'
    failures = run(['manage.py', 'test', 'test', '-v', '2'], 'django-tests.txt')
    failures += run(['manage.py', 'makemigrations', '--check', '--dry-run'], 'migrations-check.txt')
    failures += run(['-m', 'bandit', '-r', 'src', '-f', 'json', '-o', str(ROOT / 'test/bandit.json')], 'bandit-output.txt')
    prod_env = {**os.environ, 'DJANGO_DEBUG': 'false', 'DJANGO_SECRET_KEY': secrets.token_urlsafe(64)}
    failures += run(['manage.py', 'check', '--deploy', '--fail-level', 'WARNING'], 'deploy-check.txt', prod_env)
    failures += run(['tools/build_evidence_tables.py'], 'evidence-index.txt')
    sys.exit(1 if failures else 0)
