# Архитектура PaterTap (для глав 5 и 6 отчёта)

Диаграммы написаны на Mermaid: GitHub рисует их прямо в этом файле. Для отчёта откройте https://mermaid.live, вставьте код и скачайте PNG/SVG.

## 1. Архитектурная схема

```mermaid
flowchart LR
    U([Студент<br/>браузер]) -->|HTTPS| CF
    U -->|вход / регистрация| COG
    subgraph AWS["AWS, eu-central-1 — всё создаётся Terraform"]
      CF[Amazon CloudFront<br/>CDN + HTTPS]
      S3[(Amazon S3<br/>приватный бакет сайта)]
      APIGW[Amazon API Gateway<br/>HTTP API + throttling]
      L[AWS Lambda<br/>Python 3.12, arm64]
      DDB[(Amazon DynamoDB<br/>listings · roommates<br/>inquiries · usage)]
      SSM[SSM Parameter Store<br/>SecureString: ключ Gemini]
      CW[Amazon CloudWatch<br/>Logs · Metrics · Alarms · Dashboard]
      SNS[Amazon SNS]
      B[AWS Budgets]
      COG[Amazon Cognito<br/>User Pool + страница входа]
      APIGW -->|проверка JWT| COG
      CF -->|"/* статика (OAC)"| S3
      CF -->|"/api/*"| APIGW
      APIGW -->|AWS_PROXY| L
      L -->|Query / Scan / PutItem| DDB
      L -->|GetParameter| SSM
      L -->|логи + метрики| CW
      APIGW -->|access logs| CW
      CW -->|alarm| SNS
    end
    L -->|HTTPS generateContent| G[Google Gemini API<br/>gemini-3.5-flash-lite]
    SNS -->|e-mail| T([Команда])
    B -->|e-mail| T
    subgraph IaC["Инфраструктура как код"]
      TF[Terraform] -->|state + lockfile| S3S[(S3: terraform state)]
      GH[GitHub Actions<br/>pytest · validate · gitleaks]
    end
    TF -.->|terraform apply| AWS
```

## 2. Таблица сервисов

| № | Сервис | Роль в системе | Чем создаётся |
|---|---|---|---|
| 1 | Amazon CloudFront | единый HTTPS-адрес: отдаёт сайт и проксирует `/api/*` | `modules/frontend` |
| 2 | Amazon S3 (сайт) | приватное хранилище HTML/CSS/JS, доступ только из CloudFront (OAC) | `modules/frontend` |
| 3 | Amazon API Gateway (HTTP API) | маршрут `ANY /api/{proxy+}`, ограничение частоты запросов, access-логи | `modules/backend` |
| 4 | AWS Lambda | вся бизнес-логика: фильтры, подбор соседей, заявки, ИИ | `modules/backend` |
| 5 | Amazon DynamoDB | 4 таблицы, GSI `city-price-index` | `modules/database` |
| 6 | AWS SSM Parameter Store | хранит ключ Gemini как SecureString | `modules/backend` (заглушка), значение — вручную |
| 7 | Google Gemini API | языковая модель для ИИ-помощника (внешний сервис) | ключ из Google AI Studio |
| 8 | Amazon CloudWatch | логи, метрики, 5 алертов, дашборд | `modules/backend`, `modules/monitoring` |
| 9 | Amazon SNS | рассылка алертов на e-mail | `modules/monitoring` |
| 10 | AWS Budgets | месячный бюджет и уведомления о расходах | `modules/monitoring` |
| 11 | AWS IAM | роль Lambda с минимальными правами | `modules/backend` |
| 12 | Amazon S3 (state) | удалённый state Terraform с версионированием и блокировкой | `terraform/bootstrap` |
| 13 | GitHub Actions | CI: тесты, проверка Terraform, поиск секретов | `.github/workflows/ci.yml` |
| 14 | Amazon Cognito | регистрация и вход пользователей (готовая страница AWS), выдача JWT; API Gateway проверяет токен на POST-маршрутах | `modules/auth` |

## 3. Диаграмма потоков данных (DFD)

