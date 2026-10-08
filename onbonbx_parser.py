#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Парсер характеристик с ru.onbonbx.com по числовому ID
"""

import requests
import csv
import re
import time
from bs4 import BeautifulSoup
from datetime import datetime
from pathlib import Path
import logging
from collections import defaultdict

# ==================== КОНФИГУРАЦИЯ ====================
CONFIG = {
    'base_url': 'https://ru.onbonbx.com',
    'mapping_file': 'id_mapping.csv',
    'output_csv': 'onbonbx_catalog.csv',
    'images_dir': 'images_bx',
    'timeout': 30,
    'delay': 1.0,
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    }
}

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

def load_mapping(filepath: str) -> list[dict]:
    with open(filepath, 'r', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def fetch_page(url: str) -> str | None:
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
    except:
        return None

def parse_value_unit(raw: str) -> dict:
    result = {'value': raw.strip(), 'unit': '', 'notes': ''}
    notes_match = re.search(r'\(([^)]+)\)\s*$', raw)
    if notes_match:
        result['notes'] = notes_match.group(1).strip()
        result['value'] = raw[:notes_match.start()].strip()
    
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

def extract_images(html: str, base_url: str, slug: str, images_dir: Path) -> list[str]:
    """Скачивает изображения с оригинальными именами"""
    from urllib.parse import urljoin, urlparse, unquote
    
    soup = BeautifulSoup(html, 'html.parser')
    downloaded = []
    images_dir.mkdir(exist_ok=True)
    
    for img in soup.find_all('img'):
        src = img.get('src') or img.get('data-src')
        if not src or 'icon' in src.lower() or 'logo' in src.lower():
            continue
        
        img_url = urljoin(base_url, src)
        if not img_url.lower().endswith(('.jpg', '.jpeg', '.png', '.gif', '.webp')):
            continue
        
        # Оригинальное имя файла
        filename = Path(unquote(urlparse(img_url).path)).name
        if not filename or '.' not in filename:
            filename = f'{slug}_{len(downloaded)+1}.jpg'
        
        filepath = images_dir / filename
        if filepath.exists():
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
        except:
            pass
    
    return downloaded

def parse_product(html: str, slug: str) -> list[dict]:
    """Извлекает характеристики — гибкий поиск"""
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
            if not param or not value or param.lower() in ['параметр', 'наименование', 'характеристика', 'параметры']:
                continue
            parsed = parse_value_unit(value)
            sig = (param.lower(), parsed['value'].lower(), parsed['unit'].lower())
            if sig not in seen:
                seen.add(sig)
                specs.append({'parameter': param, 'value': parsed['value'], 'unit': parsed['unit'], 'notes': parsed['notes']})
    
    # === Способ 2: Списки ===
    if len(specs) < 3:
        for dl in soup.find_all('dl'):
            for dt, dd in zip(dl.find_all('dt'), dl.find_all('dd')):
                param = dt.get_text(strip=True)
                value = dd.get_text(strip=True)
                if param and value:
                    parsed = parse_value_unit(value)
                    sig = (param.lower(), parsed['value'].lower())
                    if sig not in seen:
                        seen.add(sig)
                        specs.append({'parameter': param, 'value': parsed['value'], 'unit': parsed['unit'], 'notes': parsed['notes']})
    
    # === Способ 3: Блоки с классами ===
    if len(specs) < 3:
        for block in soup.find_all(class_=re.compile(r'spec|param|detail|attribute|property|feature', re.I)):
            for item in block.find_all(['p', 'div', 'li']):
                text = item.get_text(strip=True)
                if ':' in text and 5 < len(text) < 200:
                    parts = text.split(':', 1)
                    param, value = parts[0].strip(), parts[1].strip()
                    if param and value and len(param) < 50:
                        parsed = parse_value_unit(value)
                        sig = (param.lower(), parsed['value'].lower())
                        if sig not in seen:
                            seen.add(sig)
                            specs.append({'parameter': param, 'value': parsed['value'], 'unit': parsed['unit'], 'notes': parsed['notes']})
    
    return specs

def detect_category(title: str) -> str:
    title_up = title.upper()
    cats = [
        ('OVP', 'Видеопроцессоры'), ('SENDING', 'Передающие карты'),
        ('RECEIVING', 'Приёмные карты'), ('CONTROLLER', 'Контроллеры'),
        ('HUB', 'HUB и адаптеры'), ('SENSOR', 'Датчики'),
        ('WIFI', 'Сетевые модули'), ('RF', 'Сетевые модули'),
        ('POWER', 'Питание'), ('CABLE', 'Кабели'),
    ]
    for key, name in cats:
        if key in title_up:
            return name
    return 'Прочее'

def export_csv(products: list[dict], filepath: str):
    if not products:
        return
    fieldnames = ['sku', 'slug', 'product_id', 'model', 'category', 'parameter', 'value', 'unit', 'notes', 'url', 'images', 'updated']
    rows = []
    for prod in products:
        images_str = ';'.join(prod.get('images', []))
        for spec in prod['specs']:
            rows.append({
                'sku': f"{prod['category'][:3].upper()}-{prod['slug'].upper().replace('-', '_')[:10]}-{hash(spec['parameter']) % 1000:03d}",
                'slug': prod['slug'], 'product_id': prod['product_id'],
                'model': prod['slug'].upper().replace('-', ' '),
                'category': prod['category'], 'parameter': spec['parameter'],
                'value': spec['value'], 'unit': spec['unit'],
                'notes': spec['notes'], 'url': prod['url'],
                'images': images_str, 'updated': prod['updated']
            })
    rows.sort(key=lambda x: (x['category'], x['slug'], x['parameter']))
    with open(filepath, 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    logger.info(f'💾 Экспортировано {len(rows)} строк в {filepath}')

def main():
    logger.info('🚀 Запуск парсера ru.onbonbx.com')
    
    mapping = load_mapping(CONFIG['mapping_file'])
    if not mapping:
        logger.error('❌ Нет маппинга. Запустите scrape_catalog.py и match_slugs.py')
        return
    
    images_dir = Path(CONFIG['images_dir'])
    products = []
    
    for i, item in enumerate(mapping, 1):
        slug, pid, title, url = item['slug'], item['product_id'], item['title'], item['url']
        logger.info(f'[{i}/{len(mapping)}] {slug} (ID {pid})')
        
        html = fetch_page(url)
        if not html:
            logger.warning(f'⚠️ Не загружен: {slug}')
            continue
        
        specs = parse_product(html, slug)
        if not specs:
            logger.debug(f'⚠️ Нет характеристик: {slug}')
            continue
        
        images = extract_images(html, CONFIG['base_url'], slug, images_dir)
        
        products.append({
            'slug': slug, 'product_id': pid, 'url': url,
            'title': title, 'category': detect_category(title),
            'specs': specs, 'images': images,
            'updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        })
        
        if i < len(mapping):
            time.sleep(CONFIG['delay'])
    
    if products:
        export_csv(products, CONFIG['output_csv'])
        print(f'\n✅ Готово: {len(products)} продуктов, {sum(p["spec_count"] for p in products)} параметров')
    else:
        print('\n❌ Не удалось спарсить ни один товар')

if __name__ == '__main__':
    main()