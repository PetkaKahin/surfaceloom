# SurfaceLoom

Терминальный редактор тем для Linux с цветным предпросмотром, историей и откатом. Сейчас можно менять цвет выделения в активной схеме QtEngine. Интерфейс доступен на русском и английском.

## Установка

Нужны Bash и Python 3.11+ со стандартными модулями SQLite и curses. Для установки из клона:

```bash
git clone https://github.com/PetkaKahin/surfaceloom.git
cd surfaceloom
bash install.sh
```

Повторный запуск обновляет приложение. Установка выполняется для текущего пользователя, без `sudo`, `make` и `pip`. Если уже стоит предыдущая версия из `uv tool install .`, сначала выполните `uv tool uninstall surfaceloom`. История сохранится.

Для установки одной командой дополнительно нужны curl и Git.

```bash
curl -fsSL https://raw.githubusercontent.com/PetkaKahin/surfaceloom/main/install.sh | bash -s -- https://github.com/PetkaKahin/surfaceloom.git
```

## Запуск

Откройте **SurfaceLoom** в меню приложений или выполните `surfaceloom`. Для запуска в текущем терминале используйте `surfaceloom --interactive`. В интерфейсе стрелки перемещают курсор, Enter подтверждает выбор, а Esc возвращает назад.

Для удаления выполните `bash install.sh --uninstall` из клона. Установщик сохраняет историю в `$XDG_STATE_HOME/surfaceloom/history.sqlite3` (обычно `~/.local/state/surfaceloom/history.sqlite3`).
