#!/usr/bin/env python3
"""
Japan Itinerary Map (Three Split Itineraries)

Configs included:
  1) balanced_split   – Engagement-focused, 4–5 bases, split/rejoin with friends' Yakushima leg.
  2) coastal_split    – Coastal adventure variant with island-hopping and Nagasaki.
  3) mountain_split   – Mountain & countryside variant with Kurokawa Onsen.

All configs produce:
  - Map with landmass & prefecture outlines
  - Two routes per config: "Our Route" and "Friends' Yakushima Route"
  - Footer listing ordered stops and highlight tags

Deps:
  pip install geopandas shapely pyproj matplotlib requests rtree
"""

import io
import os
import zipfile
import textwrap
import requests
import geopandas as gpd
import matplotlib.pyplot as plt
from shapely.geometry import Point, LineString
from matplotlib.lines import Line2D

# Which configs to render
ENABLED_CONFIGS = [
    "balanced_split",
    "coastal_split",
    "mountain_split",
]

# Data source for prefecture boundaries
DATA_DIR = "data_japan_map"
PREF_ZIP_URL = "https://geodata.ucdavis.edu/gadm/gadm4.1/shp/gadm41_JPN_shp.zip"
PREF_LEVEL_FILENAME = "gadm41_JPN_1.shp"

# Locations with coordinates (lat, lon) and highlight tags
LOC = {
    # Kanto/Kansai
    "Tokyo":          ((35.6895, 139.6917), "hub & nightlife"),
    "Hakone":         ((35.2324, 139.1066), "Fuji views & onsen"),
    "Kyoto":          ((35.0116, 135.7681), "temples & sake (Fushimi)"),
    # Chugoku region
    "Hiroshima":      ((34.3853, 132.4553), "Peace Memorial"),
    "Miyajima":       ((34.2993, 132.3199), "Itsukushima Shrine"),
    "Okayama":        ((34.6551, 133.9195), "Korakuen garden"),
    "Kurashiki":      ((34.5850, 133.7717), "Edo canal quarter"),
    "Onomichi":       ((34.4089, 133.2041), "island-hopping cycling"),
    # Kyushu
    "Beppu":          ((33.2796, 131.5006), "onsen variety"),
    "Yufuin":         ((33.2656, 131.3543), "rustic onsen"),
    "Fukuoka":        ((33.5904, 130.4017), "yatai food stalls"),
    "Nagasaki":       ((32.7503, 129.8777), "historic port city"),
    "Kurokawa Onsen": ((33.0833, 131.1167), "traditional onsen town"),
    "Kagoshima":      ((31.5966, 130.5571), "gateway to Yakushima"),
    "Yakushima":      ((30.3587, 130.5070), "ancient cedar hikes"),
}

# Itinerary configurations
CONFIGS = {
    "balanced_split": {
        "outfile": "japan_itinerary_balanced_split.png",
        "title": "Japan Itinerary (Balanced Split – Engagement Focused)",
        "extent": (128, 141, 29, 37),
        "routes": [
            {
                "name": "Our Route",
                "color": "#e377c2",
                "linestyle": "-",
                "stops": [
                    "Tokyo",
                    "Kyoto",
                    "Hiroshima",
                    "Miyajima",
                    "Beppu",
                    "Yufuin",
                    "Fukuoka",
                    "Tokyo",
                ],
            },
            {
                "name": "Friends' Yakushima Route",
                "color": "#17becf",
                "linestyle": "--",
                "stops": [
                    "Tokyo",
                    "Kyoto",
                    "Hiroshima",
                    "Miyajima",
                    "Kagoshima",
                    "Yakushima",
                    "Kagoshima",
                    "Fukuoka",
                    "Tokyo",
                ],
            },
        ],
    },

    "coastal_split": {
        "outfile": "japan_itinerary_coastal_split.png",
        "title": "Japan Itinerary (Coastal Adventure Split)",
        "extent": (128, 141, 29, 37),
        "routes": [
            {
                "name": "Our Route",
                "color": "#ff7f0e",
                "linestyle": "-",
                "stops": [
                    "Tokyo",
                    "Kyoto",
                    "Hiroshima",
                    "Onomichi",
                    "Nagasaki",
                    "Fukuoka",
                    "Tokyo",
                ],
            },
            {
                "name": "Friends' Yakushima Route",
                "color": "#1f77b4",
                "linestyle": "--",
                "stops": [
                    "Tokyo",
                    "Kyoto",
                    "Hiroshima",
                    "Onomichi",
                    "Kagoshima",
                    "Yakushima",
                    "Kagoshima",
                    "Fukuoka",
                    "Tokyo",
                ],
            },
        ],
    },

    "mountain_split": {
        "outfile": "japan_itinerary_mountain_split.png",
        "title": "Japan Itinerary (Mountain & Countryside Split)",
        "extent": (128, 141, 29, 37),
        "routes": [
            {
                "name": "Our Route",
                "color": "#2ca02c",
                "linestyle": "-",
                "stops": [
                    "Tokyo",
                    "Kyoto",
                    "Okayama",
                    "Kurashiki",
                    "Kurokawa Onsen",
                    "Fukuoka",
                    "Tokyo",
                ],
            },
            {
                "name": "Friends' Yakushima Route",
                "color": "#9467bd",
                "linestyle": "--",
                "stops": [
                    "Tokyo",
                    "Kyoto",
                    "Okayama",
                    "Kurashiki",
                    "Kagoshima",
                    "Yakushima",
                    "Kagoshima",
                    "Fukuoka",
                    "Tokyo",
                ],
            },
        ],
    },
}

