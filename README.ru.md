[![BOGOM OS • Одно ядро. Разные тела.](docs/assets/cover.png)](https://bogomspb.github.io/BOGOM-OS/?lang=ru)

<p align="center"><a href="https://bogomspb.github.io/BOGOM-OS/?lang=ru"><strong>Вращать 3D-модели</strong></a>　·　<a href="https://github.com/BogomSPB/BOGOM-OS/discussions/18">Discussions</a>　·　<a href="ROADMAP.md">Roadmap</a></p>

<p align="center">
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.1/BOGOM-OS-2.1.0-alpha.1.zip"><strong>Скачать ZIP</strong></a>　·
  <a href="https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.1">Выпуск 2.1.0-alpha.1</a>　·
  <a href="README.en.md">English</a>　·
  <a href="CONTRIBUTING.md"><strong>Присоединиться</strong></a>　·
  <a href="LICENSE">AGPL-3.0-only</a>
</p>

[![CORE tests](https://github.com/BogomSPB/BOGOM-OS/actions/workflows/check.yml/badge.svg)](https://github.com/BogomSPB/BOGOM-OS/actions/workflows/check.yml) · [Changelog](CHANGELOG.md) · [Security](SECURITY.md)

**BOGOM OS** — открытая платформа для работы одного ядра с разными телами и устройствами. Наша цель — дать ядру возможность выяснить, что оно видит, чем может управлять и как проверить результат действия после смены тела.

> [!NOTE]
> **Альфа для разработчиков.** Сегодня можно проверить смену виртуального тела и обнаружение интерфейсов компьютера. Подключение физических роботов — следующий этап. Для запуска нужен установленный хост.

## Внутри ядра

[Пройти девять команд CORE](https://bogomspb.github.io/BOGOM-OS/?lang=ru#experiment) · [Сравнить движения](https://bogomspb.github.io/BOGOM-OS/?lang=ru#motion) · [Повторить локально](tools/behavior)

**Где заканчиваются полномочия тела?** У аватара подтверждены три поворота из трёх. При смене тела коннектор останавливается после второго. В отдельном запуске мы всё же передали третий поворот через тестовый интерфейс. Ядро ответило `denied`. После возврата аватар помнит запись о столе, а для подтверждения камеры требуется новый кадр.

**Как меняется управление?** Мотор получает заданное движение и оценивает отклик и инерцию звеньев. В симуляции после 480 кадров обучения средняя ошибка положения на отдельном отрезке уменьшилась в 23,9 раза у птицы и в 67,7 раза у волка. После повторного открытия базы восстановились коэффициенты птицы. График показывает по одному звену, средние вычислены по всему скелету. Физические приводы не подключались.

[![Ошибка крыла и лапы до и после настройки](docs/assets/motor-error.png)](https://bogomspb.github.io/BOGOM-OS/?lang=ru#motion)

Мы разрабатываем собственные модели. [Отдельный опыт с локальными прогнозами](tools/learning_demo.py) использует библиотеку C++17 и повторяющийся сигнал для проверки сохранения опыта.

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

<p align="center">
<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/poster.png">
  <img src="docs/assets/transfer.gif" width="640" alt="Концепция BOGOM OS. Ядро из частиц переходит с компьютера в робособаку, роборуку, гуманоидного робота и аватара.">
</picture>
</p>

## Одна задача, разные тела

Представьте команду **«Найди чашку и покажи, где она»**. Ядру нужно различать, кто видел чашку, в какой среде и как давно. Дальнейшие действия зависят от того, какие возможности доступны сейчас.

| Тело или устройство | Как выглядело бы действие | Что доступно сегодня |
| --- | --- | --- |
| Виртуальный персонаж | Повернуться к столу, указать на чашку | [Повороты и подтверждение результата в виртуальной комнате](BOGOM-CONNECTORS/virtual_room.py) |
| Камера и датчики | Получить изображение и расстояние | [Обнаружение интерфейсов](BOGOM-CORE/v2/auto_adapt_boot.py) и проверка формата на тестовом кадре |
| Гуманоидный робот | Согласовать направление взгляда, позу и жест | Планируем интеграцию |
| Роботизированная рука | Подвести захват к предмету с учётом границ движения | Планируем интеграцию |
| Робособака | Подойти к столу и выбрать ракурс для осмотра | Планируем интеграцию |

Это пример проектируемого поведения. Самостоятельный поиск чашки в реальной комнате пока не реализован.

## Проверьте смену тела за минуту

После распаковки архива из корня проекта на macOS или Linux с CPython 3.12 выполните

```sh
python3 -B BOGOM-CORE/v2/body_adapt_demo.py
python3 -B BOGOM-CONNECTORS/virtual_room.py
```

**Первый опыт** показывает, как ядро различает квартиру робота-пылесоса и комнату аватара. Наблюдение «чашка на виртуальном столе» остаётся привязано к своему миру. При возвращении аватара сравните `return_before_read` и `return_after_read`. Только после повторной проверки тестовой камеры поле `fixture_frame_verified` меняется с `false` на `true`.

**Второй опыт** показывает границу управления. После двух подтверждённых поворотов тело меняется. Ядро останавливает последовательность с результатом `body_changed`. Последняя команда `right` остаётся невыполненной. Оба опыта идут в симуляции без обращения к приводам.

## Ищем участников

**Проверить запуск можно без опыта программирования.** Ищем разработчиков симуляторов, специалистов по робототехнике, датчикам и кинематике. Нам также интересны разработчики Python, C++, Swift и Metal, специалисты по трёхмерной графике, тестированию и доступности интерфейсов. Выберите первый шаг и расскажите о результате на русском или английском.

[Проверить CORE на своём компьютере](https://github.com/BogomSPB/BOGOM-OS/issues/1) · [Написать тест Text3D](https://github.com/BogomSPB/BOGOM-OS/issues/2) · [Как предложить изменение](CONTRIBUTING.md)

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

## Что можно проверить

| Возможность | Состояние | Как проверить |
|---|---|---|
| Запуск без сети и профиля | Доступно | [Запуск и перезапуск](tools/check.py) |
| Смена тела | В симуляции | [Два поворота и остановка](BOGOM-CONNECTORS/virtual_room.py) |
| Сохранение опыта | На тестовых данных | [Пример с C++17](tools/learning_demo.py) |
| Оболочка macOS | Из исходников | [Сборка](BOGOM-APP/presence-macos/build.sh) |
| Создание форм | Ограниченный словарь | [Text3D](BOGOM-INTELLIGENCE/gpu/text3d) |
| Физические приводы, свободная речь, загрузка с USB | В планах | [Этапы](ROADMAP.md) |

На схеме показаны роли модулей. Пунктиром отмечена будущая интеграция.

```mermaid
flowchart TD
    C[BOGOM CORE] --> D[ADAPT]
    C --> I[INTELLIGENCE]
    C --> M[MEMORY]
    D --> V[CONNECTORS]
    V --> R[Virtual room]
    V -.-> H[Physical devices]
    I --> A[APP + MOTION]
    A --> B[Virtual body]
    style C fill:#ceff49,color:#101314,stroke:#101314
    click C "https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-CORE"
    click D "https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-ADAPT"
    click I "https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-INTELLIGENCE"
    click M "https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-MEMORY"
    click V "https://github.com/BogomSPB/BOGOM-OS/tree/main/BOGOM-CONNECTORS"
```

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


[14 modules](versions.json) · [Video](https://bogomspb.github.io/BOGOM-OS/assets/bodies.mp4) · [Simulation](https://github.com/BogomSPB/BOGOM-OS/labels/simulation) · [Hardware](https://github.com/BogomSPB/BOGOM-OS/issues/14)
