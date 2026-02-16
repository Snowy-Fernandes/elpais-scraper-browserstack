# El País Opinion Scraper (Selenium + BrowserStack)

This project scrapes opinion articles from El País, extracts the article titles and content, downloads the cover images, and translates the article titles from Spanish to English using RapidAPI.

It supports:
- Local execution using Selenium + Chrome
- Cloud execution on BrowserStack across multiple browsers/devices

The goal of the project is to demonstrate web scraping, basic text processing, API integration, and cross-browser testing.

---

## Features

- Scrapes the latest opinion articles from El País  
- Extracts:
  - Article URL  
  - Spanish title  
  - Article text  
  - Cover image  
- Saves images locally (no overwriting between runs or threads)  
- Translates article titles to English using RapidAPI  
- Runs locally or on BrowserStack (parallel sessions)  
- Handles cookie popups and dynamic page loading  
- Works in headless mode  
- Safe fallback if translation API rate limits  

---
<img width="1352" height="721" alt="image" src="https://github.com/user-attachments/assets/70afc72f-ccb1-4a19-918f-407295885dbe" />
<img width="1365" height="697" alt="image" src="https://github.com/user-attachments/assets/f436162e-a0b1-4456-b696-d3d7eb3d5a11" />
<img width="1365" height="723" alt="image" src="https://github.com/user-attachments/assets/ce112814-3b3d-4d33-8228-eb307413feae" />


