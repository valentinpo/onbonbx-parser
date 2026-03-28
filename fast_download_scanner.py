#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Быстрый сканер файлов onbonbx.com
Использует bx_products_brute.csv (реальные товары с сайта)
"""

import requests
import csv
import re
import time
from pathlib import Path
from urllib.parse import quote
import logging

# ==================== КОНФИГУРАЦИЯ ====================
CONFIG = {
    'base_url': 'https://en.onbonbx.com/upload/download/',
    'products_file': 'bx_products_brute.csv',  # ✅ Реальные товары с сайта
    'output_csv': 'available_downloads.csv',
    'timeout': 5,
    'delay': 0.1,
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    },
    # Паттерны имён файлов
    'filename_patterns': [
        '{model}.pdf',
        '{model}_manual.pdf',
        '{model}_manual.zip',
        '{model}_specification.pdf',
        '{model}_specification.zip',
        '{model}_guide.pdf',
        '{model}_fw.bin',
        '{model}_firmware.bin',
        '{model}_update.zip',
        '{model}.zip',
        '{model}.exe',
        '{model}_driver.zip',
        # Общие файлы
        'LedSetPro.exe',
        'LedSetPro.zip',
        'OnbonTool.exe',
        'USB_driver.zip',
    ],
}

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

# ==================== ФУНКЦИИ ====================

def load_products(filepath: str) -> list[dict]:
    """Загружает товары из bx_products_brute.csv"""
    products = []
    with open(filepath, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get('id') and row.get('title'):
                # Извлекаем модель из заголовка
                model = extract_model_from_title(row['title'])
                if model:
                    row['model'] = model
                    products.append(row)
    logger.info(f'📦 Загружено {len(products)} товаров')
    return products


def extract_model_from_title(title: str) -> str:
    """Извлекает название модели из заголовка товара"""
    # Ищем паттерны типа BX-5M, OVP-M1, HUB256, и т.д.
    patterns = [
        r'(BX[-\s]?[A-Z0-9]+(?:-[A-Z0-9]+)?)',  # BX-5M, BX-6Q, etc.
        r'(OVP[-\s]?[A-Z0-9]+)',  # OVP-M1, OVP-L1
        r'(HUB\d+[A-Z0-9\-]*)',  # HUB256, HUB128
        r'(X-[UW]\d+[A-Z0-9\-]*)',  # X-U2, X-W4
    ]
    
    for pattern in patterns:
        match = re.search(pattern, title, re.I)
        if match:
            # Очищаем название: убираем пробелы, приводим к стандартному виду
            model = match.group(1).replace(' ', '-').upper()
            return model
    
    # Если не нашли — используем очищенный заголовок
    clean = re.sub(r'[^a-z0-9\-]', '', title.lower())
    return clean[:20] if clean else None


def check_file_exists(url: str) -> bool:
    """Быстрая проверка: существует ли файл"""
    try:
        resp = requests.head(url, headers=CONFIG['headers'], timeout=CONFIG['timeout'], allow_redirects=True)
        return resp.status_code == 200
    except:
        try:
            resp = requests.get(url, headers=CONFIG['headers'], timeout=CONFIG['timeout'], stream=True)
            return resp.status_code == 200
        except:
            return False


def main():
    logger.info('⚡ Быстрый сканер файлов onbonbx.com')
    
    products = load_products(CONFIG['products_file'])
    if not products:
        logger.error('❌ Нет товаров для проверки')
        return
    
    logger.info(f'🔍 Паттернов имён: {len(CONFIG["filename_patterns"])}')
    
    found_files = []
    total_checks = len(products) * len([p for p in CONFIG['filename_patterns'] if '{model}' in p]) + len([p for p in CONFIG['filename_patterns'] if '{model}' not in p])
    checked = 0
    
    # Проверяем общие файлы
    logger.info('\n🔍 Проверка общих файлов...')
    for pattern in CONFIG['filename_patterns']:
        if '{model}' in pattern:
            continue
        
        filename = pattern
        url = CONFIG['base_url'] + quote(filename)
        
        if check_file_exists(url):
            logger.info(f'✅ {filename}')
            found_files.append({
                'filename': filename,
                'url': url,
                'model': '*',
                'product_id': '*',
                'type': 'general'
            })
        checked += 1
    
    # Проверяем файлы для каждой модели
    logger.info(f'\n🔍 Проверка файлов для {len(products)} моделей...')
    for prod in products:
        model = prod['model']
        pid = prod['id']
        title = prod['title'][:30]
        
        for pattern in CONFIG['filename_patterns']:
            if '{model}' not in pattern:
                continue
            
            filename = pattern.format(model=model)
            url = CONFIG['base_url'] + quote(filename)
            
            if check_file_exists(url):
                logger.info(f'✅ ID {pid:4s} | {model:20s} → {filename}')
                found_files.append({
                    'filename': filename,
                    'url': url,
                    'model': model,
                    'product_id': pid,
                    'title': title,
                    'type': 'model-specific'
                })
            
            checked += 1
            if checked % 100 == 0:
                percent = (checked / total_checks) * 100
                logger.info(f'  ⏳ Прогресс: {percent:.0f}% ({checked}/{total_checks})')
        
        time.sleep(CONFIG['delay'])
    
    # Сохраняем результат
    if found_files:
        with open(CONFIG['output_csv'], 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['filename', 'url', 'model', 'product_id', 'title', 'type'])
            writer.writeheader()
            writer.writerows(found_files)
    
    # Итог
    print('\n' + '=' * 70)
    print('✅ ГОТОВО')
    print('=' * 70)
    print(f'🔍 Всего проверок: {checked}')
    print(f'✅ Найдено файлов: {len(found_files)}')
    print(f'📋 Результат: {CONFIG["output_csv"]}')
    
    if found_files:
        print(f'\n🏷️ Найденные файлы:')
        for f in found_files[:20]:
            print(f'  • ID {f["product_id"]:4s} | {f["model"]:20s} | {f["filename"]}')
        if len(found_files) > 20:
            print(f'  ... и ещё {len(found_files) - 20}')
        
        print(f'\n💡 Чтобы скачать найденные файлы:')
        print(f'  py download_found.py')
    
    print('=' * 70)


if __name__ == '__main__':
    main()