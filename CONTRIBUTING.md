# Присоединиться к BOGOM OS

Мы ищем тех, кому интересно, как одно ядро может учиться управлять разными телами. В первой альфе особенно нужны независимые проверки, примеры текстовых команд и небольшие тесты. Можно начать с одного комментария.

| Что вам интересно | Первый шаг |
| --- | --- |
| Проверка на своём компьютере | [Запустить CORE и сообщить результат](https://github.com/BogomSPB/BOGOM-OS/issues/1) |
| Python и 3D | [Проверить геометрию Text3D](https://github.com/BogomSPB/BOGOM-OS/issues/2) |
| Swift, Metal и доступность | Описать один сценарий взаимодействия в [оболочке](BOGOM-APP/presence-macos) и предложить способ его проверки |
| Документация и перевод | Сверить [английское руководство](README.en.md) с реальным запуском и прислать уточнение |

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

We welcome first-time contributors. Try the [offline check](https://github.com/BogomSPB/BOGOM-OS/issues/1) or [write a headless geometry test](https://github.com/BogomSPB/BOGOM-OS/issues/2). You can comment in English or Russian.

Branch from `main` in your fork. Run `python3 -I -B tools/check.py` and the affected tests. Include the expected behavior, reproduction steps and limitations in your pull request. Keep CORE offline and profile-free. Use synthetic examples and project-owned models only. Exclude private information, credentials and local state. Contributions must be compatible with [AGPL-3.0-only](LICENSE).

[Roadmap · План](ROADMAP.md) · [Community · Общение](CODE_OF_CONDUCT.md) · [Private reporting · Безопасность](SECURITY.md) · [Discussions](https://github.com/BogomSPB/BOGOM-OS/discussions)

Перед отправкой проверьте индексированные файлы командой `python3 -I -B tools/public_check.py`. Для проверки состава скачанного ZIP укажите его путь аргументом. Проверка ищет известные признаки приватных данных и не заменяет просмотр изменений.

Run `python3 -I -B tools/public_check.py` after staging changes. Pass a release ZIP as its argument to inspect that archive instead. Review the diff manually too. To regenerate the web sample, run `python3 -I -B tools/showcase.py`.
