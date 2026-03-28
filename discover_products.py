#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Сканирует каталоги ru.onbonbx.com и находит все товары
Сохраняет список slug в onbonbx_slugs.txt
"""

import requests
from bs4 import BeautifulSoup
import re
import logging
import time
from urllib.parse import urljoin, urlparse
from pathlib import Path

# ==================== КОНФИГУРАЦИЯ ====================
CONFIG = {
    'base_url': 'https://ru.onbonbx.com',
    'output_file': 'onbonbx_slugs.txt',
    'timeout': 30,
    'delay': 1.0,
    'headers': {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
    }
}

# Категории для сканирования (на основе структуры BX-сайтов)
CATEGORIES = [
    '/product/video-processor',
    '/product/sending-card', 
    '/product/receiving-card',
    '/product/controller-bx5',
    '/product/controller-bx6',
    '/product/controller-yq',
    '/product/hub-adapter',
    '/product/sensor',
    '/product/network-module',
    '/product/power-cable',
    '/product/accessory',
    '/products',  # Общий каталог
]

# ==================== ЛОГИРОВАНИЕ ====================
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


def extract_slug_from_url(url: str) -> str | None:
    """Извлекает slug из URL товара"""
    # Убираем домен и параметры
    parsed = urlparse(url)
    path = parsed.path.strip('/')
    parts = path.split('/')
    
    # Ищем slug в конце пути (после категории)
    if len(parts) >= 2:
        slug = parts[-1].replace('.html', '').replace('.php', '').strip()
        # Фильтруем служебные страницы
        if slug and len(slug) > 2 and slug not in ['product', 'products', 'catalog', 'category']:
            return slug
    return None


def parse_category_page(html: str, base_url: str) -> list[str]:
    """Извлекает ссылки на товары со страницы категории"""
    soup = BeautifulSoup(html, 'html.parser')
    slugs = []
    seen = set()
    
    # Ищем ссылки на товары
    for link in soup.find_all('a', href=True):
        href = link['href']
        
        # Пропускаем внешние ссылки и якоря
        if href.startswith('#') or href.startswith('javascript:') or '://' in href and base_url not in href:
            continue
        
        # Делаем абсолютный URL
        full_url = urljoin(base_url, href)
        
        # Проверяем, что это страница товара
        if '/product/' in full_url or '/products/' in full_url:
            slug = extract_slug_from_url(full_url)
            if slug and slug not in seen:
                seen.add(slug)
                slugs.append(slug)
    
    # Альтернатива: ищем карточки товаров по классам
    product_cards = soup.find_all(class_=re.compile(r'product|item|card|goods', re.I))
    for card in product_cards:
        link = card.find('a', href=True)
        if link:
            href = link['href']
            full_url = urljoin(base_url, href)
            slug = extract_slug_from_url(full_url)
            if slug and slug not in seen:
                seen.add(slug)
                slugs.append(slug)
    
    return slugs


def find_pagination_urls(html: str, base_url: str) -> list[str]:
    """Находит ссылки на следующие страницы пагинации"""
    soup = BeautifulSoup(html, 'html.parser')
    pages = []
    
    # Ищем пагинацию по классам
    for link in soup.find_all('a', href=True, class_=re.compile(r'page|next|pagination', re.I)):
        href = link['href']
        if href and not href.startswith('#'):
            pages.append(urljoin(base_url, href))
    
    # Ищем по тексту "следующая", ">", "Next"
    for link in soup.find_all('a', href=True, string=re.compile(r'след|следующ|>|next|»', re.I)):
        href = link['href']
        if href and not href.startswith('#'):
            pages.append(urljoin(base_url, href))
    
    return list(set(pages))


def main():
    logger.info('🔍 Поиск товаров на ru.onbonbx.com')
    
    all_slugs = []
    processed_urls = set()
    
    for category in CATEGORIES:
        cat_url = f"{CONFIG['base_url']}{category}"
        logger.info(f'\n📁 Категория: {cat_url}')
        
        page_num = 1
        current_url = cat_url
        
        while current_url and current_url not in processed_urls:
            processed_urls.add(current_url)
            logger.info(f'  📄 Страница {page_num}: {current_url}')
            
            html = fetch_page(current_url)
            if not html:
                break
            
            # Извлекаем товары
            slugs = parse_category_page(html, CONFIG['base_url'])
            logger.info(f'     → Найдено: {len(slugs)} товаров')
            all_slugs.extend(slugs)
            
            # Ищем следующую страницу
            next_pages = find_pagination_urls(html, CONFIG['base_url'])
            current_url = next_pages[0] if next_pages else None
            page_num += 1
            
            if page_num > 10:  # Защита от бесконечного цикла
                logger.warning('  ⚠️ Достигнут лимит страниц (10)')
                break
            
            time.sleep(CONFIG['delay'])
    
    # Удаляем дубликаты и фильтруем
    unique_slugs = list(dict.fromkeys(s for s in all_slugs if s and len(s) > 2))
    
    # Фильтруем по известным префиксам (опционально)
    known_prefixes = ['ovp-', 'bx-', 'hub', 'x-u', 'x-w', '5v2a', '50pin', 'usb', 'infrared', 'temperatur', 'brightness', '676']
    filtered_slugs = [s for s in unique_slugs if any(s.startswith(p) or p in s for p in known_prefixes)]
    
    # Если фильтровка убрала слишком много — используем все
    if len(filtered_slugs) < len(unique_slugs) * 0.5:
        logger.info(f'⚠️ Фильтр убрал много моделей, используем все: {len(unique_slugs)}')
        final_slugs = unique_slugs
    else:
        logger.info(f'✅ После фильтрации: {len(filtered_slugs)} моделей')
        final_slugs = filtered_slugs
    
    # Сохраняем результат
    with open(CONFIG['output_file'], 'w', encoding='utf-8') as f:
        for slug in final_slugs:
            f.write(f'{slug}\n')
    
    # Итог
    print('\n' + '=' * 70)
    print('✅ ГОТОВО')
    print('=' * 70)
    print(f'📦 Всего моделей: {len(final_slugs)}')
    print(f'💾 Сохранено в: {CONFIG["output_file"]}')
    
    if final_slugs:
        print(f'\n🏷️ Примеры:')
        for slug in final_slugs[:15]:
            print(f'  • {slug}')
        if len(final_slugs) > 15:
            print(f'  ... и ещё {len(final_slugs) - 15}')
    
    print('=' * 70)


if __name__ == '__main__':
    main()