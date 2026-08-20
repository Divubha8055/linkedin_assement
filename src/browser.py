import os
import time
import shutil
import random
import logging
import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.common.action_chains import ActionChains
from selenium.common.exceptions import TimeoutException, NoSuchElementException

# Import config fallbacks
try:
    from src.config import BROWSER_PROFILE_PATH, HEADLESS
except ImportError:
    try:
        from config import BROWSER_PROFILE_PATH, HEADLESS
    except ImportError:
        BROWSER_PROFILE_PATH = os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\User Data")
        HEADLESS = False

try:
    from extensions.proxy_extension import LocalProxyForwarder
except ImportError:
    LocalProxyForwarder = None

logger = logging.getLogger("BrowserFactory")

class Browser(uc.Chrome):
    def __init__(self, *args, **kwargs):
        self.proxy_instance = kwargs.pop("proxy_instance", None)
        super().__init__(*args, **kwargs)

    def quit(self):
        try:
            super().quit()
        except Exception:
            pass
        if self.proxy_instance:
            try:
                self.proxy_instance.cleanup()
            except Exception:
                pass


def nuke_chrome_processes():
    """Kills orphan chrome/chromedriver processes and background crash handlers."""
    logger.debug("[*] Cleaning up orphan processes and crash handlers...")
    if os.name != 'nt':
        os.system("pkill -15 -f chrome > /dev/null 2>&1")
        time.sleep(0.5)
        os.system("pkill -9 -f chrome > /dev/null 2>&1")
        os.system("pkill -9 -f chromedriver > /dev/null 2>&1")
        os.system("rm -rf /dev/shm/* > /dev/null 2>&1")
    else:
        # Windows aggressive taskkill for chrome and background crash handlers
        os.system("taskkill /F /IM chrome.exe /T >nul 2>&1")
        os.system("taskkill /F /IM chromedriver.exe /T >nul 2>&1")
        os.system("taskkill /F /IM GoogleCrashHandler.exe /T >nul 2>&1")
        os.system("taskkill /F /IM GoogleCrashHandler64.exe /T >nul 2>&1")
    time.sleep(1.5)


def remove_profile_locks(user_data_path: str, profile_name: str = "Profile 8"):
    """Removes lingering Chrome lock files across root User Data and sub-profile."""
    if not os.path.exists(user_data_path):
        return

    target_folders = [
        user_data_path,
        os.path.join(user_data_path, profile_name),
        os.path.join(user_data_path, "Default")
    ]
    
    locks = ['SingletonLock', 'SingletonSocket', 'SingletonCookie', 'parent.lock', 'lockfile']
    
    for folder in target_folders:
        if not os.path.exists(folder):
            continue
        for lock_file in locks:
            lock_path = os.path.join(folder, lock_file)
            try:
                if os.path.exists(lock_path) or os.path.islink(lock_path):
                    if os.path.isdir(lock_path):
                        shutil.rmtree(lock_path, ignore_errors=True)
                    else:
                        os.remove(lock_path)
                    logger.debug(f"[*] Cleared lock: {lock_path}")
            except Exception:
                pass


def get_chrome_executable() -> str:
    """Finds the real Chrome 151 executable path on Windows."""
    paths = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")
    ]
    for p in paths:
        if os.path.exists(p):
            return p
    return None


def get_stealth_chrome_options(proxy_relay_port: int = None, profile_name: str = "Default") -> uc.ChromeOptions:
    options = uc.ChromeOptions()
    
    # Critical flags to prevent CDP connection timeout on Chrome 151
    options.add_argument('--remote-allow-origins=*')
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-setuid-sandbox')
    options.add_argument('--no-default-browser-check')
    options.add_argument('--no-first-run')
    # options.add_argument('--disable-blink-features=AutomationControlled')
    options.add_argument('--window-size=1920,1080')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--lang=en-US')
    options.add_argument('--log-level=3')
    options.add_argument('--silent')

    # Pass the profile directory name
    if profile_name:
        options.add_argument(f"--profile-directory={profile_name}")

    options.add_argument('--disable-notifications')
    options.add_argument('--disable-popup-blocking')
    options.add_argument('--disable-background-timer-throttling')
    options.add_argument('--disable-backgrounding-occluded-windows')
    options.add_argument('--disable-renderer-backgrounding')

    prefs = {
        "credentials_enable_service": False,
        "profile.password_manager_enabled": False,
        "webrtc.ip_handling_policy": "disable_non_proxied_udp",
        "profile.exit_type": "Normal",
        "webrtc.multiple_routes_enabled": False,
        "webrtc.nonproxied_udp_enabled": False
    }
    options.add_experimental_option("prefs", prefs)

    if proxy_relay_port:
        options.add_argument(f'--proxy-server=http://127.0.0.1:{proxy_relay_port}')

    return options