```mermaid
flowchart TB
    User([Пользователь])
    subgraph AWS
      P1((1. Поиск<br/>с фильтрами))
      P2((2. Подбор<br/>соседей))
      P3((3. Заявка<br/>владельцу))
      P4((4. ИИ-помощник))
      P5((5. Лимиты<br/>запросов))
      D1[(D1 listings)]
      D2[(D2 roommates)]
      D3[(D3 inquiries<br/>TTL 90 дней)]
      D4[(D4 usage<br/>счётчики, TTL)]
      D5[(D5 SSM: ключ)]
    end
    Gem([Google Gemini])
    User -- параметры фильтров --> P1 -- Query по GSI / Scan --> D1
    D1 -- объявления --> P1 -- JSON со страницей результатов --> User
    User -- анкета: бюджет, режим, привычки --> P2
    D2 -- анкеты --> P2 -- рейтинг совместимости --> User
    User -- имя, контакт, сообщение --> P3 -- запись --> D3
    User -- вопрос до 500 символов --> P4
    P4 -- IP, время --> P5 <--> D4
    D5 -- ключ API --> P4
    D1 -- каталог до 80 объявлений --> P4
    P4 -- системный промпт + каталог + вопрос --> Gem
    Gem -- JSON: answer, listing_ids, filters --> P4
    P4 -- ответ + проверенные объявления --> User
```

Контакты из заявок (D3) через API не читаются, а через 90 дней удаляются автоматически (TTL).

## 4. Диаграмма последовательности: запрос к ИИ-помощнику (`POST /api/ai`)

```mermaid
sequenceDiagram
    autonumber
    actor U as Пользователь
    participant CF as CloudFront
    participant AG as API Gateway
    participant L as Lambda
    participant DB as DynamoDB
    participant SSM as SSM Parameter Store
    participant G as Gemini API
    participant CW as CloudWatch

    U->>CF: POST /api/ai + Authorization: Bearer ID-токен Cognito
    CF->>AG: проксирует /api/* (без кэша)
    AG->>AG: throttling (20 rps, burst 40)
    AG->>AG: JWT-authorizer: подпись, issuer, audience, срок токена
    alt токена нет или он неверный
        AG-->>U: 401 Unauthorized
    end
    AG->>L: событие payload v2.0
    L->>L: проверка длины (3–500 символов)
    L->>SSM: GetParameter (раз в 5 минут, далее кэш)
    SSM-->>L: ключ Gemini
    L->>DB: UpdateItem usage (лимит на пользователя в час и на сервис в сутки)
    alt лимит превышен
        L-->>U: 429 Too Many Requests
    end
    L->>DB: Scan listings
    DB-->>L: объявления
    L->>G: generateContent (system prompt, каталог, вопрос в блоке user_query, JSON-схема)
    G-->>L: {"answer", "listing_ids", "filters", "off_topic"}
    L->>L: отбросить несуществующие id и лишние фильтры
    L->>CW: метрики AiRequests, AiLatencyMs (EMF)
    L-->>AG: 200 JSON
    AG-->>CF: ответ
    CF-->>U: ответ + карточки объявлений
```

## 5. Структура репозитория

```
backend/            код Lambda: app.py (API, фильтры), ai.py (Gemini), i18n.py (тексты на 3 языках), prompts/system_prompt.txt
frontend/           статический сайт: index.html, style.css, app.js, i18n.js (тексты на 3 языках)
data/               демо-данные: listings.json (42), roommates.json (12)
terraform/
  bootstrap/        S3-бакет для state (запускается 1 раз)
  modules/          database, backend, frontend, auth, monitoring
  envs/dev, prod/   корневые конфигурации окружений, у каждого свой state
tests/              pytest + moto, 32 тест-кейса
loadtest/           замер p50/p95 (latency.py), результаты в loadtest/results/
eval/               25 запросов для оценки ИИ, run_eval.py, score.py
scripts/            local_server.py — запуск всего сайта локально без AWS
docs/               архитектура, безопасность, требования
.github/workflows/  CI
```

## 6. Модули Terraform: входы и выходы

