#!/bin/bash
# Кладёт ключи Telegram в секреты репозитория и запускает сборку. Ввод скрыт, на диск ничего не пишется.
set -euo pipefail
cd "$(dirname "$0")"

ask() {
  local value
  while true; do
    read -rsp "$1: " value
    echo >&2
    value=$(printf %s "$value" | tr -d '[:space:]')
    if [[ $value =~ $2 ]]; then
      printf %s "$value"
      return
    fi
    echo "$3 Попробуй ещё раз." >&2
  done
}

echo 'Вставь ключи с my.telegram.org. Символы на экране не появятся, так и должно быть.'
id=$(ask 'api_id' '^[1-9][0-9]{3,9}$' 'Не похоже на api_id: там только цифры.')
hash=$(ask 'api_hash' '^[0-9a-fA-F]{32}$' 'Не похоже на api_hash: там 32 символа, цифры и буквы от a до f.')

printf %s "$id" | gh secret set TELEGRAM_API_ID
printf %s "$hash" | gh secret set TELEGRAM_API_HASH
gh workflow run build.yml
echo 'Готово: ключи сохранены, сборка поставлена в очередь. Окно можно закрыть.'
