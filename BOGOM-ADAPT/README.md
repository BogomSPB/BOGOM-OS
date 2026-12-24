# BOGOM-ADAPT

Adapts local predictions from observations.

Настраивает локальные прогнозы по наблюдениям.

[cell/learner.py](cell/learner.py) · [System](../README.md) · [По-русски](../README.ru.md) · [Contribute](../CONTRIBUTING.md)

From the repository root / Из корня проекта

```sh
python3 -I -B tools/check.py
```

## Профиль процесса

Команда `python3 -B BOGOM-CORE/v2/corectl.py status --inventory` выводит в поле
`inventory.process` архитектуру, разрядность, порядок байтов, ABI Python и доступные
сведения о памяти. В Linux учитывается видимый лимит memory.max cgroup v2.
Значение compact служит подсказкой для бюджета до 256 МиБ. Профиль описывает
базовый путь CPU и не включает ускорители или устройства.

Кэш исполняемого файла Cell разделён по профилям процесса и компилятору.
На macOS библиотека INTELLIGENCE собирается с двумя архитектурами ARM64 и x86-64.
Для кросс-сборки Linux переменная CXX может указывать на обёртку целевого компилятора.
