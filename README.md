# Larpgram для айфона: своя сборка

Неофициальный мод Telegram. С Telegram и его командой не связан.

Приложение собирается на серверах GitHub, на компьютер ничего ставить не нужно.

- `larpgram.patch`: мод [Larpgram 1.7](https://github.com/vantus0945-ops/larpgram/releases/tag/v1.7), автор vantus0945-ops, без изменений.
- `patches/`: правки поверх мода, с ними он выглядит как обычный Telegram. [Что изменено](patches/README.md).
- `tools/build.py`: скачивает [исходники Telegram для iOS](https://github.com/TelegramMessenger/Telegram-iOS/tree/4334a025cfdfcbf10ed5d98d5f07914797e7c19f), накладывает правки, собирает и готовит файл для ESign.

Подарки, звёзды и балансы в моде ненастоящие. Их видишь ты и те, у кого стоит мод. Продать или вывести их нельзя.

## Как собрать

1. Получи свои `api_id` и `api_hash` на [my.telegram.org](https://my.telegram.org), раздел API development tools.
2. Сохрани их на своём Mac: запусти `python3 tools/build.py keys` и скопируй страницу с ключами (открой скрытый api_hash, потом Cmd+A и Cmd+C). На GitHub ключи не попадают.
3. Запусти сборку: `gh workflow run build.yml`. Первая идёт около двух с половиной часов, готовая заготовка появляется в черновике релиза. Если сборка прошла, а заготовки нет, её достанет из кэша `rescue.yml`.
4. Сделай из неё файл для ESign: `python3 tools/build.py pack`. Он появится в `out/Larpgram-ESign.ipa`. Никому его не пересылай: внутри твои ключи.

Идентификатор приложения `org.larpgram.ios`, поэтому обычный Telegram остаётся на месте.

## Лицензия

GPL-2.0, как у Telegram-iOS и Larpgram.
