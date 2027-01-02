# Changelog · Изменения

## 2.2.0-alpha.2 · Developer alpha / Альфа-версия для разработчиков

- BOGOM INTELLIGENCE can identify intermediate goals, choose skills to practise, adjust difficulty and compare learning methods on later virtual tasks. If a route fails, the core can try another or pause.
- The core can select which parts of an episode to retain, resume a goal after a restart and use an older solution as a proposal. It checks the current conditions and records the cost of preparing for future requests.
- The virtual gripper distinguishes measured compression levels from predictions. Motion review can flag a loss of precision even when both predictions are within tolerance.
- Text3D keeps the rocket body intact and places the requested number of fins on each rocket. Adding fins to a saved rocket preserves existing parts.

- BOGOM INTELLIGENCE выделяет промежуточные цели, выбирает навыки для практики, меняет сложность и сравнивает способы обучения на следующих виртуальных задачах. Если путь не сработал, ядро может попробовать другой или остановиться.
- Ядро выбирает, какие части истории сохранить, возвращается к цели после перезапуска и использует давнее решение как подсказку. Оно перепроверяет условия и учитывает затраты на подготовку к будущим просьбам.
- Виртуальный захват различает измеренные и расчётные уровни сжатия. При проверке движения ядро отмечает потерю точности, даже если оба прогноза укладываются в допуск.
- Text3D сохраняет корпус и размещает заданное число стабилизаторов на каждой ракете. Добавление стабилизаторов к сохранённой ракете оставляет прежние детали на месте.

[CORE guide](CORE.md) · [Руководство](CORE.ru.md) · [BOGOM INTELLIGENCE](BOGOM-INTELLIGENCE/README.md) · [Text3D](BOGOM-INTELLIGENCE/TEXT3D.md)

## 2.2.0-alpha.1 · Developer alpha / Альфа-версия для разработчиков

- BOGOM INTELLIGENCE connects a name, a 3D shape, the actions performed on it and the source of each observation. Corrections preserve earlier records across restarts.
- The core can build a model of a virtual task, predict the effect of a change and compare the outcome with its prediction. It can ask for more evidence or leave a question open.
- Virtual comparisons now track individual contacts. A choice recorded in 2.1.0-alpha.3 remains in the history. If execution evidence is missing, a new trial is required before the choice can be confirmed again.

- BOGOM INTELLIGENCE связывает имя предмета, его форму, действия с ним и источники наблюдений. После исправления и перезапуска прежние записи сохраняются.
- Ядро строит модель виртуальной задачи, прогнозирует, как изменение условий повлияет на выбор, и сверяет прогноз с результатом. Оно может запросить дополнительные данные или оставить вопрос открытым.
- При сравнении виртуальных образцов ядро проверяет каждое касание. Старый выбор из 2.1.0-alpha.3 остаётся в истории. Если сведений об исполнении нет, для нового подтверждения нужен повторный опыт.

[CORE guide](CORE.md) · [Руководство](CORE.ru.md) · [Memory](tests/test_semantic_memory.py) · [Model](tests/test_inner_explanation.py) · [Execution](tests/test_execution_review.py)

## [2.1.0-alpha.3](https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.3) · 2026-12-28

Changes since the first developer alpha. Version 2.1.0-alpha.2 was an internal candidate with no public tag.

- [Compare virtual samples](CORE.md#compare-three-virtual-samples) from an empty journal. The core learns, predicts how the samples will respond to a load and checks its choice against measurements. It can defer a decision.
- BOGOM INTELLIGENCE can plan virtual trials, combine skills and review earlier predictions when conditions change.
- The [ROS 2 adapter](BOGOM-CONNECTORS/ROS2/README.md) reads joint descriptions and feedback. Physical actuation stays disabled.
- The macOS desktop supports temporary previews, shape editing, undo and motion feedback. Updated tests cover experience across restarts.

Изменения с первой открытой альфы. Версия 2.1.0-alpha.2 осталась внутренним кандидатом без публичного тега.

- [Сравнение виртуальных образцов](CORE.ru.md#сравнение-трёх-виртуальных-образцов) начинается с пустого журнала. Ядро учится, прогнозирует отклик под нагрузкой и сверяет выбор с измерениями. При недостатке данных оно может отложить решение.
- BOGOM INTELLIGENCE планирует виртуальные опыты, объединяет навыки и перепроверяет прогнозы при смене условий.
- [Адаптер ROS 2](BOGOM-CONNECTORS/ROS2/README.md) читает описание суставов и показания датчиков. Управление физическими приводами отключено.
- В оболочке macOS появились временный показ, редактирование формы, отмена и обратная связь при движении. Добавлены проверки сохранения опыта при перезапуске.

## [2.1.0-alpha.1](https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.1) · 2026-12-23

First developer source release. Offline CORE, virtual room, local learning, Text3D and macOS desktop sources.

Первый открытый выпуск исходников. Автономное ядро, виртуальная комната, локальное обучение, Text3D и оболочка macOS.
