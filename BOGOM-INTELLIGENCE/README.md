# BOGOM INTELLIGENCE

[BOGOM OS](../README.md)　/　[По-русски](#опыт-тела)　/　[Text3D](TEXT3D.md)　/　[Source](intelligence.py)

![CORE checks each body. INTELLIGENCE reads an optional prior and keeps local history.](architecture.svg)

## What survives a body switch?

In the [virtual room](../tools/behavior), an avatar can turn. Switch to the vacuum and CORE checks the command again. The same request can be denied. The diagram shows two responsibilities. The room tests access to a body. The separate desktop example below tests learning from particle motion.

The desktop tracks observations by body. Its [event language](body_language.py) uses two signs. The first records how the cloud size changed, the second how the motion measure changed. For example, `+-` means the cloud grew while motion decreased. The predictor scores its previous guess before learning from the new observation.

| Source | Role |
|---|---|
| [Optional prior](prior.py) | A validated table of transition counts supplies a starting estimate. The demo runs without it. |
| [Local experience](intelligence.py) | SQLite stores recent observations, counts, scores and weights for each stream. The demo uses a temporary database. |

## Restart check

Run from the root of `main` with CPython 3.12 and a C++17 compiler on macOS or Linux.

```sh
python3 -I -B tools/learning_demo.py
```

The first process observes 1,101 synthetic frames, saves 1,100 transitions and exits. A new process opens the same database. The test fails if the saved state differs or any of eight probe predictions change. Success includes `"restored": true` and `"probes_matched": 8`. The test covers a clean restart with the same code. Migration across releases remains an open test.

## Опыт тела

В [виртуальной комнате](../tools/behavior) аватар выполняет поворот. При переключении на пылесос CORE заново проверяет доступность команды и может отказать. Схема показывает две задачи. В комнате проверяем доступ к действиям тела. В отдельном примере для рабочего стола проверяем обучение на движении частиц.

[Язык событий](body_language.py) описывает изменение тела двумя знаками. Первый показывает изменение размера облака, второй — изменение показателя движения. Например, `+-` означает, что облако выросло, а движение ослабло. Система оценивает предыдущий прогноз до того, как учтёт новое наблюдение.

| Источник | Назначение |
|---|---|
| [Предобучение](prior.py) | Проверенная таблица частот переходов даёт начальную оценку. Пример работает и без неё. |
| [Личный опыт](intelligence.py) | В SQLite для каждого потока хранятся недавние наблюдения, счётчики, оценки и веса. Пример создаёт временную базу. |

### Проверка перезапуска

Из корня ветки `main` выполните команду ниже. Нужны macOS или Linux, CPython 3.12 и компилятор C++17.

```sh
python3 -I -B tools/learning_demo.py
```

Первый процесс обрабатывает 1 101 синтетический кадр, сохраняет 1 100 переходов и завершается. Второй открывает ту же базу. Различие в сохранённом состоянии или хотя бы в одном из восьми прогнозов завершает тест с ошибкой. При успехе появятся `"restored": true` и `"probes_matched": 8`. Проверяется штатный перезапуск одной версии. Перенос опыта между версиями ещё предстоит проверить.
