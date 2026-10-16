"""Set non-provider deployment secrets through stdin, without printing their values."""
import json
import argparse
import secrets
import shutil
import subprocess
from pathlib import Path
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent.parent

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--environment', choices=['preview', 'production'], default='preview')
    environment = parser.parse_args().environment
    local = ROOT / ('.env.deploy.local' if environment == 'preview' else '.env.deploy.production.local')
    values = dict(dotenv_values(local)) if local.exists() else {}
    for name in ('SECRET_KEY', 'BLOB_BRIDGE_SECRET', 'CRON_SECRET'):
        values.setdefault(name, secrets.token_urlsafe(48))
    values.update(DEBUG='0', PRIVATE_STORAGE='blob', DOCUMENT_SANDBOX='vercel', JOB_QUEUE='vercel',
                  SANDBOX_SNAPSHOT_ID=json.loads((ROOT / '.vercel/processor-snapshot.json').read_text())['snapshot_id'])
    local.write_text(''.join(f'{key}={value}\n' for key, value in values.items()))
    for key, value in values.items():
        kind = '--sensitive' if key in ('SECRET_KEY', 'BLOB_BRIDGE_SECRET', 'CRON_SECRET') else '--no-sensitive'
        result = subprocess.run([shutil.which('vercel'), 'env', 'add', key, environment, '--force', '--yes',
                                 kind, '--scope', 'eyu-builds', '--non-interactive'], input=value,
                                capture_output=True, text=True, cwd=ROOT)
        print(key, 'configured' if result.returncode == 0 else 'FAILED', flush=True)
        if result.returncode:
            # Do not echo CLI error bodies: providers can echo secret-bearing requests.
            raise RuntimeError('Environment configuration failed for ' + key)

if __name__ == '__main__':
    main()
