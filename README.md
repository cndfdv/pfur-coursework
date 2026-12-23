# Учебные работы — ПФУР, Факультет искусственного интеллекта

Архив лабораторных и курсовых работ бакалавриата Российского университета дружбы
народов (Peoples' Friendship University of Russia). Каждый курс лежит в своей
папке и остаётся самостоятельным: свои зависимости, данные и инструкции запуска.

История коммитов перенесена из отдельных репозиториев, в которых эти работы
велись изначально.

## Последний сигнал · RX_08

[Отчёт (PDF)](signals/Отчёт_Последний_сигнал.pdf) · [ZIP для сдачи](signals/Князев_Гречаников_Последний_сигнал_RX_08.zip) · [Папка проекта](signals/Последний_сигнал_решение/) · [Код](signals/Последний_сигнал_решение/scripts/)

## Курсы

| Папка | Курс | Основное содержание |
| --- | --- | --- |
| [`intro-to-it/`](intro-to-it/) | Введение в ИТ | Python и `pytest`; третий семестр — RAG, LangChain, LangGraph, стоимость LLM и защита от prompt injection |
| [`python-programming/`](python-programming/) | Программирование на Python | Синтаксис, ООП, регулярные выражения, файлы, асинхронность, Telegram-бот |
| [`git-basics/`](git-basics/) | Git | Практика коммитов, веток и удалённых репозиториев |
| [`java/`](java/) | Java | Maven-проект: очередь, стек, сортировки, модульные тесты |
| [`data-analysis/`](data-analysis/) | Анализ данных | Табличные данные, SQL-подобный анализ, проект по NoSQL |
| [`big-data-analysis/`](big-data-analysis/) | Анализ больших данных | Подготовка и анализ крупных выборок |
| [`data-visualization/`](data-visualization/) | Визуализация данных | Семь лабораторных: графики, статистика, интерактивная визуализация |
| [`data-collection/`](data-collection/) | Сбор и обработка данных | Парсинг на BeautifulSoup и Selenium, CatBoost, детекция объектов |
| [`nosql/`](nosql/) | NoSQL | Нереляционные базы данных в Docker |
| [`neural-networks/`](neural-networks/) | Нейронные сети | Первый семестр — шесть лабораторных с отчётами; второй — операции над графами, ResNet, деревья решений и Vision Transformers |
| [`hadoop/`](hadoop/) | Hadoop и обработка данных | MapReduce, Spark SQL, подготовка признаков, регрессия; ноутбуки и PDF-отчёты |
| [`ai_in_linguist/`](ai_in_linguist/) | ИИ в лингвистике | Регулярные выражения, токенизация, TF-IDF, классификация текстов и коррекция опечаток |
| [`it_secur/`](it_secur/) | Информационная безопасность | Пять лабораторных по классическим шифрам, конспект и домашние работы |
| [`signals/`](signals/) | Обработка сигналов | Практикум «Последний сигнал» и проект Arduino Uno |

## Как запускать

Единой точки входа нет — работы независимы. Сначала откройте README нужного
курса или лабораторной. Ноутбуки выполняйте сверху вниз в JupyterLab;
зависимости устанавливайте из `requirements.txt`, `environment.yml` или
по инструкциям конкретной работы.

- [Hadoop и Spark](hadoop/README.md): окружение `hadoop`, запуск ноутбуков и экспорт PDF.
- [ИИ в лингвистике](ai_in_linguist/README.md): Python 3.12, зависимости и локальный корпус текстов.
- [RAG, третий семестр](intro-to-it/third_semestr/README.md): подготовка данных и индексов на `home`, запуск Streamlit или Docker. Большие данные и индексы исключены из Git.
- [Нейронные сети, первый семестр](neural-networks/semestr_1/README.md): ноутбуки, пояснения и готовые отчёты. [Работы второго семестра](neural-networks/semestr_2/).
- [Информационная безопасность](it_secur/README.md): Excel-книга, четыре ноутбука и материалы занятий.
- [NoSQL](nosql/README.md): Redis в Docker и реализации кэша, WAL и SSTable; [Java](java/README.md): JDK 23 и Maven.

### Веса ResNet

[Лабораторная работа по ResNet](neural-networks/semestr_2/lab_2/main.ipynb)
загружает предобученные веса через TorchVision при первом запуске. Для запуска
без сети заранее скачайте [ResNet-34](https://download.pytorch.org/models/resnet34-b627a593.pth)
и [ResNet-152](https://download.pytorch.org/models/resnet152-f82ba261.pth). Положите
их с исходными именами в `neural-networks/semestr_2/lab_2/data/torch/checkpoints/`.
Эта папка используется как локальный кеш весов.
