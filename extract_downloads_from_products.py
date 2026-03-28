#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Извлекает и скачивает файлы (инструкции, прошивки) со страниц товаров
Использует уже найденные товары из bx_products_brute.csv
"""

import requests
import csv
import re
import time
from bs4 import BeautifulSoup
from pathlib import Path
from urllib.parse import urljoin, unquote, urlparse
import logging

# ==================== КОНФИГУРАЦИЯ ====================
CONFIG = {
    'base_url': 'https://ru.onbonbx.com',
    'products_file': 'bx_products_brute.csv',  # Список товаров
    'output_dir': 'downloads_bx',
    'output_csv': 'product_downloads.csv',
    'timeout': 30,
    'delay': 0.8,
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    },
    # Фильтры по расширениям
    'allowed_extensions': [
        '.pdf', '.doc', '.docx', '.xls', '.xlsx',
        '.exe', '.zip', '.rar', '.7z',
        '.bin', '.hex', '.fw',
        '.txt', '.rtf',
    ],
}

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

# ==================== ФУНКЦИИ ====================

def load_products(filepath: str) -> list[dict]:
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


def extract_files_from_product(html: str, base_url: str, product_id: str) -> list[dict]:
    """Извлекает ссылки на файлы со страницы товара"""
    soup = BeautifulSoup(html, 'html.parser')
    files = []
    seen = set()
    
    # Ищем все ссылки <a>
    for link in soup.find_all('a', href=True):
        href = link['href']
        text = link.get_text(strip=True)
        
        if href.startswith('#') or href.startswith('javascript:'):
            continue
        
        file_url = urljoin(base_url, href)
        parsed = urlparse(file_url)
        path = unquote(parsed.path)
        
        # Ищем расширение
        ext_match = re.search(r'\.([a-z0-9]+)(?:\?.*)?$', path, re.I)
        if not ext_match:
            continue
        
        ext = '.' + ext_match.group(1).lower()
        if ext not in CONFIG['allowed_extensions']:
            continue
        
        if file_url in seen:
            continue
        seen.add(file_url)
        
        filename = Path(path).name
        if not filename:
            filename = f'{product_id}_file{len(files)+1}{ext}'
        
        # Категория по имени
        fn_lower = filename.lower()
        if any(x in fn_lower for x in ['manual', 'guide', 'instruction', 'spec']):
            category = 'Инструкции'
        elif any(x in fn_lower for x in ['firmware', 'update', '.bin', '.hex']):
            category = 'Прошивки'
        elif any(x in fn_lower for x in ['software', 'tool', '.exe']):
            category = 'Программы'
        else:
            category = 'Файлы'
        
        files.append({
            'product_id': product_id,
            'url': file_url,
            'filename': filename,
            'title': text or filename,
            'ext': ext,
            'category': category
        })
    
    return files


def download_file(url: str, filepath: Path) -> bool:
    try:
        resp = requests.get(url, headers=CONFIG['headers'], timeout=CONFIG['timeout'], stream=True)
        resp.raise_for_status()
        with open(filepath, 'wb') as f:
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
        return True
    except Exception as e:
        logger.warning(f'⚠️ {filepath.name}: {e}')
        return False


def main():
    logger.info('🔍 Поиск файлов на страницах товаров')
    
    products = load_products(CONFIG['products_file'])
    if not products:
        logger.error('❌ Нет списка товаров')
        return
    
    logger.info(f'📦 Товаров для проверки: {len(products)}')
    
    output_dir = Path(CONFIG['output_dir'])
    output_dir.mkdir(exist_ok=True)
    
    all_files = []
    
    for i, prod in enumerate(products, 1):
        pid = prod['id']
        url = prod['url']
        title = prod['title'][:30]
        
        logger.info(f'[{i}/{len(products)}] ID {pid} | {title}')
        
        html = fetch_page(url)
        if not html:
            continue
        
        files = extract_files_from_product(html, CONFIG['base_url'], pid)
        
        for f in files:
            # Создаём подпапку по категории
            cat_dir = output_dir / f['category']
            cat_dir.mkdir(exist_ok=True)
            filepath = cat_dir / f['filename']
            
            # Скачиваем если нет
            if not filepath.exists():
                logger.info(f'  📥 {f["filename"]}')
                if download_file(f['url'], filepath):
                    f['status'] = 'downloaded'
                else:
                    f['status'] = 'failed'
            else:
                f['status'] = 'skipped'
                logger.debug(f'  ⏭️ {f["filename"]} (уже есть)')
            
            all_files.append(f)
        
        time.sleep(CONFIG['delay'])
    
    # Сохраняем каталог
    if all_files:
        with open(CONFIG['output_csv'], 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.DictWriter(f, fieldnames=['product_id','url','filename','title','ext','category','status'])
            w.writeheader()
            w.writerows(all_files)
    
    # Итог
    print('\n' + '=' * 70)
    print('✅ ГОТОВО')
    print('=' * 70)
    
    if all_files:
        from collections import Counter
        by_cat = Counter(f['category'] for f in all_files)
        by_status = Counter(f['status'] for f in all_files)
        
        print(f'📦 Найдено файлов: {len(all_files)}')
        print(f'📥 Скачано: {by_status["downloaded"]}')
        print(f'⏭️ Пропущено: {by_status["skipped"]}')
        print(f'❌ Ошибки: {by_status["failed"]}')
        print(f'\n📊 По категориям:')
        for cat, cnt in sorted(by_cat.items(), key=lambda x: -x[1]):
            print(f'  • {cat}: {cnt}')
        print(f'\n📁 Папка: {output_dir}/')
        print(f'📋 Каталог: {CONFIG["output_csv"]}')
    else:
        print('ℹ️ Файлы не найдены на страницах товаров')
        print('💡 Возможно, файлы загружаются через JavaScript')
    
    print('=' * 70)


if __name__ == '__main__':
    main()