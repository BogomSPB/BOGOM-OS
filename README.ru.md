[![BOGOM OS • Одно ядро. Разные тела.](docs/assets/cover.png)](https://bogomspb.github.io/BOGOM-OS/?lang=ru)

<p align="center"><a href="https://bogomspb.github.io/BOGOM-OS/?lang=ru"><strong>Открыть демонстрацию</strong></a>　·　<a href="https://github.com/BogomSPB/BOGOM-OS/discussions/18">Обсуждения</a>　·　<a href="ROADMAP.md">План развития</a></p>

<p align="center">
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/BOGOM-OS-2.1.0-alpha.1.zip"><strong>Скачать альфу · ZIP</strong></a>　·
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.1">Выпуск 2.1.0-alpha.1</a>　·
  <a href="README.md">English</a>　·
  <a href="CONTRIBUTING.md"><strong>Присоединиться</strong></a>　·
  <a href="LICENSE">AGPL-3.0-only</a>
</p>

[![CORE tests](https://github.com/BogomSPB/BOGOM-OS/actions/workflows/check.yml/badge.svg)](https://github.com/BogomSPB/BOGOM-OS/actions/workflows/check.yml) · [Изменения](CHANGELOG.md) · [Безопасность](SECURITY.md)

**BOGOM OS** — локальная система, которая позволяет одному ядру работать с разными виртуальными телами. При смене тела ядро проверяет доступные команды и датчики, сохраняя наблюдения о каждом мире отдельно.

Альфа для разработчиков запускается на macOS и Linux. Для графической оболочки нужна macOS 14+ с Metal. Управление физическими роботами и загрузка с USB пока в планах.

## Внутри ядра

**[Что ядро запоминает](BOGOM-INTELLIGENCE/README.md#опыт-тела)** · Схема модулей, язык событий и проверка восьми прогнозов после перезапуска.

**[Смена тела](https://bogomspb.github.io/BOGOM-OS/?lang=ru#experiment)** · Аватар выполняет два поворота. После переключения на виртуальный пылесос та же команда получает ответ `denied`. При возврате к аватару ядро помнит, где оставили чашку, и заново проверяет камеру. Место чашки задано в тесте.

**[Настройка движения](https://bogomspb.github.io/BOGOM-OS/?lang=ru#motion)** · Контроллер оценивает отклик и инерцию суставов для заданной траектории. При действующей в каждом прогоне обратной связи после 480 кадров обучения средняя ошибка положения по всему скелету на отдельном участке снизилась в 6,8 раза у птицы и в 11,2 раза у волка. На графике показана средняя ошибка после каждого учебного блока.

[![Средняя ошибка по скелету на каждом этапе обучения](docs/assets/motor-error.png)](https://bogomspb.github.io/BOGOM-OS/?lang=ru#motion)

На сайте можно изучить записи запусков. [Повторить опыты локально](tools/behavior) можно из ветки `main`. В ZIP альфа-версии этих сценариев нет.

## Первый запуск

Распакуйте ZIP выпуска и откройте каталог `BOGOM-OS` в терминале. На macOS или Linux с CPython 3.12 выполните

```sh
python3 -I -B tools/check.py
```

```text
BOGOM OS 2.1.0-alpha.1 OK 2
```

Последняя цифра показывает число выполненных шагов в виртуальной комнате. Проверка также перезапускает ядро и восстанавливает результат операции. Всё происходит во временном каталоге, без профиля, сети и установки системных служб.

[Как устроен запуск CORE](CORE.ru.md) · [Проверка архива](https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.1)

## Рабочий стол как виртуальное тело

![Робот с крыльями и короной, замок с тремя башнями, ракета с четырьмя стабилизаторами](docs/assets/text3d.png)

В оболочке macOS частицы образуют видимое тело ядра. Text3D строит сетку из знакомых деталей. MOTION управляет суставами поддерживаемых форм, а INTELLIGENCE сравнивает прогноз с очередным измерением. У произвольных сборных форм движения упрощены.

| В чате рабочего стола | Что происходит |
| --- | --- |
| `Стань птицей` | Частицы собираются в виртуальное тело с управляемыми крыльями. |
| `Создай робота с двумя крыльями и короной` | Text3D разбирает знакомые слова и собирает форму из деталей. |
| `Добавь две антенны` | Меняется текущая конструкция. |
| `Покажи интеллект` | Ядро показывает статистику прогнозов размера облака и нагрузки. |
| `Вернись` | На рабочий стол возвращается исходное облако частиц. |

[Пять команд Text3D и число деталей](BOGOM-INTELLIGENCE/TEXT3D.md)

<details>
<summary>Концепция перехода между устройствами · анимация</summary>

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/poster.png">
  <img src="docs/assets/transfer.gif" width="640" alt="Концепция BOGOM OS. Ядро из частиц переходит с компьютера в робособаку, роборуку, гуманоидного робота и аватара.">
</picture>

</details>

[14 модулей](versions.json) · [Desktop](BOGOM-APP/presence-macos) · [Text3D](BOGOM-INTELLIGENCE/gpu/text3d) · [BOGOM MOTION](BOGOM-MOTION) · [BOGOM INTELLIGENCE](BOGOM-INTELLIGENCE)

## Сборка и тесты

<details>
<summary><strong>Ядро, локальное обучение и TOUCH</strong></summary>

Для тестов локального обучения нужен компилятор C++17. NumPy требуется для дополнительной проверки числовых типов TOUCH и обработки аудиопримеров.

```sh
python3 -I -B -m unittest discover -s tests
python3 -I -B -m unittest discover -s BOGOM-TOUCH
```

</details>

<details>
<summary><strong>Рабочий стол · macOS 14+, Metal, Xcode Command Line Tools</strong></summary>

Выполните из корня проекта. Приложение и тестовые сцены сохранятся во временном каталоге. Проверки используют отдельную память.

```sh
root="$PWD"
work=$(mktemp -d)
bash BOGOM-APP/presence-macos/build.sh "$work/BOGOM.app"
cd "$work"
python3 -I -B "$root/tools/macos/test_bundle.py" "$work/BOGOM.app"
python3 -I -B "$root/tools/macos/test_shapes.py" "$work/BOGOM.app"
```

</details>

## Проверка архива

Скачайте [SHA256SUMS](https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/SHA256SUMS) в каталог с ZIP выпуска. Выполните `shasum -a 256 -c SHA256SUMS` и сравните сумму с указанной в подписанном теге.

## Ищем участников

Помочь можно и без программирования. Принимаем отчёты о запуске, тесты и исправления документации на русском и английском.

[Проверить CORE на своём компьютере](https://github.com/BogomSPB/BOGOM-OS/issues/1) · [Написать тест Text3D](https://github.com/BogomSPB/BOGOM-OS/issues/2) · [Как предложить изменение](CONTRIBUTING.md)

---

**Андрей Кузнецов (Bogom)**　·　[Лицензия](LICENSE)　·　[Сообщить об ошибке](https://github.com/BogomSPB/BOGOM-OS/issues)
