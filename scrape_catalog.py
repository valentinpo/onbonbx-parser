#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сканирует ru.onbonbx.com и находит все товары с числовыми ID
"""

import requests
from bs4 import BeautifulSoup
import re
import csv
import logging
from urllib.parse import urljoin

# ==================== КОНФИГУРАЦИЯ ====================
CONFIG = {
    'base_url': 'https://ru.onbonbx.com',
    'start_urls': [
        'https://ru.onbonbx.com/product/OVP',
        'https://ru.onbonbx.com/product/LED-Sending-Card',
        'https://ru.onbonbx.com/product/LED-Receiving-Card',
        'https://ru.onbonbx.com/product/LED-Controller',
        'https://ru.onbonbx.com/product/HUB-Board',
        'https://ru.onbonbx.com/product/Accessories',
        'https://ru.onbonbx.com/product',  # Общий каталог
    ],
    'output_file': 'bx_products_found.csv',
    'timeout': 30,
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    }
}

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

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

def extract_products(html: str, base_url: str) -> list[dict]:
    """Извлекает товары со страницы"""
    soup = BeautifulSoup(html, 'html.parser')
    products = []
    seen_ids = set()
    
    # Ищем все ссылки вида /product/123.html
    for link in soup.find_all('a', href=True):
        href = link['href']
        match = re.search(r'/product/(\d+)\.html', href)
        
        if match:
            pid = match.group(1)
            if pid in seen_ids:
                continue
            seen_ids.add(pid)
            
            title = link.get_text(strip=True)
            # Очищаем заголовок от лишних пробелов и переносов
            title = re.sub(r'\s+', ' ', title).strip()
            
            if title and len(title) > 3:
                products.append({
                    'id': pid,
                    'title': title,
                    'url': urljoin(base_url, href)
                })
    
    return products

def main():
    logger.info('🔍 Сканирование каталога ru.onbonbx.com')
    
    all_products = []
    seen_urls = set()
    
    for start_url in CONFIG['start_urls']:
        logger.info(f'\n📁 Старт: {start_url}')
        
        html = fetch_page(start_url)
        if not html:
            logger.warning(f'⚠️ Не загружена')
            continue
        
        products = extract_products(html, CONFIG['base_url'])
        logger.info(f'   → Найдено: {len(products)} товаров')
        
        for prod in products:
            if prod['url'] not in seen_urls:
                seen_urls.add(prod['url'])
                all_products.append(prod)
    
    # Удаляем дубли по ID
    unique = {}
    for p in all_products:
        if p['id'] not in unique:
            unique[p['id']] = p
    
    final_products = list(unique.values())
    
    # Сохраняем результат
    with open(CONFIG['output_file'], 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['id', 'title', 'url'])
        writer.writeheader()
        writer.writerows(final_products)
    
    # Итог
    print('\n' + '=' * 70)
    print('✅ ГОТОВО')
    print('=' * 70)
    print(f'📦 Найдено товаров: {len(final_products)}')
    print(f'💾 Сохранено: {CONFIG["output_file"]}')
    
    if final_products:
        print(f'\n🏷️ Примеры:')
        for p in final_products[:15]:
            print(f'  • ID {p["id"]:4s} | {p["title"][:50]}')
    
    print('=' * 70)

if __name__ == '__main__':
    main()