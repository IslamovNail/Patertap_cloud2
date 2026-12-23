# PaterTap — жильё и соседи для студентов (Cloud + AI)

Серверлесс-приложение на AWS: каталог студенческого жилья с расширенными фильтрами, подбор соседей по совместимости, полу и языкам, интерфейс на казахском, русском и английском, заявки владельцам и ИИ-помощник на Gemini, который подбирает варианты только из каталога.

**Приложение:** https://d343z5inifevb2.cloudfront.net · **Версия:** 1.1.0

| Слой | Технология |
|---|---|
| Фронтенд | HTML/CSS/JS → Amazon S3 (приватный) + CloudFront (HTTPS) |
| API | Amazon API Gateway HTTP API → AWS Lambda (Python 3.12) |
| База | Amazon DynamoDB: 4 таблицы, GSI `city-price-index`, TTL |
| Авторизация | Amazon Cognito (страница входа AWS, code + PKCE), JWT-authorizer в API Gateway |
| ИИ | Google Gemini API (`gemini-3.5-flash-lite`), ключ в SSM Parameter Store |
| Мониторинг | CloudWatch Logs, метрики, 5 алертов, дашборд; SNS e-mail; AWS Budgets |
| IaC | Terraform ≥ 1.10: 5 модулей, окружения dev/prod, state в S3 |
| CI | GitHub Actions: pytest, terraform fmt/validate, gitleaks |

Подробнее: [архитектура и диаграммы](docs/architecture.md) · [безопасность](docs/security.md) · [требования](docs/requirements.md) · [оценка ИИ](eval/README.md)

---

## 1. Запуск локально (без AWS, 1 минута)

```bash
pip install -r requirements-dev.txt
python scripts/local_server.py          # открыть http://127.0.0.1:8000
```
DynamoDB эмулируется в памяти (moto). Чтобы проверить ИИ локально, задайте переменную окружения `GEMINI_API_KEY` перед запуском.

Тесты:
```bash
pytest -v                                # 32 тест-кейса (TC-01…TC-32)
```

## 2. Развёртывание с пустого аккаунта AWS до работающего URL

