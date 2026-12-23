<p align="center">
  <img src="docs/assets/bogom-os.svg" width="100%" alt="BOGOM OS — одно ядро соединяет разные устройства">
</p>

<h3 align="center">Одно ядро. Разные тела. Локальное обучение.</h3>

<p align="center">
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/BOGOM-OS-2.1.0-alpha.1.zip"><strong>Скачать ZIP</strong></a>　·　
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.1">Выпуск 2.1.0-alpha.1</a>　·　
  <a href="README.en.md">English</a>　·　
  <a href="LICENSE">AGPL-3.0-only</a>
</p>

**BOGOM OS** объединяет локальное ядро, виртуальные тела и рабочий стол из частиц. В оболочке для macOS можно попросить ядро превратиться в птицу, собрать объект по описанию и посмотреть, чему система научилась на собственных движениях.

> [!NOTE]
> **Альфа для разработчиков.** Один архив содержит исходный код и собственные веса Text3D. Для запуска нужен компьютер с установленной ОС. Загрузочного образа пока нет.

## Первый запуск

Распакуйте ZIP и откройте каталог `BOGOM-OS` в терминале. На macOS или Linux с CPython 3.12 выполните

```sh
python3 -I -B tools/check.py
```

```text
BOGOM OS 2.1.0-alpha.1 OK 2
```

Последняя цифра показывает число выполненных шагов в виртуальной комнате. Проверка также перезапускает ядро и восстанавливает результат операции. Всё происходит во временном каталоге, без профиля, сети и установки системных служб.

[Как устроен запуск CORE](CORE.ru.md) · [Проверить подпись и архив](https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.1)

## От команды к движению

| В чате рабочего стола | Что происходит |
| --- | --- |
| `Стань птицей` | Частицы собираются в виртуальное тело с управляемыми крыльями. |
| `Создай робота с двумя крыльями и короной` | Text3D разбирает знакомые слова и собирает форму из деталей. |
| `Добавь две антенны` | Меняется текущая конструкция. |
| `Покажи интеллект` | Ядро показывает статистику прогнозов размера облака и нагрузки. |
| `Вернись` | На рабочий стол возвращается исходное облако частиц. |

## Карта проекта

| Направление | Исходный код |
| --- | --- |
| Запуск и подключение устройств | [CORE](BOGOM-CORE/v2) · [ADAPT](BOGOM-ADAPT) · [CONNECTORS](BOGOM-CONNECTORS) · [PACKAGES](BOGOM-PACKAGES) |
| Наблюдение и опыт | [INTELLIGENCE](BOGOM-INTELLIGENCE) · [MEMORY](BOGOM-MEMORY) |
| Виртуальное тело | [Desktop](BOGOM-APP/presence-macos) · [MOTION](BOGOM-MOTION) · [Text3D](BOGOM-INTELLIGENCE/gpu/text3d) |
| Обработка сигналов | [VISION](BOGOM-VISION) · [VOICE](BOGOM-VOICE) · [TOUCH](BOGOM-TOUCH) |
| Команды и действия | [TEXT](BOGOM-TEXT) · [LOGIC](BOGOM-LOGIC) · [SKILLS](BOGOM-SKILLS) |

Все модули используют [общий номер выпуска](versions.json). Локальный опыт сохраняется отдельно от параметров Text3D. Модель понимает ограниченный словарь. Свободный голосовой диалог, физические приводы и сетевая синхронизация пока недоступны.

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

---

**Андрей Кузнецов (Bogom)**　·　[Лицензия](LICENSE)　·　[Сообщить об ошибке](https://github.com/BogomSPB/BOGOM-OS/issues)
