#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Парсер работодателей с hh.uz
Автоматически собирает информацию о работодателях с активными вакансиями
и обновляет данные в Google Sheets
"""

import json
import time
import logging
import os
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from collections import defaultdict

from playwright.sync_api import sync_playwright, Page, Browser
import gspread
from oauth2client.service_account import ServiceAccountCredentials

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('errors.log', encoding='utf-8')
    ]
)
logger = logging.getLogger(__name__)


class HHParser:
    """Основной класс парсера hh.uz"""

    def __init__(self, headless: bool = True, slow_mo: int = 0):
        self.cookies_file = 'hh_cookies.json'
        self.credentials_file = 'credentials.json'
        self.email = 'barradach90@gmail.com'
        self.spreadsheet_url = 'https://docs.google.com/spreadsheets/d/1btyzATZKDsisuoYoEWxVgbHV4tBJOv2CpFNBgQKrWD4/edit'
        self.sheet_name = 'Avto'
        
        # Параметры браузера
        self.headless = headless
        self.slow_mo = slow_mo

        self.browser: Optional[Browser] = None
        self.page: Optional[Page] = None
        self.gc: Optional[gspread.Client] = None
        self.worksheet = None

    def login_to_hh(self, headless: bool = False) -> bool:
        """
        Авторизация на hh.uz
        Использует сохраненные cookies или требует ручной авторизации

        Args:
            headless: Запуск браузера в headless режиме (по умолчанию False для отладки)
        """
        logger.info("Начало авторизации на hh.uz")

        try:
            playwright = sync_playwright().start()
            self.browser = playwright.chromium.launch(
                headless=self.headless,
                slow_mo=self.slow_mo
            )
            context = self.browser.new_context()

            # Загрузка cookies если они есть
            if os.path.exists(self.cookies_file):
                logger.info(f"Загрузка cookies из {self.cookies_file}")
                with open(self.cookies_file, 'r') as f:
                    cookies = json.load(f)
                    context.add_cookies(cookies)

            self.page = context.new_page()
            self.page.goto('https://hh.uz', wait_until='networkidle')
            time.sleep(3)

            # Проверка авторизации (несколько вариантов)
            is_logged_in = False
            
            # Вариант 1: кнопка профиля соискателя
            if self.page.query_selector('a[data-qa="mainmenu_applicantProfile"]'):
                is_logged_in = True
                logger.info("✅ Найден профиль соискателя")
            
            # Вариант 2: проверка отсутствия кнопки "Войти"
            elif not self.page.query_selector('a[data-qa="login"]'):
                is_logged_in = True
                logger.info("✅ Кнопка 'Войти' отсутствует - похоже вы авторизованы")
            
            # Вариант 3: проверка URL или других элементов
            elif 'applicant' in self.page.url or self.page.query_selector('[data-qa="mainmenu_myResumes"]'):
                is_logged_in = True
                logger.info("✅ Обнаружена авторизация")
            
            if is_logged_in:
                logger.info("Успешная авторизация (cookies действительны)")
                return True

            logger.info("Требуется новая авторизация")
            logger.info("=" * 60)
            logger.warning("ВНИМАНИЕ: Откроется браузер для авторизации на hh.uz")
            logger.warning("Пожалуйста, авторизуйтесь ВРУЧНУЮ любым доступным способом:")
            logger.warning("  - Email (если придет письмо)")
            logger.warning("  - SMS (если доступно)")
            logger.warning("  - Или другой метод, который предложит hh.uz")
            logger.warning("После успешной авторизации нажмите Enter в консоли...")
            logger.info("=" * 60)

            # Переход на страницу входа
            try:
                login_button = self.page.query_selector('a[data-qa="login"]')
                if login_button:
                    login_button.click()
                    time.sleep(3)

                # Попытка ввода email (необязательно, можно сделать вручную)
                email_input = self.page.query_selector('input[data-qa="login-input-username"]')
                if email_input:
                    logger.info(f"Автоматический ввод email: {self.email}")
                    email_input.fill(self.email)
                    time.sleep(1)

                    # Нажатие кнопки "Войти"
                    submit_button = self.page.query_selector('button[data-qa="account-login-submit"]')
                    if submit_button:
                        submit_button.click()
                        time.sleep(5)

                logger.info("Проверьте браузер и выберите метод авторизации")
                logger.info("Если не пришло письмо - попробуйте SMS или другой метод")
            except Exception as e:
                logger.warning(f"Автоматический ввод не удался: {e}")
                logger.warning("Пожалуйста, авторизуйтесь вручную в браузере")

            input("\nНажмите Enter после того, как УСПЕШНО авторизуетесь в браузере: ")
            time.sleep(3)
            
            # Перезагружаем страницу для обновления контекста
            try:
                self.page.reload(wait_until='networkidle')
                time.sleep(2)
            except:
                pass

            # Проверка успешной авторизации (несколько вариантов)
            is_logged_in = False
            
            if self.page.query_selector('a[data-qa="mainmenu_applicantProfile"]'):
                is_logged_in = True
                logger.info("✅ Найден профиль соискателя")
            elif not self.page.query_selector('a[data-qa="login"]'):
                is_logged_in = True
                logger.info("✅ Кнопка 'Войти' отсутствует")
            elif 'applicant' in self.page.url or self.page.query_selector('[data-qa="mainmenu_myResumes"]'):
                is_logged_in = True
                logger.info("✅ Обнаружена авторизация по другим признакам")
            
            if is_logged_in:
                logger.info("Авторизация успешна!")

                # Сохранение cookies
                cookies = context.cookies()
                with open(self.cookies_file, 'w') as f:
                    json.dump(cookies, f)
                logger.info(f"Cookies сохранены в {self.cookies_file}")

                return True
            else:
                logger.error("Авторизация не удалась")
                return False

        except Exception as e:
            logger.error(f"Ошибка при авторизации: {e}")
            return False

    def parse_vacancies(self) -> List[Dict]:
        """
        Парсинг всех вакансий по Узбекистану
        Возвращает список всех вакансий
        """
        logger.info("Начало парсинга вакансий")

        all_vacancies = []
        base_url = 'https://hh.uz/search/vacancy?area=2759'
        page_num = 0

        try:
            while True:
                url = f"{base_url}&page={page_num}"
                logger.info(f"Парсинг страницы {page_num}: {url}")

                self.page.goto(url, wait_until='networkidle')
                time.sleep(2)

                # Проверка наличия вакансий на странице
                vacancy_items = self.page.query_selector_all('div[data-qa="vacancy-serp__vacancy"]')

                if not vacancy_items:
                    logger.info(f"Вакансии закончились на странице {page_num}")
                    break

                logger.info(f"Найдено {len(vacancy_items)} вакансий на странице {page_num}")

                for item in vacancy_items:
                    try:
                        # Извлечение данных вакансии
                        title_elem = item.query_selector('a[data-qa="serp-item__title"]')
                        company_elem = item.query_selector('a[data-qa="vacancy-serp__vacancy-employer"]')
                        location_elem = item.query_selector('div[data-qa="vacancy-serp__vacancy-address"]')

                        if not title_elem or not company_elem:
                            continue

                        vacancy_title = title_elem.inner_text().strip()
                        vacancy_url = title_elem.get_attribute('href')
                        company_name = company_elem.inner_text().strip()
                        company_url = company_elem.get_attribute('href')

                        # Извлечение ID работодателя из URL
                        employer_id = None
                        if company_url:
                            try:
                                employer_id = company_url.split('/employer/')[1].split('?')[0]
                            except:
                                pass

                        # Регион
                        region = location_elem.inner_text().strip() if location_elem else ""
                        # Убираем лишнюю информацию (метро, адрес)
                        if region:
                            region = region.split(',')[0].strip()

                        vacancy = {
                            'title': vacancy_title,
                            'url': vacancy_url,
                            'employer_name': company_name,
                            'employer_id': employer_id,
                            'employer_url': company_url,
                            'region': region
                        }

                        all_vacancies.append(vacancy)

                    except Exception as e:
                        logger.error(f"Ошибка при парсинге вакансии: {e}")
                        continue

                # Проверка наличия следующей страницы
                next_button = self.page.query_selector('a[data-qa="pager-next"]')
                if not next_button:
                    logger.info("Достигнута последняя страница")
                    break

                page_num += 1
                time.sleep(1.5)  # Задержка между запросами

                # Ограничение для безопасности (максимум 150 страниц)
                if page_num >= 150:
                    logger.warning("Достигнут лимит страниц (150)")
                    break

            logger.info(f"Парсинг завершен. Всего найдено вакансий: {len(all_vacancies)}")
            return all_vacancies

        except Exception as e:
            logger.error(f"Критическая ошибка при парсинге вакансий: {e}")
            return all_vacancies

    def group_by_employer(self, vacancies: List[Dict]) -> Dict:
        """
        Группировка вакансий по работодателям
        Возвращает словарь с информацией по каждому работодателю
        """
        logger.info("Группировка вакансий по работодателям")

        employers = defaultdict(lambda: {
            'vacancies': [],
            'regions': set(),
            'employer_url': None,
            'employer_id': None
        })

        for vacancy in vacancies:
            employer_name = vacancy['employer_name']

            employers[employer_name]['vacancies'].append({
                'title': vacancy['title'],
                'url': vacancy['url'],
                'region': vacancy['region']
            })

            if vacancy['region']:
                employers[employer_name]['regions'].add(vacancy['region'])

            if not employers[employer_name]['employer_url']:
                employers[employer_name]['employer_url'] = vacancy['employer_url']
                employers[employer_name]['employer_id'] = vacancy['employer_id']

        # Преобразование set в list для регионов
        for employer_name in employers:
            employers[employer_name]['regions'] = sorted(list(employers[employer_name]['regions']))

        logger.info(f"Найдено уникальных работодателей: {len(employers)}")
        return dict(employers)

    def extract_contacts(self, employers: Dict) -> Dict:
        """
        Извлечение контактов для каждого работодателя
        Открывает первую вакансию и ищет кнопку "Связаться"
        """
        logger.info("Начало извлечения контактов")

        for idx, (employer_name, data) in enumerate(employers.items(), 1):
            logger.info(f"[{idx}/{len(employers)}] Обработка: {employer_name}")

            data['contacts'] = {
                'fio': '',
                'phone': '',
                'telegram': ''
            }

            if not data['vacancies']:
                continue

            # Берем первую вакансию
            vacancy_url = data['vacancies'][0]['url']

            try:
                self.page.goto(vacancy_url, wait_until='networkidle')
                time.sleep(2)

                # Поиск кнопки "Связаться"
                contact_button = self.page.query_selector('button[data-qa="vacancy-serp__vacancy_contacts"]')

                if not contact_button:
                    # Альтернативный селектор
                    contact_button = self.page.query_selector('button[data-qa="vacancy-contacts-call-tracking"]')

                if contact_button:
                    logger.info(f"  Найдена кнопка 'Связаться' для {employer_name}")
                    contact_button.click()
                    time.sleep(2)

                    # Извлечение данных из popup
                    fio_elem = self.page.query_selector('div[data-qa="vacancy-contacts__fio"]')
                    phone_elem = self.page.query_selector('span[data-qa="vacancy-contacts__phone-number"]')
                    telegram_elem = self.page.query_selector('div[data-qa="vacancy-contacts__phone-comment"]')

                    if fio_elem:
                        data['contacts']['fio'] = fio_elem.inner_text().strip()

                    if phone_elem:
                        data['contacts']['phone'] = phone_elem.inner_text().strip()

                    if telegram_elem:
                        data['contacts']['telegram'] = telegram_elem.inner_text().strip()

                    logger.info(f"  Контакты извлечены: {data['contacts']}")
                    
                    # ВАЖНО: Закрываем popup после получения данных
                    try:
                        # Способ 1: Нажимаем ESC
                        self.page.keyboard.press('Escape')
                        time.sleep(0.5)
                    except:
                        # Способ 2: Кликаем вне popup (на затемнённую область)
                        try:
                            overlay = self.page.query_selector('.bloko-modal-overlay')
                            if overlay:
                                overlay.click()
                                time.sleep(0.5)
                        except:
                            pass
                else:
                    logger.info(f"  Кнопка 'Связаться' не найдена для {employer_name}")

                time.sleep(1)  # Задержка между запросами

            except Exception as e:
                logger.error(f"  Ошибка при извлечении контактов для {employer_name}: {e}")
                continue

        logger.info("Извлечение контактов завершено")
        return employers

    def connect_to_google_sheets(self) -> bool:
        """
        Подключение к Google Sheets через Service Account
        """
        logger.info("Подключение к Google Sheets")

        try:
            scope = [
                'https://spreadsheets.google.com/feeds',
                'https://www.googleapis.com/auth/drive'
            ]

            credentials = ServiceAccountCredentials.from_json_keyfile_name(
                self.credentials_file,
                scope
            )

            self.gc = gspread.authorize(credentials)

            # Открытие таблицы
            spreadsheet = self.gc.open_by_url(self.spreadsheet_url)
            self.worksheet = spreadsheet.worksheet(self.sheet_name)

            logger.info(f"Успешное подключение к таблице: {self.sheet_name}")
            return True

        except Exception as e:
            logger.error(f"Ошибка подключения к Google Sheets: {e}")
            return False

    def update_google_sheet(self, employers: Dict):
        """
        Обновление данных в Google Sheets
        """
        logger.info("Начало обновления Google Sheets")

        try:
            # Получение всех существующих данных
            all_values = self.worksheet.get_all_values()

            # Первая строка - заголовки, пропускаем
            existing_employers = {}
            for idx, row in enumerate(all_values[1:], start=2):  # Начинаем с 2 (т.к. 1 - заголовки)
                if len(row) > 0 and row[0]:  # Проверяем, что есть название
                    employer_name = row[0].strip()
                    existing_employers[employer_name] = idx

            logger.info(f"В таблице найдено работодателей: {len(existing_employers)}")

            # Подготовка данных для batch update
            updates = []

            for employer_name, data in employers.items():
                vacancy_count = len(data['vacancies'])
                regions = ', '.join(data['regions']) if data['regions'] else ''

                # Формирование примечания со списком вакансий
                note_text = '\n'.join([
                    f"- {v['title']} ({v['region']}): {v['url']}"
                    for v in data['vacancies']
                ])

                # Подготовка данных строки
                row_data = [
                    employer_name,  # A: Название
                    vacancy_count,  # B: Открытые вакансии
                    'База обзвона',  # C: Стадия
                    '',  # D: Общий телефон (не трогаем)
                    '',  # E: Телефон рук. (не трогаем)
                    '',  # F: Имя рук. (не трогаем)
                    data['contacts']['phone'],  # G: Телефон HR
                    data['contacts']['fio'],  # H: Имя HR
                    data['contacts']['telegram'],  # I: Юзернейм
                    'Hh.uz',  # J: Источник сделки
                    '',  # K: Тариф (не трогаем)
                    '',  # L: Скидка (не трогаем)
                    '',  # M: Итоговая сумма (не трогаем)
                    regions  # N: Регион
                ]

                if employer_name in existing_employers:
                    # Обновление существующей строки
                    row_idx = existing_employers[employer_name]

                    # Обновляем только нужные колонки
                    updates.append({
                        'range': f'B{row_idx}',
                        'values': [[vacancy_count]]
                    })
                    updates.append({
                        'range': f'G{row_idx}:I{row_idx}',
                        'values': [[
                            data['contacts']['phone'],
                            data['contacts']['fio'],
                            data['contacts']['telegram']
                        ]]
                    })
                    updates.append({
                        'range': f'N{row_idx}',
                        'values': [[regions]]
                    })

                    # Обновление примечания для ячейки B
                    try:
                        cell = self.worksheet.cell(row_idx, 2)  # Колонка B
                        if vacancy_count == 0:
                            note_text = "На данный момент нет открытых вакансий"
                        self.worksheet.update_note(f'B{row_idx}', note_text)
                    except Exception as e:
                        logger.error(f"Ошибка при обновлении примечания: {e}")

                    logger.info(f"  Обновлен: {employer_name} ({vacancy_count} вакансий)")

                else:
                    # Добавление новой строки
                    next_row = len(all_values) + 1

                    updates.append({
                        'range': f'A{next_row}:N{next_row}',
                        'values': [row_data]
                    })

                    logger.info(f"  Добавлен: {employer_name} ({vacancy_count} вакансий)")

                    # Добавляем строку в список для обновления примечаний
                    all_values.append(row_data)

                    # Добавление примечания
                    try:
                        time.sleep(0.5)  # Задержка для API
                        self.worksheet.update_note(f'B{next_row}', note_text)
                    except Exception as e:
                        logger.error(f"Ошибка при добавлении примечания: {e}")

            # Обработка работодателей без вакансий (которые были в таблице, но не в парсинге)
            parsed_employer_names = set(employers.keys())
            for existing_name, row_idx in existing_employers.items():
                if existing_name not in parsed_employer_names:
                    logger.info(f"  Работодатель '{existing_name}' больше не имеет вакансий")

                    updates.append({
                        'range': f'B{row_idx}',
                        'values': [[0]]
                    })

                    try:
                        self.worksheet.update_note(f'B{row_idx}', "На данный момент нет открытых вакансий")
                    except Exception as e:
                        logger.error(f"Ошибка при обновлении примечания: {e}")

            # Batch update
            if updates:
                logger.info(f"Выполнение batch update ({len(updates)} операций)")
                self.worksheet.batch_update(updates)

            logger.info("Обновление Google Sheets завершено успешно")

        except Exception as e:
            logger.error(f"Критическая ошибка при обновлении Google Sheets: {e}")
            raise

    def run(self):
        """
        Основной метод запуска парсера
        """
        start_time = datetime.now()
        logger.info("=" * 60)
        logger.info(f"ЗАПУСК ПАРСЕРА HH.UZ - {start_time}")
        logger.info("=" * 60)

        try:
            # 1. Авторизация
            if not self.login_to_hh():
                logger.error("Не удалось авторизоваться. Завершение работы.")
                return

            # 2. Парсинг вакансий
            vacancies = self.parse_vacancies()
            if not vacancies:
                logger.warning("Не найдено ни одной вакансии")
                return

            # 3. Группировка по работодателям
            employers = self.group_by_employer(vacancies)

            # 4. Извлечение контактов
            employers = self.extract_contacts(employers)

            # 5. Подключение к Google Sheets
            if not self.connect_to_google_sheets():
                logger.error("Не удалось подключиться к Google Sheets. Завершение работы.")
                return

            # 6. Обновление таблицы
            self.update_google_sheet(employers)

            end_time = datetime.now()
            duration = end_time - start_time

            logger.info("=" * 60)
            logger.info(f"ПАРСИНГ ЗАВЕРШЕН УСПЕШНО")
            logger.info(f"Время выполнения: {duration}")
            logger.info(f"Обработано вакансий: {len(vacancies)}")
            logger.info(f"Обработано работодателей: {len(employers)}")
            logger.info("=" * 60)

        except Exception as e:
            logger.error(f"КРИТИЧЕСКАЯ ОШИБКА: {e}")
            raise

        finally:
            # Закрытие браузера
            if self.browser:
                self.browser.close()
                logger.info("Браузер закрыт")


if __name__ == '__main__':
    # headless=False - видимый браузер для отладки
    # slow_mo=500 - замедление действий на 500мс (чтобы видеть что происходит)
    # Для продакшна измените на: headless=True, slow_mo=0
    parser = HHParser(headless=False, slow_mo=500)
    parser.run()