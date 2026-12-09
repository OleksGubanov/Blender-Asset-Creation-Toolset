# ACT — контрольная точка рабочей сборки

**09.12.2026 · ACT 2025.2.1 · Blender 5.3.1 / Unity 6.3 LTS**

Статус: рабочий производственный пайплайн подтверждён владельцем; продолжаем обычное использование и собираем замечания. Не замораживаем разработку, но новые изменения делаем по конкретным потребностям. Этот документ — точка входа для будущих сессий разработки и подготовки PR в upstream.

## 1. Где находятся сохранённые изменения

- Проверенный код: [a7f2bbc] (полный SHA: `a7f2bbc83c7c5dd40a5348e989c2fcfa7db5ce45`).
- Рабочая ветка: [test/oleks-all-features]. Папка аддона: [act_2025_2_1]; для скачивания одной папки можно использовать https://githubfolder.com/.
- Резервная контрольная ветка: `snapshot/2026-12-09-working-build` — тот же проверенный код плюс документация. Не продвигать её при дальнейшей разработке; рабочая ветка может меняться.
- Исходная база форка: `master` / `953646343fa81614f8c222f3fdf86527b6d2eeff`. Upstream: [mrven/Blender-Asset-Creation-Toolset](https://github.com/mrven/Blender-Asset-Creation-Toolset), ветка master.
- Это контрольная точка Git, а не опубликованный GitHub Release; версия manifest не повышалась.

| Функция | Источник для дальнейшей подготовки |
|---|---|
| Collection Instance Offset | [feature/collection-instance-offset], `179a3109592629ecbd202cf8c9bb26e8554c1bab`; upstream [PR #57](https://github.com/mrven/Blender-Asset-Creation-Toolset/pull/57) открыт на дату записи |
| Preserve Shared Meshes | [feature/fbx-shared-mesh-materials], `24af0f58c47649876f675da671d30913e0f12584`; до интеграции Repair — `9a0aae962482c3fafdd7ec807bfa8570449aa9d5` |
| Collection Instance Material Repair | Входит в Preserve; самостоятельный feature-коммит `24af0f5`, интеграция с Offset в личной сборке `4e2cd3c` |
| Sync Instance Names | Коммиты `4081e119e916313f872ff12bf002de69658ccb3a` и `a7f2bbc83c7c5dd40a5348e989c2fcfa7db5ce45`; пока в личной сборке |
| Старые эксперименты | `feature/fbx-collection-instance-materials` @ `72ead626970f6e4237f19b05077eb8eac70aae43`; `feature/fbx-texture-export` @ `48d813da2a53488060146df237619ef261482a9b`; `feature/export-reset-transforms` @ `0f0f7d962a9c605f3847160fe9710fd052d51d2a` |

## 2. Утверждённый функционал

**Collection Instance Offset.** Opt-in для By Collection. Временно переносит выбранные корневые объекты относительно instance_offset экспортируемой коллекции, проверяет трансформации, восстанавливает положения. Нужен для baking и сборок с правильным origin.

**Preserve Shared Meshes.** Opt-in; скрыт в One-to-One, не используется при Combine. Сохраняет отдельные Model, имена, трансформации и материальные связи. Объединяет только совместимые записи Geometry внутри одного FBX: исходный Mesh ID плюс строгая сигнатура экспортированной геометрии (включая UV, нормали, индексы материалов). Разные материалы допустимы, разные геометрии — нет. Не сравнивать лишь настройки модификаторов, не вводить приблизительное объединение. Оригинальный алгоритм и Apply оставляем.

**Repair внутри Preserve.** Для проверенной конфигурации FBX / By Collection / обычный Unity (Apply Rotation/Scale, Combine, Delete All Materials, Triangulate OFF). Считывает depsgraph.object_instances, исходные объекты и эффективные слоты материалов; нормализует Material ID через original. Штатный FBX exporter создаёт файл, Repair восстанавливает полностью отсутствующие Material → Model связи по проверенному донору того же исходного объекта и Geometry; затем выполняется Preserve и audit. Нет Make Instances Real, временных мешей или отдельной кнопки Repair. При неоднозначности оставляет штатный FBX, предупреждает и не оптимизирует его; штатный файл может содержать исходный дефект. При сбое Preserve после Repair сохраняет исправленный файл.

**Sync Instance Names.** N → ACT → Renaming Tools; три независимых оператора Selected / Scene / All File, F3 и Quick Favorites. Selected без подходящего выделения неактивен; Scene включает скрытые объекты текущей сцены; All File запрашивает подтверждение. Имена соответствуют фактической коллекции, свободные суффиксы проверяются глобально, правильные имена сохраняются. Двухфазное переименование, Undo, linked/override исключены. Общий объект нескольких сцен переименовывается везде. Не запускается автоматически при экспорте.

**Не включать:** Realize Collection Instances, Texture Mode / Normal Map metadata, Reset Location/Transforms, отклонённые UI/настройки, личные пути/ассеты. Оригинальный Apply, форматы, пресеты, обработку путей текстур сохранять.

## 3. Проверенный производственный сценарий

- Исходные процедурные модули можно хранить отдельно; на финале одна готовая Mesh Data на форму (прямую стену, угол и т. п.), варианты T1–T6 — linked objects с Object Materials; сборки — Collection Instances. Разные формы не принуждать к объединению.
- Для отдельных модулей Unity — One-to-One, один чистый FBX на геометрию, корректные имена материальных слотов; материалы и prefab variants настраиваются в Unity.
- Для layout: By Collection, Unity (не Pre-Rotated), Apply Rotation/Scale OFF, Combine/Delete Materials/Triangulate OFF, Offset + Preserve ON; Unity Bake Axis Conversion ON. При замене layout на prefabs сохранять pivots и transforms; тип модуля определять по имени родительского инстанса, не по служебному |Dupli|. Проверять коллизии имён и коллекции с собственными числовыми суффиксами. Для Marmoset baking — By Collection + Offset.
- Перед финальным экспортом по необходимости Sync Instances: Selected или Scene; All File — только намеренно.

### Подтверждения из реальных тестов владельца

| Сценарий | Объекты | Geometry до → после | Восстановлено связей | Audit |
|---|---:|---:|---:|---|
| Эксперимент с 16 стенами | 16 | 2 → 2 | 14 | Все материалы корректны |
| Интеграция Repair, `4e2cd3c` | 37 | 6 → 4 | 11 | 37/37 корректны |
| Последняя рабочая сборка, `a7f2bbc` | 37 | 8 → 4 | 9 | 37/37 корректны |

Последний лог: 28 моделей уже корректны, 9 исправлены, 4 дубликата Geometry удалены, 2 Geometry переименованы, split_groups=1, skips={}. Материалы: Basement 16, Wall T1 13, T2 1, T3 2, T4 5. without_material_links, invalid_geometry_links, missing_models, material_mismatches — пустые списки. Разделение относится к Basement_03 и Basement_07; это ожидаемые разные формы. Selected переименовал 1 объект; Scene сначала не обнаружил изменений, затем переименовал 1. Повторный экспорт успешен. Предупреждения штатного FBX exporter о material index сами по себе не означают дефект итогового файла. Отсутствующая emissive-текстура — отдельная проблема путей проекта.

Предыдущие отчёты разработки: 14/14 synthetic Repair tests, 9/9 rename tests; исходники тестов сохранены. Это не полная сертификация runtime, тесты заново при создании этой записи не запускались.

### Что ещё проверять по мере работы

- All File, подтверждение, Q/F3, Undo, несколько сцен, shared objects; отсутствие изменений вне выбранной области.
- Одновременные Object Materials + GN Set Material: нормализация original протестирована синтетически, реальный смешанный сценарий ещё не подтверждён. Многослотовые меши, unused slots, отрицательный scale, разные режимы экспортёра.
- Вложенные инстансы, анимация/constraints, shape keys, активный Armature, неоднозначные имена, частичные/неверные связи и отсутствие донора — за пределами гарантированного Repair. В иных режимах действует прежний Preserve без обещания Repair.
- Сравнение экспорта с выключенными опциями, обычные meshes, All/Parent/Individual, Unreal, OBJ/glTF, Undo/scene restoration. Unity: Model names, hierarchy, transforms, MeshFilter.sharedMesh, ordered sharedMaterials, визуальный результат и reimport. Audit не доказывает точное соответствие каждого полигона исходному Blender. Замеры больших сборок 200+ объектов.
- Не исправлять гипотетические случаи заранее. Записывать commit, режим, шаги, ожидаемый/фактический результат, минимальный воспроизводимый .blend, лог и скриншот. Не публиковать рабочие коммерческие ассеты.

## 4. План чистых Pull Requests для разработчиков ACT

**Не отправлять test/oleks-all-features целиком.** В истории есть отменённые эксперименты и интеграционные merge-коммиты. Готовить минимальные независимые diff от актуального upstream/master; перед отправкой перепроверить статус PR #57, новый upstream SHA и его правила. Не переписывать сохранённые рабочие ветки.

| Пакет | Как подготовить |
|---|---|
| PR A — Collection Instance Offset | Уже открыт #57. Проверить diff существующей feature-ветки, обновить/ответить на review при необходимости; не дублировать PR. |
| PR B — Preserve Shared Meshes | От чистой upstream базы перенести только самостоятельную feature-ветку (до Repair: `9a0aae9`) или актуальный вариант `24af0f5`, если разработчики готовы рассматривать Repair вместе. Не переносить Offset, личные изменения и тестовые интеграции. |
| PR C — Instance Material Repair | Если разделяем B и C: отдельный зависимый PR поверх B, минимальный diff `9a0aae9..24af0f5`; после принятия B обновить базу на upstream. Repair логически зависит от Preserve/parser и не должен заявляться независимым от B без переработки. Без дополнительного UI. |
| PR D — Sync Instance Names | Создать новую feature-ветку от чистого upstream и перенести только rename-модуль, три оператора, UI, документацию и тесты (из `4081e11` + `a7f2bbc`). Не тянуть историю личной сборки. |

Для каждого пакета: английское описание проблемы, до/после, строго ограниченный diff, исходники и тесты, короткая инструкция воспроизведения и проверки, минимальная свободно распространяемая тестовая сцена при необходимости, реальные результаты Blender/Unity и ограничения. Проверить совместимость со стилем/версией ACT и отсутствие изменений поведения при выключенных опциях. Сначала проверить каждую функцию отдельно, затем совместную сборку. По завершении review собрать личную ветку из одобренных upstream изменений и ещё не принятых функций, сравнить с контрольной точкой. Тесты и документация не должны случайно включать чужие функции или личные пути. Никаких новых PR или release сейчас — решение после накопления производственных проверок.

## 5. Связанные материалы

- [Техническое описание Preserve / Repair](FBX_SHARED_MESHES.md)
- [История интеграции и настроек](INTEGRATION_TESTING.md)
- [Renaming Tools](rename_tools.md)
- [Export Tools](export_tools.md)
- Тесты: `tests/test_fbx_shared_meshes.py`, `tests/test_fbx_instance_material_repair.py`, `tests/test_instance_names.py`, `tests/blender_smoke_fbx_shared_meshes.py`.

[a7f2bbc]: https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/commit/a7f2bbc83c7c5dd40a5348e989c2fcfa7db5ce45
[test/oleks-all-features]: https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/tree/test/oleks-all-features
[act_2025_2_1]: https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/tree/test/oleks-all-features/act_2025_2_1
[feature/collection-instance-offset]: https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/tree/feature/collection-instance-offset
[feature/fbx-shared-mesh-materials]: https://github.com/OleksGubanov/Blender-Asset-Creation-Toolset/tree/feature/fbx-shared-mesh-materials
