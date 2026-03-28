#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Брут-форс скрапер ru.onbonbx.com | ID 1-500
"""

import requests
from bs4 import BeautifulSoup
import csv
import re
import time
import logging

CONFIG = {
    'base_url': 'https://ru.onbonbx.com',
    'min_id': 1,
    'max_id': 500,  # С запасом, если 443 — последняя
    'output_file': 'bx_products_brute.csv',
    'timeout': 10,
    'delay': 0.4,
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    }
}

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

def is_valid_product(html: str) -> tuple[bool, str]:
    soup = BeautifulSoup(html, 'html.parser')
    title_tag = soup.find('title')
    if not title_tag:
        return False, ''
    title = title_tag.get_text(strip=True)
    
    if any(x in title for x in ['404', 'Not Found', 'не найдена', 'Ошибка']):
        return False, ''
    
    # Проверяем наличие признаков товара
    has_table = bool(soup.find('table'))
    has_price = bool(soup.find(class_=re.compile(r'price|buy|cart|order', re.I)))
    has_model = bool(re.search(r'(BX[-\s]?[A-Z0-9]|OVP[-\s]?[A-Z0-9]|HUB\d+|X-[UW]\d)', title, re.I))
    
    if has_model or (has_table and len(title) > 5 and 'Onbon' in title):
        return True, title
    return False, title

def extract_info(html: str, pid: str, base_url: str) -> dict:
    soup = BeautifulSoup(html, 'html.parser')
    title = soup.find('title').get_text(strip=True) if soup.find('title') else ''
    
    images = []
    for img in soup.find_all('img'):
        src = img.get('src') or img.get('data-src')
        if src and src.lower().endswith(('.jpg', '.jpeg', '.png', '.webp')):
            if 'icon' not in src.lower() and 'logo' not in src.lower():
                if src.startswith('//'): src = 'https:' + src
                elif src.startswith('/'): src = base_url + src
                images.append(src)
    
    spec_count = sum(len(t.find_all('tr')) for t in soup.find_all('table'))
    
    return {
        'id': pid, 'title': re.sub(r'\s+', ' ', title).strip(),
        'image_count': len(images), 'first_image': images[0] if images else '',
        'spec_rows': spec_count, 'url': f'{base_url}/product/{pid}.html'
    }

def main():
    logger.info(f'🔍 Сканирование ID {CONFIG["min_id"]}-{CONFIG["max_id"]}')
    found = []
    
    for pid in range(CONFIG['min_id'], CONFIG['max_id'] + 1):
        url = f"{CONFIG['base_url']}/product/{pid}.html"
        try:
            resp = requests.get(url, headers=CONFIG['headers'], timeout=CONFIG['timeout'])
            if resp.status_code == 200:
                ok, title = is_valid_product(resp.text)
                if ok:
                    info = extract_info(resp.text, pid, CONFIG['base_url'])
                    found.append(info)
                    logger.info(f'✅ ID {pid:4d} | {info["title"][:50]}')
        except:
            pass
        if pid % 20 == 0:
            time.sleep(CONFIG['delay'])
    
    with open(CONFIG['output_file'], 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=['id','title','image_count','first_image','spec_rows','url'])
        w.writeheader(); w.writerows(found)
    
    print(f'\n✅ Найдено: {len(found)} товаров из {CONFIG["max_id"]} ID')
    print(f'💾 {CONFIG["output_file"]}')

if __name__ == '__main__':
    main()