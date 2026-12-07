import csv
from pathlib import Path
from urllib.parse import urlencode

CATALOG_PATH = Path(__file__).resolve().parents[1] / "data/destinations.tsv"

FEATURED = {
    "bir": ("/bir.jpg", 32.04, 76.724),
    "udaipur": ("/udaipur.jpg", 24.585, 73.713),
    "munnar": ("/munnar.jpg", 10.089, 77.059),
    "pahalgam": ("/valley.jpg", 34.016, 75.316),
}


def load_catalog():
    with CATALOG_PATH.open(encoding="utf-8") as source:
        for row in csv.DictReader(source, delimiter="\t"):
            image, latitude, longitude = FEATURED.get(row["id"], (None, None, None))
            yield {
                "id": row["id"],
                "name": row["name"],
                "state": row["state"],
                "country": row["country"],
                "interests": row["interests"].split(),
                "daily_budget": int(row["daily"]),
                "recommended_days": int(row["days"]),
                "seasons": row["seasons"].split(),
                "activities": row["activities"].split("|"),
                "image": image,
                "latitude": latitude,
                "longitude": longitude,
                "source": "https://en.wikivoyage.org/w/index.php?" + urlencode(
                    {"search": row["name"] + " " + row["country"]}
                ),
            }
