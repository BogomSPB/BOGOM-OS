# BOGOM OS

[English](#roadmap) · [Русский](#план-развития)

## Roadmap

Our goal is to create an **artificial mind** that can explore the world, set its own goals and learn throughout its life. We’re developing BOGOM OS for robots and virtual avatars so that perception, memory, reasoning and action can work together.

### What we want to understand

- **Perception and language.** How can a mind learn what a word means from what it sees and does? Can it tell two objects of the same shape apart?
- **Reasoning.** When a prediction fails, how can the system identify the assumption that led it astray and decide what to check next?
- **Memory and individuality.** How can a mind revise a belief, remember why it changed its mind and develop its own interests over time?
- **Experience across bodies.** Which skills still apply when a virtual assistant takes control of a different body? What must it learn again?

### What you can try today

In simulation, the core can [remember an object and revise its description](tests/test_semantic_memory.py) and [compare a prediction with the outcome](tests/test_inner_explanation.py). You can also [restart the core offline](tools/check.py), [check eight predictions after a restart](BOGOM-INTELLIGENCE/README.md) and [build five shapes with Text3D](BOGOM-INTELLIGENCE/TEXT3D.md).

The [virtual room](BOGOM-CONNECTORS/virtual_room.py) shows two confirmed turns and a stop when the active device changes. Explore the [motion experiments](tools/behavior) and the [tests for restoring predictions](tests/test_intelligence.py).

[Download the release](https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.2.0-alpha.1) · [Get started](CORE.md) · [BOGOM Research](https://github.com/BogomSPB/BOGOM-Research)

### Next steps

| Area | Next check |
| --- | --- |
| Perception | Check [Text3D geometry](https://github.com/BogomSPB/BOGOM-OS/issues/2) and the response to [an unfamiliar shape](https://github.com/BogomSPB/BOGOM-OS/issues/19). |
| Language | Compare what paired requests mean before adding support for another input language. |
| Memory | Check whether [the histories of two bodies stay separate](https://github.com/BogomSPB/BOGOM-OS/issues/20) after a restart. Test recovery offline without a pretrained table. |
| Actions | [Interrupt a turn](https://github.com/BogomSPB/BOGOM-OS/issues/3), switch bodies mid-command and check which actions are still possible. |
| Simulation | Compare [two observers](https://github.com/BogomSPB/BOGOM-OS/issues/15), test [simulated touch](https://github.com/BogomSPB/BOGOM-OS/issues/11) and [map sensor readings](https://github.com/BogomSPB/BOGOM-OS/issues/13). |
| Hardware | Compare the same synthetic input on two computers. For a [virtual robot arm](https://github.com/BogomSPB/BOGOM-OS/issues/14), document units, ranges, stale readings and stop conditions before considering a physical test. |

Physical actuation, open-ended dialogue and booting directly into BOGOM OS each require separate testing.

### An experiment you can repeat

In an [earlier simulation](https://bogomspb.github.io/BOGOM-OS/demo.html#lab), the core chose the third of three samples when asked which compressed the least. Asked which moved the least sideways, it deferred the decision. Can you reproduce both outcomes on a different computer?

[Run both trials](CORE.md#compare-three-virtual-samples) · [Share your results](https://github.com/BogomSPB/BOGOM-OS/issues/1)

### Get involved

[Check the first run](https://github.com/BogomSPB/BOGOM-OS/milestone/1) · [Test virtual bodies](https://github.com/BogomSPB/BOGOM-OS/milestone/2) · [Prepare connectors](https://github.com/BogomSPB/BOGOM-OS/milestone/3)

[Suggest a test](https://github.com/BogomSPB/BOGOM-OS/discussions) · [Suggest a device for simulation](https://github.com/BogomSPB/BOGOM-OS/discussions/18)

---

## План развития

Наша цель — создать **искусственный разум**, способный самостоятельно познавать мир, ставить собственные цели и учиться на протяжении всей жизни. В BOGOM OS мы объединяем восприятие, память и мышление, чтобы роботы и виртуальные аватары могли действовать и учиться на собственном опыте.

### Что мы хотим понять

- **Восприятие и язык.** Как разуму понять смысл слова через то, что он видит и делает? Как отличить друг от друга два предмета одинаковой формы?
- **Мышление.** Если прогноз не сбылся, как найти ошибочное предположение и решить, что проверить дальше?
- **Память и индивидуальность.** Как сохранить память о том, почему пришлось пересмотреть прежний вывод? Как со временем формируются собственные интересы?
- **Перенос опыта.** Какие навыки пригодятся виртуальному помощнику, когда он получит другое тело? Чему придётся учиться заново?

### Что можно попробовать уже сейчас

В симуляции ядро умеет [запоминать предмет и уточнять его описание](tests/test_semantic_memory.py), а также [сверять прогноз с результатом](tests/test_inner_explanation.py). Можно [перезапустить ядро без сети](tools/check.py), [проверить восемь прогнозов после перезапуска](BOGOM-INTELLIGENCE/README.md#опыт-тела) и [собрать пять фигур в Text3D](BOGOM-INTELLIGENCE/TEXT3D.md).

В [виртуальной комнате](BOGOM-CONNECTORS/virtual_room.py) ядро подтверждает два поворота и останавливает выполнение команд при смене устройства. Можно изучить [опыты с движением](tools/behavior) и [проверки восстановления прогнозов](tests/test_intelligence.py).

[Скачать выпуск](https://github.com/BogomSPB/BOGOM-OS/releases/tag/v2.2.0-alpha.1) · [Первый запуск](CORE.ru.md) · [BOGOM Research](https://github.com/BogomSPB/BOGOM-Research/blob/main/README.ru.md)

### Ближайшие задачи

| Направление | Что предстоит проверить |
| --- | --- |
| Восприятие | Проверить [геометрию фигур Text3D](https://github.com/BogomSPB/BOGOM-OS/issues/2) и реакцию на [незнакомую форму](https://github.com/BogomSPB/BOGOM-OS/issues/19). |
| Язык | Перед добавлением нового языка сопоставить смысл одних и тех же просьб на двух языках. |
| Память | Проверить, [сохраняются ли истории двух тел раздельно](https://github.com/BogomSPB/BOGOM-OS/issues/20) после перезапуска. Проверить восстановление памяти без сети и предобученной таблицы. |
| Действия | [Прервать поворот](https://github.com/BogomSPB/BOGOM-OS/issues/3), сменить тело во время выполнения команды и проверить, какие действия по-прежнему доступны. |
| Симуляция | Сопоставить наблюдения [двух аватаров](https://github.com/BogomSPB/BOGOM-OS/issues/15), проверить [виртуальные касания](https://github.com/BogomSPB/BOGOM-OS/issues/11) и [связь показаний с датчиками](https://github.com/BogomSPB/BOGOM-OS/issues/13). |
| Оборудование | Сравнить результаты на двух компьютерах с одинаковыми входными данными. До обсуждения физических испытаний описать для [виртуального манипулятора](https://github.com/BogomSPB/BOGOM-OS/issues/14) единицы измерения, допустимые диапазоны, признаки устаревших данных и условия остановки. |

Управление физическими приводами, свободный диалог и загрузка BOGOM OS без другой операционной системы требуют отдельных испытаний.

### Опыт, который можно повторить

В [одном из прежних опытов](https://bogomspb.github.io/BOGOM-OS/demo.html?lang=ru#lab) ядро сравнило три виртуальных образца. На вопрос, какой образец сжимается меньше всего, оно выбрало третий. Когда нужно было определить, какой из них меньше всего смещается вбок, ядро отложило решение. Удастся ли повторить оба результата на другом компьютере?

[Повторить оба опыта](CORE.ru.md#сравнение-трёх-виртуальных-образцов) · [Сообщить результаты](https://github.com/BogomSPB/BOGOM-OS/issues/1)

### Как участвовать

[Проверить первый запуск](https://github.com/BogomSPB/BOGOM-OS/milestone/1) · [Испытать виртуальные тела](https://github.com/BogomSPB/BOGOM-OS/milestone/2) · [Подготовить подключение устройств](https://github.com/BogomSPB/BOGOM-OS/milestone/3)

[Предложить проверку](https://github.com/BogomSPB/BOGOM-OS/discussions) · [Предложить устройство для симуляции](https://github.com/BogomSPB/BOGOM-OS/discussions/18)
