<div align="center">

# ИИ в лингвистике

**Обработка естественного языка · NLP**

ПФУР · Факультет искусственного интеллекта

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![Jupyter](https://img.shields.io/badge/Jupyter-F37626?style=flat-square&logo=jupyter&logoColor=white)
![Лабораторные](https://img.shields.io/badge/Лабораторные-5-168A72?style=flat-square)
![Итоговый проект](https://img.shields.io/badge/Итоговый_проект-1.6-5268A6?style=flat-square)

[Лабораторные](#лабораторные-работы) · [Итоговый проект](#итоговый-проект) · [Запуск](#запуск) · [Материалы](#материалы-курса)

</div>

Учебные работы по анализу русскоязычных текстов: от регулярных выражений и токенизации до морфологии, синтаксиса и векторных представлений слов. В каждой лабораторной — Jupyter Notebook с решениями и примерами.

## Лабораторные работы

| № | Тема | Задания | Решение | Разбор кода |
| :---: | --- | --- | :---: | :---: |
| 01 | **Регулярные выражения** | Автомобильные номера, HTML, сборка предложения | [Ноутбук](lab_1/main.ipynb) | [PDF](lab_1/materials/explanation.pdf) |
| 02 | **Токенизация** | Облака слов, n-граммы, TF-IDF, классификация с BPE | [Ноутбук](lab_2/main.ipynb) | [PDF](lab_2/materials/explanation.pdf) |
| 03 | **Исправление опечаток** | Расстояние Дамерау — Левенштейна, SymSpell, сходство слов | [Ноутбук](lab_3/main.ipynb) | [PDF](lab_3/materials/explanation.pdf) |
| 04 | **Морфологический анализ** | Имена собственные, склонение, лемматизация, t-SNE | [Ноутбук](lab_4/main.ipynb) | [PDF](lab_4/materials/explanation.pdf) |
| 05 | **Синтаксический анализ** | Деревья зависимостей, общий предок, BERT | [Ноутбук](lab_5/main.ipynb) | [PDF](lab_5/materials/explanation.pdf) |

В PDF собран код текущих ноутбуков с подробными комментариями, объяснением аргументов и вопросами для защиты.

<details>
<summary><b>Методы и результаты лабораторных</b></summary>

| Работа | Что используется |
| --- | --- |
| 01 | `re`, `python-docx`. Поиск номеров учитывает прицепы, похожие латинские буквы и смешение алфавитов. В двух DOCX найдено 25 и 17 совпадений, включая повторы. |
| 02 | `pandas`, `wordcloud`, `scikit-learn`, BPE. Корпус из 79 новостей и 49 научных текстов. Для классификации — 96 обучающих и 32 проверочных текста, accuracy и macro-F1. |
| 03 | `difflib`, RapidFuzz, SymSpell, буквенные частоты и косинусное сходство. Размер словаря задаётся в `most_common()`. Исправление без контекста может ошибаться. |
| 04 | `pymorphy3`, MyStem, RusVectores, t-SNE. Варианты А, А, Б, А. Для проекции используются 100 новостных слов с 300-мерными векторами. |
| 05 | Natasha, UD Russian PUD, `zss`, RuBERT-tiny2. Вариант А для всех заданий. Расстояния деревьев для трёх пар — 0, 0, 1, косинусное сходство — 0.9374, 0.5095, 0.9447 (предыдущий запуск). |

</details>

## Итоговый проект

### 1.6. Историческая трансформация сна

Обзор исторических источников и современных исследований того, как освещение, сезон, труд и культура влияют на режим сна.

| Материал | Содержание |
| --- | --- |
| [Отчёт · DOCX](final_project/sleep_history_review.docx) | 6 страниц, научная полемика, выводы и библиография |
| [Таблица · XLSX](final_project/sleep_history_review.xlsx) | 16 листов, итоговая матрица по 15 работам и данные о ночных перерывах |
| [Ноутбук · IPYNB](final_project/history_of_sleep/main.ipynb) | Анализ источников, таблицы и графики |
| [Данные · CSV](final_project/history_of_sleep/data/sources.csv) | 11 источников с библиографией и ограничениями |
| [Подробнее о проекте](final_project/history_of_sleep/README.md) | Методология, данные и запуск |

<div align="center">
  <img src="final_project/history_of_sleep/figures/toba_sleep.png" alt="Средняя продолжительность сна в общинах Toba/Qom летом и зимой при разном доступе к электричеству" width="660" />
  <br />
  <sub>Сравнение продолжительности сна в общинах Toba/Qom по данным de la Iglesia et al. (2015). Средние ± SEM.</sub>
</div>

## Запуск

Для работы в существующем окружении mamba `main` откройте папку `ai_in_linguist` и выполните:

```bash
mamba activate main
python -m pip install -r requirements.txt
```

Перед первым запуском лабораторных 4 и 5 подготовьте модели из этой же папки:

```bash
python scripts/prepare_models.py
```

Затем перейдите в нужную лабораторную и откройте ноутбук:

```bash
cd lab_2
jupyter lab main.ipynb
```

Выберите ядро Python из используемого окружения и выполните ячейки сверху вниз. Лабораторные ранее проверялись на Python 3.12. Итоговый проект проверен в `main` на Python 3.10.20. Для него есть [отдельные зависимости и команды запуска](final_project/history_of_sleep/README.md#запуск).

<details>
<summary><b>Модели и локальные данные</b></summary>

- MyStem и RuBERT загружаются в `.models/`. На macOS с Apple Silicon для Intel-версии MyStem нужна Rosetta. Также поддерживается Linux x86_64.
- В `lab_4/data/` уже сохранён префикс Word2Vec. Если он отсутствует, скрипт подготовки скачивает архив RusVectores №184 (около 640 МБ) и извлекает первые 1000 ключей.
- Лабораторная 3 использует корпус из `../lab_2/data/news_science.zip`.
- После подготовки моделей для выполнения ноутбуков достаточно локальных файлов.

</details>

## Структура

```text
ai_in_linguist/
├── lab_1/             Регулярные выражения
├── lab_2/             Токенизация и классификация
├── lab_3/             Коррекция опечаток
├── lab_4/             Морфология
├── lab_5/             Синтаксис
├── final_project/
│   ├── sleep_history_review.docx    Отчёт
│   ├── sleep_history_review.xlsx    Таблица с пояснениями
│   ├── materials/     План, методология, шаблон и примеры
│   └── history_of_sleep/
│       ├── main.ipynb
│       ├── data/
│       └── figures/
├── materials/         Общий ноутбук с заданиями
├── scripts/           Подготовка моделей
└── requirements.txt
```

В папках лабораторных `main.ipynb` содержит решение, `data/` — входные данные, `materials/` — материалы конкретной работы, если они есть.

## Материалы курса

| Лабораторные | Итоговый проект |
| --- | --- |
| [Исходный ноутбук с заданиями](materials/Примеры_кода_для_практических_заданий.ipynb) | [План проекта](final_project/materials/План_Контент_Сон_проект.docx) |
| [Токенизация · презентация](lab_2/materials/PPIL_2-Tokenization.pptx) | [Методология обзора](final_project/materials/Metodologiya_sistematicheskogo_obzora_sna.docx) |
| [Задание 2](lab_2/materials/task.md) · [Задание 3](lab_3/materials/task.md) | [Шаблон извлечения данных](final_project/materials/Shablon_izvlecheniya_dannyh_son.xlsx) |
| [Задание 4 · Морфология](lab_4/materials/LR04_Morfologiya.docx) | |
| [Задание 5 · Синтаксис](lab_5/materials/LR05_Sintaksis.docx) | |

<details>
<summary><b>Источники данных и моделей</b></summary>

- [HTML для лабораторной 1](https://www.dropbox.com/s/dqp8yjmtu23fblj/moviescripts.html?dl=1), локальная копия от 08.10.2026.
- [Корпус news_science](https://www.dropbox.com/s/ug0b4pvuynwj4pe/news_science.zip?dl=1), локальная копия от 09.11.2026.
- [Русские стоп-слова NLTK](https://github.com/nltk/nltk_data/blob/gh-pages/packages/corpora/stopwords.zip), сохранены в `lab_2/data/stopwords_ru.txt`.
- [RusVectores №184](https://vectors.nlpl.eu/repository/20/184.zip), модель `news_upos_skipgram_300_5_2019`, CC BY. [Сведения о префиксе](lab_4/data/vector_source.json).
- [UD Russian PUD r2.15](https://github.com/UniversalDependencies/UD_Russian-PUD/blob/r2.15/ru_pud-ud-test.conllu), предложение `n02078004`, CC BY-SA 3.0.
- [RuBERT-tiny2](https://huggingface.co/cointegrated/rubert-tiny2/tree/e8ed3b0c8bb4fb6984c3de043bf7d2f4e5969ae), закреплённая ревизия, MIT.

</details>

[↑ К началу страницы](#ии-в-лингвистике)
