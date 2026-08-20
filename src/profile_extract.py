import csv
import time
import urllib.parse
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

from browser import create_stealth_browser, human_scroll, check_anti_bot_checkpoint
from linkedin_login import LinkedinLoginManager
from config import INITIAL_DATA_PATH, ELEMENT_WAIT, EXTRACTION_SLEEP, MAX_PAGES, CHROME_PROFILE_NAME, BROWSER_PROFILE_PATH
from logger import get_custom_logger

logger = get_custom_logger("Stage1Harvester")

# Original XPaths
XPATHS_SEARCH = {
    "results_container": '//div[@role="list"]/div',
    "name": './/a[contains(@href, "/in/")]',
    "url": './/a[contains(@href, "/in/")]',
    "headline": './div/div/a/div/div/div/div/p/span',
    "next_page_btn": '//button[@aria-label="Next"] | //button[@data-testid="pagination-controls-next-button-visible"]'
}

def harvest_graduates(institution: str, max_pages: int = MAX_PAGES, dispatch_to_celery: bool = True):
    driver = create_stealth_browser(profile_path=BROWSER_PROFILE_PATH, profile_name=CHROME_PROFILE_NAME)
    if not driver:
        logger.error("Could not initialize browser driver.")
        return []

    harvested = []
    
    try:
        # 1. Enforce automated login check
        login_manager = LinkedinLoginManager()
        is_authenticated = login_manager.login_with_driver(driver)
        if not is_authenticated:
            logger.error("Authentication failed. Aborting extraction.")
            return []

        # 2. Navigate to search query
        encoded_query = urllib.parse.quote(f'"{institution}"')
        base_search_url = f"https://www.linkedin.com/search/results/people/?keywords={encoded_query}&origin=SWITCH_SEARCH_VERTICAL"
        
        logger.info(f"Navigating to LinkedIn search for: {institution}")
        driver.get(base_search_url)
        time.sleep(EXTRACTION_SLEEP + 2)

        current_page = 1
        while current_page <= max_pages:
            logger.info(f"--- Processing Search Page {current_page}/{max_pages} ---")
            
            if check_anti_bot_checkpoint(driver):
                logger.error("Anti-bot challenge detected. Halting search.")
                break

            human_scroll(driver, min_steps=2, max_steps=4)

            try:
                WebDriverWait(driver, ELEMENT_WAIT).until(
                    EC.presence_of_all_elements_located((By.XPATH, XPATHS_SEARCH["results_container"]))
                )
            except Exception:
                logger.warning(f"No more results found on page {current_page}.")
                break

            cards = driver.find_elements(By.XPATH, XPATHS_SEARCH["results_container"])
            page_extracted = 0

            for card in cards:
                try:
                    name_nodes = card.find_elements(By.XPATH, XPATHS_SEARCH["name"])
                    url_nodes = card.find_elements(By.XPATH, XPATHS_SEARCH["url"])
                    
                    if not name_nodes or not url_nodes:
                        continue

                    raw_url = url_nodes[0].get_attribute("href")
                    clean_url = raw_url.split("?")[0] if raw_url else ""
                    name = name_nodes[0].text.strip().split('\n')[0].strip()

                    headline_nodes = card.find_elements(By.XPATH, XPATHS_SEARCH["headline"])
                    headline = headline_nodes[0].text.strip() if headline_nodes else ""

                    if clean_url and "/in/" in clean_url and name and name != "LinkedIn Member":
                        entry = {
                            "institution": institution,
                            "name": name,
                            "profile_url": clean_url,
                            "headline": headline
                        }
                        if entry not in harvested:
                            harvested.append(entry)
                            page_extracted += 1
                except Exception as parse_err:
                    logger.debug(f"Row parsing skipped: {parse_err}")
                    continue

            logger.info(f"Extracted {page_extracted} profiles from page {current_page}")

            # Pagination handling
            next_btns = driver.find_elements(By.XPATH, XPATHS_SEARCH["next_page_btn"])
            if next_btns and next_btns[0].is_enabled():
                driver.execute_script("arguments[0].click();", next_btns[0])
                current_page += 1
                time.sleep(EXTRACTION_SLEEP + 2)
            else:
                current_page += 1
                if current_page <= max_pages:
                    driver.get(f"{base_search_url}&page={current_page}")
                    time.sleep(EXTRACTION_SLEEP + 2)
                else:
                    break

    finally:
        driver.quit()

    if harvested:
        with open(INITIAL_DATA_PATH, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=["institution", "name", "profile_url", "headline"])
            writer.writeheader()
            writer.writerows(harvested)
        logger.info(f"Saved {len(harvested)} records to {INITIAL_DATA_PATH}")

    return harvested