def human_scroll(driver, min_steps: int = 2, max_steps: int = 4):
    steps = random.randint(min_steps, max_steps)
    for _ in range(steps):
        step = random.randint(250, 600)
        driver.execute_script(f"window.scrollBy(0, {step});")
        time.sleep(random.uniform(0.4, 0.9))


def check_anti_bot_checkpoint(driver) -> bool:
    """Checks whether the browser got redirected to a checkpoint or security challenge."""
    current_url = driver.current_url.lower()
    page_source = driver.page_source.lower()
    if "checkpoint/challenge" in current_url or "arkoselabs" in page_source:
        logger.warning(f"Anti-bot checkpoint detected: {driver.current_url}")
        return True
    return False


def create_stealth_browser(
    profile_path: str = None, 
    profile_name: str = "Profile 8",
    proxy: str = None, 
    headless: bool = None, 
    max_retries: int = 3,
    version_main: int = 151
):
    """
    Creates an undetected Chrome instance locked to Chrome 151 and Profile 8.
    """
    if profile_path is None:
        profile_path = BROWSER_PROFILE_PATH

    if headless is None:
        headless = HEADLESS

    # Normalize path and extract profile name if a subfolder was passed
    raw_path = os.path.abspath(os.path.expandvars(profile_path))
    last_folder = os.path.basename(raw_path)

    if last_folder.lower().startswith("profile") or last_folder.lower() == "default":
        actual_user_data_dir = os.path.dirname(raw_path)
        actual_profile_name = last_folder
    else:
        actual_user_data_dir = raw_path
        actual_profile_name = profile_name

    os.makedirs(actual_user_data_dir, exist_ok=True)
    chrome_exe = get_chrome_executable()

    for attempt in range(1, max_retries + 1):
        driver = None
        proxy_instance = None
        try:
            logger.debug(f"[*] Booting Chrome 151 (User Data: '{actual_user_data_dir}', Profile: '{actual_profile_name}') [Attempt {attempt}/{max_retries}]...")
            nuke_chrome_processes()
            remove_profile_locks(actual_user_data_dir, actual_profile_name)

            proxy_port = None
            if proxy and LocalProxyForwarder:
                proxy_port = random.randint(9100, 9900)
                proxy_instance = LocalProxyForwarder(proxy, local_port=proxy_port)

            options = get_stealth_chrome_options(proxy_relay_port=proxy_port, profile_name=actual_profile_name)

            # Initialize undetected_chromedriver with version_main=151 and explicit binary path
            driver = Browser(
                options=options,
                user_data_dir=actual_user_data_dir,
                version_main=version_main,
                headless=headless,
                use_subprocess=True,
                proxy_instance=proxy_instance
            )

            driver.set_window_size(1920, 1080)

            # Mask automation properties via CDP
            driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
                "source": """
                    Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                    window.navigator.chrome = { runtime: {} };
                    Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
                    Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
                """
            })

            driver.get('about:blank')
            time.sleep(1.0)
            return driver

        except Exception as e:
            logger.warning(f"[!] Driver boot failed on attempt {attempt}: {e}")
            if driver:
                try:
                    driver.quit()
                except Exception:
                    pass
            if proxy_instance:
                try:
                    proxy_instance.cleanup()
                except Exception:
                    pass
            time.sleep(2.0)

    logger.error("[!] Failed to boot Chrome.")
    return None