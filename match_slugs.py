#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сопоставляет найденные товары (по ID) с нашим списком slug
"""

import csv
import re
import logging

# ==================== КОНФИГУРАЦИЯ ====================
CONFIG = {
    'slugs_file': 'onbonbx_slugs.txt',  # Твой список из 131 модели
    'products_file': 'bx_products_found.csv',  # Результат scrape_catalog.py
    'output_file': 'id_mapping.csv',
}

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

def load_slugs(filepath: str) -> list[str]:
    with open(filepath, 'r', encoding='utf-8') as f:
        return [line.strip() for line in f if line.strip() and '-' in line]

def load_products(filepath: str) -> list[dict]:
    with open(filepath, 'r', encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def normalize(text: str) -> str:
    """Приводит текст к виду для сравнения"""
    return re.sub(r'[^a-z0-9]', '', text.lower())

def match_slug_to_product(slug: str, products: list[dict]) -> dict | None:
    """Находит товар, соответствующий slug"""
    slug_norm = normalize(slug)
    
    for prod in products:
        title_norm = normalize(prod['title'])
        
        # Проверяем: содержится ли slug в заголовке или наоборот
        if slug_norm in title_norm or title_norm in slug_norm:
            return prod
        
        # Дополнительная проверка: совпадение по ключевым частям
        slug_parts = set(slug.lower().split('-'))
        title_words = set(re.findall(r'[a-z0-9]+', prod['title'].lower()))
        
        # Если совпадает 2+ ключевых слова — вероятно, это тот товар
        if len(slug_parts & title_words) >= 2:
            return prod
    
    return None

def main():
    logger.info('🔗 Сопоставление slug → product_id')
    
    slugs = load_slugs(CONFIG['slugs_file'])
    products = load_products(CONFIG['products_file'])
    
    logger.info(f'📦 Slug для сопоставления: {len(slugs)}')
    logger.info(f'📦 Товаров на сайте: {len(products)}')
    
    mapping = []
    matched = 0
    not_found = []
    
    for slug in slugs:
        prod = match_slug_to_product(slug, products)
        if prod:
            mapping.append({
                'slug': slug,
                'product_id': prod['id'],
                'title': prod['title'],
                'url': prod['url']
            })
            matched += 1
            logger.info(f'✅ {slug:30s} → ID {prod["id"]} | {prod["title"][:40]}')
        else:
            not_found.append(slug)
            logger.debug(f'⚠️ Не найден: {slug}')
    
    # Сохраняем маппинг
    with open(CONFIG['output_file'], 'w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=['slug', 'product_id', 'title', 'url'])
        writer.writeheader()
        writer.writerows(mapping)
    
    # Итог
    print('\n' + '=' * 70)
    print('✅ ГОТОВО')
    print('=' * 70)
    print(f'📊 Сопоставлено: {matched} из {len(slugs)} моделей')
    print(f'💾 Маппинг: {CONFIG["output_file"]}')
    
    if not_found:
        print(f'\n❌ Не найдено ({len(not_found)}):')
        for slug in not_found[:10]:
            print(f'  • {slug}')
        if len(not_found) > 10:
            print(f'  ... и ещё {len(not_found) - 10}')
    
    print('=' * 70)

if __name__ == '__main__':
    main()