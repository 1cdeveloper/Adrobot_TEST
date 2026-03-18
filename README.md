# Adrobot (Keitaro Integration)

Django 5 приложение для создания и редактирования рекламных кампаний в Keitaro через Admin API.

## Требования

- Python 3.12+
- Keitaro Admin API key

## Быстрый старт (локально)

1) Создайте и заполните `.env`:

```bash
copy .env.example .env
```

2) Установите зависимости и примените миграции:

```bash
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python manage.py migrate
```

3) Запуск:

```bash
.\.venv\Scripts\python manage.py runserver
```

Откройте:

- список кампаний: `http://127.0.0.1:8000/campaigns/`
- создание: `http://127.0.0.1:8000/campaigns/create/`
- редактор: `http://127.0.0.1:8000/campaigns/<campaign_id>/`

## API

### Создание кампании

`POST /campaigns/create/`

Body:

```json
{
  "name": "Название кампании",
  "country_code": "US",
  "redirect_url": "https://google.com",
  "offer_ids": "123,124"
}
```

Ответ:

```json
{
  "campaign_id": 999
}
```

Создаётся:

- кампания в Keitaro
- стрим 1: фильтр по стране → redirect на `redirect_url`
- стрим 2: `Stream with offers` со списком `offers[]` и распределением долей

### Редактор кампании

UI: `GET /campaigns/{id}/`

Кнопки:

- Fetch Streams: синхронизация потоков из Keitaro
- Add/Remove/Bring Back: управление офферами внутри offer-стрима
- Pin/Set: фиксация веса и перерасчет процентов
- Push to KT: отправка изменений в Keitaro
- Cancel: откат к последнему опубликованному состоянию

## Docker

1) Скопируйте `.env.example` → `.env` и заполните Keitaro параметры
2) Запуск:

```bash
docker compose up --build
```

База SQLite сохраняется в volume (кампании не пропадают после пересборки).

Откройте `http://127.0.0.1:8000/campaigns/`.

## Тесты

```bash
.\.venv\Scripts\pytest -q
```

Тесты мокают Keitaro API через библиотеку `responses`.
