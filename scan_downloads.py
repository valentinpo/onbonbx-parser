#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сканирует раздел загрузок onbonbx.com и скачивает файлы
"""

import requests
import re
import csv
import time
from bs4 import BeautifulSoup
from pathlib import Path
from urllib.parse import urljoin, urlparse, parse_qs, unquote
import logging
import os

# ==================== КОНФИГУРАЦИЯ ====================
CONFIG = {
    'base_urls': [
        'https://en.onbonbx.com/upload/download',
        'https://ru.onbonbx.com/upload/download',
        'https://ru.onbonbx.com/download',
        'https://ru.onbonbx.com/support/download',
    ],
    'output_dir': 'downloads_bx',
    'output_csv': 'downloads_list.csv',
    'timeout': 30,
    'delay': 0.5,
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    },
    # Фильтры по расширениям (что скачивать)
    'allowed_extensions': [
        '.pdf', '.doc', '.docx', '.xls', '.xlsx',  # Документы
        '.exe', '.zip', '.rar', '.7z', '.tar', '.gz',  # Архивы и софт
        '.bin', '.hex', '.fw', '.upd',  # Прошивки
        '.txt', '.rtf', '.odt',  # Тексты
    ],
    # Исключения (что пропускать)
    'exclude_keywords': ['icon', 'logo', 'thumb', 'preview', 'sample'],
}

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)

# ==================== ФУНКЦИИ ====================

def fetch_page(url: str) -> str | None:
    """Скачивает HTML или текст ответа"""
    try:
        resp = requests.get(url, headers=CONFIG['headers'], timeout=CONFIG['timeout'], allow_redirects=True)
        resp.raise_for_status()
        # Пробуем разные кодировки
        for enc in ['utf-8-sig', 'utf-8', 'cp1251']:
            try:
                return resp.content.decode(enc)
            except:
                continue
        return resp.text
    except Exception as e:
        logger.debug(f'⚠️ {url}: {e}')
        return None


def extract_download_links(html: str, base_url: str) -> list[dict]:
    """Извлекает ссылки на файлы со страницы"""
    soup = BeautifulSoup(html, 'html.parser')
    files = []
    seen = set()
    
    # Ищем все ссылки <a>
    for link in soup.find_all('a', href=True):
        href = link['href']
        text = link.get_text(strip=True)
        
        # Пропускаем якоря и внешние ссылки
        if href.startswith('#') or href.startswith('javascript:'):
            continue
        
        # Делаем абсолютный URL
        file_url = urljoin(base_url, href)
        
        # Проверяем расширение
        parsed = urlparse(file_url)
        ext = Path(parsed.path).suffix.lower()
        
        if not ext or ext not in CONFIG['allowed_extensions']:
            continue
        
        # Пропускаем по ключевым словам
        if any(kw in file_url.lower() or kw in text.lower() for kw in CONFIG['exclude_keywords']):
            continue
        
        # Уникальность
        if file_url in seen:
            continue
        seen.add(file_url)
        
        # Имя файла
        filename = Path(unquote(parsed.path)).name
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
            'ext': ext
        })
    
    return files


def extract_from_json(content: str, base_url: str) -> list[dict]:
    """Парсит JSON-ответы (если эндпоинт возвращает API)"""
    import json
    files = []
    
    try:
        # Пробуем найти JSON в тексте
        json_match = re.search(r'(\[.*\]|\{.*\})', content, re.DOTALL)
        if json_match:
            data = json.loads(json_match.group(1))
            
            # Рекурсивный поиск файлов в структуре
            def find_files(obj, path=''):
                if isinstance(obj, dict):
                    for k, v in obj.items():
                        if k.lower() in ['url', 'file', 'download', 'link', 'href'] and isinstance(v, str):
                            if any(v.lower().endswith(ext) for ext in CONFIG['allowed_extensions']):
                                files.append({
                                    'url': urljoin(base_url, v),
                                    'filename': Path(urlparse(v).path).name,
                                    'title': obj.get('title') or obj.get('name') or '',
                                    'size': obj.get('size', ''),
                                    'ext': Path(v).suffix.lower()
                                })
                        else:
                            find_files(v, f'{path}.{k}')
                elif isinstance(obj, list):
                    for i, item in enumerate(obj):
                        find_files(item, f'{path}[{i}]')
            
            find_files(data)
    except:
        pass
    
    return files


def download_file(url: str, filepath: Path) -> bool:
    """Скачивает файл"""
    try:
        resp = requests.get(url, headers=CONFIG['headers'], timeout=CONFIG['timeout'], stream=True)
        resp.raise_for_status()
        
        with open(filepath, 'wb') as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)
        
        return True
    except Exception as e:
        logger.warning(f'⚠️ Ошибка загрузки {url}: {e}')
        return False


def main():
    logger.info('🔍 Сканирование раздела загрузок onbonbx.com')
    
    Path(CONFIG['output_dir']).mkdir(exist_ok=True)
    all_files = []
    seen_urls = set()
    
    for base_url in CONFIG['base_urls']:
        logger.info(f'\n📁 Проверяем: {base_url}')
        
        # Пробуем основную страницу
        html = fetch_page(base_url)
        if html:
            files = extract_download_links(html, base_url)
            files += extract_from_json(html, base_url)
            logger.info(f'   → Найдено: {len(files)} файлов')
            
            for f in files:
                if f['url'] not in seen_urls:
                    seen_urls.add(f['url'])
                    all_files.append(f)
        
        # Пробуем с параметрами (если есть пагинация)
        for page in range(1, 4):
            test_url = f"{base_url}?page={page}"
            html = fetch_page(test_url)
            if html and '404' not in html and 'not found' not in html.lower():
                files = extract_download_links(html, base_url)
                for f in files:
                    if f['url'] not in seen_urls:
                        seen_urls.add(f['url'])
                        all_files.append(f)
                if not files:
                    break
            time.sleep(CONFIG['delay'])
    
    # Скачиваем файлы (опционально)
    downloaded = 0
    for f in all_files:
        filepath = Path(CONFIG['output_dir']) / f['filename']
        
        # Если уже есть — пропускаем
        if filepath.exists():
            logger.info(f'⏭️ Уже есть: {f["filename"]}')
            downloaded += 1
            continue
        
        logger.info(f'📥 {f["filename"]} ({f["size"]})')
        if download_file(f['url'], filepath):
            downloaded += 1
            f['downloaded'] = 'yes'
        else:
            f['downloaded'] = 'no'
        
        time.sleep(CONFIG['delay'])
    
    # Сохраняем список
    with open(CONFIG['output_csv'], 'w', encoding='utf-8-sig', newline='') as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=['url', 'filename', 'title', 'size', 'ext', 'downloaded'])
        writer.writeheader()
        writer.writerows(all_files)
    
    # Итог
    print('\n' + '=' * 70)
    print('✅ ГОТОВО')
    print('=' * 70)
    print(f'📦 Найдено файлов: {len(all_files)}')
    print(f'📥 Скачано: {downloaded}')
    print(f'📁 Папка: {CONFIG["output_dir"]}/')
    print(f'📋 Список: {CONFIG["output_csv"]}')
    
    if all_files:
        print(f'\n🏷️ Примеры:')
        for f in all_files[:10]:
            status = '✅' if f.get('downloaded') == 'yes' else '⏭️'
            print(f'  {status} {f["filename"]:40s} {f["size"]:>10s}')
    
    print('=' * 70)


if __name__ == '__main__':
    main()