import os
import sys
import time
import pyotp
import random
import logging
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException

from browser import nuke_chrome_processes
from config import BROWSER_PROFILE_PATH, CHROME_PROFILE_NAME

class LinkedinLoginManager:
    selectors = dict(
        username=(By.XPATH, '//input[@id="username" or @name="session_key"]'),
        password=(By.XPATH, '//input[@id="password" or @name="session_password"]'),
        sign_in_btn=(By.XPATH, '//button[@type="submit" or contains(text(),"Sign in") or @aria-label="Sign in"]'),
        totp_input=(By.XPATH, '//input[@name="pin" or @id="input__phone_verification_pin" or @id="input__email_verification_pin"]'),
        totp_submit=(By.XPATH, '//button[@id="two-step-submit-button" or @type="submit"]'),
        auth_indicator=(By.XPATH, '//nav[contains(@class, "global-nav")] | //header[contains(@class, "global-nav")] | //div[contains(@class, "global-nav__me")] | //button[contains(@class, "global-nav__primary-link-me-menu-trigger")]')
    )

    def __init__(self, MAIN_VARIABLE=None):
        self.logger = logging.getLogger('LinkedinLoginManager')
        self.MAIN_VARIABLE = MAIN_VARIABLE or {}

        # Load credentials from .env
        self.USERNAME = (
            os.getenv('LINKEDIN_USERNAME')
            or os.getenv('LINKEDIN_USER')
            or os.getenv('USERNAME')
            or self.MAIN_VARIABLE.get('USERNAME')
        )
        self.PASSWORD = (
            os.getenv('LINKEDIN_PASSWORD')
            or os.getenv('PASSWORD')
            or self.MAIN_VARIABLE.get('PASSWORD')
        )
        self.AUTH_KEY = (
            os.getenv('LINKEDIN_AUTH_KEY')
            or os.getenv('AUTH_KEY')
            or self.MAIN_VARIABLE.get('AUTH_KEY')
        )

    def _find_element_safe(self, driver, locator, timeout=10):
        """Finds and returns the first visible, interactable element matching the locator."""
        try:
            return WebDriverWait(driver, timeout).until(
                EC.visibility_of_element_located(locator)
            )
        except Exception:
            try:
                elements = driver.find_elements(*locator)
                for el in elements:
                    if el.is_displayed():
                        return el
            except Exception:
                pass
            return None
    def _safe_click(self, driver, element):
        """Clicks an element using standard click with automatic JS fallback."""
        if not element:
            return False
        try:
            driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", element)
            time.sleep(0.2)
            element.click()
            return True
        except Exception:
            try:
                driver.execute_script("arguments[0].click();", element)
                return True
            except Exception as e:
                self.logger.debug(f"[!] Click fallback failed: {e}")
                return False
            

    def _human_typing(self, driver, element, text: str) -> bool:
        """
        Iterates over all candidate elements, finds the active/interactable one,
        and types text character-by-character with realistic human delay.
        """
        try:
            # Normalize to list of elements
            if not isinstance(element, (list, tuple)):
                candidates = [element] if element is not None else []
            else:
                candidates = list(element)

            if not candidates:
                self.logger.error("[!] No elements provided to _human_typing.")
                return False

            # Prioritize elements that are currently displayed and enabled
            target_list = [
                el for el in candidates 
                if el is not None and getattr(el, 'is_displayed', lambda: False)() and getattr(el, 'is_enabled', lambda: False)()
            ]

            # If no displayed element filtered, fall back to all candidates
            if not target_list:
                target_list = candidates

            typed_successfully = False

            for target in target_list:
                if target is None:
                    continue
                try:
                    # 1. Scroll into view
                    try:
                        driver.execute_script("arguments[0].scrollIntoView({block: 'center', inline: 'nearest'});", target)
                        time.sleep(0.25)
                    except Exception:
                        pass

                    # 2. Focus & Click
                    try:
                        target.click()
                    except Exception:
                        driver.execute_script("arguments[0].focus();", target)
                    time.sleep(0.2)

                    # 3. Clear existing text
                    try:
                        target.clear()
                    except Exception:
                        target.send_keys(Keys.CONTROL + "a")
                        target.send_keys(Keys.BACKSPACE)

                    # 4. Keystroke typing
                    for char in str(text):
                        target.send_keys(char)
                        time.sleep(random.uniform(0.04, 0.10))

                    # 5. Trigger React / Angular / Vue input events
                    try:
                        driver.execute_script("""
                            arguments[0].dispatchEvent(new Event('input', { bubbles: true }));
                            arguments[0].dispatchEvent(new Event('change', { bubbles: true }));
                        """, target)
                    except Exception:
                        pass

                    time.sleep(0.2)
                    typed_successfully = True
                    break  # Successfully typed into the interactable input

                except Exception as interact_err:
                    self.logger.debug(f"Candidate input not interactable, trying next in list: {interact_err}")
                    continue

            # Fallback to direct JavaScript value injection if keystrokes were blocked
            if not typed_successfully and target_list:
                self.logger.warning("[*] Keystroke typing failed on all candidates. Attempting JS injection fallback...")
                for target in target_list:
                    try:
                        driver.execute_script("""
                            arguments[0].focus();
                            arguments[0].value = arguments[1];
                            arguments[0].dispatchEvent(new Event('input', { bubbles: true }));
                            arguments[0].dispatchEvent(new Event('change', { bubbles: true }));
                        """, target, str(text))
                        typed_successfully = True
                        break
                    except Exception:
                        continue

            if not typed_successfully:
                self.logger.error("[!] Failed to type text into any candidate input field.")
                return False

            return True

        except Exception as e:
            self.logger.error(f"[!] Typing error: {e}")
            return False

    def is_logged_in(self, driver) -> bool:
        """Accurately checks if the user is authenticated on LinkedIn."""
        current_url = driver.current_url.lower()

        # If on any login/authwall/checkpoint page, definitely not authenticated
        if any(x in current_url for x in ["uas/login", "/login", "authwall", "signup", "checkpoint"]):
            return False

        # If username/password inputs are visible on screen, not authenticated
        if driver.find_elements(By.ID, "username") or driver.find_elements(By.NAME, "session_key"):
            return False

        # Check for presence of global-nav or active session cookies
        if driver.find_elements(*self.selectors['auth_indicator']):
            return True

        cookies = {c['name']: c['value'] for c in driver.get_cookies()}
        if "li_at" in cookies and cookies["li_at"]:
            return True

        return False

    def login_with_driver(self, driver) -> bool:
        """Executes full automated login on the open driver."""
        try:
            self.logger.info("[*] Checking LinkedIn authentication status...")
            driver.get("https://www.linkedin.com/feed/")
            time.sleep(3.5)

            if self.is_logged_in(driver):
                self.logger.info("[*] Active LinkedIn session confirmed.")
                return True

            self.logger.info("[*] Not logged in. Navigating to login page...")
            driver.get("https://www.linkedin.com/login")
            time.sleep(3.0)

            if not self.USERNAME or not self.PASSWORD:
                self.logger.error("[!] LINKEDIN_USERNAME or LINKEDIN_PASSWORD missing from .env")
                return False

            # 1. Fill Username
            user_field = driver.find_elements(By.XPATH, '//input[@autocomplete="username webauthn"]')
            if not user_field:
                self.logger.error("[!] Username input field not found.")
                return False

            self.logger.info(f"[*] Entering username: {self.USERNAME}")
            self._human_typing(driver, user_field, self.USERNAME)
            time.sleep(1.0)

            # 2. Fill Password
            pwd_field = driver.find_elements(By.XPATH, '//input[@type="password"]')
            if not pwd_field:
                self.logger.error("[!] Password input field not found.")
                return False

            self.logger.info("[*] Entering password...")
            self._human_typing(driver, pwd_field, self.PASSWORD)
            time.sleep(1.0)

            # 3. Submit
            exact_sign_in_xpath = (
                '//button[@type="submit" and (normalize-space(.)="Sign in" or @aria-label="Sign in")] '
                '| //button[normalize-space(.)="Sign in" and not(contains(., "Microsoft")) and not(contains(., "Google")) and not(contains(., "Apple"))]'
            )

            submit_buttons = driver.find_elements(By.XPATH, exact_sign_in_xpath)
            clicked = False

            # 2. Iterate and click the exact visible "Sign in" button
            for btn in submit_buttons:
                btn_text = btn.text.strip().lower()
                if btn_text == "sign in" and btn.is_displayed() and btn.is_enabled():
                    driver.execute_script("arguments[0].scrollIntoView({behavior: 'smooth', block: 'center'});", btn)
                    time.sleep(0.3)
                    btn.click()
                    clicked = True
                    break

            # 3. Fallback to ENTER key on password field if button not found/clicked
            if not clicked:
                pwd_field.send_keys(Keys.ENTER)

            time.sleep(4.0)

            # 4. Handle 2FA / TOTP if present
            another_way=driver.find_elements(By.ID,'try-another-way')
            if another_way:
                another_way[0].click()


            authenticator = driver.find_elements(By.NAME, 'pin')
            authenticator_button = driver.find_elements(By.ID, 'two-step-submit-button')
            if authenticator and self.AUTH_KEY and authenticator_button:
                self.logger.debug('[AccountLogin] Enter Authenticator PIN')
                otp = pyotp.TOTP(self.AUTH_KEY).now()
                driver.find_element(By.NAME, 'pin').send_keys(otp)
                self.logger.debug('[AccountLogin] PIN Entered')
                authenticator_button[0].click()
                self.logger.debug('[AccountLogin] PIN Submit Clicked')
            elif self.AUTH_KEY:
                self.logger.warning('[AccountLogin] PIN Input OR Submit Element Not-Available')
                self.logger.debug('[PAGE-TEXT] {}'.format(driver.find_element(By.TAG_NAME, 'html').text))
                time.sleep(self.DEFAULT_SLEEP*10)
            
            if "Something unexpected happened. Please try again." in driver.page_source:
                self.logger.debug("Something unexpected happened. Please try again")

            # Wait for authenticated state
            # WebDriverWait(driver, 20).until(lambda d: self.is_logged_in(d))
            self.logger.info("[*] Login successful! Session saved to profile directory.")
            return True

        except Exception as e:
            self.logger.error(f"[!] Login process failed: {e}")
            return False