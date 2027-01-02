# Inside CORE · Внутри ядра

[Replay / Запись](https://bogomspb.github.io/BOGOM-OS/demo.html#experiment) · [Motion / Движение](https://bogomspb.github.io/BOGOM-OS/demo.html?lang=ru#motion) · [JSON](../../docs/assets/behavior.json)

Use the main branch and CPython 3.12 from the repository root. The web page replays exported data. The commands below start the local programs with synthetic fixtures in temporary directories. No user profile, network or hardware controller is required.

Используйте ветку main и CPython 3.12. Страница показывает запись. Команды ниже запускают программы локально из корня репозитория. Данные тестовые, состояние хранится во временных каталогах.

## 1 · CORE command log / Журнал команд CORE

macOS or Linux

```sh
python3 -I -B tools/behavior/pilot.py
```

Enter these lines one at a time. Try changing the order, adding a status check or skipping the last frame. Each line is sent to [local_service.py](../../BOGOM-CORE/v2/local_service.py). The [pilot](../../BOGOM-CORE/v2/body_local_pilot.py) accepts only fixture commands.

Вводите команды по одной. Можно менять порядок, добавить status или пропустить последний кадр. Каждая команда передаётся запущенному процессу CORE.

```text
avatar
frame
remember
turn right
turn left
new
turn right
avatar
frame
quit
```

The first `frame` command identifies the channel order as BGR. The `remember` command records a location supplied by the test. The `new` command switches to another simulated device without access to the original scene. CORE rejects the next `turn right`. When the original device reconnects, the saved location is available, but a fresh frame is required to confirm the camera format.

При первой команде `frame` ядро определяет порядок цветовых каналов BGR. Команда `remember` сохраняет заданное в тесте положение объекта. Команда `new` переключает ядро на другое виртуальное устройство без доступа к исходной сцене. Поэтому ядро отклоняет следующую команду `turn right`. При возврате запись о положении объекта сохраняется. Формат камеры нужно подтвердить по новому кадру.

## 2 · Control runs / Проверка двух сценариев

```sh
python3 -I -B tools/behavior/run.py --core-only --verify
```

[The connector](../../BOGOM-CONNECTORS/virtual_room.py) runs the same sequence of three commands twice. All three turns complete in the control run. If the device changes after the second turn, the third command stays in the queue. The separate pilot test sends it directly. The `camera` trace uses its own session numbers and checks whether the observation remains associated with the original environment.

[Коннектор](../../BOGOM-CONNECTORS/virtual_room.py) дважды запускает одну и ту же последовательность команд. В контрольном запуске выполнены три поворота. При смене устройства после второго поворота третья команда остаётся в очереди. В отдельной проверке её отправляют напрямую. Поле `camera` содержит запись независимой проверки связи наблюдения с исходной средой. Сессии в ней нумеруются отдельно.

## 3 · Motion calibration / Настройка движения

macOS 14+, Xcode Command Line Tools

```sh
python3 -I -B tools/behavior/run.py --verify --export bogom-run.json
```

[The skeleton](../../BOGOM-APP/presence-macos/Skeleton.swift) specifies target poses. [VirtualMotor](../../BOGOM-MOTION/VirtualMotor.swift) applies effort to a simulated plant. [DesktopMotor](../../BOGOM-MOTION/desktop_motor.py) updates response and inertia from aggregate measurements. Training uses four two-second blocks at 60 Hz. Each evaluation resets the virtual plant and runs the same separate interval from 10 to 12 seconds. Evaluation packets never update the model.

Скелет задаёт цель. Мотор измеряет отклик виртуальных суставов и подбирает два коэффициента на звено. Четыре отрезка обучения по 120 кадров при 60 Гц. Проверка всегда начинается с одинаковой позы соответствующего тела на отдельном отрезке 10–12 с. Оценочные пакеты не участвуют в обучении.

| Body / Тело | Before / До | After / После | Ratio / Отношение |
|---|---:|---:|---:|
| Bird / Птица | 0.000116314733 | 0.000017106482 | 6.80× |
| Wolf / Волк | 0.000031115354 | 0.000002780461 | 11.19× |

The metric is mean Euclidean endpoint distance in model units across all bones (including the root) over 120 updates. The initial pose is excluded. JSON samples contain target, untrained and trained XYZ positions every third frame including the initial pose, scaled by 10,000 and rounded. Use errors for full precision. The motor database is closed after wolf training and opened by a fresh controller. The harness checks the bird coefficients, sampled poses and mean error for equality. CI allows 1% numeric variation across build environments when comparing mean errors with the published run.

Ошибка — среднее расстояние между фактическим и заданным концом каждого звена с учётом корня за 120 обновлений. Начальная поза пропускается. В samples записаны цель, исходная и обученная позы через три кадра, включая начальную. Координаты умножены на 10 000 и округлены. Для средних используйте errors. После обучения волка новый контроллер открывает базу и проверяет точное восстановление параметров, сохранённых поз и ошибки модели птицы. При сравнении средних на разных машинах допуск 1%.

The test measures tracking on these two virtual rigs. It does not show autonomous gait discovery, physical performance or generalization to unseen devices.

Измерения показывают, насколько точно две виртуальные модели воспроизводят заданное движение. В этом тесте не проверялись самостоятельный выбор походки, перенос на новые устройства и управление физическими приводами.

During each trial, the virtual motor estimates joint response from previous frames. Each trial starts with fresh estimates. Only training blocks update the persistent model. The reported error includes feedback within the trial. The first value is therefore the error with online feedback before persistent training, not an uncontrolled baseline. Ratios from earlier controller versions are not directly comparable.

В каждом прогоне виртуальный мотор оценивает отклик суставов по предыдущим кадрам. При новом прогоне эти оценки сбрасываются. В постоянную память попадают только учебные блоки. Измеренная ошибка учитывает обратную связь внутри прогона. Первое значение — ошибка с действующей обратной связью до накопления постоянного опыта, а не ошибка без контроля. Коэффициенты прежних версий контроллера напрямую не сопоставимы.
