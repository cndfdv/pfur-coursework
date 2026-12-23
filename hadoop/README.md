# Лабораторные работы

[Лабораторная № 8](lab_8/) содержит основную и альтернативную версии ноутбука и отчётов.

Для всех работ используется окружение `hadoop`.

```bash
mamba env create -f environment.yml
mamba activate hadoop
jupyter lab
```

В Jupyter нужно выбрать ядро `Python (hadoop)`.

В лабораторной 3 рядом с ноутбуком лежит
`WA_Fn-UseC_-Telco-Customer-Churn.csv`, в работах 4 и 5 — `adult.data`.
В работе 6 используется `haberman.data` рядом с ноутбуком.
В работе 7 — `wine.data` (Wine из UCI, не Wine Quality).
В работе 8 — [Amazon Electronics 5-core (UCSD, 2014)](https://mcauleylab.ucsd.edu/public_datasets/data/amazon/links_local.html).
При первом запуске ноутбук скачивает архив (около 473 МБ) и сохраняет рядом
`ratings_electronics_2pct.csv`. В нём все оценки примерно 2% пользователей,
отобранных фиксированным хешем. При наличии CSV повторная загрузка не нужна.
Архив `reviews_Electronics_5.json.gz` также можно заранее положить рядом с ноутбуком.
Telco взят из [репозитория IBM](https://github.com/IBM/telco-customer-churn-on-icp4d/tree/master/data),
Adult — из [UCI](https://archive.ics.uci.edu/dataset/2/adult).
Haberman — [UCI, S. Haberman (1976)](https://archive.ics.uci.edu/dataset/43/haberman+s+survival),
лицензия CC BY 4.0. Для варианта 7 используются возраст и год операции;
метка 1 означает смерть в течение пяти лет, метка 0 — выживание не менее пяти лет.
Wine — [UCI, S. Aeberhard и M. Forina (1992)](https://archive.ics.uci.edu/dataset/109/wine),
лицензия CC BY 4.0. В нём 178 образцов и 13 химических признаков;
столбец класса не используется для обучения кластеризации и выбора K.

Для уже созданного окружения зависимости можно обновить так:

```bash
mamba env update -n hadoop -f environment.yml
```

Повторный запуск работы из её каталога:

```bash
mamba run -n hadoop jupyter nbconvert --to notebook --execute --inplace main.ipynb --ExecutePreprocessor.timeout=600
```

По умолчанию скрипт экспортирует ноутбуки всех лабораторных 1–8 в PDF рядом с ними. Для экспорта нужен установленный Google Chrome:

```bash
mamba run -n hadoop python scripts/export_notebooks.py
```

Экспорт шестой работы из корня этой папки:

```bash
mamba run -n hadoop python scripts/export_notebooks.py lab_6/main.ipynb
```

Экспорт седьмой работы:

```bash
mamba run -n hadoop python scripts/export_notebooks.py lab_7/main.ipynb
```

Экспорт восьмой работы:

```bash
mamba run -n hadoop python scripts/export_notebooks.py lab_8/main.ipynb
```

Экспорт использует сохранённые результаты: все кодовые ячейки должны быть выполнены
и не содержать ошибок. Отдельные ноутбуки можно передать позиционными аргументами;
путь к Chrome в другом каталоге задаётся через `--chrome`.
Широкие таблицы в PDF разделяются на подписанные части по столбцам
с повторением первого столбца; все значения сохраняются.
Служебные предупреждения Spark остаются в ноутбуке.
Печатная вёрстка использует короткие отступы и разрешает перенос длинных
блоков кода и текста между страницами. Рисунки сохраняются целиком;
размер шрифта при уплотнении не уменьшается.
