# Присоединиться к BOGOM OS

Начать можно с независимого запуска BOGOM OS, проверки геометрии модели или уточнения инструкции. Для первого отчёта достаточно комментария в соответствующей задаче.

| Что вам интересно | Первый шаг |
| --- | --- |
| Проверка на своём компьютере | [Запустить CORE и сообщить результат](https://github.com/BogomSPB/BOGOM-OS/issues/1) |
| Python и 3D | [Проверить геометрию Text3D](https://github.com/BogomSPB/BOGOM-OS/issues/2) |
| Swift, Metal и доступность | Описать один сценарий взаимодействия в [оболочке](BOGOM-APP/presence-macos) и предложить способ его проверки |
| Документация и перевод | Сверить [английское руководство](CORE.md) с реальным запуском и прислать уточнение |

### Исследователям и инженерам

- [Сравните сжатие и боковой сдвиг одних и тех же образцов](https://bogomspb.github.io/BOGOM-OS/demo.html?lang=ru#lab). Для воспроизведения используйте [выпуск 2.1.0-alpha.3](https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.3) и [обе команды](CORE.ru.md#сравнение-трёх-виртуальных-образцов). В [задаче № 1](https://github.com/BogomSPB/BOGOM-OS/issues/1) укажите `status`, `choice` и `reason` для каждого запуска. Если изменили параметры, приложите команды.
- [Обучение и память](https://github.com/BogomSPB/BOGOM-OS/issues/20) — предложите способ выявить смешение опыта разных тел после перезапуска.
- [Робототехника](https://github.com/BogomSPB/BOGOM-OS/issues/14) — опишите кинематику руки, единицы измерения и допустимые диапазоны для симуляции.
- [Зрение](https://github.com/BogomSPB/BOGOM-OS/issues/8) — проверьте, что наблюдение из одной виртуальной среды не принимается за наблюдение из другой.

В комментарии к задаче достаточно указать, что хотите проверить, какие данные планируете использовать и какой результат ожидаете. Для идей, которые пока не стали задачами, есть [обсуждения](https://github.com/BogomSPB/BOGOM-OS/discussions).

## Предложить изменение

1. Посмотрите [открытые задачи](https://github.com/BogomSPB/BOGOM-OS/issues). Если хотите взяться за задачу, напишите, что именно проверите. Для крупного изменения сначала опишите пример и ожидаемое поведение.
2. Создайте fork и отдельную ветку от актуальной `main`. Для разработки берите исходники ветки, для воспроизведения ошибки выпуска укажите его тег.
3. Проверьте `python3 -I -B tools/check.py` из корня проекта и тесты затронутого компонента. Для исправления ошибки добавьте пример, на котором она воспроизводилась.
4. Откройте pull request. Расскажите, что изменилось для пользователя, как повторить проверку и какие ограничения остались. Укажите ОС и версию Python. Для изменений интерфейса полезен снимок тестовой сцены.

## Границы проекта

- Ядро запускается локально без учётной записи, SOUL и обязательной сети. Сохраняйте это свойство.
- Используем собственные модели. Не добавляйте сторонние нейросети, внешние веса, сервисы генерации и зависимости от удалённых моделей.
- Для тестов используйте вымышленные данные. В публичные обсуждения и коммиты не должны попадать личные записи, логи с именами, ключи, настройки серверов или содержимое локальной памяти.
- Присылайте только то, что вправе распространять на условиях [AGPL-3.0-only](LICENSE). Указывайте происхождение новых материалов.

## Join the project

[Compare the two outcomes](https://bogomspb.github.io/BOGOM-OS/demo.html#lab) on the same samples. Use [release 2.1.0-alpha.3](https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.1.0-alpha.3) and [run both commands](CORE.md#compare-three-virtual-samples). Share `status`, `choice` and `reason` for each question in [issue #1](https://github.com/BogomSPB/BOGOM-OS/issues/1). Include the commands if you changed any options.

Researchers and robotics engineers can start with [memory isolation](https://github.com/BogomSPB/BOGOM-OS/issues/20), [robot arm kinematics](https://github.com/BogomSPB/BOGOM-OS/issues/14) or [vision across environments](https://github.com/BogomSPB/BOGOM-OS/issues/8). In the issue, describe the question, the data you plan to use and the result you expect.

We welcome first-time contributors. Try the [offline check](https://github.com/BogomSPB/BOGOM-OS/issues/1) or [write a headless geometry test](https://github.com/BogomSPB/BOGOM-OS/issues/2). You can comment in English or Russian.

Branch from `main` in your fork. Run `python3 -I -B tools/check.py` and the affected tests. Include the expected behavior, reproduction steps and limitations in your pull request. Keep CORE offline and profile-free. Use synthetic examples and project-owned models only. Exclude private information, credentials and local state. Contributions must be compatible with [AGPL-3.0-only](LICENSE).

[Roadmap · План](ROADMAP.md) · [Community · Общение](CODE_OF_CONDUCT.md) · [Private reporting · Безопасность](SECURITY.md) · [Discussions](https://github.com/BogomSPB/BOGOM-OS/discussions)

Перед отправкой проверьте индексированные файлы командой `python3 -I -B tools/public_check.py`. Для проверки состава скачанного ZIP укажите его путь аргументом. Проверка ищет известные признаки приватных данных и не заменяет просмотр изменений.

Run `python3 -I -B tools/public_check.py` after staging changes. Pass a release ZIP as its argument to inspect that archive instead. Review the diff manually too. To regenerate the particle cloud example, run `python3 -I -B tools/showcase.py`.

### Запись сравнения · Comparison replay

Для проверки записи используйте CPython 3.12 и чистую копию [исходников alpha.3](https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.3/BOGOM-OS-2.1.0-alpha.3.zip). Из корня текущей ветки запустите команду ниже, заменив `path/to/BOGOM-OS` путём к распакованному выпуску. Вывод содержит только данные симуляции. Сравните с [опубликованной записью](docs/lab/alpha3.json).

To inspect the lab data, use CPython 3.12 and the [alpha.3 ZIP](https://github.com/BogomSPB/BOGOM-OS/releases/download/v2.1.0-alpha.3/BOGOM-OS-2.1.0-alpha.3.zip). From the current repository root, replace `path/to/BOGOM-OS` with the extracted release folder. Compare the output with [the replay](docs/lab/alpha3.json).

```sh
python3 -IB docs/lab/record.py path/to/BOGOM-OS
```

В каждой строке `readings_mm` одного образца идут прогноз и замеры A и B. Для геометрии `rings_mm` задаёт два радиуса и высоту кольца. Значения приведены в миллиметрах.

For each gripper, a row of `readings_mm` gives one sample’s forecast, check A and check B. Each row of `rings_mm` gives two radii and a height. Both use millimetres.

### Автоматические проверки · Continuous integration

Для локального повтора запустите `python3 -IB tools/run_tests.py` из корня проекта с CPython 3.12 и компилятором C++17. По умолчанию работают до четырёх процессов. Задать предел можно параметром `--jobs 2`. Каждый модуль получает собственный процесс и временный каталог. Список тестов сверяется с обычным поиском `unittest`. Проверки [TOUCH и оболочки](CORE.ru.md#тесты-проекта-и-рабочий-стол) запускаются отдельно.

[CORE](.github/workflows/check.yml) всегда проверяет состав поставки, номер версии, запуск, короткую запись команд и синтаксис JavaScript. Для правок только текста и оформления действует [узкий список путей](tools/ci_scope.py). Изменения кода и тестовых данных, неизвестная база сравнения, теги и ручные запуски проходят полную проверку. В журнале каждой платформы видны время и результат по модулям.

Run `python3 -IB tools/run_tests.py` from the repository root with CPython 3.12 and a C++17 compiler. The runner uses up to four workers by default. Use `--jobs 2` to limit parallelism. Each module runs in a fresh process with a private temporary directory. The runner checks test IDs against standard `unittest` discovery. Run the [TOUCH and desktop checks](CORE.md#project-tests-and-desktop) separately.

The [CORE workflow](.github/workflows/check.yml) always checks the package inventory, version, startup, a short command trace and JavaScript syntax. A [small allowlist](tools/ci_scope.py) identifies presentation-only changes. Code changes, test data, unknown comparison bases, tags and manual runs trigger the full matrix. Expand the log groups to see each module’s timing and results.
