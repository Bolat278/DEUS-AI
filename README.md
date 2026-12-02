# DEUS AI — интеллектуальная система видеомониторинга

**DEUS AI** — десктопное приложение для Windows, которое в реальном времени анализирует видео с камеры с помощью нейросети **YOLOv8**, распознаёт людей и подозрительные предметы (телефоны, рюкзаки, бутылки и т. д.), сохраняет события с кадрами и мгновенно рассылает предупреждения в **Telegram** всем, кто подписался через **QR-код**.

> 📊 Презентация проекта: [Google Drive](https://drive.google.com/file/d/1-pEiMS00rZKD0HAtW4a6GNJHJa6NsxjT/view?usp=sharing) · [PDF в репозитории](docs/DEUS-PitchDeck.pdf)

---

## ⬇️ Скачать и запустить (для жюри)

1. Скачайте установщик **[DEUS_AI_Setup_v2.0.8.exe](https://github.com/Bolat278/DEUS-AI/raw/main/release/DEUS_AI_Setup_v2.0.8.exe)** (прямая ссылка на скачивание; файл также лежит в папке `release/` и в разделе *Releases*).
2. Установите Python 3.11+ (если не установлен) и зависимости:
   ```bash
   pip install -r desktop/app/requirements.txt
   ```
3. Запустите установщик — права администратора не нужны.
4. Откройте ярлык **DEUS AI** на рабочем столе. Откроется консоль мониторинга с видеопотоком камеры.

### Запуск из исходников (без установщика)
```bash
git clone https://github.com/Bolat278/DEUS-AI.git
cd DEUS-AI/desktop/app
pip install -r requirements.txt
python run.py
```
Интерфейс также доступен в браузере: <http://127.0.0.1:8000>  
Страница QR-оповещений: <http://127.0.0.1:8000/alerts.html>

---

## ✨ Возможности

| Функция | Описание |
|---|---|
| 🎯 Детекция объектов | YOLOv8n (CPU/GPU), классы: человек, телефон, рюкзак, бутылка, чашка |
| ⚠️ Уровни угрозы | WARNING / CRITICAL с антиспам-задержкой 60 сек и эскалацией |
| 📸 Архив событий | Кадр с рамками объектов, время, уверенность; локальная база SQLite |
| 🧠 Самообучение | Оператор подтверждает/исправляет события — порог уверенности для класса адаптируется (до +15 п.п.) |
| 📱 QR + Telegram | Посетитель сканирует QR → подписывается на бота → получает фото-предупреждения. `/stop` — отписка |
| ☁️ Облачный режим | Подписки и рассылка работают на сервере даже при выключенном ПК; ПК шлёт подписанные события и heartbeat |
| 🗺️ Карта устройства | Геолокация камеры (только с разрешения пользователя, без отправки на сервер) |
| 🔒 Приватность | Токены не хранятся в коде, ключи — в `LocalAppData`, у подписчиков не запрашивается телефон/геолокация |

---

## 🏗️ Архитектура

```
 Камера ──► YOLOv8 детектор ──► FastAPI backend ──► Веб-интерфейс (pywebview)
                                     │
                                     ├──► SQLite (события, отзывы оператора)
                                     │
                                     └──► Cloud relay (HMAC) ──► DEUS Cloud (Cloudflare Workers + D1)
                                                                      │
                                                     QR-сайт ◄────────┴──► Telegram Bot ──► Подписчики
```

## 📁 Структура репозитория

```
DEUS-AI/
├── desktop/              # Десктопное приложение (Python)
│   ├── app/
│   │   ├── backend/      # FastAPI: детектор, камера, БД, Telegram, облачный релей
│   │   ├── frontend/     # Интерфейс мониторинга (HTML/CSS/JS)
│   │   ├── qr-pages/     # Страницы QR-подписки
│   │   ├── models/       # Модель YOLOv8n
│   │   └── run.py        # Точка входа
│   ├── DEUS.iss          # Скрипт сборки установщика (Inno Setup)
│   └── test_alerts.py    # Тесты системы оповещений
├── cloud/                # Облачный сервис оповещений (TypeScript, Next.js/vinext, Cloudflare D1)
├── tools/                # Скрипты подключения Telegram-вебхука
├── docs/                 # Презентация и скриншоты
└── release/              # Готовый установщик .exe
```

## 🛠️ Технологии

- **AI / CV:** Ultralytics YOLOv8, OpenCV, PyTorch
- **Backend:** Python, FastAPI, Uvicorn, SQLite
- **Desktop:** pywebview, Inno Setup
- **Frontend:** HTML5, CSS3, JavaScript (Server-Sent Events)
- **Cloud:** TypeScript, Next.js (vinext), Cloudflare Workers, D1, Drizzle ORM
- **Интеграции:** Telegram Bot API, QR-коды

## 🧪 Тесты
```bash
cd desktop
python -m unittest test_alerts.py
```

## ⚙️ Настройка Telegram
Создайте бота через [@BotFather](https://t.me/BotFather) и введите токен на странице `alerts.html`, либо задайте переменные окружения:
```
DEUS_TELEGRAM_BOT_TOKEN=...
DEUS_TELEGRAM_CHAT_ID=...
```

---

**Версия:** 2.0.8 · **Платформа:** Windows 10/11
