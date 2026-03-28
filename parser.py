import requests
from bs4 import BeautifulSoup
import os
import time
import re

# 1. Читаем "черный список" (те, что уже скачали другие фармеры)
def load_blacklist(filename="used_companies.txt"):
    blacklist = set()
    try:
        with open(filename, "r", encoding="utf-8") as f:
            for line in f:
                name = line.strip().upper()
                if name:
                    blacklist.add(name)
        print(f"[*] В базе отработанных (черный список): {len(blacklist)} компаний.")
    except FileNotFoundError:
        print(f"[*] Файл {filename} не найден. Скрипт создаст пустой файл и начнет с чистого листа.")
        open(filename, 'w').close()
    return blacklist

# Сохраняем свежескачанную компанию в черный список, чтобы не скачать ее завтра
def append_to_blacklist(company_name, filename="used_companies.txt"):
    with open(filename, "a", encoding="utf-8") as f:
        f.write(company_name + "\n")

BLACKLIST = load_blacklist()

# 2. Список SIC-кодов для поиска (добавь сюда нужные коды из своего списка ниш)
SIC_CODES = ["73110", "62012"]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}

def get_companies_by_sic(sic_code, page=1):
    """Парсит страницу выдачи по конкретному SIC-коду и фильтрам"""
    print(f"\n  [~] Сканируем страницу {page} для SIC {sic_code}...")
    search_url = "https://find-and-update.company-information.service.gov.uk/advanced-search/get-results"
    
    # Строгие фильтры для поиска качественных фирм
    params = {
        "companyNameExcludes": "HOLDINGS INVEST CAPITAL",
        "status": "active",
        "type": ["ltd", "private-limited-guarant-nsc-limited-exemption"],
        "incorporationFromDay": "1",
        "incorporationFromMonth": "1",
        "incorporationFromYear": "2015",
        "incorporationToDay": "1",
        "incorporationToMonth": "1",
        "incorporationToYear": "2024",
        "sicCodes": sic_code,
        "page": page
    }
    
    response = requests.get(search_url, params=params, headers=HEADERS)
    if response.status_code != 200:
        print(f"  [!] Ошибка доступа к поиску (Код: {response.status_code})")
        return []
        
    soup = BeautifulSoup(response.text, "html.parser")
    results = soup.find_all("h2", class_="govuk-heading-m")
    
    companies = []
    for result in results:
        link_tag = result.find("a", href=re.compile(r"/company/[A-Za-z0-9]{8}$"))
        if link_tag:
            raw_name = link_tag.text.upper()
            found_name = raw_name.replace("(LINK OPENS A NEW WINDOW)", "").strip()
            company_id = link_tag["href"].split("/")[-1]
            companies.append({"name": found_name, "id": company_id})
            
    return companies

def download_incorporation_pdf(company_id, company_name):
    """Переход в Filing History и скачивание PDF"""
    history_url = f"https://find-and-update.company-information.service.gov.uk/company/{company_id}/filing-history?category=incorporation"
    
    response = requests.get(history_url, headers=HEADERS)
    if response.status_code != 200:
        print("      [!] Ошибка доступа к истории.")
        return False

    soup = BeautifulSoup(response.text, "html.parser")
    rows = soup.find_all("tr")
    pdf_url = None
    
    for row in rows:
        if "Incorporation" in row.get_text(separator=" "):
            links = row.find_all("a")
            for a in links:
                if "View PDF" in a.text:
                    pdf_url = "https://find-and-update.company-information.service.gov.uk" + a["href"]
                    break
            if pdf_url:
                break
                
    if not pdf_url:
        print("      [-] Документ Incorporation не найден (или нет кнопки PDF).")
        return False
        
    print("      [~] Скачиваем PDF...")
    pdf_response = requests.get(pdf_url, headers=HEADERS, allow_redirects=True)
    
    if pdf_response.status_code == 200 and b"%PDF" in pdf_response.content[:10]:
        os.makedirs("UK_Documents", exist_ok=True)
        safe_name = "".join([c for c in company_name if c.isalpha() or c.isdigit() or c==' ']).rstrip()
        file_path = f"UK_Documents/{safe_name}_incorporation.pdf"
        
        with open(file_path, "wb") as f:
            f.write(pdf_response.content)
            
        print(f"      [V] Успех! Сохранено: {file_path}")
        return True
    else:
        print("      [!] Не удалось скачать файл. Сервер вернул ошибку.")
        return False

def main():
    # Перебираем наши ниши (SIC коды)
    for sic in SIC_CODES:
        print(f"\n=========================================")
        print(f"[*] НАЧИНАЕМ ПОИСК ПО SIC КОДУ: {sic}")
        print(f"=========================================")
        
        page = 1
        while True:
            companies_on_page = get_companies_by_sic(sic, page)
            
            if not companies_on_page:
                print(f"[*] Результаты по SIC {sic} закончились на странице {page}.")
                break
                
            for company in companies_on_page:
                name = company["name"]
                
                # Самая главная проверка - есть ли она в txt файле?
                if name in BLACKLIST:
                    print(f"  [-] ПРОПУСК (отработана другими): {name}")
                    continue
                    
                print(f"\n  [+] НАШЛИ НОВУЮ: {name} (ID: {company['id']})")
                
                # Пытаемся скачать
                success = download_incorporation_pdf(company["id"], name)
                
                if success:
                    # Заносим в базу, чтобы больше не трогать
                    BLACKLIST.add(name)
                    append_to_blacklist(name)
                    
                # Пауза, чтобы реестр нас не забанил
                time.sleep(3)
                
            page += 1
            
    print("\n[V] Глобальный поиск завершен!")

if __name__ == "__main__":
    main()