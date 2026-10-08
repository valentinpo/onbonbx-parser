# 🕷️ OnbonBX Parser

Парсер каталога светодиодного оборудования с сайта **ru.onbonbx.com**.
Автоматически находит товары по числовым ID, извлекает характеристики, скачивает изображения и файлы (инструкции, прошивки).

> **Сайт:** https://ru.onbonbx.com
> **Компания:** Onbon — тот же вендор, что и в [onbon-parser](https://github.com/valentinpo/onbon-parser), но у **onbonbx.club другой домен и структура сайта**.
> Связанный репозиторий: [Onbon-LED-Controllers-Data-Repository](https://github.com/valentinpo/Onbon-LED-Controllers-Data-Repository).

---

## ✨ Возможности

- 🔍 **Поиск товаров по числовым ID** — перебор `https://ru.onbonbx.com/product/{ID}.html`
- 🏷 **Извлечение характеристик** товаров LED-оборудования
- 🖼 **Скачивание изображений** товаров
- 📄 **Скачивание файлов** — инструкции, прошивки
- 📊 **Экспорт** в CSV для систем учёта (1С, МойСклад)

---

## 📁 Структура проекта

```
onbonbx-parser/
├── brute_force_scraper.py      # Поиск товаров по ID (первый шаг)
├── discover_ids.py             # Выявление диапазона числовых ID
├── discover_products.py        # Обнаружение товаров по категориям
├── parse_all_found.py          # Парсинг характеристик + фото
├── fast_download_scanner.py    # Быстрый поиск доступных файлов
├── download_files.py           # Скачивание найденных файлов
├── extract_downloads_from_products.py  # Извлечение ссылок из товаров
├── scan_downloads.py           # Сканирование доступных загрузок
├── find_url_pattern.py         # Поиск закономерностей в URL
├── scrape_catalog.py           # Парсинг каталога
├── match_slugs.py              # Сопоставление моделей (slug)
├── onbonbx_parser.py           # Основной парсер
├── requirements.txt            # Зависимости
└── README.md                   # Документация
```

---

## 🚀 Быстрый старт

### 1. Установка зависимостей

```bash
pip install -r requirements.txt
```

### 2. Поиск товаров

```bash
python brute_force_scraper.py
# Результат: bx_products_brute.csv
```

### 3. Парсинг характеристик

```bash
python parse_all_found.py
# Результат: onbonbx_full_catalog.csv + images_bx/
```

### 4. Скачивание файлов (инструкции, прошивки)

```bash
python fast_download_scanner.py   # поиск доступных файлов
python download_files.py          # скачивание
# Результат: downloads_bx/
```

### 5. Обновление данных

Чтобы обновить каталог — запусти шаги 2–4 заново:

```bash
python brute_force_scraper.py
python parse_all_found.py
python fast_download_scanner.py
python download_files.py
```

---

## 💡 Как был решён ключевой вопрос парсинга

Долго бились над правильным парсингом **ru.onbonbx.com**. Что пробовали:

- ❌ Искали `sitemap.xml` — не нашли.
- ❌ Сканировали категории (`/product/OVP`, `/product/BX-VS`) — многие возвращали 404.
- ❌ Пытались сопоставить список моделей с товарами по заголовкам.

Результат был печальный: все 131 модель «прилипли» к одному товару — ID 39 (ИК пульт ДУ). 😅

**Решение оказалось простым** — сайт использует последовательные числовые ID:

```
https://ru.onbonbx.com/product/{ID}.html
```

Достаточно было перебрать ID от 1 до 500:

```python
for product_id in range(1, 500):
    url = f"https://ru.onbonbx.com/product/{product_id}.html"
    if exists(url):
        parse(url)
```

- ✅ Последняя найденная страница: ID 443
- ✅ Найдено реальных товаров: ~150–200
- ✅ Никаких сложных сопоставлений — только чистые данные с сайта

Итог: иногда проще перебрать все варианты, чем угадывать структуру! 🚀

---

## 📄 Примечания

- Сгенерированные файлы (`*.csv`, `*.log`, `images_bx/`, `downloads_bx/`) **не хранятся в git** — они воспроизводимы скриптами и исключены через `.gitignore`.
- Последним версия: **2.0** (2026-03-29) — поддержка ru.onbonbx.com, брут-форс ID.
- Версия 1.0 (2026-03-28) — парсинг onbon.ru.

---

## 📫 Связанные репозитории

- [onbon-parser](https://github.com/valentinpo/onbon-parser) — парсер сайта **onbon.ru**
- [Onbon-LED-Controllers-Data-Repository](https://github.com/valentinpo/Onbon-LED-Controllers-Data-Repository) — структурированная база данных LED-контроллеров Onbon