# Электронная библиотека

Учебный проект на FastAPI, SQLAlchemy, MySQL и React. Читатель может найти книгу по названию, автору или категории, добавить её в избранное, отметить прочитанной, открыть PDF и оставить отзыв. Администратор управляет каталогом и загружает PDF.

<a name="18-рекомендации"></a>

Персональные рекомендации рассчитываются по истории чтения с помощью TF-IDF и косинусного сходства. [Архитектура проекта](docs/architecture.md)

## Итоговый запуск

Понадобится Docker с поддержкой Linux-контейнеров. Команды ниже выполняются из корня проекта в PowerShell.

1. Если `.env` ещё нет, скопируйте шаблон командой `Copy-Item .env.example .env`. В Bash используйте `cp .env.example .env`.
2. Заполните разные пароли `MYSQL_PASSWORD` и `MYSQL_ROOT_PASSWORD`, а также случайный `JWT_SECRET_KEY` длиной от 32 символов.
3. Запустите приложение.

   ```powershell
   docker compose -f compose.production.yaml up -d --build --wait --wait-timeout 180
   ```

MySQL создаст базу при первом запуске, Alembic применит миграции автоматически. [Библиотека](http://127.0.0.1:8080/) · [Swagger](http://127.0.0.1:8080/docs)

<a name="19-сценарий-защиты"></a>

### Демонстрационные данные

Заполните каталог и при необходимости создайте администратора.

```powershell
docker compose -f compose.production.yaml exec -T api python -m app.scripts.seed
docker compose -f compose.production.yaml exec api python -m app.scripts.create_admin
```

Для остановки используйте `docker compose -f compose.production.yaml down`. База и PDF сохраняются в томах Docker.

## Тесты

Для тестов понадобится Python 3.15. Полный набор запускается на отдельной MySQL через профиль `test`.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
docker compose --profile test up -d --wait --wait-timeout 180 db_test
$env:TEST_DATABASE_URL = 'mysql+pymysql://library_test:library_test_password@127.0.0.1:3308/electronic_library_test?charset=utf8mb4'
.\.venv\Scripts\python.exe -m pytest -q
docker compose --profile test stop db_test
```

### Автоматический E2E-тест

Тест проверяет путь читателя от регистрации до рекомендаций через HTTP. Выполните в отдельном терминале после установки тестовых зависимостей.

```powershell
$env:WEB_PORT = '18082'
$e2eCompose = @('-f', 'compose.production.yaml', '-p', 'electronic-library-e2e')
docker compose @e2eCompose up -d --build --wait --wait-timeout 180
docker compose @e2eCompose exec -T api python -m app.scripts.seed
$env:E2E_BASE_URL = 'http://127.0.0.1:18082'
.\.venv\Scripts\python.exe -m pytest -q examples/e2e
docker compose @e2eCompose down --volumes
```

Последняя команда удаляет временный стенд вместе с тестовыми данными.

*P.S. README отредактирован с помощью модели ChatGPT 6.2 Sol от OpenAI.*