| Модуль | Создаёт | Входы | Выходы |
|---|---|---|---|
| `database` | 4 таблицы DynamoDB, GSI, TTL, демо-записи | `name_prefix`, `seed_dir`, `seed_demo_data`, `enable_pitr`, `deletion_protection` | `table_names`, `table_arns`, `seeded_items` |
| `backend` | Lambda, IAM-роль и политика, API Gateway (API, интеграция, маршрут, stage), SSM-параметр, 2 лог-группы | `name_prefix`, `environment`, `source_dir`, `table_names`, `table_arns`, `gemini_model`, `ai_daily_limit`, `ai_ip_hourly_limit`, `write_ip_hourly_limit`, `throttle_rate`, `throttle_burst`, `memory_mb`, `timeout_s`, `log_retention_days` | `api_endpoint`, `api_domain`, `api_id`, `function_name`, `lambda_role_arn`, `lambda_log_group`, `gemini_key_parameter` |
| `frontend` | S3-бакет, блокировка публичного доступа, шифрование, файлы сайта, CloudFront + OAC, политика бакета | `name_prefix`, `site_dir`, `api_domain`, `price_class` | `url`, `distribution_id`, `bucket_name` |
| `auth` | Cognito User Pool, домен страницы входа, App Client (code + PKCE), JWT-authorizer, 4 защищённых маршрута, `config.json` для сайта | `name_prefix`, `app_url`, `site_bucket`, `api_id`, `integration_id`, `protected_routes`, `deletion_protection` | `user_pool_id`, `client_id`, `login_url` |
| `monitoring` | SNS + подписка, 5 алертов, дашборд, бюджет | `name_prefix`, `environment`, `alert_email`, `function_name`, `api_id`, `listings_table`, `p95_threshold_ms`, `monthly_budget_usd` | `sns_topic_arn`, `dashboard_url`, `alarm_names` |

Связи: `database.table_names / table_arns → backend`, `backend.api_domain → frontend`, `frontend.url / bucket_name + backend.api_id / integration_id → auth`, `backend.function_name / api_id → monitoring`.

## 7. State и окружения

- State хранится в S3-бакете `patertap-tfstate-*` (создаётся `terraform/bootstrap`): версионирование включено, шифрование SSE-S3, публичный доступ закрыт, блокировка через S3 lockfile (`use_lockfile = true`, Terraform ≥ 1.10).
- Окружения разделены каталогами: `envs/dev` пишет state в `patertap/dev/terraform.tfstate`, `envs/prod` — в `patertap/prod/terraform.tfstate`. У ресурсов разные префиксы имён (`patertap-dev-*`, `patertap-prod-*`), так что окружения не пересекаются.
- В `prod` автоматически включаются резервные копии DynamoDB (PITR) и защита таблиц от удаления.
- State бутстрапа хранится локально у того, кто его запускал, и в git не попадает.

## 8. Модель данных DynamoDB

| Таблица | Ключ | Индексы и TTL | Поля |
|---|---|---|---|
| `listings` | `id` (S) | GSI `city-price-index`: `city` (S) + `price` (N) | title, city, district, type, price, rooms, area_m2, walk_min, university, furnished, pets, internet, utilities_included, available_from, description, created_at; в демо-данных ещё переводы title_kk, title_en, description_kk, description_en |
| `roommates` | `id` (S) | — | name, gender (male/female), languages (список: kk, ru, en), city, budget, sleep, cleanliness, social, smoking, pets, bio, created_at; в демо-данных ещё bio_kk, bio_en |
| `inquiries` | `listing_id` (S) + `created_at` (S) | TTL `expires_at` (90 дней) | name, contact, message |
| `usage` | `pk` (S) | TTL `expires_at` | hits — счётчики лимитов |

Фильтр «город + диапазон цены» выполняется через `Query` по GSI. Остальные фильтры (район, тип, комнаты, площадь, удобства, университет, время пешком, дата заезда, текстовый поиск) применяются в Lambda после выборки. При десятках тысяч объявлений понадобится OpenSearch или дополнительные индексы (см. гл. 11).

## 9. API

| Метод | Путь | Что делает |
|---|---|---|
| GET | `/api/health` | проверка работоспособности |
| GET | `/api/meta` | города, районы, университеты для фильтров |
| GET | `/api/listings` | поиск: `city, district, min_price, max_price, type, rooms_min, rooms_max, area_min, university, max_walk, available_by, furnished, pets, internet, utilities_included, q, sort, limit, offset` |
| GET | `/api/listings/{id}` | одно объявление |
| POST | `/api/listings` | новое объявление |
| GET/POST | `/api/roommates` | анкеты соседей |
|  |  | **POST-маршруты (`listings`, `roommates`, `inquiries`, `ai`) требуют входа через Cognito; все GET открыты** |
| GET | `/api/matches` | рейтинг совместимости: `budget, sleep, cleanliness, social, smoking, pets, city`, `gender` — пол соседа (фильтр), `languages` — мои языки |
| POST | `/api/inquiries` | заявка владельцу |
| GET | `/api/stats` | статистика |
| POST | `/api/ai` | ИИ-помощник |

Язык ответа (тексты ошибок, причины совместимости, демо-объявления) выбирается по заголовку `Accept-Language`: `kk`, `ru` или `en`, по умолчанию `ru`. Тексты API лежат в `backend/i18n.py`, тексты сайта — в `frontend/i18n.js`.
