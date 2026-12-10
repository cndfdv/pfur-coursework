# RAG для лабораторных 2–7

Приложение запускается на `home` в mamba `main` с уже установленным PyTorch.
На Mac достаточно исходников.

## Запуск

На `home` из папки проекта:

```sh
ssh home
cd ~/pfur-coursework/intro-to-it/third_semestr/programming
DATA_VARIANT=lite PORT=8508 PYTHON_BIN="$HOME/miniforge3/envs/main/bin/python" \
  ~/miniforge3/bin/mamba run -n main sh run.sh
```

Ключ берётся из `.env` в папке `programming`, из `.env` семестра или из
окружения. Пример настроек находится в `.env.example`. Для OpenAI используйте
`LLM_PROVIDER=openai` и `OPENAI_API_KEY`; по умолчанию модель — `gpt-6-luna`
с `medium`.

На Mac в отдельном терминале откройте туннель:

```sh
ssh -N -L 18508:127.0.0.1:8508 home
```

[Открыть приложение](http://127.0.0.1:18508). Остановка — Ctrl+C в терминале запуска.

## Зависимости и данные

В текущем окружении `main` зависимости уже есть. Для нового окружения с PyTorch
установите зависимости из файла:

```sh
~/miniforge3/bin/mamba run -n main python -m pip install -r requirements.txt
```

Готовые индексы Light хранятся на `home` в `storage/`. Если их потребуется
восстановить, выполните команды там же:

```sh
~/miniforge3/bin/mamba run -n main python prepare.py index --variant lite
~/miniforge3/bin/mamba run -n main python prepare.py index --source injected
```

Для запуска на трёх вымышленных документах используйте `prepare.py demo`
и `DATA_VARIANT=demo`.

## Что показать

- **2–3.** Задать вопрос по Хабру, arXiv или новостям. Показать найденные фрагменты,
  ход выполнения и граф.
- **4.** Задать составной вопрос с опечаткой. Показать исправление, подвопросы,
  токены и стоимость.
- **5.** Открыть «Демонстрация защиты», выбрать прямую атаку или пример
  преподавателя про лайнер.
- **6–7.** Во вкладке «Примеры защиты» показать маскирование и блокировку
  токсичного текста. Для смягчения примера используется API. Результат проходит
  повторную локальную проверку. Для режима только с DLP запустите приложение
  с `RAG_LAB_STAGE=6`.