**Нужно:** аккаунт AWS, [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html), [Terraform ≥ 1.10](https://developer.hashicorp.com/terraform/install), Python 3.12, git, ключ Gemini из [Google AI Studio](https://aistudio.google.com/apikey).

**Шаг 1. Пользователь для Terraform.** В консоли AWS: IAM → Users → Create user (например, `terraform-admin`) → Attach policies directly → `AdministratorAccess`. Затем в Security credentials → Create access key (тип «CLI»). Работайте под этим пользователем, а не под root.
```bash
aws configure            # ключи этого пользователя, region: eu-central-1, output: json
aws sts get-caller-identity
```
Если бюджет на шаге 4 не создаётся (AccessDenied), войдите под root → Account → «IAM user and role access to Billing information» → Activate.

**Шаг 2. Бакет для state (один раз на аккаунт).**
```bash
cd terraform/bootstrap
terraform init
terraform apply                         # yes; запомните output state_bucket
```

**Шаг 3. Настройки окружения dev.**
```bash
cd ../envs/dev
cp terraform.tfvars.example terraform.tfvars     # впишите свой alert_email
terraform init -backend-config="bucket=<state_bucket из шага 2>"
```

**Шаг 4. Создание инфраструктуры** (5–15 минут, дольше всего создаётся CloudFront).
```bash
terraform plan -out=tfplan
terraform show -no-color tfplan > ../../../docs/terraform-plan-dev.txt   # для приложения к отчёту
terraform apply tfplan
```
В конце будут выведены `app_url`, `dashboard_url` и `set_gemini_key_command`.

**Шаг 5. Ключ Gemini** (в git и state он не попадает):
```bash
aws ssm put-parameter --name /patertap-dev/gemini-api-key --type SecureString --overwrite --value "ВАШ_КЛЮЧ"
```

**Шаг 6.** Подтвердите письмо «AWS Notification – Subscription Confirmation», иначе алерты не будут приходить.

**Шаг 6а. Авторизация** настраивается сама при `terraform apply`. На сайте нажмите **«Войти / Регистрация»** → Sign up → e-mail и пароль (от 8 символов, с цифрой) → код из письма. Смотреть каталог можно без входа. Публиковать объявления, отправлять заявки и спрашивать ИИ — только после входа. Список пользователей: консоль AWS → Amazon Cognito → User pools → `patertap-dev-users`.

**Шаг 7. Проверка.**
```bash
curl https://<app_url>/api/health
```
Откройте `app_url` в браузере и задайте вопрос на вкладке «ИИ-помощник».

**Обновление.** После изменения кода в `backend/` или `frontend/` достаточно снова выполнить `terraform apply`: zip Lambda и файлы сайта пересобираются сами, сайт обновится примерно через минуту (кэш CloudFront 60 с).

**Окружение prod** поднимается так же из `terraform/envs/prod`. У него свой state (`patertap/prod/...`), свои имена ресурсов (`patertap-prod-*`), включены резервные копии и защита таблиц.

**Удаление.** `terraform destroy` в `envs/dev`. Бакет state удаляется отдельно в `bootstrap`, после очистки его версий.

## 3. Замеры для отчёта (глава 8)

```bash
# каталог: 200 запросов, 10 параллельных клиентов
python loadtest/latency.py --url https://<app_url> --scenario catalog -n 200 -c 10
# ИИ: 50 запросов последовательно, пауза 7 с (лимит Gemini free tier)
python loadtest/latency.py --url https://<app_url> --scenario ai -n 50 -c 1 --delay 7
# качество ответов: 25 запросов, потом два проверяющих ставят баллы 0/1/2
python eval/run_eval.py --url https://<app_url>
python eval/score.py
```
Результаты сохраняются в `loadtest/results/` и `eval/`. Закоммитьте их: это доказательство цифр в отчёте. Учтите, что каждый запуск ИИ-замера расходует квоту Gemini и дневной лимит сервиса (300 вопросов).

## 4. Мониторинг

- **Дашборд CloudWatch** (`dashboard_url`): вызовы, ошибки и p50/p95 Lambda; запросы, 4xx и 5xx API Gateway; запросы, ошибки и задержка ИИ; потребление DynamoDB.
- **Алерты → e-mail через SNS:**

| Алерт | Условие |
|---|---|
| `lambda-errors` | ≥ 1 необработанной ошибки за 5 мин |
| `lambda-p95-duration` | p95 > 8000 мс в 2 из 3 пятиминуток |
| `lambda-throttles` | ≥ 1 троттлинга |
| `api-5xx` | ≥ 5 ответов 5xx за 5 мин |
| `ai-errors` | ≥ 3 ошибок Gemini за 5 мин |

- **Бюджет:** 5 USD в месяц, письмо при 50 % фактических расходов и при прогнозе 100 %.
- **Логи:** `/aws/lambda/patertap-dev-api` (каждый запрос пишется JSON-строкой `type=access`), `/aws/apigateway/patertap-dev-http-api`. Запрос для CloudWatch Logs Insights:
```
fields @timestamp, path, status, ms | filter type = "access" | stats pct(ms, 50), pct(ms, 95), count() by path
```

## 5. Типовые проблемы

| Симптом | Причина | Решение |
|---|---|---|
| Сразу после `apply` сайт отдаёт ошибку или `AccessDenied` | CloudFront ещё разворачивается | подождать 5–15 минут, обновить страницу |
| ИИ отвечает «ИИ не настроен» (503) | ключ Gemini не записан в SSM | выполнить команду `set_gemini_key_command` (шаг 5) |
| ИИ отвечает «Ошибка Gemini (400/403/404)» | неверный ключ, имя модели или `thinkingBudget` не поддерживается моделью | проверить ключ в AI Studio; задать другой `gemini_model`; для моделей без отключаемого мышления задать `gemini_thinking_budget = ""` в модуле backend |
| ИИ отвечает 429 | исчерпан лимит Gemini free tier (запросы в минуту/сутки) или наш лимит на IP | подождать минуту; при замерах ставить `--delay 7`; изменить `ai_ip_hourly_limit` / `ai_daily_limit` |
| `terraform init`: `S3 bucket does not exist` / `NoSuchBucket` | не передан или опечатан `-backend-config="bucket=..."`, либо регион бакета не `eu-central-1` | повторить `init` с правильным именем из `bootstrap` (`terraform output` там) |
| `Error acquiring the state lock` | другой участник сейчас выполняет `apply`, или прошлый запуск прервался | дождаться; если запуск точно умер — `terraform force-unlock <LOCK_ID>` |
| `AccessDenied` при создании `aws_budgets_budget` | IAM-пользователям закрыт доступ к Billing | включить доступ под root (шаг 1) или временно задать `monthly_budget_usd = 0` |
| Не приходят письма об алертах | подписка SNS не подтверждена | найти письмо от AWS Notifications (проверить «Спам»), нажать Confirm |
| Изменения сайта не видны | кэш CloudFront и браузера (60 с) | подождать минуту, обновить страницу с Ctrl+F5 |
| После «Войти» ошибка `redirect_mismatch` | адрес сайта не совпадает с callback URL в Cognito | открывать сайт именно по `app_url` (https://dxxxx.cloudfront.net), а не по другому адресу; после смены домена сделать `terraform apply` |
| «Войдите в аккаунт…» (401), хотя вход был | ID-токен живёт 60 минут | нажать «Войти» ещё раз |
| Не приходит письмо с кодом при регистрации | встроенная почта Cognito медленная и с лимитом писем в день | проверить «Спам», подождать; для учебного проекта лимита хватает |
| Фильтр по городу ничего не находит | город указан не так, как в базе (`Almaty`, `Astana`) | выбирать город из списка; список приходит из `/api/meta` |

## 6. Структура репозитория

См. [docs/architecture.md, раздел 5](docs/architecture.md#5-структура-репозитория).

## 7. Ограничения

- Объявления и анкеты — демонстрационные данные, не реальные предложения.
- Вход есть, но личного кабинета нет: пользователь не может отредактировать или удалить своё объявление (поле `owner_sub` для этого уже сохраняется).
- Встроенная почта Cognito отправляет ограниченное число писем в день. Для реальной нагрузки нужен Amazon SES.
- Фильтры кроме «город + цена» применяются в Lambda после выборки. Это быстро на сотнях записей, но для десятков тысяч объявлений нужен OpenSearch или дополнительные GSI.
- Качество ИИ зависит от внешнего Gemini API и его бесплатных лимитов.