# ----------------------------
# Helpers
# ----------------------------
def ensure_prefecture_shapefile():
    os.makedirs(DATA_DIR, exist_ok=True)
    target_shp = os.path.join(DATA_DIR, PREF_LEVEL_FILENAME)
    if os.path.exists(target_shp):
        return target_shp

    print("Downloading Japan prefectures shapefile (GADM v4.1)…")
    r = requests.get(PREF_ZIP_URL, timeout=60)
    r.raise_for_status()

    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        zf.extractall(DATA_DIR)

    if not os.path.exists(target_shp):
        for root, _, files in os.walk(DATA_DIR):
            if PREF_LEVEL_FILENAME in files:
                return os.path.join(root, PREF_LEVEL_FILENAME)
        raise FileNotFoundError("Could not locate prefecture shapefile after extraction.")
    return target_shp

def make_linestring(stop_names):
    coords = [(LOC[n][0][1], LOC[n][0][0]) for n in stop_names]
    return LineString(coords)

def footer_text_for_route(route):
    order_line = f"{route['name']}: " + " \u2192 ".join(route["stops"])
    seen = set()
    pairs = []
    for s in route["stops"]:
        if s in seen:
            continue
        seen.add(s)
        tag = LOC.get(s, ((0, 0), ""))[1]
        if tag:
            pairs.append(f"{s}={tag}")
    highlight_line = "Highlights: " + "; ".join(pairs)
    return (order_line, highlight_line)

# ----------------------------
# Plotting
# ----------------------------
def plot_config(config_key):
    cfg = CONFIGS[config_key]
    shp_path = ensure_prefecture_shapefile()

    gdf_pref = gpd.read_file(shp_path)
    japan_land = gdf_pref.dissolve()

    used_places = set()
    for r in cfg["routes"]:
        used_places.update(r["stops"])
    pts = gpd.GeoDataFrame(
        {"name": list(used_places)},
        geometry=[Point(LOC[n][0][1], LOC[n][0][0]) for n in used_places],
        crs="EPSG:4326"
    )

    route_gdfs = []
    for r in cfg["routes"]:
        route_gdfs.append({
            "meta": r,
            "gdf": gpd.GeoDataFrame({"name": [r["name"]]},
                                    geometry=[make_linestring(r["stops"])],
                                    crs="EPSG:4326")
        })

    fig, ax = plt.subplots(figsize=(10, 12), dpi=160)

    japan_land.plot(ax=ax, color="#e9ecef", edgecolor="none")
    gdf_pref.boundary.plot(ax=ax, color="#ffffff", linewidth=0.5)

    legend_handles = []
    for r in route_gdfs:
        meta = r["meta"]
        r["gdf"].plot(ax=ax, linewidth=2.8,
                      color=meta["color"], linestyle=meta["linestyle"])
        legend_handles.append(Line2D([0], [0], color=meta["color"], lw=3,
                                     linestyle=meta["linestyle"], label=meta["name"]))

    pts.plot(ax=ax, color="black", markersize=22, zorder=5)
    for _, row in pts.iterrows():
        x, y = row.geometry.x, row.geometry.y
        ax.text(x + 0.15, y + 0.15, row["name"], fontsize=9, weight="bold")

    xmin, xmax, ymin, ymax = cfg["extent"]
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(ymin, ymax)
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_title(cfg["title"], fontsize=14, weight="bold")
    ax.legend(handles=legend_handles, loc="lower left")
    ax.grid(True, linewidth=0.4, alpha=0.5)

    footer_lines = []
    for r in cfg["routes"]:
        order, highlights = footer_text_for_route(r)
        footer_lines.append("\n".join([
            textwrap.fill(order, width=105),
            textwrap.fill(highlights, width=105),
        ]))
    footer_block = "\n\n".join(footer_lines)

    fig.text(0.5, 0.02, footer_block, ha="center", va="bottom", fontsize=9)

    plt.tight_layout(rect=(0, 0.06, 1, 1))
    outfile = cfg["outfile"]
    plt.savefig(outfile)
    print(f"Saved map → {outfile}")

# ----------------------------
# Entry
# ----------------------------
def main():
    for key in ENABLED_CONFIGS:
        if key not in CONFIGS:
            print(f"[skip] Unknown config: {key}")
            continue
        plot_config(key)

if __name__ == "__main__":
    main()
