#!/usr/bin/env python3
"""Build the hosted riri page: encrypt a private data file into src/shell.html.

Usage:
  python3 tools/build.py --data PATH/backup.json --key-file PATH/riri.key --out dist/index.html

The key file holds the existing 32-byte access key (base64url, as it appears
after "#key=" in the private link). The key, the data file and any decoded
figures must stay outside this repository; this script refuses paths inside it.
"""
import shutil
import argparse, base64, json, os, re, secrets, sys
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ROOT = Path(__file__).resolve().parent.parent
AAD = b'riri-finance:v1'


def b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b'=').decode()


def unb64u(text: str) -> bytes:
    text = text.strip()
    if text.startswith('http'):
        match = re.search(r'[#&]key=([A-Za-z0-9_-]+)', text)
        if not match:
            sys.exit('The key file holds a link without "#key=".')
        text = match.group(1)
    if not re.fullmatch(r'[A-Za-z0-9_-]+', text):
        sys.exit('The key must be base64url text or a private link.')
    raw = base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))
    if b64u(raw) != text or len(raw) != 32:
        sys.exit('The key must decode to exactly 32 bytes.')
    return raw


def outside_repo(path: Path, label: str) -> Path:
    resolved = path.resolve()
    if resolved == ROOT or ROOT in resolved.parents:
        sys.exit(f'Refusing to read the {label} from inside the repository: {path}')
    return resolved


def encrypt(plain: str, key: bytes) -> dict:
    iv = secrets.token_bytes(12)
    cipher = AESGCM(key).encrypt(iv, plain.encode('utf-8'), AAD)
    return {'version': 1, 'algorithm': 'A256GCM', 'iv': b64u(iv), 'ciphertext': b64u(cipher)}


def script_json(value) -> str:
    # Safe inside <script type="application/json">.
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')


def build(data_path: Path, key: bytes, out: Path, envelope_page: Path = None) -> None:
    data = json.loads(data_path.read_text(encoding='utf-8'))
    if data.get('version') not in range(1, 10) or not isinstance(data.get('months'), list) or not data['months']:
        sys.exit('The data file is not a riri backup.')
    shell = (ROOT / 'src/shell.html').read_text(encoding='utf-8')
    app = (ROOT / 'src/vendor.js').read_text(encoding='utf-8') + (ROOT / 'src/app.js').read_text(encoding='utf-8')
    loader = (ROOT / 'src/loader.html').read_text(encoding='utf-8')
    plain = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
    if envelope_page:
        block = re.search(r'<script id="riri-encrypted-data" type="application/json">(.*?)</script>', envelope_page.read_text(encoding='utf-8'), re.S)
        if not block:
            sys.exit('The existing page has no encrypted data block.')
        envelope = json.loads(block.group(1))
    else:
        envelope = encrypt(plain, key)
    # Round-trip before writing anything.
    check = AESGCM(key).decrypt(unb64u_cipher(envelope['iv']), unb64u_cipher(envelope['ciphertext']), AAD)
    if json.loads(check) != data:
        sys.exit('The encrypted data does not match the data file.')
    page = shell
    for marker, value in (('__RIRI_ENCRYPTED_DATA__', script_json(envelope)),
                          ('__RIRI_APP_SOURCE__', script_json(app)),
                          ('__RIRI_LOADER__', loader)):
        if page.count(marker) != 1:
            sys.exit(f'Template marker {marker} is missing or repeated.')
        page = page.replace(marker, value)
    leak_check(page, data, shell + app + loader)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding='utf-8')
    # Home-screen files (manifest, icons) are public and hold no figures.
    for static in sorted((ROOT / 'src/static').glob('*')):
        if static.is_dir():
            shutil.copytree(static, out.parent / static.name, dirs_exist_ok=True)
        else:
            (out.parent / static.name).write_bytes(static.read_bytes())
    print(f'Wrote {out} ({len(page):,} bytes); data encrypted ({len(plain):,} bytes plain).')


def unb64u_cipher(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + '=' * (-len(text) % 4))


def leak_check(page: str, data: dict, template: str) -> None:
    """Fail if distinctive plaintext from the data appears in the page."""
    probes = set()
    for month in data.get('months', []):
        for item in month.get('billItems') or []:
            if isinstance(item.get('site'), str) and len(item['site'].strip()) >= 6:
                probes.add(item['site'].strip())
    for row in data.get('transactions') or []:
        if isinstance(row.get('note'), str) and len(row['note'].strip()) >= 8:
            probes.add(row['note'].strip())
    for survey in (data.get('work') or {}).get('surveys') or []:
        if isinstance(survey.get('client'), str) and len(survey['client'].strip()) >= 8:
            probes.add(survey['client'].strip())
    # Wording the app itself generates (e.g. a default note) is not private.
    leaked = sorted(p for p in probes if p in page and p not in template)
    if leaked:
        sys.exit(f'Plaintext from the private data appears in the page ({len(leaked)} items, e.g. {leaked[0][:3]}…). Nothing was written.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', required=True)
    parser.add_argument('--key-file')
    parser.add_argument('--test-key', action='store_true', help='Use a fresh random key (local testing only); prints it.')
    parser.add_argument('--envelope-from', help='Reuse the encrypted data block of an existing page unchanged (code-only update); it must open with the key.')
    parser.add_argument('--out', default=str(ROOT / 'dist/index.html'))
    args = parser.parse_args()
    data_path = outside_repo(Path(args.data), 'data file')
    if args.test_key:
        key = secrets.token_bytes(32)
        print('TEST KEY', b64u(key))
    elif args.key_file:
        key = unb64u(outside_repo(Path(args.key_file), 'key file').read_text(encoding='utf-8'))
    else:
        sys.exit('Pass --key-file (the existing key) or --test-key.')
    build(data_path, key, Path(args.out), args.envelope_from and outside_repo(Path(args.envelope_from), 'existing page'))


if __name__ == '__main__':
    main()
