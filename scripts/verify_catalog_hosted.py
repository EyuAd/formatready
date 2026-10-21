"""Read-only release check for all public catalog downloads."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import sys
import urllib.request
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.catalog import entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', required=True)
    parser.add_argument('--production', action='store_true')
    args = parser.parse_args()
    headers = {} if args.production else {
        'x-vercel-trusted-oidc-idp-token': dotenv_values(ROOT / '.env.vercel.local')['VERCEL_OIDC_TOKEN'],
    }

    def verify(task):
        key, filename = task
        path = f'/static/catalog/v1/{key}/{filename}'
        request = urllib.request.Request(args.url.rstrip('/') + path, headers=headers)
        with urllib.request.urlopen(request, timeout=90) as response:
            remote = response.read()
        local = (ROOT / 'static/catalog/v1' / key / filename).read_bytes()
        if hashlib.sha256(remote).digest() != hashlib.sha256(local).digest():
            raise AssertionError(f'Deployed asset mismatch: {key}/{filename}')
        return len(remote)

    tasks = [(entry['key'], filename) for entry in entries()
             for filename in ('starter.docx', 'example.docx', 'example.pdf', 'preview.jpg')]
    with ThreadPoolExecutor(max_workers=6) as pool:
        sizes = list(pool.map(verify, tasks))
    print(f'CATALOG PASSED: {len(entries())} templates, {len(sizes)} matching hosted assets, {sum(sizes)} bytes')


if __name__ == '__main__':
    main()
