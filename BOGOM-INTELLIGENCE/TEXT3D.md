# Text3D · Five shapes / Пять форм

[BOGOM OS](../README.md)　/　[Русский](../README.ru.md)　/　[Text3D source](gpu/text3d/text3d.py)

Use the Russian column as input to `assemble()`. The English column explains each phrase. The count is the length of the returned list of geometric parts.

Вводите в `assemble()` фразы из первого столбца. Во втором дан перевод для справки. Последний столбец показывает число геометрических деталей в готовой сборке.

| Ввод / Input | English gloss | Parts / Детали |
|---|---|---:|
| `робот` | robot | 13 |
| `робот с крыльями` | robot with wings | 23 |
| `замок` | castle | 12 |
| `замок с тремя башнями` | castle with three towers | 7 |
| `ракету с четырьмя стабилизаторами` | rocket with four stabilizers | 12 |

## Try it / Проверка

From the repository root on `main` / Из корня репозитория в ветке `main`

```sh
python3 -I -B tools/text3d_examples.py
python3 -I -B -m unittest discover -s tests -p test_rocket_stabilizers.py
```

Compare the two castles. Specifying three towers changes the assembly, so adding words can reduce the part count. The decoder uses a limited vocabulary. An unknown shape can raise `ValueError`.

Сравните два замка. Уточнение «с тремя башнями» меняет сборку, поэтому деталей может стать меньше. Словарь ограничен. Если форма незнакома, декодер может вернуть ошибку `ValueError`.

## Stabilizers / Стабилизаторы

The rocket has two fins by default. An explicit count replaces that pair on each newly created rocket. For example, `две ракеты с четырьмя стабилизаторами` gives two rockets with four fins each. Adding fins to a saved rocket keeps the existing parts. The complete assembly is limited to 96 parts.

У ракеты по умолчанию два стабилизатора. Если при создании назвать количество, каждая ракета получит столько стабилизаторов. Например, `две ракеты с четырьмя стабилизаторами` даёт восемь стабилизаторов, по четыре на корпус. Команда `добавь два плавника` сохраняет прежние детали текущей формы. В сборке может быть до 96 деталей.

The tests check the shape, triangle areas and overlap with the cylinder. This does not establish a watertight mesh or suitability for manufacturing.

Тесты проверяют состав модели, площадь треугольников и пересечение стабилизаторов с цилиндром. Цельность поверхности и пригодность для изготовления требуют отдельной проверки.
