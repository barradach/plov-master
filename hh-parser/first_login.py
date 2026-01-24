#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Вспомогательный скрипт для первой авторизации на hh.uz
Запускает браузер в видимом режиме для ручной авторизации
"""

import json
import time
import logging
from playwright.sync_api import sync_playwright

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

COOKIES_FILE = 'hh_cookies.json'
EMAIL = 'barradach90@gmail.com'

def first_login():
    """
    Первая авторизация на hh.uz с сохранением cookies
    """
    logger.info("=" * 70)
    logger.info("ПЕРВАЯ АВТОРИЗАЦИЯ НА HH.UZ")
    logger.info("=" * 70)
    logger.info("")
    logger.info("Сейчас откроется браузер Chrome.")
    logger.info("Пожалуйста, выполните следующие шаги:")
    logger.info("")
    logger.info("1. Дождитесь открытия страницы hh.uz")
    logger.info("2. Нажмите 'Войти' в правом верхнем углу")
    logger.info("3. Введите email: barradach90@gmail.com")
    logger.info("4. Выберите метод подтверждения:")
    logger.info("   - Если доступен SMS - выберите SMS")
    logger.info("   - Если только email - проверьте почту (в том числе СПАМ)")
    logger.info("   - Введите полученный код")
    logger.info("5. После успешного входа вернитесь в консоль")
    logger.info("")
    logger.info("=" * 70)
    input("Нажмите Enter для продолжения...")

    try:
        with sync_playwright() as p:
            # Запуск браузера в ВИДИМОМ режиме
            browser = p.chromium.launch(
                headless=False,
                slow_mo=1000  # Замедление для удобства
            )

            context = browser.new_context()
            page = context.new_page()

            logger.info("Переход на hh.uz...")
            page.goto('https://hh.uz', wait_until='networkidle')

            logger.info("")
            logger.info("=" * 70)
            logger.info("БРАУЗЕР ОТКРЫТ!")
            logger.info("=" * 70)
            logger.info("Выполните вход в систему hh.uz в открывшемся браузере")
            logger.info("")
            logger.info("Советы:")
            logger.info("- Если не приходит письмо на email, попробуйте:")
            logger.info("  1) Проверить папку СПАМ")
            logger.info("  2) Подождать 2-3 минуты")
            logger.info("  3) Выбрать метод 'Получить код по SMS' если доступен")
            logger.info("")
            logger.info("После успешного входа вы увидите свой профиль в правом углу")
            logger.info("=" * 70)

            input("\nНажмите Enter ПОСЛЕ того, как успешно войдете в систему: ")

            logger.info("Ожидание стабилизации страницы...")
            time.sleep(3)  # Даем больше времени на стабилизацию

            # Проверка успешной авторизации
            logger.info("Проверка авторизации...")
            
            try:
                # Обновляем страницу для стабилизации контекста
                page.reload(wait_until='networkidle')
                time.sleep(2)
                
                # Проверяем авторизацию по нескольким признакам
                is_logged_in = False
                
                # Вариант 1: кнопка профиля
                if page.query_selector('a[data-qa="mainmenu_applicantProfile"]'):
                    is_logged_in = True
                    logger.info("✅ Найден элемент профиля соискателя")
                
                # Вариант 2: проверка URL
                elif 'applicant' in page.url or 'resume' in page.url:
                    is_logged_in = True
                    logger.info("✅ Обнаружена авторизация по URL")
                
                # Вариант 3: отсутствие кнопки "Войти"
                elif not page.query_selector('a[data-qa="login"]'):
                    is_logged_in = True
                    logger.info("✅ Кнопка 'Войти' отсутствует - похоже вы авторизованы")
                
                if is_logged_in:
                    logger.info("✅ АВТОРИЗАЦИЯ ПОДТВЕРЖДЕНА!")
                    
                    # Сохранение cookies
                    cookies = context.cookies()
                    logger.info(f"Получено {len(cookies)} cookies")
                    
                    with open(COOKIES_FILE, 'w', encoding='utf-8') as f:
                        json.dump(cookies, f, indent=2, ensure_ascii=False)

                    logger.info(f"✅ Cookies сохранены в файл: {COOKIES_FILE}")
                    logger.info("")
                    logger.info("=" * 70)
                    logger.info("ГОТОВО! Теперь вы можете запускать основной парсер:")
                    logger.info("  python hh_parser.py")
                    logger.info("=" * 70)
                else:
                    logger.error("❌ АВТОРИЗАЦИЯ НЕ ОБНАРУЖЕНА!")
                    logger.error("Возможные причины:")
                    logger.error("1. Вы не завершили процесс входа")
                    logger.error("2. Страница не успела загрузиться")
                    logger.error("3. Профиль не отображается на странице")
                    logger.error("")
                    logger.error("Попробуйте еще раз и убедитесь, что:")
                    logger.error("- Вы видите свой профиль в правом верхнем углу")
                    logger.error("- URL изменился после входа")
                    logger.error("- Не видно кнопки 'Войти'")
                    
            except Exception as check_error:
                logger.error(f"Ошибка при проверке авторизации: {check_error}")
                logger.info("Попытка сохранить cookies в любом случае...")
                
                # Пытаемся сохранить cookies даже если проверка не удалась
                try:
                    cookies = context.cookies()
                    if len(cookies) > 0:
                        with open(COOKIES_FILE, 'w', encoding='utf-8') as f:
                            json.dump(cookies, f, indent=2, ensure_ascii=False)
                        logger.info(f"✅ Cookies сохранены ({len(cookies)} шт.)")
                        logger.info("Попробуйте запустить основной парсер - возможно всё работает")
                    else:
                        logger.error("Cookies пусты - авторизация не удалась")
                except Exception as save_error:
                    logger.error(f"Не удалось сохранить cookies: {save_error}")

            input("\nНажмите Enter для закрытия браузера...")
            browser.close()

    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
        logger.error("Попробуйте запустить скрипт еще раз")
        import traceback
        traceback.print_exc()

if __name__ == '__main__':
    first_login()