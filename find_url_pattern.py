#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Находит правильный формат URL для ru.onbonbx.com
"""

import requests
from bs4 import BeautifulSoup

# Тестовые модели из твоего списка
test_slugs = ['ovp-m1', 'bx-vs-sending-card', 'bx-v75l-receiving-card', 'bx-yq1', 'hub256-t12']

# Возможные шаблоны URL
url_templates = [
    'https://ru.onbonbx.com/product/{category}/{slug}',
    'https://ru.onbonbx.com/products/{category}/{slug}',
    'https://ru.onbonbx.com/{category}/{slug}',
    'https://ru.onbonbx.com/product/{slug}',
    'https://ru.onbonbx.com/products/{slug}',
    'https://ru.onbonbx.com/{slug}.html',
]

# Маппинг категорий
category_map = {
    'ovp-': 'video-processor',
    'bx-vs': 'sending-card',
    'bx-v75': 'receiving-card',
    'bx-yq': 'controller-yq',
    'hub': 'hub-adapter',
}

headers = {'User-Agent': 'Mozilla/5.0'}

print('🔍 Поиск рабочего URL-шаблона для ru.onbonbx.com')
print('=' * 70)

for slug in test_slugs:
    print(f'\n🧪 Модель: {slug}')
    
    # Определяем категорию
    category = 'other'
    for prefix, cat in category_map.items():
        if slug.startswith(prefix):
            category = cat
            break
    
    found = False
    for template in url_templates:
        if '{category}' in template:
            url = template.format(category=category, slug=slug)
        else:
            url = template.format(slug=slug)
        
        try:
            resp = requests.get(url, headers=headers, timeout=10, allow_redirects=True)
            if resp.status_code == 200:
                soup = BeautifulSoup(resp.text, 'html.parser')
                title = soup.find('title')
                if title and slug.upper() in title.get_text().upper():
                    print(f'  ✅ {url}')
                    print(f'     Заголовок: {title.get_text(strip=True)[:50]}...')
                    found = True
                    break
        except:
            continue
    
    if not found:
        print(f'  ❌ Не найдено')

print('\n' + '=' * 70)