"""Достаёт готовый Telegram.ipa из кэша Bazel: в ac/ записано, какой файл из cas/ получился на последнем шаге."""

import plistlib
import re
import shutil
import sys
import zipfile
from pathlib import Path

RESULT = re.compile(rb'/Telegram/Telegram\.ipa\x12.\x0a\x40([0-9a-f]{64})', re.S)


def find(cache, number):
    for entry in (cache / 'ac').rglob('*'):
        if not entry.is_file():
            continue
        for digest in {m.decode() for m in RESULT.findall(entry.read_bytes())}:
            blob = cache / 'cas' / digest[:2] / digest
            if not blob.exists() or not zipfile.is_zipfile(blob):
                print(f'{digest[:12]}: файла нет')
                continue
            with zipfile.ZipFile(blob) as ipa:
                if ipa.testzip():
                    print(f'{digest[:12]}: файл повреждён')
                    continue
                info = plistlib.loads(ipa.read('Payload/Telegram.app/Info.plist'))
            print(f'{digest[:12]}: {info["CFBundleIdentifier"]} {info["CFBundleShortVersionString"]} '
                  f'({info["CFBundleVersion"]}), {blob.stat().st_size // 1048576} МБ')
            if info['CFBundleVersion'] == str(100 + number):
                return blob


if __name__ == '__main__':
    found = find(Path(sys.argv[1]), int(sys.argv[2]))
    if not found:
        raise SystemExit('Готового файла в кэше нет.')
    out = Path('out')
    out.mkdir(exist_ok=True)
    shutil.copyfile(found, out / 'Larpgram-no-keys.ipa')
