# Змінні оточення з панелі

Панель → Налаштування → **Змінні оточення** (лише системний адміністратор).

Там видно всі змінні конфігу (`backend/shop/config.py`), згруповані за змістом: Telegram і бот,
доступ і безпека, магазин, інтеграції (Нова пошта, SalesDrive), розсилки й журнали, база даних. Нова змінна в конфігу
зʼявляється в панелі сама — у групі «Інше».

## Як це працює

Налаштування сервера лежать на хості: `.env.domains` (бойовий запуск через `deploy/domains.sh`) або
`.env` (стара схема `docker-compose.prod.yml`). У контейнери вони потрапляють через `env_file`.
Контейнер їх не переписує — і не повинен: API не має права керувати власним запуском. Тому
значення, змінені в панелі, зберігаються окремо, у каталозі `/data/env` усередині контейнерів:

| Файл | Що там |
|---|---|
| `/data/env/overrides.json` | значення, змінені в панелі (права `600`) |
| `/data/env/history/` | 10 попередніх версій — для відкату |
| `/data/env/journal.jsonl` | хто, коли й **які ключі** змінив; значень немає |
| `/data/env/restart.json` | запит на перезапуск сервісів |

Де цей каталог фізично:

- **`deploy/domains.sh` (бойовий сервер ACCORD)** — окремий Docker-том `envdata`. API монтує його на
  запис, бот, планувальник і `maintenance` — лише на читання. Контейнери вітрини, панелі й Mini App
  (nginx) цього тому не бачать узагалі: у спільному томі `appdata` секретів немає.
- **`docker-compose.prod.yml` (стара схема)** — `deploy/data/env` на хості.

Пріоритет під час старту процесу: **панель → змінні оточення → `.env` → значення за замовчуванням**.

Зміна набирає сили після перезапуску. Кнопка «Застосувати зараз» просить процеси мʼяко
завершитися (той самий SIGTERM, що й `docker stop`). Docker (`restart: unless-stopped` /
`restart: always`) піднімає їх уже з новими значеннями. Самоперезапуск дозволений лише процесам
зі змінною `ELFAR_SUPERVISED=1` (назва спільна з базовим кодом, як і `ELFAR_DATA_ROOT`). У compose
вона задана для api, bot, scheduler і maintenance. Docker-сокета в API немає й не буде.

## Захист

- Лише роль «системний адміністратор». Адміністратор магазину й менеджер отримують 403 навіть із
  правильним паролем.
- **Кожна дія підтверджується паролем** того, хто її виконує: збереження, відкат, перезапуск.
  Вкрадена сесія без пароля нічого не змінить. Після `LOGIN_MAX_ATTEMPTS` помилок поспіль
  підтвердження блокується на `LOGIN_LOCK_MINUTES`.
- **Секрети не повертаються ніколи** — лише «задано / не задано». `JWT_SECRET`, `WEBHOOK_SECRET`,
  `CRON_SECRET` можна згенерувати на сервері — значення не проходить через браузер узагалі.
- Кожне значення перевіряється окремо (тип, діапазон, формат токена, https-адреси, CIDR, часовий
  пояс, рівень журналу), а потім уся конфігурація — тими самими перевірками, що й під час старту.
  Перенос рядка й керівні символи відхиляються.
- Ревізія файла: якщо його змінили з іншої вкладки, збереження повертає 409, а не перезаписує.
- Перед кожним записом попередня версія йде в історію; запис атомарний (tmp + fsync + rename) під
  блокуванням.
- Журнал безпеки (`security.env.*`) і `journal.jsonl` містять лише назви ключів.
- Зміни з наслідками (`JWT_SECRET`, логін і пароль входу, `BOT_TOKEN`, `TRUSTED_HOSTS`,
  `CORS_ORIGINS`, `PUBLIC_URL`, `WEBHOOK_SECRET`) показують попередження й вимагають окремої
  згоди у вікні підтвердження.

## Що змінюється лише на сервері

`POSTGRES_*`, `DATABASE_URL`, `REDIS_URL`, `REDIS_PASSWORD`, `DATA_ENCRYPTION_KEY`, `SERVERLESS`,
`DOMAIN_ONLY`.
Паролі бази й Redis задаються самим сервісам у compose ще до старту застосунку, а зміна ключа
шифрування робить уже зашифровані дані нечитабельними. Режим трьох доменів (`DOMAIN_ONLY`)
задається розгортанням. Панель показує ці змінні з поясненням, але не дає їх змінити.

У режимі трьох доменів старт перевіряє точні домени, `CORS_ORIGINS`, `TRUSTED_HOSTS` і
`ENABLE_API_DOCS` (`shop/domain_security.py`). Панель проганяє ту саму перевірку до запису, тож
значення, з яким сервіс не стартує, просто не збережеться.

## Аварійний вихід

Якщо з панелі збережено щось, із чим система не стартує.

Бойовий сервер (`deploy/domains.sh`):

```bash
# варіант 1 — тимчасово вимкнути шар панелі
echo 'ENV_OVERRIDES_DISABLED=1' >> .env.domains
bash deploy/domains.sh --docker-edge up -d

# варіант 2 — повернути попередню версію вручну
bash deploy/domains.sh run --rm --no-deps --entrypoint sh api -c 'ls /data/env/history/'
bash deploy/domains.sh run --rm --no-deps --entrypoint sh api \
  -c 'cp /data/env/history/<остання>.json /data/env/overrides.json'
bash deploy/domains.sh --docker-edge restart api maintenance
# бот і планувальник, якщо їхні профілі ввімкнені:
bash deploy/domains.sh --docker-edge --profile bot --profile workers restart bot scheduler
```

Стара схема (`docker-compose.prod.yml`):

```bash
echo 'ENV_OVERRIDES_DISABLED=1' >> .env
cd deploy && docker compose -f docker-compose.prod.yml up -d
# або
cp deploy/data/env/history/<остання>.json deploy/data/env/overrides.json
cd deploy && docker compose -f docker-compose.prod.yml restart api bot scheduler
```

Каталог ENV містить секрети. Том `envdata` і `deploy/data/env` закриті правами `700`, файли в них
мають права `600` (`data-init`, `deploy.sh`). `deploy/data` — у `.gitignore`. Резервуйте цей
каталог разом із `.env.domains`. `deploy/security-check.sh` перевіряє права й `.gitignore`.
