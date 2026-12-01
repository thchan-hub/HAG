import os
import re
import datetime
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

TARGET_GYM = "Hougang ActiveSG Gym"
URL = "https://activesg.gov.sg"
THINGSPEAK_WRITE_KEY = os.environ.get("THINGSPEAK_WRITE_KEY")

def get_sgt_now():
    """Returns the current datetime in Singapore Time (UTC+8)."""
    return datetime.datetime.now(ZoneInfo("Asia/Singapore"))

def push_to_thingspeak(value):
    """Sends the numeric capacity percentage directly to your ThingSpeak channel."""
    url = "https://thingspeak.com"
    payload = {
        "api_key": THINGSPEAK_WRITE_KEY,
        "field1": value
    }
    
    try:
        print(f"[{get_sgt_now()}] Sending {value}% capacity to ThingSpeak...")
        response = requests.get(url, params=payload, timeout=10)
        
        if response.status_code == 200 and response.text.strip() != "0":
            print(f"Successfully updated ThingSpeak! Entry ID: {response.text.strip()}")
        else:
            print(f"ThingSpeak rejected update. Status: {response.status_code}, Response: {response.text}")
    except Exception as e:
        print(f"Network error updating ThingSpeak: {str(e)}")

def log_capacity():
    now_sgt = get_sgt_now()
    current_hour = now_sgt.hour
    
    # Skip tracking loops if the facility is closed overnight (10:00 PM to 7:00 AM SGT)
    if current_hour < 7 or current_hour >= 22:
        print(f"[{now_sgt}] Facility is currently closed (SGT). Skipping data run.")
        return

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5"
    }

    try:
        print("Connecting to ActiveSG...")
        response = requests.get(URL, headers=headers, timeout=20)
        print(f"HTTP Status Code: {response.status_code}")
        
        if response.status_code != 200:
            print("Blocked or failed to fetch page. Cloud IPs are often blocked by WAFs.")
            return

        soup = BeautifulSoup(response.text, "html.parser")
        elements = soup.find_all(string=lambda text: text and "Hougang" in text)
        
        capacity_num = None
        capacity_str = "N/A"
        
        if not elements:
            print("No visible 'Hougang' tags found (likely loaded via JavaScript). Scanning scripts...")
            for script in soup.find_all("script"):
                if script.string and "Hougang" in script.string:
                    match = re.search(r'Hougang ActiveSG Gym.*?(\d{1,3})%', script.string)
                    if match:
                        capacity_num = int(match.group(1))
                        capacity_str = f"{capacity_num}%"
                        break

        for element in elements:
            parent = element.find_parent(["li", "div", "p"])
            if parent:
                text_content = parent.get_text(separator=" ").strip()
                if "Closed" in text_content:
                    capacity_num = 0
                    capacity_str = "0% (Closed)"
                    break
                
                digits = [int(s) for s in text_content.replace('%', ' ').split() if s.isdigit()]
                if digits:
                    capacity_num = digits[0]
                    capacity_str = f"{capacity_num}%"
                    break

        timestamp = now_sgt.strftime("%Y-%m-%d %H:%M:%S")
        file_exists = os.path.isfile("gym_data.csv")
        with open("gym_data.csv", "a") as csv_file:
            if not file_exists:
                csv_file.write("Timestamp,Capacity\n")
            csv_file.write(f"{timestamp},{capacity_str}\n")
            
        print(f"Logged locally: {timestamp} -> {TARGET_GYM}: {capacity_str}")
        
        if capacity_num is not None:
            push_to_thingspeak(capacity_num)
        else:
            print("Could not extract capacity. Check if the site requires a headless browser (Playwright/Selenium) or direct API endpoint.")
            
    except Exception as e:
        print(f"Script error: {str(e)}")

if __name__ == "__main__":
    if os.environ.get("GITHUB_ACTIONS") == "true":
        print(f"🚀 ActiveSG Data Processor engaged via GitHub Cloud for {TARGET_GYM}...")
        log_capacity()

