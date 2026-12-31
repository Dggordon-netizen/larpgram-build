"""Собирает Larpgram для айфона: исходники Telegram-iOS + мод + наши правки.

  build.py prepare   скачать исходники и наложить правки
  build.py build     собрать (нужны macOS и Xcode из versions.json)
  build.py pack      сделать из сборки файл для ESign
"""
import argparse
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = 'https://github.com/TelegramMessenger/Telegram-iOS.git'
REVISION = '4334a025cfdfcbf10ed5d98d5f07914797e7c19f'
BUNDLE_ID = 'org.larpgram.ios'
OUTPUT = ROOT / 'out' / 'Larpgram-ESign.ipa'

# Без Apple-подписи и без расширений: файл всё равно подписывает ESign.
BAZEL_FLAGS = '''
build --//Telegram:disableProvisioningProfiles
build --//Telegram:disableExtensions
build --features=disable_legacy_signing
'''


def run(*command, **kwargs):
    return subprocess.run([str(part) for part in command], check=True, **kwargs)


def output(*command, **kwargs):
    return run(*command, stdout=subprocess.PIPE, text=True, **kwargs).stdout.strip()


def apply(tree, patch):
    print(f'Правка: {patch.name}', flush=True)
    run('git', 'apply', '--whitespace=nowarn', patch, cwd=tree)


def prepare(source, submodules):
    if not (source / '.git').exists():
        source.mkdir(parents=True, exist_ok=True)
        run('git', 'init', '--quiet', cwd=source)
        run('git', 'remote', 'add', 'origin', UPSTREAM, cwd=source)
        run('git', 'fetch', '--quiet', '--depth=1', 'origin', REVISION, cwd=source)
        run('git', 'checkout', '--quiet', '--detach', 'FETCH_HEAD', cwd=source)
    if output('git', 'rev-parse', 'HEAD', cwd=source) != REVISION:
        raise SystemExit(f'В {source} другая версия Telegram-iOS, нужна {REVISION}.')

    for patch in [ROOT / 'larpgram.patch', *sorted((ROOT / 'patches').glob('*.patch'))]:
        apply(source, patch)
    with open(source / '.bazelrc', 'a', encoding='utf-8') as bazelrc:
        bazelrc.write(BAZEL_FLAGS)

    if submodules:
        update = ('git', 'submodule', 'update', '--init', '--recursive', '--jobs', '8')
        if subprocess.run([*update, '--depth', '1'], cwd=source).returncode:
            run(*update, cwd=source)
        apply(source / 'build-system/bazel-rules/rules_apple', ROOT / 'tools' / 'unsigned.patch')


def write_config(path):
    api_id = os.environ.get('TELEGRAM_API_ID', '').strip()
    api_hash = os.environ.get('TELEGRAM_API_HASH', '').strip()
    if not api_id and not api_hash:
        print('Ключей нет: пробная сборка, войти в аккаунт в ней нельзя.', flush=True)
        api_id, api_hash = '1', '0' * 32
    if not re.fullmatch(r'[1-9][0-9]{0,9}', api_id) or not re.fullmatch(r'[0-9A-Fa-f]{32}', api_hash):
        raise SystemExit('Ключи Telegram записаны с ошибкой: api_id это число, api_hash это 32 символа.')
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as config:
        json.dump({
            'bundle_id': BUNDLE_ID,
            'api_id': api_id,
            'api_hash': api_hash,
            'team_id': '0000000000',
            'is_internal_build': 'false',
            'is_appstore_build': 'false',
            'appstore_id': '0',
            'app_specific_url_scheme': 'tg',
            'premium_iap_product_id': '',
            'enable_siri': False,
            'enable_icloud': False,
        }, config)


def build(source, cache, number):
    config = ROOT / 'config.json'
    write_config(config)
    try:
        run(sys.executable, '-u', 'build-system/Make/Make.py', f'--cacheDir={cache}', 'build',
            f'--configurationPath={config}', '--xcodeManagedCodesigning',
            '--configuration=release_arm64', f'--buildNumber={number}', cwd=source)
    finally:
        config.unlink()


def pack(source):
    work = ROOT / 'out' / 'work'
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    run('ditto', '-x', '-k', source / 'bazel-bin' / 'Telegram' / 'Telegram.ipa', work)
    app = work / 'Payload' / 'Telegram.app'

    info_path = app / 'Info.plist'
    info = plistlib.loads(info_path.read_bytes())
    # Ссылки tg:// и ton:// остаются обычному Telegram.
    info.pop('CFBundleURLTypes', None)
    info_path.write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))

    if info['CFBundleIdentifier'] != BUNDLE_ID:
        raise SystemExit(f'Не тот идентификатор: {info["CFBundleIdentifier"]}')
    if (app / 'PlugIns').exists() or (app / 'Watch').exists():
        raise SystemExit('В сборке остались расширения, ESign на них споткнётся.')

    for framework in sorted((app / 'Frameworks').glob('*.framework')):
        run('codesign', '--force', '--sign', '-', '--timestamp=none', framework)
    run('codesign', '--force', '--sign', '-', '--timestamp=none', app)
    run('codesign', '--verify', '--deep', '--strict', app)

    OUTPUT.unlink(missing_ok=True)
    run('zip', '-qry', OUTPUT, 'Payload', cwd=work)
    shutil.rmtree(work)
    print(f'Готово: {OUTPUT} ({OUTPUT.stat().st_size // 1048576} МБ), '
          f'версия {info["CFBundleShortVersionString"]} ({info["CFBundleVersion"]})')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=['prepare', 'build', 'pack'])
    parser.add_argument('--source', type=Path, default=ROOT / 'src')
    parser.add_argument('--cache', type=Path, default=Path.home() / 'bazel-cache')
    parser.add_argument('--number', type=int, default=100)
    parser.add_argument('--no-submodules', action='store_true', help='только проверить, что правки ложатся')
    args = parser.parse_args()
    source = args.source.resolve()
    if args.step == 'prepare':
        prepare(source, not args.no_submodules)
    elif args.step == 'build':
        build(source, args.cache, args.number)
    else:
        pack(source)


if __name__ == '__main__':
    main()
