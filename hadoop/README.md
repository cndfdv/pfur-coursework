# Лабораторные работы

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
Telco взят из [репозитория IBM](https://github.com/IBM/telco-customer-churn-on-icp4d/tree/master/data),
Adult — из [UCI](https://archive.ics.uci.edu/dataset/2/adult).
Haberman — [UCI, S. Haberman (1976)](https://archive.ics.uci.edu/dataset/43/haberman+s+survival),
лицензия CC BY 4.0. Для варианта 7 используются возраст и год операции;
метка 1 означает смерть в течение пяти лет, метка 0 — выживание не менее пяти лет.

Повторный запуск работы из её каталога:

```bash
mamba run -n hadoop jupyter nbconvert --to notebook --execute --inplace main.ipynb --ExecutePreprocessor.timeout=600
```

По умолчанию скрипт экспортирует ноутбуки всех лабораторных 1–6 в PDF рядом с ними. Для экспорта нужен установленный Google Chrome:

```bash
mamba run -n hadoop python scripts/export_notebooks.py
```

Экспорт шестой работы из корня этой папки:

```bash
mamba run -n hadoop python scripts/export_notebooks.py lab_6/main.ipynb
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
