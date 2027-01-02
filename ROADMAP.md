# Roadmap · План развития

[Release 2.2.0-alpha.1](https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.2.0-alpha.1) · [Interactive replay · 2.1.0-alpha.3](https://bogomspb.github.io/BOGOM-OS/demo.html#lab) · [Запись опыта · 2.1.0-alpha.3](https://bogomspb.github.io/BOGOM-OS/demo.html?lang=ru#lab)

**Independent replication.** Check whether the same three virtual samples produce the recorded results on another computer. The core selected sample 3 for compression and deferred its decision on sideways displacement. [Run both trials](CORE.md#compare-three-virtual-samples) and [report the results](https://github.com/BogomSPB/BOGOM-OS/issues/1). This alpha uses simulated devices only.

**Независимая проверка.** Цель — воспроизвести на другом компьютере оба результата для одних и тех же виртуальных образцов. При сравнении сжатия ядро выбрало третий образец, при сравнении бокового сдвига отложило решение. [Запустить оба теста](CORE.ru.md#сравнение-трёх-виртуальных-образцов) · [Сообщить результаты](https://github.com/BogomSPB/BOGOM-OS/issues/1). Испытания проходят в симуляции.

## Evidence and next steps · Проверки и планы

| Stage / Этап | Evidence / Проверка |
| --- | --- |
| Available / Доступно | [Offline restart](tools/check.py), [two confirmed turns and a stop](BOGOM-CONNECTORS/virtual_room.py), [restored predictions](tests/test_intelligence.py), [CORE and motion experiments · Опыты с виртуальными телами](tools/behavior) |
| Reproduce / Повторить | [Eight predictions after a restart · Восемь прогнозов после перезапуска](BOGOM-INTELLIGENCE/README.md) · [Five Text3D assemblies · Пять сборок Text3D](BOGOM-INTELLIGENCE/TEXT3D.md) |
| Next / Ближайшее | [Independent runs](https://github.com/BogomSPB/BOGOM-OS/issues/1), [Text3D geometry](https://github.com/BogomSPB/BOGOM-OS/issues/2), [interrupted turns](https://github.com/BogomSPB/BOGOM-OS/issues/3) |
| Research / Исследования | [Verify separate histories across a restart / Проверить разделение опыта двух тел после перезапуска](https://github.com/BogomSPB/BOGOM-OS/issues/20) |
| Simulation / Симуляция | [Two observers](https://github.com/BogomSPB/BOGOM-OS/issues/15), [synthetic contacts](https://github.com/BogomSPB/BOGOM-OS/issues/11), [sensor mapping](https://github.com/BogomSPB/BOGOM-OS/issues/13) |
| Hardware proposal / Проектирование | [Arm fixture](https://github.com/BogomSPB/BOGOM-OS/issues/14). Document units, ranges, stale data and stop criteria in simulation before hardware review. |
| Longer term / В перспективе | Physical connectors, more flexible speech and bootable systems require separate validation. Управление приводами, свободный диалог и загрузка без установленной ОС требуют отдельных испытаний. |

## Design goals · Цели

| Goal / Цель | Next check / Следующая проверка |
|---|---|
| Hardware / Оборудование | Compare the same synthetic stream on two machines. Сравнить один поток на двух компьютерах. |
| Bodies / Тела | Switch bodies mid-command and check which actions remain valid. Проверить доступные действия при смене тела во время команды. |
| Languages / Языки | Compare the meaning of paired prompts before enabling another input language. Сверить смысл парных запросов до подключения нового языка ввода. |
| Offline / Автономность | Test recovery after a restart without network access or a pretrained table. Повторить проверку памяти без сети и предобученной таблицы. |

[Suggest a test / Предложить проверку](https://github.com/BogomSPB/BOGOM-OS/discussions)

## Work queue · Задачи

1. [Reproduce the alpha · Проверка запуска](https://github.com/BogomSPB/BOGOM-OS/milestone/1)
2. [Verify virtual bodies · Испытания виртуальных тел](https://github.com/BogomSPB/BOGOM-OS/milestone/2)
3. [Prepare connectors · Подготовка подключений](https://github.com/BogomSPB/BOGOM-OS/milestone/3)

[Suggest a device for simulation · Предложить устройство для симуляции](https://github.com/BogomSPB/BOGOM-OS/discussions/18)
