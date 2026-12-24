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

![Text3D projections / Проекции Text3D](../docs/assets/text3d.png)

## Try it / Проверка

From the repository root on `main` / Из корня репозитория в ветке `main`

```sh
python3 -I -B tools/text3d_examples.py
```

Compare the two castles. Specifying three towers changes the assembly, so adding words can reduce the part count. The decoder uses a limited vocabulary. An unknown shape can raise `ValueError`.

Сравните два замка. Уточнение «с тремя башнями» меняет сборку, поэтому деталей может стать меньше. Словарь ограничен. Если форма незнакома, декодер может вернуть ошибку `ValueError`.
