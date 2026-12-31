"""Собирает Larpgram для айфона: исходники Telegram-iOS + мод + наши правки.

На сервере GitHub:
  build.py prepare   скачать исходники и наложить правки
  build.py build     собрать приложение без ключей Telegram

На своём Mac:
  build.py keys      один раз скопировать свои ключи Telegram, они останутся на этом Mac
  build.py pack      скачать последнюю сборку, вставить ключи и сделать файл для ESign
"""
import argparse
import getpass
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = 'https://github.com/TelegramMessenger/Telegram-iOS.git'
REVISION = '4334a025cfdfcbf10ed5d98d5f07914797e7c19f'
BUNDLE_ID = 'org.larpgram.ios'
RAW_NAME = 'Larpgram-no-keys.ipa'
READY_NAME = 'Larpgram-ESign.ipa'
KEYS_FILE = Path.home() / '.config' / 'larpgram-build' / 'keys.json'
API_ID = re.compile(r'[1-9][0-9]{3,9}')
API_HASH = re.compile(r'[0-9a-f]{32}')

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


def write_private(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w', encoding='utf-8') as file:
        json.dump(data, file)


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


def build(source, cache, number):
    config = ROOT / 'config.json'
    config.write_text(json.dumps({
        'bundle_id': BUNDLE_ID,
        # Заглушки: настоящие ключи вставляет pack, см. patches/01-keys-from-info-plist.patch.
        'api_id': '1',
        'api_hash': '0' * 32,
        'team_id': '0000000000',
        'is_internal_build': 'false',
        # Как у Telegram из App Store. С false видны вещи для разработчиков, а десять нажатий на «Чаты» роняют приложение.
        'is_appstore_build': 'true',
        'appstore_id': '0',
        'app_specific_url_scheme': 'tg',
        'premium_iap_product_id': '',
        'enable_siri': False,
        'enable_icloud': False,
    }), encoding='utf-8')
    run(sys.executable, '-u', 'build-system/Make/Make.py', f'--cacheDir={cache}', 'build',
        f'--configurationPath={config}', '--xcodeManagedCodesigning',
        '--configuration=release_arm64', f'--buildNumber={number}', cwd=source)
    result = ROOT / 'out' / RAW_NAME
    result.parent.mkdir(exist_ok=True)
    shutil.copyfile(source / 'bazel-bin' / 'Telegram' / 'Telegram.ipa', result)
    print(f'Собрано: {result.name}, {result.stat().st_size // 1048576} МБ')


def ask(name, pattern, hint):
    while True:
        value = re.sub(r'\s', '', getpass.getpass(f'{name}: ')).lower()
        if pattern.fullmatch(value):
            print('  принято')
            return value
        print(f'  Не похоже на {name}: {hint} Попробуй ещё раз.')


def typed_keys():
    print('Вставь ключи с my.telegram.org. Символы на экране не появятся, так и должно быть.')
    return {
        'api_id': ask('api_id', API_ID, 'там только цифры.'),
        'api_hash': ask('api_hash', API_HASH, 'там 32 символа, цифры и буквы от a до f.'),
    }


def find_keys(text):
    """Ключи в скопированном тексте: в нём страница сайта, сообщение с обоими ключами или один ключ."""
    found = {}
    match = re.search(rf'(?<![0-9A-Za-z]){API_HASH.pattern}(?![0-9A-Za-z])', text)
    if match:
        found['api_hash'] = match[0]
        text = text.replace(match[0], ' ')
    match = re.search(rf'api_id\D{{0,200}}?(?<![0-9A-Za-z])({API_ID.pattern})(?![0-9A-Za-z])', text)
    # Без подписи верим только одинокому числу. Короче шести цифр может оказаться код для входа.
    numbers = re.findall(r'(?<![0-9A-Za-z+])[1-9][0-9]{5,9}(?![0-9A-Za-z])', text)
    if match:
        found['api_id'] = match[1]
    elif len(numbers) == 1 and (found or text.strip() == numbers[0]):
        found['api_id'] = numbers[0]
    return found


def clipboard():
    data = run('pbpaste', stdout=subprocess.PIPE, env={**os.environ, 'LANG': 'en_US.UTF-8'}).stdout
    return data.decode('utf-8', 'replace')


def copied_keys(hours=3):
    print('Жду ключи: выдели api_id и api_hash и нажми Cmd+C, сразу оба или по одному.')
    print('На странице https://my.telegram.org/apps сначала нажми на скрытый api_hash, чтобы он открылся.')
    print('Сюда ничего вставлять не надо. Остановить: Ctrl+C.', flush=True)
    seen = clipboard()
    found = find_keys(seen)
    if len(found) < 2:
        found = {}
    deadline = time.monotonic() + hours * 3600
    while len(found) < 2:
        if time.monotonic() > deadline:
            raise SystemExit('Ключей так и не было. Запусти команду ещё раз.')
        time.sleep(0.7)
        text = clipboard()
        if text == seen:
            continue
        seen = text
        new = find_keys(text)
        found.update(new)
        if new and len(found) < 2:
            left = 'api_hash' if 'api_id' in found else 'api_id'
            print(f'Есть {", ".join(found)}. Не хватает {left}: скопируй и его.', flush=True)
    if clipboard() == seen:
        run('pbcopy', input=b'')
    return found


def keys(typed):
    try:
        found = typed_keys() if typed else copied_keys()
    except KeyboardInterrupt:
        raise SystemExit('\nОстановлено, ключи не сохранены.')
    write_private(KEYS_FILE, {'api_id': int(found['api_id']), 'api_hash': found['api_hash']})
    print('Готово. Ключи сохранены только на этом Mac, буфер обмена очищен.' if not typed else
          'Готово. Ключи сохранены только на этом Mac.')


def download():
    latest = output('gh', 'release', 'list', '--limit', '1', '--json', 'tagName', '--jq', '.[0].tagName', cwd=ROOT)
    if not latest:
        raise SystemExit('Готовых сборок пока нет.')
    print(f'Скачиваю {latest}', flush=True)
    run('gh', 'release', 'download', latest, '--pattern', RAW_NAME, '--dir', ROOT / 'out', '--clobber', cwd=ROOT)
    return ROOT / 'out' / RAW_NAME


def pack(ipa):
    if not KEYS_FILE.exists():
        raise SystemExit('Сначала введи ключи: python3 tools/build.py keys')
    secrets = json.loads(KEYS_FILE.read_text(encoding='utf-8'))
    ipa = ipa or download()

    work = ROOT / 'out' / 'work'
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    run('ditto', '-x', '-k', ipa, work)
    app = work / 'Payload' / 'Telegram.app'

    info_path = app / 'Info.plist'
    info = plistlib.loads(info_path.read_bytes())
    if info['CFBundleIdentifier'] != BUNDLE_ID:
        raise SystemExit(f'Не тот идентификатор: {info["CFBundleIdentifier"]}')
    if (app / 'PlugIns').exists() or (app / 'Watch').exists():
        raise SystemExit('В сборке остались расширения, ESign на них споткнётся.')
    # Ссылки tg:// и ton:// остаются обычному Telegram.
    info.pop('CFBundleURLTypes', None)
    info['LarpgramApiId'] = secrets['api_id']
    info['LarpgramApiHash'] = secrets['api_hash']
    info_path.write_bytes(plistlib.dumps(info, fmt=plistlib.FMT_BINARY))

    for target in [*sorted((app / 'Frameworks').glob('*.framework')), app]:
        run('codesign', '--force', '--sign', '-', '--timestamp=none', target, stderr=subprocess.DEVNULL)
    run('codesign', '--verify', '--deep', '--strict', app)

    result = ROOT / 'out' / READY_NAME
    result.unlink(missing_ok=True)
    run('zip', '-qry', result, 'Payload', cwd=work)
    result.chmod(0o600)
    shutil.rmtree(work)
    print(f'Готово: {result} ({result.stat().st_size // 1048576} МБ), '
          f'версия {info["CFBundleShortVersionString"]} ({info["CFBundleVersion"]})')
    print('Внутри твои ключи Telegram, поэтому файл никому не пересылай.')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('step', choices=['prepare', 'build', 'keys', 'pack'])
    parser.add_argument('--source', type=Path, default=ROOT / 'src')
    parser.add_argument('--cache', type=Path, default=Path.home() / 'bazel-cache')
    parser.add_argument('--number', type=int, default=100)
    parser.add_argument('--ipa', type=Path, help='готовая сборка без ключей, по умолчанию последняя с GitHub')
    parser.add_argument('--type', action='store_true', help='ввести ключи вручную, а не копировать со страницы')
    parser.add_argument('--no-submodules', action='store_true', help='только проверить, что правки ложатся')
    args = parser.parse_args()
    if args.step == 'prepare':
        prepare(args.source.resolve(), not args.no_submodules)
    elif args.step == 'build':
        build(args.source.resolve(), args.cache, args.number)
    elif args.step == 'keys':
        keys(args.type)
    else:
        pack(args.ipa)


if __name__ == '__main__':
    main()
