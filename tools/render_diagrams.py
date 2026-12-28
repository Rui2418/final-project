"""Export public course design diagrams with PlantUML HTTPS (no private records).
Prefer the course's local Java/VS Code renderer when available.
"""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
ALPHABET = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_'

def encode(source):
    data = zlib.compress(source.encode('utf-8'), 9)[2:-4]
    result = []
    for i in range(0, len(data), 3):
        a, b, c = list(data[i:i+3]) + [0] * (3-len(data[i:i+3]))
        result.extend([ALPHABET[a >> 2], ALPHABET[((a & 3) << 4) | (b >> 4)],
                       ALPHABET[((b & 15) << 2) | (c >> 6)], ALPHABET[c & 63]])
    return ''.join(result)

def render(path):
    try:
        url = 'https://www.plantuml.com/plantuml/png/' + encode(path.read_text(encoding='utf-8'))
        request = Request(url, headers={'User-Agent': 'CampusLostFound-course-diagram/0.1'})
        with urlopen(request, timeout=40) as response:
            body = response.read()
            if response.status != 200 or not body.startswith(b'\x89PNG'):
                raise ValueError('未收到有效PNG，检查源码和服务器响应')
        target = ROOT / 'docs/img' / (path.stem + '.png')
        target.write_bytes(body)
        return path.name, True, len(body)
    except Exception as exc:
        return path.name, False, str(exc)

if __name__ == '__main__':
    (ROOT / 'docs/img').mkdir(exist_ok=True)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(render, sorted((ROOT / 'docs/uml').glob('*.puml'))))
    for name, ok, detail in results:
        print(f'{"OK" if ok else "FAIL"} {name}: {detail}')
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)
