from playwright.sync_api import sync_playwright
import json
import time

with sync_playwright() as p:
    browser = p.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    
    print("Открываю браузер...")
    print("Вручную открой hh.uz и авторизуйся")
    print()
    
    # Просто открываем пустую страницу, дальше вручную
    page.goto('about:blank')
    
    print("Инструкция:")
    print("1. В адресной строке браузера введи: hh.uz")
    print("2. Авторизуйся")
    print("3. Вернись сюда и нажми Enter")
    
    input("\nНажми Enter после авторизации: ")
    
    cookies = context.cookies()
    
    with open('hh_cookies.json', 'w', encoding='utf-8') as f:
        json.dump(cookies, f, indent=2)
    
    print(f"✅ Сохранено {len(cookies)} cookies")
    
    input("Нажми Enter чтобы закрыть...")
    browser.close()