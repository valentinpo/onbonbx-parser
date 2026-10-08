#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Парсит характеристики и скачивает изображения для всех товаров из bx_products_brute.csv
"""

import requests
import csv
import re
import time
from bs4 import BeautifulSoup
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse, unquote
import logging

# ==================== КОНФИГУРАЦИЯ ====================
CONFIG = {
    'base_url': 'https://ru.onbonbx.com',
    'input_file': 'bx_products_brute.csv',  # Результат брут-форса
    'output_csv': 'onbonbx_full_catalog.csv',
    'images_dir': 'images_bx',
    'timeout': 30,
    'delay': 0.8,  # Задержка между запросами
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    }
}

# ==================== ЛОГИРОВАНИЕ ====================
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('onbonbx_parser.log', encoding='utf-8', mode='w'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ==================== ФУНКЦИИ ====================

def load_products(filepath: str) -> list[dict]:
    """Загружает список товаров из CSV"""
    products = []
    with open(filepath, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get('id') and row.get('url'):
                products.append(row)
    logger.info(f'📦 Загружено {len(products)} товаров')
    return products


def fetch_page(url: str) -> str | None:
    """Скачивает HTML страницы"""
    try:
        resp = requests.get(url, headers=CONFIG['headers'], timeout=CONFIG['timeout'], allow_redirects=True)
        if resp.status_code != 200:
            return None
        for enc in ['utf-8-sig', 'utf-8', 'cp1251']:
            try:
                return resp.content.decode(enc)
            except:
                continue
        return resp.text
    except Exception as e:
        logger.debug(f'⚠️ {url}: {e}')
        return None


def parse_value_unit(raw: str) -> dict:
    """Разбирает значение на части"""
    result = {'value': raw.strip(), 'unit': '', 'notes': ''}
    
    # Выделяем примечания в скобках
    notes_match = re.search(r'\(([^)]+)\)\s*$', raw)
    if notes_match:
        result['notes'] = notes_match.group(1).strip()
        result['value'] = raw[:notes_match.start()].strip()
    
    # Паттерны для единиц измерения
    for pattern, unit in [
        (r'([\d.,]+)\s*(Вт|W)', 'W'), (r'([\d.,]+)\s*(кг|kg)', 'kg'),
        (r'([\d.,]+)\s*(мм|mm)', 'mm'), (r'([\d.,]+)\s*(°C|℃)', '°C'),
        (r'([\d.,]+)\s*(%)', '%'), (r'([\d.,]+)\s*(V|В)', 'V'),
        (r'([\d.,]+)\s*(Hz)', 'Hz'), (r'([\d.,]+)\s*(пикс?|px)', 'px'),
    ]:
        if re.search(pattern, result['value'], re.I):
            result['unit'] = unit
            break
    return result


def parse_specifications(html: str) -> list[dict]:
    """Извлекает характеристики — гибкий поиск в разных форматах"""
    specs = []
    seen = set()
    soup = BeautifulSoup(html, 'html.parser')
    
    # === Способ 1: Таблицы ===
    for table in soup.find_all('table'):
        for row in table.find_all('tr'):
            cells = row.find_all(['td', 'th'])
            if len(cells) < 2:
                continue
            param = cells[0].get_text(strip=True)
            value = cells[1].get_text(strip=True)
            
            if not param or not value:
                continue
            if param.lower() in ['параметр', 'наименование', 'характеристика', 'параметры', '']:
                continue
            
            parsed = parse_value_unit(value)
            signature = (param.lower(), parsed['value'].lower(), parsed['unit'].lower())
            
            if signature not in seen:
                seen.add(signature)
                specs.append({
                    'parameter': param,
                    'value': parsed['value'],
                    'unit': parsed['unit'],
                    'notes': parsed['notes']
                })
    
    # === Способ 2: Списки dl/dt/dd ===
    if len(specs) < 3:
        for dl in soup.find_all('dl'):
            for dt, dd in zip(dl.find_all('dt'), dl.find_all('dd')):
                param = dt.get_text(strip=True)
                value = dd.get_text(strip=True)
                if param and value:
                    parsed = parse_value_unit(value)
                    signature = (param.lower(), parsed['value'].lower())
                    if signature not in seen:
                        seen.add(signature)
                        specs.append({
                            'parameter': param,
                            'value': parsed['value'],
                            'unit': parsed['unit'],
                            'notes': parsed['notes']
                        })
    
    # === Способ 3: Блоки с классами spec/param ===
    if len(specs) < 3:
        spec_blocks = soup.find_all(class_=re.compile(r'spec|param|detail|attribute|property|feature|tech', re.I))
        for block in spec_blocks:
            # Вариант А: элементы с разделителем :
            for item in block.find_all(['p', 'div', 'li']):
                text = item.get_text(strip=True)
                if ':' in text and 5 < len(text) < 250:
                    parts = text.split(':', 1)
                    param, value = parts[0].strip(), parts[1].strip()
                    if param and value and len(param) < 60:
                        if param.lower() not in ['описание', 'характеристики', 'параметры', 'product', 'details']:
                            parsed = parse_value_unit(value)
                            signature = (param.lower(), parsed['value'].lower())
                            if signature not in seen:
                                seen.add(signature)
                                specs.append({
                                    'parameter': param,
                                    'value': parsed['value'],
                                    'unit': parsed['unit'],
                                    'notes': parsed['notes']
                                })
    
    return specs


def download_images(html: str, base_url: str, product_id: str, images_dir: Path) -> list[str]:
    """Скачивает изображения с оригинальными именами"""
    soup = BeautifulSoup(html, 'html.parser')
    downloaded = []
    images_dir.mkdir(exist_ok=True)
    
    for img in soup.find_all('img'):
        src = img.get('src') or img.get('data-src') or img.get('data-original')
        if not src:
            continue
        
        # Пропускаем иконки, логотипы, заглушки
        src_lower = src.lower()
        if any(x in src_lower for x in ['icon', 'logo', 'spacer', 'pixel', 'blank', '.gif']):
            continue
        
        # Делаем абсолютный URL
        if src.startswith('//'):
            img_url = 'https:' + src
        elif src.startswith('/'):
            img_url = base_url + src
        else:
            img_url = src
        
        # Проверяем расширение
        if not img_url.lower().endswith(('.jpg', '.jpeg', '.png', '.gif', '.webp')):
            continue
        
        # Оригинальное имя файла
        parsed = urlparse(img_url)
        filename = Path(unquote(parsed.path)).name
        
        # Если нет имени — генерируем
        if not filename or '.' not in filename:
            filename = f'img_{product_id}_{len(downloaded)+1}.jpg'
        
        filepath = images_dir / filename
        
        # Если уже скачан — пропускаем
        if filepath.exists():
            if filename not in downloaded:
                downloaded.append(filename)
            continue
        
        try:
            resp = requests.get(img_url, headers=CONFIG['headers'], timeout=CONFIG['timeout'], stream=True)
            if resp.status_code == 200 and 'image' in resp.headers.get('content-type', ''):
                with open(filepath, 'wb') as f:
                    for chunk in resp.iter_content(chunk_size=8192):
                        f.write(chunk)
                downloaded.append(filename)
                logger.debug(f'  📸 {filename}')
        except Exception as e:
            logger.debug(f'  ⚠️ Ошибка {filename}: {e}')
    
    return downloaded


def detect_category(title: str) -> str:
    """Определяет категорию по заголовку"""
    title_up = title.upper()
    categories = [
        ('OVP', 'Видеопроцессоры'),
        ('SENDING', 'Передающие карты'),
        ('RECEIVING', 'Приёмные карты'),
        ('CONTROLLER', 'Контроллеры'),
        ('HUB', 'HUB и адаптеры'),
        ('SENSOR', 'Датчики'),
        ('WIFI', 'Сетевые модули'),
        ('RF', 'Сетевые модули'),
        ('GPRS', 'Сетевые модули'),
        ('POWER', 'Питание'),
        ('CABLE', 'Кабели'),
        ('REMOTE', 'Пульты'),
        ('ADAPTER', 'Адаптеры'),
    ]
    for key, name in categories:
        if key in title_up:
            return name
    return 'Прочее'


def export_csv(products: list[dict], filepath: str):
    """Экспортирует все данные в CSV"""
    if not products:
        return
    
    fieldnames = [
        'product_id', 'title', 'category', 'parameter', 'value', 
        'unit', 'notes', 'url', 'images', 'updated'
    ]
    
    rows = []
    for prod in products:
        images_str = ';'.join(prod.get('images', []))
        for spec in prod['specs']:
            rows.append({
                'product_id': prod['product_id'],
                'title': prod['title'],
                'category': prod['category'],
                'parameter': spec['parameter'],
                'value': spec['value'],
                'unit': spec['unit'],
                'notes': spec['notes'],
                'url': prod['url'],
                'images': images_str,
                'updated': prod['updated']
            })
    
    # Сортировка для удобства
    rows.sort(key=lambda x: (x['category'], x['product_id'], x['parameter']))
    
    with open(filepath, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    
    logger.info(f'💾 Экспортировано {len(rows)} строк в {filepath}')


def main():
    logger.info('🚀 Запуск полного парсера ru.onbonbx.com')
    
    # Загружаем список товаров
    products_list = load_products(CONFIG['input_file'])
    if not products_list:
        logger.error('❌ Нет товаров для парсинга')
        return
    
    images_dir = Path(CONFIG['images_dir'])
    parsed_products = []
    success = 0
    failed = 0
    
    for i, item in enumerate(products_list, 1):
        pid = item['id']
        title = item['title']
        url = item['url']
        
        logger.info(f'[{i}/{len(products_list)}] ID {pid} | {title[:40]}')
        
        # Скачиваем страницу
        html = fetch_page(url)
        if not html:
            logger.warning(f'⚠️ Не загружен: {pid}')
            failed += 1
            continue
        
        # Парсим характеристики
        specs = parse_specifications(html)
        if not specs:
            logger.debug(f'⚠️ Нет характеристик: {pid}')
        
        # Скачиваем изображения
        images = download_images(html, CONFIG['base_url'], pid, images_dir)
        
        # Сохраняем результат
        parsed_products.append({
            'product_id': pid,
            'title': title,
            'category': detect_category(title),
            'specs': specs,
            'images': images,
            'url': url,
            'updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        })
        success += 1
        
        # Задержка чтобы не блокировали
        if i < len(products_list):
            time.sleep(CONFIG['delay'])
    
    # Экспорт
    if parsed_products:
        export_csv(parsed_products, CONFIG['output_csv'])
        
        # Сводка
        print('\n' + '=' * 70)
        print('📊 СВОДКА ПО КАТЕГОРИЯМ')
        print('=' * 70)
        
        from collections import defaultdict
        by_cat = defaultdict(int)
        total_specs = 0
        total_images = 0
        
        for p in parsed_products:
            by_cat[p['category']] += 1
            total_specs += len(p['specs'])
            total_images += len(p['images'])
        
        for cat, cnt in sorted(by_cat.items(), key=lambda x: -x[1]):
            print(f'📁 {cat}: {cnt} товаров')
        
        print(f'\n🎯 ВСЕГО:')
        print(f'   • Товаров: {len(parsed_products)}')
        print(f'   • Параметров: {total_specs}')
        print(f'   • Изображений: {total_images}')
        print(f'   • Папка с фото: {images_dir}/')
        print(f'   • CSV: {CONFIG["output_csv"]}')
        print('=' * 70)
    
    print(f'\n✅ Готово: {success} успешно, {failed} с ошибками')


if __name__ == '__main__':
    main()