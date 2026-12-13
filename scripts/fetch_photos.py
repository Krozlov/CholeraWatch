"""
Download the Bangladesh photos used by the dashboard and the slides from Wikimedia Commons,
with their author and licence, into app/dashboard/public/photos/ (+ credits.json).

    python scripts/fetch_photos.py

All photos are freely licensed (CC BY / CC BY-SA); the dashboard and slides show the credit.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

import requests

OUT = Path(__file__).resolve().parents[1] / "app" / "dashboard" / "public" / "photos"
API = "https://commons.wikimedia.org/w/api.php"
UA = "CholeraWatchStudentProject/1.0 (BINUS University; https://github.com/Krozlov/CholeraWatch)"
PHOTOS = {   # Commons file -> (local name, caption)
    "File:Small boats on the Buriganga River.jpg": ("buriganga_boats.jpg", "Boats on the Buriganga River, Dhaka"),
    "File:Dhaka skyline at golden hour 14.jpg": ("dhaka_skyline.jpg", "Dhaka at golden hour"),
    "File:Sariakandi Char Land Flood Affected Bangladesh.jpg": ("flood_sariakandi.jpg", "Monsoon flooding on a river island, Sariakandi"),
    "File:Jamuna River at Sirajganj.jpg": ("jamuna_sirajganj.jpg", "The Jamuna (Brahmaputra) at Sirajganj"),
    "File:Padma River Sunset.jpg": ("padma_sunset.jpg", "The Padma (Ganges) at sunset"),
    "File:A passenger boat on the Buriganga River in Dhaka.jpg": ("buriganga_passenger.jpg", "A passenger boat on the Buriganga"),
}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    s = requests.Session()
    s.headers["User-Agent"] = UA
    r = s.get(API, params=dict(action="query", format="json", titles="|".join(PHOTOS), prop="imageinfo",
                               iiprop="url|extmetadata", iiurlwidth=1280), timeout=60)
    r.raise_for_status()
    credits = {}
    for page in r.json()["query"]["pages"].values():
        title = page["title"]
        name, cap = PHOTOS[title]
        ii = page["imageinfo"][0]
        meta = ii.get("extmetadata", {})
        artist = re.sub("<[^>]+>", "", meta.get("Artist", {}).get("value", "")).strip()
        lic = meta.get("LicenseShortName", {}).get("value", "")
        # a standard 1280 px thumbnail (Wikimedia serves only standard thumbnail widths to scripts)
        url = ii["thumburl"].split("?")[0].replace("//thumb.wikimedia.org/", "//upload.wikimedia.org/")
        for attempt in range(4):
            img = s.get(url, timeout=120)
            if img.status_code != 429:
                break
            time.sleep(30 * (attempt + 1))
        img.raise_for_status()
        (OUT / name).write_bytes(img.content)
        credits[name] = {"caption": cap, "artist": artist, "license": lic, "source": ii["descriptionurl"]}
        print(f"{name}: {artist}, {lic}")
        time.sleep(8)
    (OUT / "credits.json").write_text(json.dumps(credits, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
