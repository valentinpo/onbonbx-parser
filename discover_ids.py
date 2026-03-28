#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сканирует категории ru.onbonbx.com и находит числовые ID товаров
Создаёт маппинг: slug → product_id
"""

import requests
from bs4 import BeautifulSoup
import re
import logging
import time
from urllib.parse import urljoin
from pathlib import Path
import csv

# ==================== КОНФИГУРАЦИЯ ====================
CONFIG = {
    'base_url': 'https://ru.onbonbx.com',
    'slugs_file': 'onbonbx_slugs.txt',
    'mapping_file': 'id_mapping.csv',
    'timeout': 30,
    'delay': 1.0,
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    }
}

# Категории на сайте (на основе структуры)
CATEGORIES = [
    '/product/OVP',           # Видеопроцессоры
    '/product/BX-VS',         # Передающие карты
    '/product/BX-V',          # Приёмные карты
    '/product/BX-5',          # Контроллеры BX-5x
    '/product/BX-6',          # Контроллеры BX-6x
    '/product/BX-YQ',         # Контроллеры YQ
    '/product/HUB',           # HUB и адаптеры
    '/product/SENSOR',        # Датчики
    '/product/NETWORK',       # Сетевые модули
    '/product/ACCESSORY',     # Аксессуары
]

# Маппинг префиксов → категории на сайте
PREFIX_TO_CATEGORY = {
    'ovp-': '/product/OVP',
    'sdi-modul': '/product/OVP',
    'bx-vs': '/product/BX-VS',
    'bx-vse': '/product/BX-VS',
    'bx-vh': '/product/BX-VS',
    'bx-vhe': '/product/BX-VS',
    'x-u': '/product/BX-VS',
    'x-w': '/product/BX-VS',
    'bx-v-receiving': '/product/BX-V',
    'bx-v75': '/product/BX-V',
    'bx-vmf': '/product/BX-V',
    'bx-6q': '/product/BX-V',
    'bx-5q': '/product/BX-V',
    'bx-5ql': '/product/BX-V',
    'bx-mfyq': '/product/BX-V',
    'bx-5m': '/product/BX-5',
    'bx-5u': '/product/BX-5',
    'bx-5e': '/product/BX-5',
    'bx-5a': '/product/BX-5',
    'bx-5k': '/product/BX-5',
    'bx-6m': '/product/BX-6',
    'bx-6u': '/product/BX-6',
    'bx-6e': '/product/BX-6',
    'bx-6w': '/product/BX-6',
    'bx-yq': '/product/BX-YQ',
    'bx-y0': '/product/BX-YQ',
    'bx-y2': '/product/BX-YQ',
    'bx-y3': '/product/BX-YQ',
    'hub': '/product/HUB',
    'usbrs232': '/product/HUB',
    '50pin-row': '/product/HUB',
    'temperatur': '/product/SENSOR',
    'brightness': '/product/SENSOR',
    'infrared-remote': '/product/SENSOR',
    'bx-wifi': '/product/NETWORK',
    'bx-rf': '/product/NETWORK',
    'bx-3gprs': '/product/NETWORK',
    'bx-3gw': '/product/NETWORK',
    '5v2a-power': '/product/ACCESSORY',
    'usb-extension': '/product/ACCESSORY',
    '676': '/product/BX-5',
    'bx-dc': '/product/ACCESSORY',
}

# ==================== ЛОГИРОВАНИЕ ====================
logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

# ==================== ФУНКЦИИ ====================

def fetch_page(url: str) -> str | None:
    try:
        resp = requests.get(url, headers=CONFIG['headers'], timeout=CONFIG['timeout'], allow_redirects=True)
        resp.raise_for_status()
        for enc in ['utf-8-sig', 'utf-8', 'cp1251']:
            try:
                return resp.content.decode(enc)
            except:
                continue
        return resp.text
    except Exception as e:
        logger.debug(f'⚠️ {url}: {e}')
        return None


def extract_product_ids(html: str, base_url: str) -> list[dict]:
    """Извлекает ID и названия товаров со страницы категории"""
    soup = BeautifulSoup(html, 'html.parser')
    products = []
    
    # Ищем карточки товаров
    for link in soup.find_all('a', href=True):
        href = link['href']
        
        # Ищем ссылки вида /product/123.html
        match = re.search(r'/product/(\d+)\.html', href)
        if match:
            product_id = match.group(1)
            title = link.get_text(strip=True)
            
            # Извлекаем модель из заголовка (например, "OVP-M1" из "Видеопроцессор OVP-M1")
            model_match = re.search(r'([A-Z0-9\-]+)', title)
            model_hint = model_match.group(1) if model_match else ''
            
            products.append({
                'id': product_id,
                'title': title,
                'url': urljoin(base_url, href),
                'model_hint': model_hint.upper()
            })
    
    return products


def load_slugs(filepath: str) -> list[str]:
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return [line.strip() for line in f if line.strip() and not line.startswith('#')]
    except FileNotFoundError:
        return []


def match_slug_to_product(slug: str, products: list[dict]) -> str | None:
    """Сопоставляет slug из списка с найденным товаром по ID"""
    slug_upper = slug.upper().replace('-', '')
    
    for prod in products:
        hint = prod['model_hint'].replace('-', '')
        title = prod['title'].upper().replace('-', '').replace(' ', '')
        
        # Проверяем совпадение по модели
        if slug_upper in hint or slug_upper in title:
            return prod['id']
    
    return None


def main():
    logger.info('🔍 Поиск ID товаров на ru.onbonbx.com')
    
    # Загружаем список slug
    slugs = load_slugs(CONFIG['slugs_file'])
    if not slugs:
        logger.error('❌ Нет списка моделей')
        return
    
    logger.info(f'📦 Моделей для поиска: {len(slugs)}')
    
    # Маппинг: slug → product_id
    id_mapping = {}
    all_products = {}  # id → info
    
    for category in CATEGORIES:
        cat_url = f"{CONFIG['base_url']}{category}"
        logger.info(f'\n📁 Категория: {category}')
        
        html = fetch_page(cat_url)
        if not html:
            logger.warning(f'⚠️ Не загружена: {cat_url}')
            continue
        
        products = extract_product_ids(html, CONFIG['base_url'])
        logger.info(f'   → Найдено товаров: {len(products)}')
        
        # Сохраняем все продукты для поиска
        for prod in products:
            all_products[prod['id']] = prod
        
        # Пробуем сопоставить slug из нашей категории
        expected_prefixes = [p for p, c in PREFIX_TO_CATEGORY.items() if c == category]
        for slug in slugs:
            if slug in id_mapping:
                continue
            if any(slug.startswith(prefix) for prefix in expected_prefixes):
                product_id = match_slug_to_product(slug, products)
                if product_id:
                    id_mapping[slug] = product_id
                    logger.info(f'   ✅ {slug} → ID {product_id}')
        
        time.sleep(CONFIG['delay'])
    
    # Для не найденных — пробуем общий поиск
    logger.info('\n🔄 Дополнительный поиск для остальных моделей...')
    for slug in slugs:
        if slug in id_mapping:
            continue
        for prod_id, prod_info in all_products.items():
            if match_slug_to_product(slug, [prod_info]):
                id_mapping[slug] = prod_id
                logger.info(f'   ✅ {slug} → ID {prod_id}')
                break
    
    # Сохраняем маппинг
    with open(CONFIG['mapping_file'], 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['slug', 'product_id', 'title', 'url'])
        for slug, prod_id in sorted(id_mapping.items()):
            info = all_products.get(prod_id, {})
            writer.writerow([slug, prod_id, info.get('title', ''), info.get('url', '')])
    
    # Итог
    print('\n' + '=' * 70)
    print('✅ ГОТОВО')
    print('=' * 70)
    print(f'📊 Найдено ID: {len(id_mapping)} из {len(slugs)} моделей')
    print(f'💾 Маппинг: {CONFIG["mapping_file"]}')
    
    if id_mapping:
        print(f'\n🏷️ Примеры:')
        for slug, pid in list(id_mapping.items())[:10]:
            print(f'  • {slug:30s} → ID {pid}')
    
    print('=' * 70)


if __name__ == '__main__':
    main()