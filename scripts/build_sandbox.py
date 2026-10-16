"""Build a dependency-only processor snapshot. Never put user documents in it."""
import json
from pathlib import Path
from dotenv import load_dotenv
from vercel.sandbox import SandboxResources
from vercel.sandbox.sync import create_sandbox

ROOT = Path(__file__).resolve().parent.parent

def main():
    load_dotenv(ROOT / '.env.vercel.local')
    with create_sandbox(name=None, execution_time_limit=900, resources=SandboxResources(vcpus=1),
                        region='fra1', persistent=False, destroy=False) as box:
        print('Building processor dependencies:', box.name, flush=True)
        for command, args, sudo in [
            ('apt-get', ['update', '-qq'], True),
            ('apt-get', ['install', '-y', '--no-install-recommends', 'libreoffice-writer', 'poppler-utils',
                         'fonts-liberation', 'fonts-dejavu-core', 'python3-venv'], True),
            ('python3', ['-m', 'venv', '/vercel/sandbox/processor-venv'], False),
            ('/vercel/sandbox/processor-venv/bin/pip', ['install', 'lxml==6.0.2', 'python-docx==1.2.0'], False),
            ('apt-get', ['clean'], True),
        ]:
            result = box.run_process(command, args, sudo=sudo, capture_output=True, kill_after=600)
            print(command, 'exit:', result.returncode, flush=True)
            if result.returncode:
                print((result.stderr or result.stdout or '')[-3000:])
                result.check_returncode()
        snapshot = box.snapshot(expiration=365 * 24 * 3600)
        state = {'snapshot_id': snapshot.id, 'region': 'fra1', 'sandbox_name': box.name}
        (ROOT / '.vercel' / 'processor-snapshot.json').write_text(json.dumps(state, indent=2))
        print(json.dumps(state), flush=True)

if __name__ == '__main__':
    main()
