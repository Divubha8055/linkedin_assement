# import os
# import csv
# import time
# import threading
# from selenium.webdriver.common.by import By
# from celery_app import app
# from browser import create_stealth_browser, check_anti_bot_checkpoint, human_scroll
# from config import FINAL_DATA_PATH, EXTRACTION_SLEEP
# from logger import get_custom_logger

# logger = get_custom_logger("CeleryProfileWorker")
# csv_lock = threading.Lock()

# # Worker-level persistent driver instance
# _driver = None

# def get_shared_driver():
#     global _driver
#     if _driver is None:
#         _driver = create_stealth_browser()
#     return _driver

# XPATHS_DEEP = {
#     "headline": '//div[contains(@class, "text-body-medium")]',
#     "location": '//span[contains(@class, "text-body-small") and contains(@class, "inline t-black--light")]',
#     "about": '//div[@id="about"]/following-sibling::div[1]//span[@aria-hidden="true"]',
#     "current_role": '//div[@id="experience"]/following-sibling::div[1]//ul/li[1]//span[@aria-hidden="true"]',
#     "education_list": '//div[@id="education"]/following-sibling::div[1]//ul/li'
# }

# @app.task(bind=True, max_retries=3, default_retry_delay=45)
# def scrape_profile_details(self, institution: str, name: str, profile_url: str):
#     logger.info(f"Scraping profile details for: {name} | {profile_url}")
#     driver = get_shared_driver()

#     try:
#         driver.get(profile_url)
#         time.sleep(EXTRACTION_SLEEP)

#         if check_anti_bot_checkpoint(driver):
#             logger.error("Hit challenge checkpoint. Retrying profile via Celery backoff.")
#             raise self.retry(exc=Exception("Anti-bot Challenge Detected"))

#         human_scroll(driver, min_steps=2, max_steps=4)

#         # 1. Headline & Location
#         headline_el = driver.find_elements(By.XPATH, XPATHS_DEEP["headline"])
#         headline = headline_el[0].text.strip() if headline_el else ""

#         loc_el = driver.find_elements(By.XPATH, XPATHS_DEEP["location"])
#         location = loc_el[0].text.strip() if loc_el else ""

#         # 2. About section
#         about_el = driver.find_elements(By.XPATH, XPATHS_DEEP["about"])
#         about = about_el[0].text.strip().replace("\n", " ") if about_el else ""

#         # 3. Current Experience
#         curr_role_el = driver.find_elements(By.XPATH, XPATHS_DEEP["current_role"])
#         current_role = curr_role_el[0].text.strip() if curr_role_el else ""

#         # 4. Education (Filter for targeted institution)
#         degree = ""
#         edu_cards = driver.find_elements(By.XPATH, XPATHS_DEEP["education_list"])
#         for card in edu_cards:
#             text = card.text
#             if institution.lower() in text.lower():
#                 degree = text.replace("\n", " | ")
#                 break
#         if not degree and edu_cards:
#             degree = edu_cards[0].text.replace("\n", " | ")

#         record = {
#             "institution": institution,
#             "name": name,
#             "profile_url": profile_url,
#             "headline": headline,
#             "location": location,
#             "current_company": current_role,
#             "education_details": degree,
#             "about": about[:250]
#         }

#         # Safe append to CSV
#         with csv_lock:
#             exists = os.path.exists(FINAL_DATA_PATH)
#             with open(FINAL_DATA_PATH, "a", newline="", encoding="utf-8") as f:
#                 writer = csv.DictWriter(f, fieldnames=list(record.keys()))
#                 if not exists:
#                     writer.writeheader()
#                 writer.writerow(record)

#         logger.info(f"Successfully processed profile: {name}")
#         return record

#     except Exception as exc:
#         logger.error(f"Error scraping {profile_url}: {exc}")
#         raise self.retry(exc=exc)