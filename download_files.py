#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Скачивает файлы (инструкции, прошивки, софт) с en.onbonbx.com
"""

import requests
from bs4 import BeautifulSoup
import csv
import re
import time
from pathlib import Path
from urllib.parse import urljoin, unquote, urlparse
import logging
import os

# ==================== КОНФИГУРАЦИЯ ====================
CONFIG = {
    'base_url': 'https://en.onbonbx.com',
    'download_page': 'https://en.onbonbx.com/upload/download',
    'output_dir': 'downloads_bx',
    'output_csv': 'downloads_catalog.csv',
    'timeout': 30,
    'delay': 0.5,
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    },
    # Фильтры по расширениям
    'allowed_extensions': [
        '.pdf', '.doc', '.docx', '.xls', '.xlsx',  # Документы
        '.exe', '.zip', '.rar', '.7z',  # Архивы и софт
        '.bin', '.hex', '.fw',  # Прошивки
        '.txt', '.rtf',  # Тексты
    ],
}

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

# ==================== ФУНКЦИИ ====================

def fetch_page(url: str) -> str | None:
    """Скачивает HTML страницы"""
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


def extract_files_from_html(html: str, base_url: str) -> list[dict]:
    """Извлекает ссылки на файлы из HTML"""
    soup = BeautifulSoup(html, 'html.parser')
    files = []
    seen = set()
    
    # Ищем все ссылки <a>
    for link in soup.find_all('a', href=True):
        href = link['href']
        text = link.get_text(strip=True)
        
        # Пропускаем якоря и javascript
        if href.startswith('#') or href.startswith('javascript:'):
            continue
        
        # Делаем абсолютный URL
        file_url = urljoin(base_url, href)
        
        # Проверяем, что это файл с нужным расширением
        parsed = urlparse(file_url)
        path = unquote(parsed.path)
        
        # Ищем расширение
        ext_match = re.search(r'\.([a-z0-9]+)(?:\?.*)?$', path, re.I)
        if not ext_match:
            continue
        
        ext = '.' + ext_match.group(1).lower()
        if ext not in CONFIG['allowed_extensions']:
            continue
        
        # Уникальность
        if file_url in seen:
            continue
        seen.add(file_url)
        
        # Имя файла
        filename = Path(path).name
        if not filename:
            filename = f'file_{len(files)+1}{ext}'
        
        # Размер (если есть в тексте)
        size_match = re.search(r'([\d.]+\s*[KMGT]?B)', text, re.I)
        size = size_match.group(1) if size_match else ''
        
        files.append({
            'url': file_url,
            'filename': filename,
            'title': text or filename,
            'size': size,
            'ext': ext,
            'category': guess_category(filename)
        })
    
    return files


def guess_category(filename: str) -> str:
    """Определяет категорию файла по имени"""
    fn_lower = filename.lower()
    
    if any(x in fn_lower for x in ['manual', 'guide', 'instruction', 'specification', 'user']):
        return 'Инструкции'
    elif any(x in fn_lower for x in ['firmware', 'update', 'upgrade', '.bin', '.hex', '.fw']):
        return 'Прошивки'
    elif any(x in fn_lower for x in ['software', 'tool', 'program', '.exe', 'setup']):
        return 'Программное обеспечение'
    elif any(x in fn_lower for x in ['driver', 'usb', 'serial']):
        return 'Драйверы'
    elif any(x in fn_lower for x in ['ovp', 'bx-', 'hub', 'x-u', 'x-w']):
        return 'Документация'
    else:
        return 'Прочее'


def download_file(url: str, filepath: Path) -> bool:
    """Скачивает файл"""
    try:
        resp = requests.get(url, headers=CONFIG['headers'], timeout=CONFIG['timeout'], stream=True)
        resp.raise_for_status()
        
        # Получаем размер
        total_size = int(resp.headers.get('content-length', 0))
        
        with open(filepath, 'wb') as f:
            downloaded = 0
            for chunk in resp.iter_content(chunk_size=8192):
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    # Показываем прогресс для больших файлов
                    if total_size > 0 and downloaded % (1024 * 1024) < 8192:
                        percent = (downloaded / total_size) * 100
                        logger.debug(f'  ⬇️ {downloaded // 1024 // 1024}MB / {total_size // 1024 // 1024}MB ({percent:.0f}%)')
        
        return True
    except Exception as e:
        logger.warning(f'⚠️ Ошибка {filepath.name}: {e}')
        return False


def main():
    logger.info('🔍 Сканирование раздела загрузок en.onbonbx.com')
    
    # Создаём папку
    output_dir = Path(CONFIG['output_dir'])
    output_dir.mkdir(exist_ok=True)
    
    # Скачиваем страницу загрузок
    html = fetch_page(CONFIG['download_page'])
    if not html:
        logger.error(f'❌ Не удалось загрузить {CONFIG["download_page"]}')
        return
    
    # Извлекаем файлы
    files = extract_files_from_html(html, CONFIG['base_url'])
    logger.info(f'📦 Найдено файлов: {len(files)}')
    
    if not files:
        logger.warning('⚠️ Файлы не найдены. Возможно, страница имеет другую структуру.')
        logger.info('💡 Попробуй открыть страницу в браузере и проверить HTML')
        return
    
    # Скачиваем файлы
    downloaded = 0
    skipped = 0
    
    for i, f in enumerate(files, 1):
        filepath = output_dir / f['category'] / f['filename']
        filepath.parent.mkdir(exist_ok=True)
        
        # Если уже есть — пропускаем
        if filepath.exists():
            logger.info(f'[{i}/{len(files)}] ⏭️ {f["filename"]} (уже есть)')
            skipped += 1
            f['status'] = 'skipped'
            continue
        
        logger.info(f'[{i}/{len(files)}] 📥 {f["filename"]} ({f["size"]})')
        
        if download_file(f['url'], filepath):
            downloaded += 1
            f['status'] = 'downloaded'
            logger.debug(f'  ✅ {filepath.name}')
        else:
            f['status'] = 'failed'
        
        time.sleep(CONFIG['delay'])
    
    # Сохраняем каталог
    with open(CONFIG['output_csv'], 'w', encoding='utf-8-sig', newline='') as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=['url', 'filename', 'title', 'size', 'ext', 'category', 'status'])
        writer.writeheader()
        writer.writerows(files)
    
    # Итог
    print('\n' + '=' * 70)
    print('✅ ГОТОВО')
    print('=' * 70)
    print(f'📦 Найдено файлов: {len(files)}')
    print(f'📥 Скачано: {downloaded}')
    print(f'⏭️ Пропущено: {skipped}')
    print(f'📁 Папка: {output_dir}/')
    print(f'📋 Каталог: {CONFIG["output_csv"]}')
    
    if files:
        # Группировка по категориям
        from collections import Counter
        by_cat = Counter(f['category'] for f in files)
        
        print(f'\n📊 По категориям:')
        for cat, cnt in sorted(by_cat.items(), key=lambda x: -x[1]):
            print(f'  • {cat}: {cnt}')
        
        print(f'\n🏷️ Примеры:')
        for f in files[:10]:
            status = '✅' if f['status'] == 'downloaded' else ('⏭️' if f['status'] == 'skipped' else '❌')
            print(f'  {status} {f["category"]:20s} | {f["filename"]}')
    
    print('=' * 70)


if __name__ == '__main__':
    main()