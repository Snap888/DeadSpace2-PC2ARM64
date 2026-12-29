# Termux: подготовка AOT-архива для Android APK

Скрипт `tools/termux_prepare_build_bundle.sh` запускается в Termux на Android. Он принимает папку установленной **собственной** копии Dead Space 2, вычисляет SHA-256 `deadspace2.exe` для метаданных (без сверки с allowlist `config/modules.json`), создаёт каталог функций, выполняет статическую рекомпиляцию и генерирует таблицы PE-данных.

## Установка и запуск

Откройте Termux и выполните:

```bash
pkg update -y
pkg install -y git gh
gh auth login
git clone --recurse-submodules https://github.com/Snap888/DeadSpace2-PC2ARM64.git
cd DeadSpace2-PC2ARM64
bash tools/termux_prepare_build_bundle.sh \
  --game-dir "/storage/emulated/0/Download/Dead Space 2" \
  --work-dir "$PWD" \
  --output "$HOME/ds2-aot-inputs.tar.gz"
```

Чтобы сразу загрузить архив в GitHub Release (требуется авторизация `gh` с правом записи):

```bash
bash tools/termux_prepare_build_bundle.sh \
  --game-dir "/storage/emulated/0/Download/Dead Space 2" \
  --work-dir "$PWD" \
  --output "$HOME/ds2-aot-inputs.tar.gz" \
  --upload
```

Проверка SHA-256 по `config/modules.json` отключена: скрипт не блокирует запуск из-за другого хеша. Фактический SHA-256 записывается в `build-input-bundle.json`. Это не означает автоматическую совместимость любой версии: disassembler, lifter и последующие этапы всё ещё могут завершиться ошибкой, если PE-структура, адреса или инструкции отличаются от ожидаемых.

## Что попадает в архив

- `generated/`: сгенерированный C-код функций, заголовки, dispatch и `modules.inc`;
- `android/game/pe_tables.inc`: индекс и сведения для статически подготовленных PE-данных;
- `build-input-bundle.json`: версия формата, commit исходников и SHA-256 исходного EXE.

Сам `deadspace2.exe`, игровые `DS2DAT*.DAT`, видео, аудио и папка игры не архивируются. После генерации временные копии EXE удаляются.

## Запуск сборки APK

Если использовали `--upload`, скопируйте выведенные URL архива и SHA-256. В GitHub откройте **Actions → Build Dead Space 2 Android APK → Run workflow** и заполните `bundle_url` и `bundle_sha256`. Workflow скачает архив, проверит хеш, безопасно распакует AOT-файлы и продолжит валидацию/сборку.

Если архив не загружали, его можно разместить в доступном HTTPS-хранилище и передать прямую ссылку на скачивание. Не используйте публичный URL, если не хотите раскрывать сгенерированный код.

## Важное ограничение

Этот архив восстанавливает только результаты, которые действительно можно получить из поддерживаемого PC EXE. Он **не может извлечь из игры исходный Android-манифест, Java/Kotlin-код приложения, ресурсы launcher, `android/port.json`, игровой слой C/C++ или исходники/бинарники DXVK, Turnip, OpenAL и vkd3d**. Эти компоненты должны уже присутствовать в репозитории или быть собраны из соответствующих исходников. Поэтому архив сам по себе не гарантирует готовый APK; workflow остановится и перечислит оставшиеся отсутствующие компоненты, если их нет в checkout.

Не помещайте игровые DAT-файлы или EXE в APK. Установленное приложение использует штатный импорт ресурсов из собственной копии игры.
