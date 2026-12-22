#!/usr/bin/env python3
"""
YouTube Travel Transcript Extractor & State-Wise Unified JSON Builder.

Reads ALL 320 .vtt files in yt_data/yt_data, deduplicates language tracks
to unique video IDs, extracts genuine Indian travel destinations mentioned
in the transcripts (including ASR-misspelled names verified manually),
enriches every missing field from india_places_unified.json + geospatial/state
knowledge, removes duplicate destinations across multiple videos, and writes
a clean STATE-WISE JSON file matching the exact Amber Fort target schema.

Output:
  /Users/shourya/Desktop/AI_Travel_agent/data/yt_places_statewise.json
"""

from __future__ import annotations

import html
import json
import math
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path("/Users/shourya/Desktop/AI_Travel_agent/data")
YT_DIR = ROOT / "yt_data" / "yt_data" / "Toll Free Traveller copy"
UNIFIED_FILE = ROOT / "india_places_unified.json"
OUTPUT_FILE = ROOT / "yt_places_statewise.json"
LAST_UPDATED = "2026-12"

# Import curated geospatial & state metadata from our existing pipeline
import sys
sys.path.insert(0, str(ROOT))
from build_unified_dataset import (
    AIRPORTS,
    DEFAULT_META,
    RAILWAY_STATIONS,
    STATE_CODES,
    STATE_META,
    category_defaults,
    district_code,
    nearest_hub,
    norm_name,
    norm_state,
)


def clean_vtt(path: Path) -> str:
    txt = path.read_text(encoding="utf-8", errors="replace")
    lines: list[str] = []
    for raw in txt.splitlines():
        s = raw.strip()
        if not s or s.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")) or "-->" in s:
            continue
        s = re.sub(r"<[^>]+>", "", s)
        s = html.unescape(s).strip()
        if not s:
            continue
        if lines and s == lines[-1]:
            continue
        lines.append(s)
    out: list[str] = []
    for l in lines:
        if out and l in out[-1]:
            continue
        if out and out[-1] in l:
            out[-1] = l
        else:
            out.append(l)
    return re.sub(r"\s+", " ", " ".join(out)).strip()


# ---------------------------------------------------------------------------
# Manually verified Indian destinations genuinely present in yt_data/yt_data
# Tuple fields:
#   state, name, district, category, sub_categories, lat, lon,
#   video_ids, asr_patterns, description_override, extra_facts, extra_tips,
#   extra_tags, timings_override, duration_override, months_override,
#   crowd_override, safety_override, dress_override, scam_override, nearby_override,
#   ticketing_override
# ---------------------------------------------------------------------------
YT_PLACES: list[dict[str, Any]] = [
    # ==================== ANDAMAN AND NICOBAR ISLANDS ====================
    {
        "state": "Andaman and Nicobar Islands", "name": "Port Blair", "district": "South Andaman",
        "category": "Tourist Attraction", "sub_categories": ["Gateway City", "Island Hub", "Heritage"],
        "lat": 11.6234, "lon": 92.7265,
        "video_ids": ["sERrE7biYDk", "6fy0gbn6xCo"],
        "description": "Capital and primary maritime/air gateway of the Andaman and Nicobar Islands, connecting ferry routes to Little Andaman, Long Island, Havelock, and Neil Island.",
        "facts": ["Main hub for government inter-island ferries to Hut Bay (Little Andaman) and Long Island."],
        "tips": ["Check government ferry schedules on arrival—onward boats to outer islands often depart early the next morning.", "Use a half-day stopover in Port Blair to visit Chidiya Tapu and Munda Pahar cliffs."],
        "tags": ["island", "ferry-hub", "coastal", "gateway"],
        "nearby": ["Chidiya Tapu", "Munda Pahar", "Little Andaman"],
    },
    {
        "state": "Andaman and Nicobar Islands", "name": "Chidiya Tapu", "district": "South Andaman",
        "category": "Natural Landmark", "sub_categories": ["Sunset Point", "Forest", "Beach"],
        "lat": 11.4912, "lon": 92.7072,
        "video_ids": ["sERrE7biYDk"],
        "description": "Southernmost tip of South Andaman known for mangroves, birdlife, dramatic sunset views, and coastal forest trails leading toward Munda Pahar.",
        "facts": ["Accessible on a short day trip from Port Blair while waiting for inter-island ferries."],
        "tips": ["Pair Chidiya Tapu with the short coastal cliff trek to Munda Pahar before sunset.", "Carry water and start early to return to Port Blair before dark."],
        "tags": ["sunset", "birding", "nature", "trekking"],
        "nearby": ["Munda Pahar", "Port Blair", "Wandoor Beach"],
    },
    {
        "state": "Andaman and Nicobar Islands", "name": "Munda Pahar", "district": "South Andaman",
        "category": "Natural Landmark", "sub_categories": ["Cliff Viewpoint", "Beach", "Trekking Trail"],
        "lat": 11.4846, "lon": 92.7089,
        "video_ids": ["sERrE7biYDk"],
        "description": "Scenic forested coastal cliffs and beach beyond Chidiya Tapu, reached via a short scenic trek overlooking the Bay of Bengal.",
        "facts": ["Featured in yt_data Andaman travel vlog as a rewarding short trek near Chidiya Tapu."],
        "tips": ["Wear sturdy shoes for the forest cliff path and leave before dusk.", "Swimming is restricted in designated areas due to currents and crocodile advisories—follow posted signs."],
        "tags": ["cliffs", "trekking", "offbeat", "sunset"],
        "nearby": ["Chidiya Tapu", "Port Blair", "Little Andaman"],
    },
    {
        "state": "Andaman and Nicobar Islands", "name": "Little Andaman", "district": "South Andaman",
        "category": "Offbeat Destination", "sub_categories": ["Island", "Beach", "Surfing & Nature"],
        "lat": 10.7429, "lon": 92.4959,
        "video_ids": ["sERrE7biYDk", "6fy0gbn6xCo"],
        "description": "One of the least-explored inhabited islands in the Andaman archipelago, offering quiet palm-fringed beaches, rainforests, waterfalls, and a slow island pace.",
        "facts": ["Reached via a 6 to 8 hour government ferry journey from Port Blair to Hut Bay."],
        "tips": ["Pack seasickness medication and snacks for the 6–8 hour ferry crossing from Port Blair.", "Book return ferry tickets promptly on arrival at Hut Bay as seats are limited."],
        "tags": ["offbeat", "island", "lesser-known", "ferry", "beach"],
        "duration": 16,
        "nearby": ["Hut Bay", "Long Island", "Port Blair"],
    },
    {
        "state": "Andaman and Nicobar Islands", "name": "Hut Bay", "district": "South Andaman",
        "category": "Offbeat Destination", "sub_categories": ["Island Port", "Beach", "Forest"],
        "lat": 10.5944, "lon": 92.5480,
        "video_ids": ["sERrE7biYDk", "6fy0gbn6xCo"],
        "description": "Main jetty and coastal settlement of Little Andaman serving as the entry port for exploring the island's secluded beaches, creeks, and forest trails.",
        "facts": ["Government ferries from Port Blair to Hut Bay take roughly 6–8 hours depending on sea conditions."],
        "tips": ["Check weather forecasts before sailing—monsoon squalls can delay or roughen ferry departures.", "Carry sufficient cash as ATMs and reliable mobile data are scarce on the island."],
        "tags": ["offbeat", "island", "port", "quiet"],
        "nearby": ["Little Andaman", "Long Island", "Port Blair"],
    },
    {
        "state": "Andaman and Nicobar Islands", "name": "Long Island", "district": "North and Middle Andaman",
        "category": "Offbeat Destination", "sub_categories": ["Island", "Beach", "Village"],
        "lat": 12.3924, "lon": 92.9317,
        "video_ids": ["6fy0gbn6xCo"],
        "description": "A serene, car-free island in Middle Andaman surrounded by mangroves and quiet forest trails leading to secluded golden beaches like Lalaji Bay.",
        "facts": ["Reached via an approximately 6-hour ferry from Port Blair (connecting from Hut Bay requires routing back via Port Blair)."],
        "tips": ["Allow buffer days between ferries—connecting Little Andaman to Long Island involves two long ferry legs via Port Blair.", "Walk the shaded jungle trail from the village to Lalaji Bay rather than relying only on boats."],
        "tags": ["offbeat", "island", "car-free", "jungle-trail", "lesser-known"],
        "duration": 16,
        "nearby": ["Lalaji Bay Beach", "Port Blair", "Little Andaman"],
    },
    {
        "state": "Andaman and Nicobar Islands", "name": "Lalaji Bay Beach", "district": "North and Middle Andaman",
        "category": "Beach & Coast", "sub_categories": ["Secluded Beach", "Jungle Trail"],
        "lat": 12.4041, "lon": 92.9462,
        "video_ids": ["6fy0gbn6xCo"],
        "description": "A pristine, uncrowded crescent beach on Long Island backed by dense tropical jungle, widely praised for crystal-clear turquoise water and peaceful ambience.",
        "facts": ["Accessible via a pleasant 1 to 1.5 hour shaded jungle walk from Long Island jetty or by boat."],
        "tips": ["Carry drinking water and snacks for the 1–1.5 hour forest walk—there are no commercial shops on the beach.", "Watch your footing around streams and slippery patches during rain; keep electronics waterproofed."],
        "tags": ["beach", "offbeat", "jungle-walk", "photography", "quiet"],
        "duration": 3,
        "nearby": ["Long Island", "Port Blair", "Little Andaman"],
    },

    # ==================== ANDHRA PRADESH ====================
    {
        "state": "Andhra Pradesh", "name": "Visakhapatnam", "district": "Visakhapatnam",
        "category": "Beach & Coast", "sub_categories": ["Coastal City", "Port City", "Beach"],
        "lat": 17.6868, "lon": 83.2185,
        "video_ids": ["l59x5zyvKAY"],
        "description": "Major East Coast port city framed by the Eastern Ghats and the Bay of Bengal, serving as a key roadtrip stop between Chennai and Kolkata.",
        "facts": ["Major highway stopover on NH16 along India's East Coast roadtrip corridor."],
        "tips": ["If touring by motorcycle, verify spare-parts availability before leaving major service hubs in Visakhapatnam.", "Plan coastal sightseeing around early mornings and evenings to avoid midday humidity."],
        "tags": ["coastal", "roadtrip", "city", "bay-of-bengal"],
        "nearby": ["Coringa Wildlife Sanctuary", "RK Beach", "Araku Valley"],
    },
    {
        "state": "Andhra Pradesh", "name": "Coringa Wildlife Sanctuary", "district": "Kakinada",
        "category": "Wildlife & Nature", "sub_categories": ["Mangrove Forest", "Wildlife Sanctuary", "Estuary"],
        "lat": 16.8266, "lon": 82.2389,
        "video_ids": ["lTjduwvSPJ8"],
        "description": "India's second-largest stretch of mangrove forests along the Godavari estuary near Kakinada and Yanam, featuring elevated wooden boardwalks, birdlife, and saltwater creeks.",
        "facts": ["Visited immediately after fueling up in nearby Yanam on the solo Chennai–Kolkata ride."],
        "tips": ["Top up fuel in nearby Yanam (Union Territory, noticeably cheaper petrol than Andhra Pradesh) before visiting.", "Visit early morning for bird sightings and cooler boardwalk walks."],
        "tags": ["mangroves", "wildlife", "birding", "offbeat", "east-coast"],
        "duration": 2.5,
        "nearby": ["Yanam", "Visakhapatnam", "Kakinada"],
    },

    # ==================== ARUNACHAL PRADESH ====================
    {
        "state": "Arunachal Pradesh", "name": "Bomdila", "district": "West Kameng",
        "category": "Hill Station", "sub_categories": ["Mountain Town", "Monastery", "Highway Stop"],
        "lat": 27.2645, "lon": 92.4159,
        "video_ids": ["wmAqc3ESidM"],
        "description": "Ridge-top district headquarters in West Kameng along the Guwahati–Tawang route offering panoramic eastern Himalayan vistas, Buddhist monasteries, and an acclimatization halt.",
        "facts": ["Approach stretches around Bomdila can be rough and slow; fuel availability at pumps is not always guaranteed."],
        "tips": ["Carry spare fuel in jerrycans before pushing deeper toward Dirang, Sela Pass, and Tawang.", "Obtain your Inner Line Permit (ILP) before crossing into Arunachal Pradesh."],
        "tags": ["hill-station", "monastery", "arunachal", "roadtrip"],
        "nearby": ["Dirang", "Sela Pass", "Tawang"],
    },
    {
        "state": "Arunachal Pradesh", "name": "Dirang", "district": "West Kameng",
        "category": "Hill Station", "sub_categories": ["Mountain Valley", "Monastery Town"],
        "lat": 27.3587, "lon": 92.2400,
        "video_ids": ["wmAqc3ESidM"],
        "description": "Scenic valley town in West Kameng along the Guwahati–Tawang highway, ideal for acclimatization before ascending to Sela Pass.",
        "facts": ["Key overnight halt between Bomdila and Tawang before tackling Sela Pass."],
        "tips": ["Obtain your Inner Line Permit (ILP) before entering Arunachal Pradesh.", "Stop in Dirang to acclimatize and carry spare fuel before climbing toward Sela Pass."],
        "tags": ["valley", "mountain", "monastery", "roadtrip"],
        "nearby": ["Sela Pass", "Bomdila", "Tawang"],
    },
    {
        "state": "Arunachal Pradesh", "name": "Sela Pass", "district": "Tawang",
        "category": "Natural Landmark", "sub_categories": ["High Altitude Mountain Pass", "Alpine Lake"],
        "lat": 27.5037, "lon": 92.1038,
        "video_ids": ["8ymRp-ckibU", "YScKQQoUMQw"],
        "description": "Dramatic high-altitude Himalayan pass at 13,700 ft connecting Dirang and Tawang, famed for glacial Sela Lake, prayer flags, and rapidly shifting mountain weather.",
        "facts": ["Elevation: ~4,170 m (13,700 ft).", "Stands on the primary road route linking West Kameng to Tawang district."],
        "tips": ["Carry emergency food rations, warm rainproof layers, and spare fuel—weather turns cold and wet fast and food stalls can be closed near the pass.", "Avoid camping right at the pass in heavy rain; descend to Dirang or Jang/Tawang if weather deteriorates.", "Inner Line Permit (ILP) required for Indian tourists; PAP for foreign nationals."],
        "tags": ["high-altitude", "pass", "adventure", "roadtrip", "photography"],
        "months": ["April", "May", "June", "September", "October", "November"],
        "duration": 2,
        "nearby": ["Tawang", "Dirang", "Jaswant Garh War Memorial"],
    },
    {
        "state": "Arunachal Pradesh", "name": "Tawang", "district": "Tawang",
        "category": "Hill Station", "sub_categories": ["Monastery Town", "High Altitude", "Cultural"],
        "lat": 27.5861, "lon": 91.8594,
        "video_ids": ["wmAqc3ESidM", "8ymRp-ckibU", "YScKQQoUMQw"],
        "description": "Remote Himalayan town in western Arunachal Pradesh known for Tawang Monastery (India's largest Buddhist monastery), alpine lakes, and Monpa heritage.",
        "facts": ["Accessed over the dramatic Sela Pass route from Bomdila and Dirang.", "Hotels in Tawang can get expensive during peak rain or holiday windows."],
        "tips": ["Carry valid Inner Line Permit (ILP) and multiple photocopies for highway checkpoints.", "Carry spare fuel in jerrycans and start early from Dirang to cross Sela Pass before afternoon fog and rain roll in.", "Book stays ahead during peak season as walk-in hotel prices spike sharply."],
        "tags": ["monastery", "himalayas", "cultural", "roadtrip", "high-altitude"],
        "months": ["March", "April", "May", "June", "September", "October", "November"],
        "duration": 16,
        "nearby": ["Sela Pass", "Dirang", "Bomdila"],
    },
    {
        "state": "Arunachal Pradesh", "name": "Tezu", "district": "Lohit",
        "category": "Offbeat Destination", "sub_categories": ["Valley Town", "Pilgrimage Base"],
        "lat": 27.9126, "lon": 96.1292,
        "video_ids": ["z1l0yT_-GCs"],
        "description": "Quiet eastern Arunachal Pradesh town nestled along the Lohit River plains, approached via the Dhola–Sadiya Bridge and serving as the base for Parshuram Kund.",
        "facts": ["Reached from upper Assam through lush jungle roads and eastern Himalayan foothills."],
        "tips": ["Plan overnight stays in Tezu rather than near the Dhola–Sadiya Bridge where lodging is limited.", "Carry your ILP papers for entry checkpoints across the Assam–Arunachal border."],
        "tags": ["offbeat", "eastern-arunachal", "river", "roadtrip"],
        "nearby": ["Parshuram Kund", "Dhola–Sadiya Bridge", "Sivasagar"],
    },
    {
        "state": "Arunachal Pradesh", "name": "Parshuram Kund", "district": "Lohit",
        "category": "Religious & Spiritual Site", "sub_categories": ["Pilgrimage Site", "River Gorge"],
        "lat": 27.8756, "lon": 96.3652,
        "video_ids": ["z1l0yT_-GCs"],
        "description": "One of India's most remote and serene Hindu pilgrimage sites set on the lower reaches of the Lohit River surrounded by misty eastern Himalayan mountains.",
        "facts": ["Outside the annual Makar Sankranti festival, the site stays remarkably peaceful with very few visitors."],
        "tips": ["Carry drinking water and sun protection—it can get hot in the river valley outside winter.", "Combine with a scenic ride across the Dhola–Sadiya Bridge and stay in Tezu."],
        "tags": ["pilgrimage", "offbeat", "river", "mountains", "lesser-known"],
        "nearby": ["Tezu", "Dhola–Sadiya Bridge", "Golden Pagoda (Kongmu Kham)"],
    },

    # ==================== ASSAM ====================
    {
        "state": "Assam", "name": "Guwahati", "district": "Kamrup Metropolitan",
        "category": "Tourist Attraction", "sub_categories": ["Gateway City", "Cultural", "Riverfront"],
        "lat": 26.1445, "lon": 91.7362,
        "video_ids": ["wmAqc3ESidM", "zv3dsa5cQAc"],
        "description": "Gateway to Northeast India straddling the Brahmaputra River, connecting major road circuits into Meghalaya, Arunachal Pradesh, Nagaland, and upper Assam.",
        "facts": ["Primary transport and supply hub for Northeast India roadtrips and permits."],
        "tips": ["Use Guwahati to stock up on riding gear, cash, and spares before heading into Arunachal Pradesh or Nagaland.", "Note rapid weather shifts: Guwahati plains can be hot and humid even when nearby Meghalaya hills are cool and rainy."],
        "tags": ["gateway", "brahmaputra", "northeast", "roadtrip"],
        "nearby": ["Kamakhya Temple", "Umiam Lake", "Kaziranga National Park"],
    },
    {
        "state": "Assam", "name": "Dhola–Sadiya Bridge (Bhupen Hazarika Setu)", "district": "Tinsukia",
        "category": "Tourist Attraction", "sub_categories": ["Engineering Landmark", "River Bridge"],
        "lat": 27.8017, "lon": 95.6762,
        "video_ids": ["z1l0yT_-GCs"],
        "description": "India's iconic 9.15 km beam bridge spanning the Lohit River (a major tributary of the Brahmaputra), linking upper Assam directly with eastern Arunachal Pradesh.",
        "facts": ["9.15 km in length across the Lohit River—popular sunset and weekend sightseeing stop."],
        "tips": ["There is very limited accommodation right beside the bridge; continue onward to Tezu or back toward Tinsukia/Dibrugarh.", "Visit near late afternoon for wide river-basin sky views."],
        "tags": ["bridge", "engineering", "landmark", "roadtrip", "photography"],
        "duration": 1,
        "nearby": ["Tezu", "Parshuram Kund", "Sivasagar"],
    },
    {
        "state": "Assam", "name": "Sivasagar", "district": "Sivasagar",
        "category": "Historical Monument", "sub_categories": ["Heritage Town", "Ahom Architecture", "Palace"],
        "lat": 26.9826, "lon": 94.6425,
        "video_ids": ["z1l0yT_-GCs"],
        "description": "Historic former capital of the ancient Ahom Kingdom, renowned for preserved royal monuments, tanks, and distinctive brick-and-terracotta Assamese architecture.",
        "facts": ["Served as the capital of the Ahom Kingdom for centuries, housing iconic heritage structures across Assam."],
        "tips": ["Pair Sivasagar with a roadtrip loop returning west from Dhola–Sadiya Bridge toward Guwahati.", "Explore the heritage structures in the morning before afternoon heat builds."],
        "tags": ["heritage", "ahom", "architecture", "history", "offbeat"],
        "duration": 4,
        "nearby": ["Dhola–Sadiya Bridge (Bhupen Hazarika Setu)", "Kaziranga National Park", "Guwahati"],
    },

    # ==================== DELHI ====================
    {
        "state": "Delhi", "name": "New Delhi", "district": "New Delhi",
        "category": "Historical Monument", "sub_categories": ["Capital City", "Heritage Hub", "Gateway"],
        "lat": 28.6139, "lon": 77.2090,
        "video_ids": ["OC7HRiUTVQM", "UTZKQzosVUs", "YScKQQoUMQw", "25rmLX4EPaE"],
        "description": "India's capital and major transit hub blending Mughal and colonial architecture, street food districts, and highway gateways to Rajasthan, Himachal, and Uttarakhand.",
        "facts": ["Frequently serves as a rest and route-planning base between Himalayan expeditions and western/southern roadtrips."],
        "tips": ["Use the Delhi Metro to bypass peak-hour road congestion while sightseeing.", "Build a rest day here before or after multi-week mountain rides."],
        "tags": ["capital", "heritage", "food", "gateway"],
        "nearby": ["India Gate", "Humayun's Tomb", "Qutub Minar"],
    },

    # ==================== GUJARAT ====================
    {
        "state": "Gujarat", "name": "Bhuj", "district": "Kutch",
        "category": "Cultural & Heritage", "sub_categories": ["Gateway City", "Kutch Heritage", "Handicrafts"],
        "lat": 23.2420, "lon": 69.6669,
        "video_ids": ["UTZKQzosVUs"],
        "description": "Historic walled city in Kutch serving as the primary staging base, supply town, and roadtrip hub (~1,000 km detour from Rajasthan/central India) for exploring the White Rann.",
        "facts": ["Primary accommodation and logistics gateway for Rann of Kutch visits."],
        "tips": ["Use Bhuj for fuel, ATMs, and accommodation flexibility if not staying at tented camps near Dhordo.", "Verify seasonal dryness of the White Desert before planning winter salt-flat photography."],
        "tags": ["kutch", "heritage", "gateway", "roadtrip"],
        "nearby": ["Rann of Kutch (White Desert)", "Kala Dungar", "Dholavira"],
    },
    {
        "state": "Gujarat", "name": "Rann of Kutch (White Desert)", "district": "Kutch",
        "category": "Natural Landmark", "sub_categories": ["Salt Desert", "Cultural Landscape"],
        "lat": 23.7337, "lon": 69.8597,
        "video_ids": ["OC7HRiUTVQM", "UTZKQzosVUs", "gkvFO0Imxpw"],
        "description": "Vast seasonal salt marsh in Gujarat's Thar Desert that transforms into a stark white salt expanse in winter—or an ethereal mirror-like flooded sheet after monsoon rains.",
        "facts": ["Smooth, wide Kutch highways offer a striking contrast to mountain routes.", "When flooded post-monsoon, the White Desert reflects the sky like a giant shallow mirror."],
        "tips": ["Visit between November and February for the dry white salt flats and Rann Utsav; post-monsoon months can keep parts flooded.", "Arrange the mandatory entry permit at the Bhirandiyara checkpoint before entering Dhordo/White Rann."],
        "tags": ["desert", "salt-flat", "photography", "cultural", "roadtrip"],
        "months": ["November", "December", "January", "February"],
        "duration": 6,
        "nearby": ["Kala Dungar", "Bhuj", "Dholavira"],
    },

    # ==================== HIMACHAL PRADESH ====================
    {
        "state": "Himachal Pradesh", "name": "Jispa", "district": "Lahaul and Spiti",
        "category": "Hill Station", "sub_categories": ["Alpine Valley", "Riverside Stop", "Manali–Leh Highway"],
        "lat": 32.6345, "lon": 77.1790,
        "video_ids": ["17twzOK00uk"],
        "description": "Tranquil riverside hamlet along the Bhaga River (~3,200 m) on the Manali–Leh highway, marking the dramatic transition into stark high-altitude Himalayan landscapes.",
        "facts": ["Highlighted in the 2021 KTM Adventure 390 Ladakh expedition as the point where true high-Himalayan scenery begins."],
        "tips": ["Ideal acclimatization overnight stop north of Keylong before crossing Baralacha La toward Ladakh.", "Carry warm evening layers and book camps/hotels early in peak summer."],
        "tags": ["himalayas", "manali-leh", "river", "roadtrip", "camping"],
        "months": ["May", "June", "July", "August", "September"],
        "duration": 8,
        "nearby": ["Leh", "Khardung La", "Pangong Tso"],
    },

    # ==================== JAMMU AND KASHMIR ====================
    {
        "state": "Jammu and Kashmir", "name": "Jammu", "district": "Jammu",
        "category": "Tourist Attraction", "sub_categories": ["Gateway City", "Cultural"],
        "lat": 32.7266, "lon": 74.8570,
        "video_ids": ["iYiUN9kDaX8", "VqawwXA4zpU"],
        "description": "Winter capital of Jammu and Kashmir and the starting point for road journeys north via Patnitop toward Srinagar and Kishtwar.",
        "facts": ["Major railhead and highway staging point for both Kashmir Valley and Ladakh-bound journeys."],
        "tips": ["Secure luggage tightly and carry warm gloves before leaving Jammu in early spring—temperatures drop quickly past Patnitop.", "Check current highway advisories before departing toward Srinagar."],
        "tags": ["gateway", "roadtrip", "north-india"],
        "nearby": ["Patnitop", "Kishtwar", "Srinagar"],
    },
    {
        "state": "Jammu and Kashmir", "name": "Patnitop", "district": "Udhampur",
        "category": "Hill Station", "sub_categories": ["Pine Forest Ridge", "Highway Stop"],
        "lat": 33.0819, "lon": 75.3312,
        "video_ids": ["25lrVqu2mBM"],
        "description": "Forested hilltop station in the Shivalik range offering a scenic alternative detour route north via Batote toward Kishtwar and Sinthan Top/Daksum.",
        "facts": ["Starting point for taking the scenic interior Kishtwar–Daksum route into Kashmir instead of the main Banihal highway."],
        "tips": ["Confirm weather and pass clearance if branching off from Patnitop toward Kishtwar and Daksum in spring."],
        "tags": ["hill-station", "pine-forest", "roadtrip", "scenic"],
        "nearby": ["Kishtwar", "Daksum", "Jammu"],
    },
    {
        "state": "Jammu and Kashmir", "name": "Kishtwar", "district": "Kishtwar",
        "category": "Offbeat Destination", "sub_categories": ["Mountain Town", "River Valley"],
        "lat": 33.3116, "lon": 75.7662,
        "video_ids": ["25lrVqu2mBM", "nxo9bSRMico"],
        "description": "Rugged Himalayan mountain district along the Chenab River offering a dramatic, lesser-traveled approach to South Kashmir via Sinthan Pass and Daksum.",
        "facts": ["Alternative adventure route connecting Patnitop to Daksum and Anantnag/Srinagar."],
        "tips": ["Carry extra warm layers, fuel, and contingency time—mountain weather and landslide delays can strand travelers overnight.", "Check Sinthan Top pass opening status before committing to the Kishtwar–Daksum road."],
        "tags": ["offbeat", "himalayas", "adventure", "roadtrip"],
        "nearby": ["Daksum", "Patnitop", "Srinagar"],
    },
    {
        "state": "Jammu and Kashmir", "name": "Daksum", "district": "Anantnag",
        "category": "Offbeat Destination", "sub_categories": ["Alpine Meadow", "Forest Valley"],
        "lat": 33.6113, "lon": 75.4368,
        "video_ids": ["25lrVqu2mBM", "nxo9bSRMico", "2cow_3IJFYY"],
        "description": "Quiet conifer-fringed meadow and riverside valley in South Kashmir below Sinthan Pass, favored for peaceful nature stays and mountain camping.",
        "facts": ["Lies along the Kishtwar–Sinthan Top–Anantnag scenic corridor into the Kashmir Valley.", "Walk-in hotel rates were quoted around ₹4,000–₹5,000/night during limited-availability curfew detours."],
        "tips": ["Negotiate or pre-book accommodation—walk-in rates can hit ₹4,000–₹5,000/night if options are scarce during highway detours.", "Be mindful of local security advisories and pack cold-weather sleeping gear if camping (local landowners/dhabas often allow safe tent pitching for a nominal ₹10–₹50)."],
        "tags": ["offbeat", "valley", "camping", "nature"],
        "nearby": ["Kishtwar", "Srinagar", "Patnitop"],
    },
    {
        "state": "Jammu and Kashmir", "name": "Srinagar", "district": "Srinagar",
        "category": "Hill Station", "sub_categories": ["Lake City", "Heritage Gardens", "Gateway"],
        "lat": 34.0837, "lon": 74.7973,
        "video_ids": ["VqawwXA4zpU", "DxOwl-Y9VOY", "25lrVqu2mBM", "25rmLX4EPaE"],
        "description": "Summer capital of Jammu and Kashmir famed for Dal Lake, Mughal gardens, old-city crafts, and as the western gateway for roadtrips toward Ladakh.",
        "facts": ["Frequent base for travelers acclimatizing or organizing stays prior to crossing Zoji La toward Ladakh."],
        "tips": ["Monitor local news, weather, and curfew/traffic advisories daily and keep flexible backup plans.", "Stay with verified local hosts or registered houseboats to navigate shifting local conditions smoothly."],
        "tags": ["lake", "valley", "culture", "gateway"],
        "nearby": ["Dal Lake", "Daksum", "Gulmarg"],
    },

    # ==================== KARNATAKA ====================
    {
        "state": "Karnataka", "name": "Bengaluru", "district": "Bengaluru Urban",
        "category": "Tourist Attraction", "sub_categories": ["Metro City", "Roadtrip Hub"],
        "lat": 12.9716, "lon": 77.5946,
        "video_ids": ["kJW6D4R0kVk", "7mOL7cT7VSU", "qB4lKUQJ3mI", "17twzOK00uk"],
        "description": "Garden City and southern India's premier hub for roadtrip routes linking the Western Ghats, Tamil Nadu backroads (Denkanikottai–Krishnagiri), and Kerala.",
        "facts": ["Starting hub for the Great Indian Trail (GRIT) slow-travel motorcycle routes through Karnataka's Western Ghats."],
        "tips": ["Exit the city early in the morning to enjoy rural backroads toward Denkanikottai and Krishnagiri instead of heavy highway traffic."],
        "tags": ["city", "roadtrip", "hub", "gateway"],
        "nearby": ["Western Ghats (Karnataka Section)", "Denkanikottai", "Sagar"],
    },
    {
        "state": "Karnataka", "name": "Western Ghats (Karnataka Section)", "district": "Shivamogga",
        "category": "Natural Landmark", "sub_categories": ["Mountain Range", "Windmill Ridge Trail", "UNESCO World Heritage Site"],
        "lat": 13.9299, "lon": 75.5681,
        "video_ids": ["kJW6D4R0kVk", "_H1AuVUz4AY"],
        "description": "Lush biodiverse mountain corridor across Malnad and coastal Karnataka offering rural slow-travel trails, scenic hill roads, and a dramatic 30 km windmill ridge trail.",
        "facts": ["Featured in the Great Indian Trail (GRIT) slow-travel series emphasizing rural roads, village homestays, and local economies."],
        "tips": ["Skip fast highways and take curated village/rural trails to support local homestays and small eateries.", "Post-monsoon (October–January) offers vibrant greenery and clearer trail traction."],
        "tags": ["western-ghats", "slow-travel", "offbeat", "trail", "windmill"],
        "months": ["October", "November", "December", "January", "February"],
        "duration": 16,
        "nearby": ["Sagar", "Bhimgad Wildlife Sanctuary", "Jog Falls"],
    },
    {
        "state": "Karnataka", "name": "Sagar", "district": "Shivamogga",
        "category": "Offbeat Destination", "sub_categories": ["Malnad Town", "Forest Gateway"],
        "lat": 14.1670, "lon": 75.0290,
        "video_ids": ["kMZx9ERD-kU"],
        "description": "Quiet Malnad gateway town in Shivamogga district surrounded by areca plantations, empty forest roads, and routes heading north toward Jog Falls and Bhimgad.",
        "facts": ["Featured on Day 2 of the GRIT 2021 slow-travel ride from Sagar toward Bhimgad via village trails and waterfall detours."],
        "tips": ["Start early to cover village roads and detour safely to lesser-known waterfalls before dark.", "Watch for wildlife crossing empty rural tarmac stretches in the Western Ghats."],
        "tags": ["malnad", "offbeat", "forest", "roadtrip", "slow-travel"],
        "nearby": ["Jog Falls", "Bhimgad Wildlife Sanctuary", "Western Ghats (Karnataka Section)"],
    },
    {
        "state": "Karnataka", "name": "Bisle Ghat", "district": "Hassan",
        "category": "Natural Landmark", "sub_categories": ["Rainforest Pass", "Viewpoint", "Western Ghats"],
        "lat": 12.7176, "lon": 75.6914,
        "video_ids": ["kJW6D4R0kVk"],
        "description": "Lush biodiverse rainforest corridor and mountain pass nestled between Sakleshpur and Kukke Subramanya, celebrated for homestays, empty backroads, and Western Ghats vistas.",
        "facts": ["Featured homestay base during the Great Indian Trail (GRIT) slow-travel motorcycle ride through Karnataka's Western Ghats."],
        "tips": ["Stay in local village homestays around Bisle to experience slow travel and misty forest mornings.", "Watch for wildlife crossings and fog along winding rainforest curves."],
        "tags": ["western-ghats", "rainforest", "offbeat", "slow-travel", "homestay"],
        "duration": 4,
        "nearby": ["Western Ghats (Karnataka Section)", "Sagar", "Bengaluru"],
    },
    {
        "state": "Karnataka", "name": "Bhimgad Wildlife Sanctuary", "district": "Belagavi",
        "category": "Wildlife & Nature", "sub_categories": ["Wildlife Sanctuary", "Western Ghats Forest"],
        "lat": 15.6197, "lon": 74.2673,
        "video_ids": ["kMZx9ERD-kU"],
        "description": "Protected tropical forest sanctuary in Belagavi district along the Sahyadri ranges, known for caves, waterfalls, bats, and scenic low-traffic village access roads.",
        "facts": ["Destination of the Sagar-to-Bhimgad rural Western Ghats trail ride in the yt_data GRIT series."],
        "tips": ["Watch for ongoing roadwork and slow down on narrow forest bends for small wildlife crossings.", "Carry snacks and water; facilities inside forest stretches are minimal."],
        "tags": ["wildlife", "forest", "offbeat", "western-ghats"],
        "nearby": ["Sagar", "Western Ghats (Karnataka Section)", "Dudhsagar Falls"],
    },

    # ==================== KERALA ====================
    {
        "state": "Kerala", "name": "Thiruvananthapuram (Trivandrum)", "district": "Thiruvananthapuram",
        "category": "Cultural & Heritage", "sub_categories": ["Capital City", "Coastal Gateway"],
        "lat": 8.5241, "lon": 76.9366,
        "video_ids": ["mV4NyetYiEk"],
        "description": "Capital of Kerala located near the southern border with Tamil Nadu, serving as the jumping-off point for coastal rides north to Varkala and Kappil.",
        "facts": ["Often paired on day rides with Padmanabhapuram Palace across the nearby Tamil Nadu border."],
        "tips": ["Take the scenic coastal backroad north out of Thiruvananthapuram toward Varkala instead of the congested main highway."],
        "tags": ["capital", "coastal", "gateway", "culture"],
        "nearby": ["Varkala", "Kappil Beach", "Padmanabhapuram Palace"],
    },
    {
        "state": "Kerala", "name": "Varkala", "district": "Thiruvananthapuram",
        "category": "Beach & Coast", "sub_categories": ["Cliff Beach", "Coastal Town"],
        "lat": 8.7379, "lon": 76.7163,
        "video_ids": ["mV4NyetYiEk"],
        "description": "Laid-back coastal town famous for towering laterite cliffs overlooking the Arabian Sea and serene backwater roads running north to Kappil Beach.",
        "facts": ["Connected to Kappil Beach by a celebrated narrow coastal strip wedged between the Arabian Sea and Edava/Paravur backwaters."],
        "tips": ["Continue north along the coastal strip toward Kappil—rated one of India's most scenic coastal road stretches in yt_data."],
        "tags": ["cliff", "beach", "coastal", "sunset", "roadtrip"],
        "nearby": ["Kappil Beach", "Thiruvananthapuram (Trivandrum)", "Alappuzha"],
    },
    {
        "state": "Kerala", "name": "Kappil Beach", "district": "Thiruvananthapuram",
        "category": "Beach & Coast", "sub_categories": ["Scenic Coastal Road", "Backwaters"],
        "lat": 8.7785, "lon": 76.6805,
        "video_ids": ["mV4NyetYiEk"],
        "description": "Idyllic coastal stretch north of Varkala where a narrow scenic road runs right between the open Arabian Sea on one side and calm emerald backwaters on the other.",
        "facts": ["Described in yt_data as one of the most visually striking coastal roads in India."],
        "tips": ["Visit around early morning or golden hour for soft coastal light and dramatic reflections across the backwaters."],
        "tags": ["coastal-road", "beach", "backwaters", "photography", "offbeat"],
        "duration": 2,
        "nearby": ["Varkala", "Alappuzha", "Thiruvananthapuram (Trivandrum)"],
    },
    {
        "state": "Kerala", "name": "Alappuzha (Alleppey)", "district": "Alappuzha",
        "category": "Natural Landmark", "sub_categories": ["Backwaters", "Coastal Town"],
        "lat": 9.4981, "lon": 76.3388,
        "video_ids": ["mV4NyetYiEk", "BnL-eo3scQ0"],
        "description": "Famed backwater hub known as the 'Venice of the East', offering palm-lined canals, houseboats, and calm lagoons along Kerala's central coast.",
        "facts": ["Major junction where coastal roadtrips often pivot inland toward Kottayam and the cooler hills of Vagamon."],
        "tips": ["Coastal heat and humidity can be intense in summer—head inland to Vagamon/Idukki hills for cooler evenings.", "Verify local hartal/strike advisories in Kerala when planning road transit days."],
        "tags": ["backwaters", "houseboat", "coastal", "photography"],
        "nearby": ["Kottayam", "Vagamon", "Kochi"],
    },
    {
        "state": "Kerala", "name": "Kottayam", "district": "Kottayam",
        "category": "Tourist Attraction", "sub_categories": ["Inland Town", "Hill Gateway"],
        "lat": 9.5916, "lon": 76.5222,
        "video_ids": ["BnL-eo3scQ0"],
        "description": "Green inland town between Alappuzha's backwaters and the Western Ghats, known for rubber plantations, churches, and winding hill ascents to Vagamon.",
        "facts": ["Key transit link from coastal Alappuzha into the Idukki/Vagamon highlands."],
        "tips": ["Double-check navigation on backroads east of Kottayam—smaller hills roads branch frequently."],
        "tags": ["gateway", "plantations", "roadtrip"],
        "nearby": ["Vagamon", "Alappuzha (Alleppey)", "Kochi"],
    },
    {
        "state": "Kerala", "name": "Vagamon", "district": "Idukki",
        "category": "Hill Station", "sub_categories": ["Meadows", "Off-Road Ridge", "Campsite"],
        "lat": 9.6862, "lon": 76.9052,
        "video_ids": ["BnL-eo3scQ0", "NovjbqNwzT0"],
        "description": "Breezy, misty hill station spanning Idukki and Kottayam borders with rolling green meadows, pine forests, tea estates, and dramatic cliffside camping views.",
        "facts": ["Cliffside ridges near Vagamon experience strong overnight winds—tent anchoring and warm sleeping bags are essential."],
        "tips": ["Check wind forecasts and pitch camp securely away from exposed ledges.", "Carry a warm sleeping bag and light jacket—night temperatures drop sharply compared to coastal Kerala."],
        "tags": ["hill-station", "camping", "meadows", "off-roading", "views"],
        "nearby": ["Kottayam", "Alappuzha (Alleppey)", "Athirappilly Waterfalls"],
    },
    {
        "state": "Kerala", "name": "Kochi", "district": "Ernakulam",
        "category": "Cultural & Heritage", "sub_categories": ["Port City", "Heritage Hub"],
        "lat": 9.9312, "lon": 76.2673,
        "video_ids": ["YKL1xsRA6Xw"],
        "description": "Historic spice-trade port city combining colonial heritage, vibrant cafés, and gateway routes into Chalakudy, Athirappilly, and the Anamalai hills.",
        "facts": ["Recommended base for checking motorcycle route tips toward Athirappilly and Valparai."],
        "tips": ["Plan your exit north through Chalakudy early to enjoy the palm-plantation forest drive to Athirappilly and Sholayar."],
        "tags": ["port", "heritage", "gateway", "food"],
        "nearby": ["Athirappilly Waterfalls", "Vazhachal Waterfalls", "Alappuzha (Alleppey)"],
    },
    {
        "state": "Kerala", "name": "Athirappilly Waterfalls", "district": "Thrissur",
        "category": "Natural Landmark", "sub_categories": ["Waterfall", "Rainforest"],
        "lat": 10.2851, "lon": 76.5698,
        "video_ids": ["YKL1xsRA6Xw"],
        "description": "Kerala's largest waterfall plunging 80 ft amidst dense rainforest along the Chalakudy River, framed by scenic oil-palm plantations and Sholayar forest drives.",
        "facts": ["Lies on the celebrated Chalakudy–Athirappilly–Vazhachal–Valparai rainforest corridor."],
        "tips": ["Visit during or immediately after monsoon (July–December) for full waterfall volume—summer flow is significantly reduced.", "Drive slowly on the Sholayar forest stretch leading to Valparai and honor checkpost timing slips."],
        "tags": ["waterfall", "rainforest", "photography", "scenic-drive"],
        "months": ["July", "August", "September", "October", "November", "December"],
        "duration": 2.5,
        "nearby": ["Vazhachal Waterfalls", "Valparai", "Kochi"],
    },
    {
        "state": "Kerala", "name": "Vazhachal Waterfalls", "district": "Thrissur",
        "category": "Natural Landmark", "sub_categories": ["Waterfall", "Forest Checkpost"],
        "lat": 10.3037, "lon": 76.5973,
        "video_ids": ["YKL1xsRA6Xw"],
        "description": "Cascading rocky waterfall just upstream of Athirappilly at the entrance to the Sholayar/Anamalai rainforest corridor crossing into Tamil Nadu's Valparai.",
        "facts": ["Forest checkpost issues timed entry slips requiring travelers to exit the 50+ km Sholayar forest corridor within about 2 hours."],
        "tips": ["Keep your forest checkpost transit slip handy and do not linger past the 2-hour exit window across the Sholayar forest road.", "Continue onward to Valparai's sprawling tea estates for a full-day scenic loop."],
        "tags": ["waterfall", "forest", "roadtrip", "timed-entry"],
        "months": ["July", "August", "September", "October", "November", "December"],
        "duration": 1.5,
        "nearby": ["Athirappilly Waterfalls", "Valparai", "Kochi"],
    },

    # ==================== LADAKH ====================
    {
        "state": "Ladakh", "name": "Leh", "district": "Leh",
        "category": "Hill Station", "sub_categories": ["High Altitude Town", "Monasteries", "Gateway"],
        "lat": 34.1526, "lon": 77.5771,
        "video_ids": ["nk2eDWNTZww", "QauAtKgYf30", "gkvFO0Imxpw", "17twzOK00uk"],
        "description": "High-altitude capital of Ladakh at ~3,500 m, serving as the essential acclimatization hub and permit base for Khardung La, Pangong Tso, Hanle, and Tso Moriri.",
        "facts": ["Spending at least 1–2 full days acclimatizing in Leh before attempting high passes like Khardung La is strongly advised."],
        "tips": ["Rest at least 24–48 hours in Leh to prevent Acute Mountain Sickness (AMS) before riding up to Khardung La.", "Arrange Inner Line Permits (ILP) online or at Leh DC office before heading to Pangong Tso, Hanle, or Tso Moriri."],
        "tags": ["high-altitude", "ladakh", "acclimatization", "roadtrip"],
        "months": ["May", "June", "July", "August", "September"],
        "duration": 16,
        "nearby": ["Khardung La", "Pangong Tso", "Tso Moriri"],
    },
    {
        "state": "Ladakh", "name": "Khardung La", "district": "Leh",
        "category": "Natural Landmark", "sub_categories": ["High Altitude Mountain Pass", "Adventure"],
        "lat": 34.2787, "lon": 77.6047,
        "video_ids": ["nk2eDWNTZww", "QauAtKgYf30", "UTZKQzosVUs"],
        "description": "Iconic high-altitude pass north of Leh (~5,359 m) connecting the Indus Valley with Nubra Valley, famous for thin air, prayer flags, and dramatic snow views.",
        "facts": ["Located roughly 35–40 km from Leh town; weather and road surface conditions shift dramatically with season and snowfall."],
        "tips": ["Limit time spent right at the summit to 15–20 minutes to avoid altitude sickness.", "Leave Leh early in the morning for clearer skies and firmer snow/ice conditions on the descent."],
        "tags": ["pass", "high-altitude", "adventure", "roadtrip", "photography"],
        "months": ["May", "June", "July", "August", "September"],
        "duration": 2,
        "nearby": ["Leh", "Pangong Tso", "Nubra Valley"],
    },
    {
        "state": "Ladakh", "name": "Pangong Tso", "district": "Leh",
        "category": "Natural Landmark", "sub_categories": ["High Altitude Lake", "Camping"],
        "lat": 33.7595, "lon": 78.6674,
        "video_ids": ["2GOhigA8kNs", "gkvFO0Imxpw"],
        "description": "Breathtaking high-altitude brackish lake (~4,225 m) spanning the India–China border, renowned for shifting shades of blue and stark desert-mountain backdrops.",
        "facts": ["Major starting point for the rugged off-road Changthang traverse toward Hanle and Tso Moriri."],
        "tips": ["Top up fuel in Leh/Karu and carry spare fuel jerrycans if continuing onward to Hanle or Tso Moriri.", "Carry an Inner Line Permit and dress in windproof layers—evening winds turn freezing even in summer."],
        "tags": ["lake", "high-altitude", "camping", "photography", "adventure"],
        "months": ["May", "June", "July", "August", "September"],
        "duration": 8,
        "nearby": ["Hanle", "Tso Moriri", "Leh"],
    },
    {
        "state": "Ladakh", "name": "Hanle", "district": "Leh",
        "category": "Offbeat Destination", "sub_categories": ["Dark Sky Reserve", "High Altitude Village", "Monastery"],
        "lat": 32.7794, "lon": 78.9647,
        "video_ids": ["2GOhigA8kNs"],
        "description": "Remote high-altitude Changthang village hosting the Indian Astronomical Observatory and a historic hillside monastery, accessed via an adventurous off-road trail from Pangong Tso.",
        "facts": ["Featured in yt_data's Pangong-to-Hanle off-road adventure across barren sandy/rocky Changthang tracks."],
        "tips": ["Verify current permit eligibility (Inner Line Permit) before departing for Hanle.", "Download offline maps and carry extra fuel—distances between settlements are vast with zero petrol pumps."],
        "tags": ["offbeat", "stargazing", "high-altitude", "off-road", "changthang"],
        "months": ["May", "June", "July", "August", "September"],
        "duration": 8,
        "nearby": ["Pangong Tso", "Tso Moriri", "Leh"],
    },
    {
        "state": "Ladakh", "name": "Tso Moriri", "district": "Leh",
        "category": "Natural Landmark", "sub_categories": ["High Altitude Lake", "Wetland Reserve"],
        "lat": 32.9056, "lon": 78.3168,
        "video_ids": ["gkvFO0Imxpw"],
        "description": "Pristine, deep-blue alpine lake in Changthang (~4,522 m) fringed by snow peaks and nomadic Changpa pastures, quieter and less commercialized than Pangong Tso.",
        "facts": ["Accessed from Pangong via Chushul–Nyoma or Mahe; remote dirt flats feature dozens of diverging tire tracks with few signboards."],
        "tips": ["Do not rely solely on tire tracks—carry offline GPS tracks and ask ITBP/local travelers at checkpoints when routes diverge.", "Acclimatize well before sleeping near Korzok village as Tso Moriri sits higher than Pangong Tso."],
        "tags": ["lake", "offbeat", "high-altitude", "wetland", "adventure"],
        "months": ["May", "June", "July", "August", "September"],
        "duration": 8,
        "nearby": ["Chushul", "Hanle", "Pangong Tso"],
    },
    {
        "state": "Ladakh", "name": "Chushul", "district": "Leh",
        "category": "Offbeat Destination", "sub_categories": ["Border Village", "Changthang Route", "Permit Zone"],
        "lat": 33.6119, "lon": 78.6476,
        "video_ids": ["gkvFO0Imxpw"],
        "description": "Remote high-altitude border village south of Pangong Tso lying close to the Indo–China frontier along the rugged Changthang route to Hanle and Tso Moriri.",
        "facts": ["Requires a special Inner Line Permit obtained in Leh specifically listing the Chushul route."],
        "tips": ["Obtain the Chushul-endorsed permit in Leh before departing Pangong Tso—checkpoints strictly enforce border access.", "Carry extra fuel and offline GPS as signboards are sparse across desert flats."],
        "tags": ["border", "offbeat", "changthang", "permit", "ladakh"],
        "months": ["May", "June", "July", "August", "September"],
        "duration": 2,
        "nearby": ["Pangong Tso", "Tso Moriri", "Hanle"],
    },
    {
        "state": "Ladakh", "name": "Lamayuru", "district": "Leh",
        "category": "Religious & Spiritual Site", "sub_categories": ["Ancient Monastery", "Moonland Landscape"],
        "lat": 34.2827, "lon": 76.7745,
        "video_ids": ["fzURniAM0jQ"],
        "description": "Dramatic high-altitude monastery village along the Leh–Kargil highway famous for eroded yellow 'Moonland' rock formations and steep winding Himalayan descents.",
        "facts": ["Referenced in Toll Free Traveller's mountain riding notes for demanding steep descents where drum/rear brakes easily overheat."],
        "tips": ["Use engine braking on steep descents around Lamayuru to prevent rear-brake fade and overheating.", "Pause at the Moonland viewpoint late afternoon for sculptural shadow contrast."],
        "tags": ["monastery", "moonland", "ladakh", "roadtrip"],
        "months": ["May", "June", "July", "August", "September"],
        "duration": 3,
        "nearby": ["Leh", "Khardung La", "Pangong Tso"],
    },

    # ==================== MADHYA PRADESH ====================
    {
        "state": "Madhya Pradesh", "name": "Jabalpur", "district": "Jabalpur",
        "category": "Tourist Attraction", "sub_categories": ["Highway Transit City", "Cultural", "Nature Gateway"],
        "lat": 23.1815, "lon": 79.9864,
        "video_ids": ["Z_gx_VOS4c0", "tIJ0EQnHBe0"],
        "description": "Central Indian city along the Narmada River connecting southern highways northward toward Uttar Pradesh and Lucknow.",
        "facts": ["Key cross-state transit hub featured in the #Tourof2Kingdoms ride from South India toward Lucknow."],
        "tips": ["Watch for cattle and heavy truck traffic on state highways north of Jabalpur toward UP.", "Pair a stop in Jabalpur with Bhedaghat Marble Rocks and Dhuandhar Falls."],
        "tags": ["central-india", "roadtrip", "narmada", "gateway"],
        "nearby": ["Bhedaghat", "Dhuandhar Falls", "Kanha National Park"],
    },

    # ==================== MAHARASHTRA ====================
    {
        "state": "Maharashtra", "name": "Pune", "district": "Pune",
        "category": "Cultural & Heritage", "sub_categories": ["Metro City", "Ghats Gateway"],
        "lat": 18.5204, "lon": 73.8567,
        "video_ids": ["Pc7ckx3hQKM"],
        "description": "Cultural capital of Maharashtra and the classic starting point for scenic drives across Mulshi and Tamhini Ghat down to the Konkan Coast.",
        "facts": ["Direct gateway to State Highway 4 (Konkan Coastal Highway) via Mulshi and Tamhini Ghat."],
        "tips": ["Start early from Pune to clear city traffic before crossing Mulshi Lake and descending Tamhini Ghat."],
        "tags": ["city", "gateway", "roadtrip", "ghats"],
        "nearby": ["Tamhini Ghat", "Mulshi Lake", "Konkan Coast (SH4)"],
    },
    {
        "state": "Maharashtra", "name": "Mulshi Lake", "district": "Pune",
        "category": "Natural Landmark", "sub_categories": ["Lake", "Dam / Reservoir", "Scenic Drive"],
        "lat": 18.5269, "lon": 73.4706,
        "video_ids": ["Pc7ckx3hQKM"],
        "description": "Serene Sahyadri backwater reservoir west of Pune leading directly into the forested mountain curves of Tamhini Ghat.",
        "facts": ["Lies on the popular Pune-to-Dapoli/Konkan roadtrip corridor."],
        "tips": ["Stop at lakeside tea stalls in the morning for misty Western Ghats views before climbing Tamhini Ghat."],
        "tags": ["lake", "sahyadris", "monsoon", "roadtrip"],
        "nearby": ["Tamhini Ghat", "Pune", "Konkan Coast (SH4)"],
    },
    {
        "state": "Maharashtra", "name": "Tamhini Ghat", "district": "Pune",
        "category": "Natural Landmark", "sub_categories": ["Mountain Pass", "Waterfalls", "Scenic Drive"],
        "lat": 18.4450, "lon": 73.4280,
        "video_ids": ["Pc7ckx3hQKM"],
        "description": "Winding Sahyadri mountain pass connecting Pune plateau with the Konkan coast, blanketed in thick forests and seasonal cascades.",
        "facts": ["Connects Mulshi directly toward Kolad, Mangaon, and Dapoli on Maharashtra's Konkan coast."],
        "tips": ["Expect fog and slippery patches during monsoon months; ride cautiously on blind hairpin turns."],
        "tags": ["ghat", "pass", "western-ghats", "roadtrip", "monsoon"],
        "nearby": ["Mulshi Lake", "Dapoli", "Konkan Coast (SH4)"],
    },
    {
        "state": "Maharashtra", "name": "Dapoli", "district": "Ratnagiri",
        "category": "Beach & Coast", "sub_categories": ["Coastal Town", "Ferry Access", "Lighthouse"],
        "lat": 17.7569, "lon": 73.1869,
        "video_ids": ["Pc7ckx3hQKM"],
        "description": "Breezy coastal town in Ratnagiri district known for quiet Konkan beaches, fishing hamlets, lighthouse cliffs, and proximity to the Dabhol Creek ferry crossing.",
        "facts": ["Direct gateway to the scenic Dabhol Creek vehicular ferry along State Highway 4."],
        "tips": ["Look near local bus stands if seeking hot tea or breakfast at very early hours along the Konkan coast.", "Time your arrival around ferry crossings at Dabhol Creek."],
        "tags": ["konkan", "coastal", "ferry", "beach", "roadtrip"],
        "nearby": ["Dabhol Creek Ferry", "Konkan Coast (SH4)", "Tamhini Ghat"],
    },
    {
        "state": "Maharashtra", "name": "Dabhol Creek Ferry", "district": "Ratnagiri",
        "category": "Offbeat Destination", "sub_categories": ["Coastal Ferry Crossing", "Creek"],
        "lat": 17.5835, "lon": 73.1753,
        "video_ids": ["Pc7ckx3hQKM"],
        "description": "Quintessential Konkan vehicular ferry crossing along State Highway 4 carrying bikes, cars, and passengers across the scenic Dabhol estuary.",
        "facts": ["Wait times and relaxed creek crossings are highlighted as a signature part of the Konkan Coastal Highway experience."],
        "tips": ["Keep buffer time in your itinerary for ferry queues, especially on weekends and holidays.", "Have small cash ready for vehicular ferry tickets."],
        "tags": ["ferry", "konkan", "coastal", "offbeat", "roadtrip"],
        "duration": 1,
        "nearby": ["Dapoli", "Konkan Coast (SH4)", "Guhagar"],
    },
    {
        "state": "Maharashtra", "name": "Konkan Coast (SH4)", "district": "Ratnagiri",
        "category": "Beach & Coast", "sub_categories": ["Coastal Highway", "Fishing Villages", "Ferries"],
        "lat": 17.2833, "lon": 73.2833,
        "video_ids": ["OC7HRiUTVQM", "Pc7ckx3hQKM"],
        "description": "Maharashtra's iconic coastal route (State Highway 4) meandering through quiet fishing hamlets, coconut groves, sea cliffs, lighthouses, and creek ferry crossings.",
        "facts": ["Called a state highway, SH4 feels like a narrow, charming rural coastal lane—best enjoyed slowly rather than for speed."],
        "tips": ["Ride slowly through narrow village lanes and enjoy the multiple creek ferries (such as Dabhol and Tavasal) as breaks.", "Carry cash for ferries and small village eateries."],
        "tags": ["konkan", "coastal-road", "ferry", "scenic-drive", "offbeat"],
        "duration": 16,
        "nearby": ["Dapoli", "Dabhol Creek Ferry", "Tamhini Ghat"],
    },

    # ==================== MANIPUR ====================
    {
        "state": "Manipur", "name": "Imphal", "district": "Imphal West",
        "category": "Cultural & Heritage", "sub_categories": ["Capital City", "Culture", "Northeast Circuit"],
        "lat": 24.8170, "lon": 93.9368,
        "video_ids": ["5RThmNsg0zQ"],
        "description": "Capital of Manipur nestled in a fertile valley, visited on the Mizoram–Manipur leg of the 2,000+ km Northeast India motorcycle expedition.",
        "facts": ["Key cultural destination on the trans-Northeast highway circuit connecting Mizoram, Manipur, and Nagaland."],
        "tips": ["Inner Line Permit (ILP) required for domestic Indian tourists (obtain online beforehand).", "Verify current local travel advisories before visiting."],
        "tags": ["northeast", "capital", "culture", "roadtrip"],
        "nearby": ["Loktak Lake", "Kangla Fort", "Kohima"],
    },

    # ==================== MEGHALAYA ====================
    {
        "state": "Meghalaya", "name": "Umiam Lake (Barapani)", "district": "Ri-Bhoi",
        "category": "Natural Landmark", "sub_categories": ["Lake", "Scenic Highway Junction"],
        "lat": 25.6596, "lon": 91.9036,
        "video_ids": ["z1l0yT_-GCs"],
        "description": "Expansive hillside reservoir just north of Shillong where travelers branch right to Shillong or continue straight along an acclaimed 88 km scenic route toward Jowai.",
        "facts": ["The ~88 km highway stretch continuing straight past the Umiam junction toward Jowai is praised as one of Meghalaya's finest drives."],
        "tips": ["Pause at the viewpoints above Umiam Lake early in the morning before mist rolls in.", "Turn straight toward Jowai from Umiam if heading to Krang Suri Waterfall without entering Shillong traffic."],
        "tags": ["lake", "scenic-drive", "northeast", "photography"],
        "duration": 1.5,
        "nearby": ["Shillong", "Jowai", "Krang Suri Waterfall"],
    },
    {
        "state": "Meghalaya", "name": "Shillong", "district": "East Khasi Hills",
        "category": "Hill Station", "sub_categories": ["Capital City", "Off-Roading", "Culture"],
        "lat": 25.5788, "lon": 91.8933,
        "video_ids": ["lZY2YNdvqK8", "JZiGOH4UHfs", "sX9jgqqRLrU"],
        "description": "Highland capital of Meghalaya famed for misty pine hills, vintage 4x4 sunrise viewpoints, music culture, and as the base for Cherrapunji, Dawki, and Jowai.",
        "facts": ["Morning sunrise excursions above the clouds near Shillong regularly drop to crisp, cold pre-dawn temperatures."],
        "tips": ["Layer up warmly for 5:00 AM sunrise viewpoints around Shillong.", "Weather shifts rapidly from sunny to heavy drizzle—always pack waterproof gear."],
        "tags": ["hill-station", "capital", "sunrise", "off-roading", "northeast"],
        "nearby": ["Umiam Lake (Barapani)", "Cherrapunji (Sohra)", "Dawki"],
    },
    {
        "state": "Meghalaya", "name": "Cherrapunji (Sohra)", "district": "East Khasi Hills",
        "category": "Hill Station", "sub_categories": ["Plateau Town", "Waterfalls", "Caves"],
        "lat": 25.2702, "lon": 91.7323,
        "video_ids": ["JZiGOH4UHfs", "ovEg2RLNF2Y"],
        "description": "Lush cliffside plateau town famous for dramatic waterfalls, limestone caves, dense cloudscapes, and as the trailhead base (via Tyrna village) for Nongriat.",
        "facts": ["One of the wettest inhabited places on earth; smooth mountain highways connect it cleanly from Shillong."],
        "tips": ["Leave heavy luggage in Cherrapunji before descending the steep stairs from Tyrna village to Nongriat.", "Bring reliable rain gear regardless of month."],
        "tags": ["waterfalls", "hill-station", "monsoon", "meghalaya"],
        "nearby": ["Nongriat", "Double Decker Living Root Bridge", "Mawlynnong"],
    },
    {
        "state": "Meghalaya", "name": "Nongriat", "district": "East Khasi Hills",
        "category": "Offbeat Destination", "sub_categories": ["Village", "Trekking Base", "Living Root Bridges"],
        "lat": 25.2528, "lon": 91.6749,
        "video_ids": ["JZiGOH4UHfs", "ovEg2RLNF2Y"],
        "description": "Remote Khasi hill village deep inside the misty rainforest gorge below Tyrna, accessible only on foot down thousands of steep stone steps.",
        "facts": ["Trail length is far more strenuous than casual local estimates of '2 km'—thousands of steep steps down and back up."],
        "tips": ["Pack ultra-light in a small backpack—never carry heavy saddle bags or rolling luggage down the steps.", "Book homestays in advance as village accommodation is basic and limited; expect humid conditions."],
        "tags": ["offbeat", "trekking", "village", "root-bridge", "meghalaya"],
        "duration": 8,
        "nearby": ["Double Decker Living Root Bridge", "Cherrapunji (Sohra)", "Dawki"],
    },
    {
        "state": "Meghalaya", "name": "Double Decker Living Root Bridge", "district": "East Khasi Hills",
        "category": "Natural Landmark", "sub_categories": ["Bio-Engineering Wonder", "Trekking", "Heritage"],
        "lat": 25.2512, "lon": 91.6710,
        "video_ids": ["ovEg2RLNF2Y"],
        "description": "Remarkable two-tiered living bridge (Umshiang) hand-woven over decades from living rubber-tree roots by the Khasi community of Nongriat.",
        "facts": ["Reached via a demanding steep stone-staircase descent from Tyrna village (3,000+ steps each way)."],
        "tips": ["Start the trek early in the morning with ample water, grip shoes, and minimal baggage.", "Plan an overnight stay in Nongriat if you want to hike onward to Rainbow Falls without rushing the climb back up."],
        "tags": ["trekking", "iconic", "living-root-bridge", "nature", "photography"],
        "duration": 6,
        "nearby": ["Nongriat", "Cherrapunji (Sohra)", "Mawlynnong"],
    },
    {
        "state": "Meghalaya", "name": "Mawlynnong", "district": "East Khasi Hills",
        "category": "Offbeat Destination", "sub_categories": ["Eco Village", "Cultural"],
        "lat": 25.2022, "lon": 91.9163,
        "video_ids": ["JZiGOH4UHfs"],
        "description": "Famed community-maintained Khasi village celebrated as one of Asia's cleanest villages, surrounded by bamboo walkways, flower gardens, and nearby living root bridges.",
        "facts": ["Lies conveniently between Cherrapunji and Dawki along the scenic southern Meghalaya border ridge."],
        "tips": ["Respect village cleanliness norms—use bamboo dustbins and avoid single-use plastics.", "Pair Mawlynnong with Dawki/Umngot River on the same day."],
        "tags": ["village", "eco-tourism", "cleanest-village", "family-friendly"],
        "duration": 2.5,
        "nearby": ["Dawki", "Cherrapunji (Sohra)", "Krang Suri Waterfall"],
    },
    {
        "state": "Meghalaya", "name": "Dawki", "district": "West Jaintia Hills",
        "category": "Natural Landmark", "sub_categories": ["River", "Border Town", "Boating"],
        "lat": 25.1846, "lon": 92.0209,
        "video_ids": ["JZiGOH4UHfs"],
        "description": "Border town on the India–Bangladesh frontier famous for the crystal-clear emerald waters of the Umngot River and dramatic suspension-bridge views.",
        "facts": ["Situated along the southern foothills connecting Mawlynnong toward Jowai."],
        "tips": ["Visit between October and March for peak water clarity—monsoon runoff turns the river muddy.", "Confirm boating rates before boarding."],
        "tags": ["river", "boating", "photography", "scenic"],
        "duration": 2.5,
        "nearby": ["Mawlynnong", "Krang Suri Waterfall", "Jowai"],
    },
    {
        "state": "Meghalaya", "name": "Jowai", "district": "West Jaintia Hills",
        "category": "Hill Station", "sub_categories": ["Jaintia Hills Town", "Waterfall Gateway"],
        "lat": 25.4480, "lon": 92.2016,
        "video_ids": ["z1l0yT_-GCs"],
        "description": "Pleasant hill town in the Jaintia Hills reached via the celebrated 88 km highway past Umiam Lake, serving as the primary gateway to Krang Suri Waterfall.",
        "facts": ["Noticeably cooler and mistier than the hot Assam plains just an hour downhill."],
        "tips": ["Enjoy the scenic highway ride from Umiam junction straight to Jowai bypassing Shillong congestion."],
        "tags": ["jaintia-hills", "roadtrip", "gateway", "meghalaya"],
        "nearby": ["Krang Suri Waterfall", "Dawki", "Umiam Lake (Barapani)"],
    },
    {
        "state": "Meghalaya", "name": "Krang Suri Waterfall", "district": "West Jaintia Hills",
        "category": "Natural Landmark", "sub_categories": ["Waterfall", "Swimming Pool"],
        "lat": 25.2747, "lon": 92.1920,
        "video_ids": ["z1l0yT_-GCs"],
        "description": "Mesmerizing turquoise waterfall tucked in the Jaintia Hills near Jowai, prized for its clear plunge pool ideal for swimming and cliffside viewpoints.",
        "facts": ["Highlighted in yt_data Vlog 17 as 'the most stunning waterfall in Meghalaya', ideal for spending a couple of hours swimming."],
        "tips": ["Carry swimwear, dry clothes, and waterproof bags—sudden heavy rainstorms can return quickly in Jaintia Hills.", "Hire a life jacket if swimming near the deeper plunge pool area."],
        "tags": ["waterfall", "swimming", "turquoise", "photography", "meghalaya"],
        "duration": 3,
        "nearby": ["Jowai", "Dawki", "Mawlynnong"],
    },

    # ==================== MIZORAM ====================
    {
        "state": "Mizoram", "name": "Aizawl", "district": "Aizawl",
        "category": "Hill Station", "sub_categories": ["Capital City", "Ridge Town", "Culture"],
        "lat": 23.7271, "lon": 92.7176,
        "video_ids": ["5RThmNsg0zQ"],
        "description": "Dramatic hilltop capital of Mizoram featured in the 2,000+ km Northeast motorcycle expedition linking Mizoram eastward to Manipur.",
        "facts": ["Key leg of the Assam Rifles & Jawa Northeast India rally across the Seven Sisters."],
        "tips": ["Inner Line Permit (ILP) required for domestic Indian travelers (available online or at Lengpui Airport)."],
        "tags": ["northeast", "hill-town", "culture", "roadtrip"],
        "nearby": ["Reiek", "Vantawng Falls", "Imphal"],
    },

    # ==================== NAGALAND ====================
    {
        "state": "Nagaland", "name": "Kohima", "district": "Kohima",
        "category": "Cultural & Heritage", "sub_categories": ["Capital City", "Tribal Heritage", "Trekking Base"],
        "lat": 25.6751, "lon": 94.1086,
        "video_ids": ["l6TcpVxh3l4", "EVxc97GLnh0"],
        "description": "Hilltop capital of Nagaland and base for arranging local guides and road access to the iconic Dzukou Valley trek.",
        "facts": ["Connects easily to Viswema/Zakhama trailheads for the Dzukou Valley hike."],
        "tips": ["Obtain an Inner Line Permit (ILP) prior to entering Nagaland.", "Arrange a reliable local guide in Kohima before tackling the steep Dzukou Valley trailhead."],
        "tags": ["nagaland", "culture", "gateway", "northeast"],
        "nearby": ["Dzukou Valley", "Khonoma", "Imphal"],
    },
    {
        "state": "Nagaland", "name": "Dzukou Valley", "district": "Kohima",
        "category": "Adventure & Trekking", "sub_categories": ["Alpine Valley", "Trekking", "Offbeat"],
        "lat": 25.5653, "lon": 94.0769,
        "video_ids": ["l6TcpVxh3l4"],
        "description": "High-altitude emerald valley straddling the Nagaland–Manipur border famed for sweeping rolling bamboo hills, seasonal wild lilies, and winding mountain streams.",
        "facts": ["Trailhead access involves a rough 5–8 km rocky steep track off the highway followed by a demanding uphill climb."],
        "tips": ["Carry high-energy picnic food (boiled eggs, potatoes, bread, water) for the full-day trek.", "Double-check trail forks carefully or trek with a local Kohima guide to avoid wrong turns."],
        "tags": ["trekking", "valley", "offbeat", "photography", "adventure"],
        "months": ["June", "July", "August", "September", "October", "November"],
        "duration": 10,
        "nearby": ["Kohima", "Khonoma", "Imphal"],
    },

    # ==================== ODISHA ====================
    {
        "state": "Odisha", "name": "Balasore", "district": "Balasore",
        "category": "Tourist Attraction", "sub_categories": ["Highway Town", "Local Dhabas", "Coastal"],
        "lat": 21.4942, "lon": 86.9317,
        "video_ids": ["l59x5zyvKAY"],
        "description": "Coastal northern Odisha highway town along NH16 linking Visakhapatnam/Bhubaneswar northward toward Kolkata, known for hearty low-cost highway dhaba meals.",
        "facts": ["Hearty local dhaba lunch (chicken curry, rice, vegetables, curd) reported at ~₹90 during the East Coast solo ride."],
        "tips": ["Great budget meal and overnight rest stop on the NH16 corridor between Bhubaneswar and Kolkata (~₹90 filling dhaba lunches)."],
        "tags": ["east-coast", "roadtrip", "budget-food", "odisha"],
        "nearby": ["Bhubaneswar Old Town", "Kolkata", "Chandipur Beach"],
    },
    {
        "state": "Odisha", "name": "Bhubaneswar Old Town", "district": "Khordha",
        "category": "Historical Monument", "sub_categories": ["Temple Quarter", "Architecture", "Cycling Trail"],
        "lat": 20.2382, "lon": 85.8338,
        "video_ids": ["tKap4Chp_4w"],
        "description": "Historic temple quarter of Bhubaneswar packed with centuries-old Kalinga sandstone temples, sacred tanks, street murals, and vibrant local sweet shops.",
        "facts": ["Docking-station public bicycles make slow exploration of Old Town temples and street art easy and inexpensive."],
        "tips": ["Rent a city dock bicycle via app to glide slowly through Old Town lanes and temple alleys for minimal cost.", "Sample freshly made Odia sweets like rasagola/chhena poda from traditional Old Town sweet shops."],
        "tags": ["temples", "heritage", "cycling", "food", "kalinga-architecture"],
        "duration": 4,
        "nearby": ["Lingaraj Temple", "Udayagiri and Khandagiri Caves", "Puri"],
    },

    # ==================== PUDUCHERRY ====================
    {
        "state": "Puducherry", "name": "Yanam", "district": "Yanam",
        "category": "Tourist Attraction", "sub_categories": ["Enclave Town", "Godavari Delta", "Fuel Stop"],
        "lat": 16.7333, "lon": 82.2167,
        "video_ids": ["lTjduwvSPJ8"],
        "description": "Quiet coastal enclave of the Union Territory of Puducherry set on the Godavari delta inside Andhra Pradesh, famous among roadtrippers for lower UT fuel taxes and riverside parks.",
        "facts": ["Petrol priced around ₹67/L versus ₹76/L in surrounding Andhra Pradesh during the 2017 solo ride—making it a classic highway tank-up stop."],
        "tips": ["Top up your fuel tank when passing Yanam to save on UT-rate petrol before heading to Coringa Wildlife Sanctuary or Visakhapatnam."],
        "tags": ["enclave", "union-territory", "fuel-stop", "roadtrip"],
        "duration": 1,
        "nearby": ["Coringa Wildlife Sanctuary", "Visakhapatnam", "Kakinada"],
    },

    # ==================== RAJASTHAN ====================
    {
        "state": "Rajasthan", "name": "Jodhpur", "district": "Jodhpur",
        "category": "Historical Monument", "sub_categories": ["Blue City", "Fort", "Architecture"],
        "lat": 26.2389, "lon": 73.0243,
        "video_ids": ["OC7HRiUTVQM"],
        "description": "Vibrant 'Blue City' of Rajasthan celebrated for towering Mehrangarh Fort, blue-painted old quarters, desert cuisine, and wide open highways into Gujarat.",
        "facts": ["Featured on the solo Delhi-to-Chennai detour through Rajasthan where planned 5-day stays easily turn into 10 days."],
        "tips": ["Budget extra days in Rajasthan—Jodhpur's architecture, food, and open highways invite slow exploration.", "Pair with Mehrangarh Fort and Jaswant Thada early in the morning."],
        "tags": ["heritage", "blue-city", "architecture", "roadtrip"],
        "nearby": ["Mehrangarh Fort", "Jaswant Thada", "Rann of Kutch (White Desert)"],
    },

    # ==================== SIKKIM ====================
    {
        "state": "Sikkim", "name": "Gangtok", "district": "Gangtok",
        "category": "Hill Station", "sub_categories": ["Capital City", "Permit Hub", "Monasteries"],
        "lat": 27.3389, "lon": 88.6065,
        "video_ids": ["2EMokwGlyjw", "fzURniAM0jQ"],
        "description": "Hill capital of Sikkim and the mandatory administrative permit hub for North Sikkim (Lachen/Gurudongmar) and East Sikkim (Zuluk/Old Silk Route) travel.",
        "facts": ["Permit offices close over weekends—arriving on a weekday helps secure North Sikkim and Zuluk permits the same day.", "Local snacks/street-side charges noted around ₹20 for small items."],
        "tips": ["Reach Gangtok on a weekday morning to submit North Sikkim / Old Silk Route (Zuluk) permits without losing days to weekend office closures.", "Carry original ID, passport photos, vehicle RC, PUC, and insurance photocopies."],
        "tags": ["capital", "permits", "sikkim", "gateway"],
        "nearby": ["Mangan", "Lachen", "Zuluk"],
    },
    {
        "state": "Sikkim", "name": "Mangan", "district": "Mangan",
        "category": "Hill Station", "sub_categories": ["Gateway Town", "Fuel Stop"],
        "lat": 27.5097, "lon": 88.5340,
        "video_ids": ["zhgEIVKHWP0"],
        "description": "District headquarters of North Sikkim perched above the Teesta River gorge, serving as the vital fuel and supply stop on the route to Lachen and Lachung.",
        "facts": ["Nearest reliable petrol pump before climbing to Lachen/Gurudongmar—high-altitude villagers mostly stock diesel for trucks and jeeps, not petrol."],
        "tips": ["Always top up petrol at Mangan—petrol is very hard to find beyond this town in North Sikkim.", "Expect basic homestay amenities (intermittent electricity and bucket-only hot water) higher up the valley."],
        "tags": ["gateway", "fuel-stop", "north-sikkim", "roadtrip"],
        "nearby": ["Lachen", "Gangtok", "Yumthang Valley"],
    },
    {
        "state": "Sikkim", "name": "Lachen", "district": "Mangan",
        "category": "Hill Station", "sub_categories": ["Alpine Village", "Monastery", "Gateway"],
        "lat": 27.7161, "lon": 88.5571,
        "video_ids": ["2EMokwGlyjw", "zhgEIVKHWP0", "OApc8VH1OSM"],
        "description": "Picturesque high-altitude mountain village in North Sikkim serving as the overnight staging point for early-morning departures to Gurudongmar Lake.",
        "facts": ["Mornings routinely start around 5:00–5:30 AM from Lachen for long high-altitude riding days."],
        "tips": ["Refuel earlier at Mangan and secure Restricted/Protected Area Permits in advance.", "Start by 5:30 AM to maximize clear-sky mountain views before afternoon clouds gather."],
        "tags": ["north-sikkim", "alpine", "roadtrip", "bucket-list"],
        "months": ["March", "April", "May", "October", "November", "December"],
        "duration": 8,
        "nearby": ["Mangan", "Yumthang Valley", "Zero Point (Yumesamdong)"],
    },
    {
        "state": "Sikkim", "name": "Yumthang Valley", "district": "Mangan",
        "category": "Natural Landmark", "sub_categories": ["Valley of Flowers", "Hot Springs", "Alpine"],
        "lat": 27.8267, "lon": 88.6958,
        "video_ids": ["OApc8VH1OSM"],
        "description": "Spectacular North Sikkim alpine valley (~3,564 m) carpeted with blooming rhododendrons in late spring and surrounded by soaring snow-dusted peaks.",
        "facts": ["Visited in May as part of a 10-day clockwise motorcycle loop across Sikkim."],
        "tips": ["Visit in April–May for peak rhododendron blooms; carry warm layers even in summer.", "Continue north up the valley road to Zero Point (Yumesamdong)."],
        "tags": ["valley", "flowers", "himalayas", "photography", "sikkim"],
        "months": ["March", "April", "May", "October", "November"],
        "duration": 4,
        "nearby": ["Zero Point (Yumesamdong)", "Lachen", "Mangan"],
    },
    {
        "state": "Sikkim", "name": "Zero Point (Yumesamdong)", "district": "Mangan",
        "category": "Natural Landmark", "sub_categories": ["High Altitude Snow Point", "Alpine Valley"],
        "lat": 27.8825, "lon": 88.6939,
        "video_ids": ["OApc8VH1OSM"],
        "description": "Dramatic high-altitude end-of-road snow valley (~4,660 m) north of Yumthang near the Tibetan border, ringed by glacial ridges and yak pastures.",
        "facts": ["Paired with Yumthang Valley on North Sikkim summer expedition circuits."],
        "tips": ["Dress for sub-zero wind chill even in May and avoid staying too long if experiencing headache or breathlessness.", "Special North Sikkim permits are mandatory."],
        "tags": ["high-altitude", "snow", "sikkim", "adventure", "photography"],
        "months": ["March", "April", "May", "October", "November"],
        "duration": 2,
        "nearby": ["Yumthang Valley", "Lachen", "Mangan"],
    },
    {
        "state": "Sikkim", "name": "Pelling", "district": "Gyalshing",
        "category": "Hill Station", "sub_categories": ["Viewpoint Town", "Monasteries", "Kanchenjunga Views"],
        "lat": 27.3195, "lon": 88.2400,
        "video_ids": ["zhgEIVKHWP0", "fzURniAM0jQ", "OApc8VH1OSM"],
        "description": "Popular West Sikkim hill town offering sweeping sunrise views of Mount Kanchenjunga and easy access to Pemayangtse Monastery and Singshore Bridge.",
        "facts": ["Starting hub for visiting Singshore Bridge and scenic west/south Sikkim circuits."],
        "tips": ["Wake early for clear Kanchenjunga visibility before clouds build.", "Ask locals about alternate scenic approaches via Darjeeling when riding from Siliguri/Bagdogra."],
        "tags": ["kanchenjunga", "hill-station", "monastery", "photography"],
        "nearby": ["Singshore Bridge", "Aritar", "Darjeeling"],
    },
    {
        "state": "Sikkim", "name": "Singshore Bridge", "district": "Gyalshing",
        "category": "Tourist Attraction", "sub_categories": ["Suspension Bridge", "Gorge Viewpoint"],
        "lat": 27.2586, "lon": 88.2036,
        "video_ids": ["fzURniAM0jQ"],
        "description": "Asia's second-highest suspension bridge near Pelling spanning a vertiginous misty gorge between two mountain ridges in West Sikkim.",
        "facts": ["Recommended by Pelling locals as a must-see landmark; periodically restricted to pedestrian access during structural maintenance."],
        "tips": ["Check whether vehicles are currently allowed across or only pedestrians before riding directly to the bridge.", "On steep West Sikkim descents, rely on engine braking to avoid overheating rear brakes."],
        "tags": ["bridge", "suspension-bridge", "gorge", "west-sikkim", "photography"],
        "duration": 1.5,
        "nearby": ["Pelling", "Tarey Bhir", "Darjeeling"],
    },
    {
        "state": "Sikkim", "name": "Tarey Bhir", "district": "Namchi",
        "category": "Natural Landmark", "sub_categories": ["Cliff Ridge", "Viewpoint"],
        "lat": 27.0819, "lon": 88.4149,
        "video_ids": ["fzURniAM0jQ"],
        "description": "Dramatic knife-edge cliff ridge in South Sikkim offering panoramic views of the Teesta and Rangeet river valleys when skies are clear.",
        "facts": ["Views are highly weather-dependent—dense clouds frequently obscure the valley below."],
        "tips": ["Visit in clear winter/autumn mornings rather than foggy monsoon afternoons to avoid white-out views."],
        "tags": ["viewpoint", "ridge", "south-sikkim", "offbeat"],
        "duration": 1.5,
        "nearby": ["Pelling", "Aritar", "Singshore Bridge"],
    },
    {
        "state": "Sikkim", "name": "Aritar", "district": "Pakyong",
        "category": "Offbeat Destination", "sub_categories": ["Mountain Village", "Lake"],
        "lat": 27.1930, "lon": 88.6897,
        "video_ids": ["fzURniAM0jQ"],
        "description": "Quiet East Sikkim village near the West Bengal border overlooking Lampokhari Lake, known for warm hospitality and gateway routes toward Rongli and Zuluk.",
        "facts": ["Natural overnight fallback near Rongli when permits for Zuluk are unavailable."],
        "tips": ["Note: onward riding from Rongli to Zuluk requires a valid vehicle/traveler permit obtained in Gangtok—do not ride up without one."],
        "tags": ["offbeat", "east-sikkim", "lake", "village"],
        "nearby": ["Rongli", "Zuluk", "Kalimpong"],
    },
    {
        "state": "Sikkim", "name": "Rongli", "district": "Pakyong",
        "category": "Offbeat Destination", "sub_categories": ["Permit Checkpoint", "Valley Town"],
        "lat": 27.1995, "lon": 88.7071,
        "video_ids": ["fzURniAM0jQ"],
        "description": "Small East Sikkim border town on the historic Silk Route acting as the official permit checkpoint before climbing the hairpin bends to Zuluk.",
        "facts": ["Travelers without a valid Gangtok-issued motorcycle/vehicle permit are turned back right at Rongli."],
        "tips": ["Obtain your Old Silk Route / Zuluk permit in Gangtok beforehand—permits cannot be improvised on arrival at Rongli."],
        "tags": ["checkpoint", "silk-route", "east-sikkim", "permit"],
        "nearby": ["Zuluk", "Aritar", "Kalimpong"],
    },
    {
        "state": "Sikkim", "name": "Zuluk", "district": "Pakyong",
        "category": "Offbeat Destination", "sub_categories": ["Old Silk Route", "Hairpin Bends", "High Altitude"],
        "lat": 27.2535, "lon": 88.7798,
        "video_ids": ["fzURniAM0jQ"],
        "description": "Dramatic high-altitude hamlet along the historic Old Silk Route in East Sikkim famous for its dizzying series of 32 hairpin bends overlooking eastern Himalayan peaks.",
        "facts": ["Strict permit enforcement at the Rongli checkpost applies to private vehicles and motorcycles."],
        "tips": ["Apply for permits in Gangtok at least a day prior and carry photocopies of ID, vehicle RC, PUC, and insurance."],
        "tags": ["silk-route", "hairpins", "offbeat", "adventure", "sikkim"],
        "nearby": ["Rongli", "Aritar", "Gangtok"],
    },

    # ==================== TAMIL NADU ====================
    {
        "state": "Tamil Nadu", "name": "Chennai", "district": "Chennai",
        "category": "Cultural & Heritage", "sub_categories": ["Coastal Metro", "Roadtrip Origin"],
        "lat": 13.0827, "lon": 80.2707,
        "video_ids": ["OC7HRiUTVQM", "lTjduwvSPJ8", "8_rJLomYbAk", "Nk-b3lkTKx4", "0kqLqH8k-Ho", "X7MNSemJcgo"],
        "description": "Vibrant capital of Tamil Nadu along the Coromandel Coast and the launchpad for the famous East Coast Road (ECR) south to Mahabalipuram, Rameswaram, and Tuticorin.",
        "facts": ["Primary origin/destination hub for numerous cross-India motorcycle expeditions documented in yt_data."],
        "tips": ["Leave before sunrise to beat Chennai heat and traffic when heading south on the East Coast Road or west to Bengaluru."],
        "tags": ["coastal", "metro", "ecr", "gateway"],
        "nearby": ["Mahabalipuram", "Rameswaram", "Thoothukudi (Tuticorin)"],
    },
    {
        "state": "Tamil Nadu", "name": "Mahabalipuram", "district": "Chengalpattu",
        "category": "Historical Monument", "sub_categories": ["UNESCO World Heritage Site", "Surfing Beach", "Rock-Cut Temples"],
        "lat": 12.6208, "lon": 80.1945,
        "video_ids": ["X7MNSemJcgo"],
        "description": "UNESCO-listed coastal town south of Chennai renowned for 7th-century Pallava rock-cut shore temples and a thriving local surfing community.",
        "facts": ["Featured in yt_data's 'Surfing in India' documentary spotlighting Mahabalipuram's surf culture and slow exploration via e-bike."],
        "tips": ["Try beginner surf lessons early in the morning when waves are cleaner and temperatures cooler.", "Consider renting an e-bike/bicycle to explore temples and beach lanes without sweating through coastal humidity."],
        "tags": ["surfing", "unesco", "beach", "heritage", "coastal"],
        "duration": 6,
        "nearby": ["Chennai", "Puducherry", "Dhanushkodi"],
    },
    {
        "state": "Tamil Nadu", "name": "Rameswaram", "district": "Ramanathapuram",
        "category": "Religious & Spiritual Site", "sub_categories": ["Island Town", "Pilgrimage", "Bridge"],
        "lat": 9.2876, "lon": 79.3129,
        "video_ids": ["AGjQvLCDkKg", "oT7KdaongPg"],
        "description": "Sacred island town connected to mainland India by the iconic Pamban Bridge, famed for Ramanathaswamy Temple and the scenic 14 km coastal strip out to Dhanushkodi.",
        "facts": ["Gateway to Dhanushkodi's ghost-town ruins and newly built dual-sea coastal road.", "Refueling note from festival ride: top up tank ahead (~₹900 full tank on Royal Enfield) to avoid coastal pump queues."],
        "tips": ["Ride early in the morning out to Dhanushkodi to beat midday coastal glare and tour-bus crowds."],
        "tags": ["pilgrimage", "island", "coastal", "pamban-bridge"],
        "nearby": ["Dhanushkodi", "Thoothukudi (Tuticorin)", "Madurai"],
    },
    {
        "state": "Tamil Nadu", "name": "Dhanushkodi", "district": "Ramanathapuram",
        "category": "Beach & Coast", "sub_categories": ["Coastal Strip", "Ghost Town", "Scenic Road"],
        "lat": 9.1763, "lon": 79.4170,
        "video_ids": ["oT7KdaongPg"],
        "description": "Dramatic narrow sandbar at the southeastern tip of Pamban Island (~14 km from Rameswaram) where a paved coastal road cuts directly between two turquoise seas.",
        "facts": ["Accessible on the paved coastal road with NO special permit required for standard daytime entry."],
        "tips": ["Despite online rumors, no special permit is required to drive the paved road to Dhanushkodi during open daytime hours.", "Arrive early before peak crowds and bring sunglasses, hat, and water—shade is almost nonexistent."],
        "tags": ["coastal-road", "beach", "photography", "scenic", "island"],
        "duration": 2.5,
        "nearby": ["Rameswaram", "Thoothukudi (Tuticorin)", "Madurai"],
    },
    {
        "state": "Tamil Nadu", "name": "Thoothukudi (Tuticorin)", "district": "Thoothukudi",
        "category": "Beach & Coast", "sub_categories": ["Port Town", "Lagoon / Water Sports"],
        "lat": 8.7642, "lon": 78.1348,
        "video_ids": ["8_rJLomYbAk", "_XDrD-HM5Zo"],
        "description": "Southern Tamil Nadu port city along the Gulf of Mannar famous for salt pans, coastal breezes, and lagoon water-sports destinations like Aqua Outback.",
        "facts": ["Featured destination of both the Southern Roadtrip and the 1,400 km Triumph Tiger coastal ride to Aqua Outback lagoon."],
        "tips": ["Allow regular rest and lunch breaks on the long 150+ km highway stretch approaching Tuticorin in southern heat."],
        "tags": ["coastal", "water-sports", "roadtrip", "southern-tn"],
        "nearby": ["Rameswaram", "Dhanushkodi", "Padmanabhapuram Palace"],
    },
    {
        "state": "Tamil Nadu", "name": "Padmanabhapuram Palace", "district": "Kanyakumari",
        "category": "Historical Monument", "sub_categories": ["Wooden Palace", "Travancore Architecture"],
        "lat": 8.2508, "lon": 77.3267,
        "video_ids": ["mV4NyetYiEk"],
        "description": "Remarkable 16th-century carved timber palace complex of the erstwhile Travancore kingdom—geographically located inside Tamil Nadu yet maintained and managed by the Government of Kerala.",
        "facts": ["Showcases extraordinary traditional South Indian woodwork, polished black floors, and intricate courtyard craftsmanship."],
        "tips": ["Large bags/backpacks are not allowed on certain stairs—store bulky luggage at the entrance counter before touring."],
        "tags": ["palace", "architecture", "history", "woodwork", "unique"],
        "duration": 2,
        "nearby": ["Thiruvananthapuram (Trivandrum)", "Kanyakumari", "Varkala"],
    },
    {
        "state": "Tamil Nadu", "name": "Valparai", "district": "Coimbatore",
        "category": "Hill Station", "sub_categories": ["Tea Plantations", "Anamalai Hills", "Scenic Drive"],
        "lat": 10.3269, "lon": 76.9554,
        "video_ids": ["YKL1xsRA6Xw"],
        "description": "Tranquil misty hill town in the Anamalai range blanketed in endless emerald tea estates, reached via 40 hairpin bends or through Kerala's Sholayar rainforest road.",
        "facts": ["Connects seamlessly across the state border from Athirappilly and Vazhachal through the Sholayar forest corridor."],
        "tips": ["Carry warm layers and allow time to meander scenic side roads through tea plantations.", "Honor timed forest checkpost slips if arriving from Athirappilly/Vazhachal."],
        "tags": ["tea-estates", "hill-station", "quiet", "roadtrip", "scenic"],
        "nearby": ["Athirappilly Waterfalls", "Vazhachal Waterfalls", "Madurai"],
    },
    {
        "state": "Tamil Nadu", "name": "Denkanikottai", "district": "Krishnagiri",
        "category": "Offbeat Destination", "sub_categories": ["Rural Backroad", "Trail Gateway"],
        "lat": 12.5293, "lon": 77.7878,
        "video_ids": ["qB4lKUQJ3mI"],
        "description": "Quiet countryside town along the scenic rural backroad loop linking Bengaluru with Krishnagiri and Dharmapuri away from NH44 traffic.",
        "facts": ["Featured on the KTM Adventure 390 scenic backroad ride from Bengaluru to Chennai."],
        "tips": ["Take the Denkanikottai backroad instead of the main highway for rolling hills and far lighter traffic."],
        "tags": ["backroad", "offbeat", "roadtrip", "countryside"],
        "nearby": ["Krishnagiri", "Dharmapuri", "Bengaluru"],
    },
    {
        "state": "Tamil Nadu", "name": "Krishnagiri", "district": "Krishnagiri",
        "category": "Tourist Attraction", "sub_categories": ["Town", "Highway Junction"],
        "lat": 12.5186, "lon": 78.2137,
        "video_ids": ["7mOL7cT7VSU", "qB4lKUQJ3mI"],
        "description": "Busy junction town framed by rocky granite hills connecting backroads from Bengaluru and Denkanikottai onto the main highway to Chennai.",
        "facts": ["Midpoint scenic-trail-to-highway transition roughly 250 km west of Chennai."],
        "tips": ["Great stop for lunch and fuel before merging onto the fast highway corridor east toward Chennai."],
        "tags": ["junction", "roadtrip", "hills"],
        "nearby": ["Denkanikottai", "Dharmapuri", "Bengaluru"],
    },
    {
        "state": "Tamil Nadu", "name": "Dharmapuri", "district": "Dharmapuri",
        "category": "Tourist Attraction", "sub_categories": ["Town", "Scenic Turnoff"],
        "lat": 12.1211, "lon": 78.1582,
        "video_ids": ["qB4lKUQJ3mI"],
        "description": "Town in northwestern Tamil Nadu linked by leafy rural hill roads branching south from the Denkanikottai–Krishnagiri trail corridor.",
        "facts": ["Branching junction referenced on the Bengaluru-to-Chennai backroad ride."],
        "tips": ["Combine with Hogenakkal Falls if extending south from Dharmapuri."],
        "tags": ["roadtrip", "backroad", "tamil-nadu"],
        "nearby": ["Krishnagiri", "Denkanikottai", "Hogenakkal Falls"],
    },

    # ==================== TELANGANA ====================
    {
        "state": "Telangana", "name": "Hyderabad", "district": "Hyderabad",
        "category": "Cultural & Heritage", "sub_categories": ["Metro City", "Food Hub", "Transit Hub"],
        "lat": 17.3850, "lon": 78.4867,
        "video_ids": ["lTjduwvSPJ8", "AGjQvLCDkKg", "Z_gx_VOS4c0", "0kqLqH8k-Ho"],
        "description": "Historic capital of Telangana roughly 650 km north of Chennai, celebrated for Charminar, Hyderabadi biryani, and as a key Day-1 overnight stop on north-south roadtrips.",
        "facts": ["Popular single-day long-distance riding target (~650–660 km) from Chennai along NH16/NH65."],
        "tips": ["Start before dawn from Chennai if attempting the 660 km stretch to Hyderabad in a single day."],
        "tags": ["heritage", "food", "roadtrip", "metro"],
        "nearby": ["Charminar", "Golconda Fort", "Visakhapatnam"],
    },

    # ==================== UTTAR PRADESH ====================
    {
        "state": "Uttar Pradesh", "name": "Varanasi (Banaras)", "district": "Varanasi",
        "category": "Religious & Spiritual Site", "sub_categories": ["River Ghats", "Ancient City", "Pilgrimage"],
        "lat": 25.3176, "lon": 82.9739,
        "video_ids": ["W1I3rn7IuJ4"],
        "description": "Ancient spiritual city along the sacred River Ganga renowned for golden sunrises over the ghats, labyrinthine old lanes, and centuries-old rituals.",
        "facts": ["Sunrise boat views along the ghats showcase the glowing city skyline across the calm river."],
        "tips": ["Arrive at the ghats well before sunrise for serene river light and thinner crowds.", "Explore the narrow old-city lanes on foot—landmarks look similar, so keep offline maps handy."],
        "tags": ["spiritual", "ghats", "sunrise", "ancient", "photography"],
        "nearby": ["Dashashwamedh Ghat", "Sarnath", "Lucknow"],
    },
    {
        "state": "Uttar Pradesh", "name": "Lucknow", "district": "Lucknow",
        "category": "Cultural & Heritage", "sub_categories": ["Capital City", "Awadhi Culture", "Food Hub"],
        "lat": 26.8467, "lon": 80.9462,
        "video_ids": ["tIJ0EQnHBe0", "FbkwUkka8M4"],
        "description": "Historic capital of Uttar Pradesh famed for Awadhi architecture, refined cuisine, and as a major northbound stop before entering Uttarakhand's Kumaon hills.",
        "facts": ["Key leg on the #Tourof2Kingdoms roadtrip from Jabalpur toward Uttarakhand."],
        "tips": ["Be extra cautious on UP state highways with heavy bidirectional trucks, stray cattle, and erratic overtaking."],
        "tags": ["heritage", "food", "culture", "roadtrip"],
        "nearby": ["Bara Imambara", "Bhimtal", "Varanasi (Banaras)"],
    },

    # ==================== UTTARAKHAND ====================
    {
        "state": "Uttarakhand", "name": "Bhimtal", "district": "Nainital",
        "category": "Hill Station", "sub_categories": ["Lake Town", "Kumaon Gateway"],
        "lat": 29.3459, "lon": 79.5638,
        "video_ids": ["1SsG0BKbGPs"],
        "description": "Peaceful lake town in Kumaon serving as a scenic, less-crowded gateway into eastern Uttarakhand toward Pithoragarh and the Kailash–Mansarovar highway.",
        "facts": ["Starting town of the Kumaon ridge ride from Bhimtal to Pithoragarh featured in yt_data Episode 4."],
        "tips": ["Stock up on warm gear and snacks before leaving the lower Kumaon lake belt toward higher border valleys."],
        "tags": ["lake", "kumaon", "hill-station", "roadtrip"],
        "nearby": ["Pithoragarh", "Nainital", "Gwaldam"],
    },
    {
        "state": "Uttarakhand", "name": "Pithoragarh", "district": "Pithoragarh",
        "category": "Hill Station", "sub_categories": ["Valley Town", "Border Gateway"],
        "lat": 29.5829, "lon": 80.2182,
        "video_ids": ["1SsG0BKbGPs", "K42rwoYGlD8"],
        "description": "Scenic Himalayan valley town in eastern Kumaon linking Bhimtal northward toward Dharchula, Darma Valley, and the new Kailash–Mansarovar road.",
        "facts": ["Strategic gateway town for high-altitude eastern Kumaon border circuits."],
        "tips": ["Check weather and forest-fire haze conditions if traveling in dry spring months for clear Himalayan peak views."],
        "tags": ["kumaon", "himalayas", "gateway", "roadtrip"],
        "nearby": ["Dharchula", "Darma Valley", "Munsiyari"],
    },
    {
        "state": "Uttarakhand", "name": "Dharchula", "district": "Pithoragarh",
        "category": "Offbeat Destination", "sub_categories": ["Border Town", "River Valley"],
        "lat": 29.8473, "lon": 80.5382,
        "video_ids": ["K42rwoYGlD8", "7k41Rd2NA34"],
        "description": "Remote Indo–Nepal border town along the rushing Kali River serving as the springboard to Darma Valley, Adi Kailash, and the dramatic mountain road to Munsiyari.",
        "facts": ["Connected to Munsiyari via a ~100 km scenic mountain route with sparse fuel stations."],
        "tips": ["Refuel fully in Dharchula before riding the ~100 km mountain stretch to Munsiyari—fuel pumps are sparse along the route.", "Food choices at small stops can be limited late in the evening; plan meals earlier."],
        "tags": ["border-town", "kumaon", "offbeat", "roadtrip"],
        "nearby": ["Darma Valley", "Munsiyari", "Pithoragarh"],
    },
    {
        "state": "Uttarakhand", "name": "Darma Valley", "district": "Pithoragarh",
        "category": "Offbeat Destination", "sub_categories": ["Alpine Valley", "Glacier Approach", "High Altitude"],
        "lat": 30.2286, "lon": 80.5620,
        "video_ids": ["K42rwoYGlD8"],
        "description": "Untouched high-altitude valley in eastern Kumaon along the Dhauliganga River, flanked by dramatic Panchachuli peaks and traditional Bhotiya stone villages.",
        "facts": ["Accessed off the new Kailash–Mansarovar highway beyond Dharchula."],
        "tips": ["Inner Line Permit/registration may be required at checkposts for upper border villages—carry original ID proofs.", "Prepare for steep gravel patches and rapidly dropping evening temperatures."],
        "tags": ["offbeat", "kumaon", "valley", "himalayas", "adventure"],
        "months": ["May", "June", "September", "October"],
        "duration": 12,
        "nearby": ["Dharchula", "Munsiyari", "Pithoragarh"],
    },
    {
        "state": "Uttarakhand", "name": "Munsiyari", "district": "Pithoragarh",
        "category": "Hill Station", "sub_categories": ["Mountain Town", "Peak Viewpoint", "Trekking Base"],
        "lat": 30.0680, "lon": 80.2377,
        "video_ids": ["7k41Rd2NA34", "ni_wqyGhEgw", "25rmLX4EPaE"],
        "description": "High-altitude Kumaon hill town famed for dramatic sunrise vistas of the five Panchachuli peaks and scenic back-road journeys west toward Gwaldam.",
        "facts": ["Dry spring forest fires in surrounding hills can create thick haze—clear Himalayan visibility improves markedly right after rain."],
        "tips": ["Visit right after rain or in October–November for crisp, haze-free views of Panchachuli.", "Plan fuel top-ups carefully when arriving along the ~100 km Dharchula–Munsiyari stretch."],
        "tags": ["panchachuli", "kumaon", "hill-station", "trekking", "photography"],
        "nearby": ["Dharchula", "Darma Valley", "Gwaldam"],
    },
    {
        "state": "Uttarakhand", "name": "Gwaldam", "district": "Chamoli",
        "category": "Hill Station", "sub_categories": ["Forest Town", "Kumaon–Garhwal Border"],
        "lat": 30.0033, "lon": 79.5637,
        "video_ids": ["25rmLX4EPaE"],
        "description": "Quiet pine-clad hill junction sitting right on the Kumaon–Garhwal border where roads branch to Almora, Bageshwar, and Karnaprayag.",
        "facts": ["Features peaceful low-traffic forest stretches where travelers can go 15+ km without passing another vehicle."],
        "tips": ["Carry warm liner gloves and layered jackets—even lower mountain altitudes feel bitingly cold at dawn.", "Skip rushed highway corridors by branching off toward New Tehri and quieter Garhwal ridge roads."],
        "tags": ["offbeat", "forest", "quiet", "roadtrip"],
        "nearby": ["Munsiyari", "Dobra Chanti Suspension Bridge", "Harsil"],
    },
    {
        "state": "Uttarakhand", "name": "Dobra Chanti Suspension Bridge", "district": "Tehri Garhwal",
        "category": "Tourist Attraction", "sub_categories": ["Suspension Bridge", "Lake Viewpoint"],
        "lat": 30.4598, "lon": 78.4148,
        "video_ids": ["25rmLX4EPaE"],
        "description": "India's longest single-lane motorable suspension bridge spanning the turquoise waters of Tehri Lake, connecting Pratapnagar with New Tehri.",
        "facts": ["Open to motorcycles and light vehicles; offers sweeping aerial views of the Tehri reservoir."],
        "tips": ["Visit in late afternoon or sunrise for dramatic golden reflections on Tehri Lake.", "Combine with the quieter 70 km ridge road between Srinagar (Garhwal) and New Tehri."],
        "tags": ["bridge", "tehri-lake", "roadtrip", "landmark", "photography"],
        "duration": 1.5,
        "nearby": ["Harsil", "Gangotri", "Gwaldam"],
    },
    {
        "state": "Uttarakhand", "name": "Harsil", "district": "Uttarkashi",
        "category": "Hill Station", "sub_categories": ["Alpine Valley", "Apple Orchards", "Deodar Forests"],
        "lat": 31.0383, "lon": 78.7376,
        "video_ids": ["9660cqvNJtM", "bwzSNz2V_WE"],
        "description": "Idyllic Himalayan hamlet along the Bhagirathi River (~2,745 m) framed by towering deodar forests, apple orchards, and crystal-clear alpine streams.",
        "facts": ["Highlighted in yt_data Episode 9 as 'a slice of paradise' with crisp blue skies roughly 90 km up from Uttarkashi."],
        "tips": ["Use Harsil as a tranquil base before visiting nearby Gangotri.", "Leave early on the return drive toward Dehradun/Delhi to avoid highway traffic bottlenecks."],
        "tags": ["valley", "himalayas", "peaceful", "photography", "offbeat"],
        "months": ["April", "May", "June", "September", "October", "November"],
        "duration": 8,
        "nearby": ["Gangotri", "Dobra Chanti Suspension Bridge", "Uttarkashi"],
    },
    {
        "state": "Uttarakhand", "name": "Gangotri", "district": "Uttarkashi",
        "category": "Religious & Spiritual Site", "sub_categories": ["Char Dham", "Temple", "Glacier Gateway"],
        "lat": 30.9947, "lon": 78.9398,
        "video_ids": ["9660cqvNJtM"],
        "description": "Revered high-altitude Hindu pilgrimage town (~3,100 m) set beside the roaring Bhagirathi River, marking the sacred source shrine of River Ganga.",
        "facts": ["Closely paired with serene Harsil just 25 km downstream on the final Uttarakhand leg."],
        "tips": ["Check official temple opening/closing dates (typically open late April/May to Diwali).", "Carry warm woolens—temperatures stay crisp even under clear sunny skies."],
        "tags": ["pilgrimage", "char-dham", "himalayas", "river"],
        "months": ["May", "June", "September", "October"],
        "duration": 3,
        "nearby": ["Harsil", "Dobra Chanti Suspension Bridge", "Gwaldam"],
    },

    # ==================== WEST BENGAL ====================
    {
        "state": "West Bengal", "name": "Kolkata", "district": "Kolkata",
        "category": "Cultural & Heritage", "sub_categories": ["Heritage City", "Food Hub", "Transit Hub"],
        "lat": 22.5726, "lon": 88.3639,
        "video_ids": ["lTjduwvSPJ8", "l59x5zyvKAY", "k3cG0chzVbQ", "8_rJLomYbAk"],
        "description": "Storied cultural capital of West Bengal famed for historic architecture, trams, street food, and warm local hospitality.",
        "facts": ["Key east-coast junction linking southern roadtrips north toward Kalimpong, Darjeeling, and Sikkim."],
        "tips": ["Check alternate bypass routes when riding north from Kolkata to Siliguri—direct highway stretches can be chaotic."],
        "tags": ["heritage", "culture", "food", "east-india"],
        "nearby": ["Kalimpong", "Darjeeling", "Victoria Memorial"],
    },
    {
        "state": "West Bengal", "name": "Kalimpong", "district": "Kalimpong",
        "category": "Hill Station", "sub_categories": ["Ridge Town", "Monasteries", "Gateway to Sikkim"],
        "lat": 27.0594, "lon": 88.4695,
        "video_ids": ["k3cG0chzVbQ", "U_8lUvQTV_k", "2EMokwGlyjw"],
        "description": "Charming misty hill town overlooking the Teesta valley, renowned for warm local hospitality, orchids, Buddhist monasteries, and as a calm gateway into Sikkim.",
        "facts": ["Common staging town on the road from Kolkata/Siliguri up into Lachen and North Sikkim."],
        "tips": ["Use Kalimpong as a relaxed overnight acclimatization stop before crossing into Sikkim."],
        "tags": ["hill-station", "monastery", "hospitality", "gateway"],
        "nearby": ["Darjeeling", "Lachen", "Aritar"],
    },
    {
        "state": "West Bengal", "name": "Darjeeling", "district": "Darjeeling",
        "category": "Hill Station", "sub_categories": ["Tea Gardens", "UNESCO Heritage Rail", "Mountain Views"],
        "lat": 27.0410, "lon": 88.2663,
        "video_ids": ["I5Ae-JOTorM", "OApc8VH1OSM"],
        "description": "Classic Himalayan hill station celebrated for aromatic tea gardens, colonial charm, and scenic alternate road approaches into West Sikkim and Pelling.",
        "facts": ["Used as the scenic detour route into Pelling during the 10-day Sikkim motorcycle loop."],
        "tips": ["Consider taking the longer scenic road through Darjeeling to Pelling rather than the rushed main highway."],
        "tags": ["tea-gardens", "hill-station", "scenic-drive", "kanchenjunga"],
        "nearby": ["Kalimpong", "Pelling", "Singshore Bridge"],
    },
]


def load_yt_video_meta() -> dict[str, dict[str, str]]:
    by_vid: dict[str, dict[str, str]] = defaultdict(dict)
    meta: dict[str, tuple[str, str]] = {}
    for f in sorted(os.listdir(YT_DIR)):
        if not f.endswith(".vtt"):
            continue
        m = re.match(r"^(\d{8})_([A-Za-z0-9_-]{11})_(.*)\.([a-zA-Z-]+)\.vtt$", f)
        if not m:
            continue
        dt, vid, title, lang = m.groups()
        by_vid[vid][lang] = str(YT_DIR / f)
        meta[vid] = (dt, title)
    out: dict[str, dict[str, str]] = {}
    for vid, langs in by_vid.items():
        dt, title = meta[vid]
        best_lang = next((l for l in ("en-orig", "en", "en-US-orig", "en-US", "hi-orig", "hi") if l in langs), "")
        out[vid] = {"date": dt, "title": title, "lang": best_lang, "path": langs.get(best_lang, "")}
    return out


def build() -> None:
    print("1/4 Scanning all VTT files in yt_data/yt_data/Toll Free Traveller copy...")
    yt_meta = load_yt_video_meta()
    print(f"  Found {len(yt_meta)} unique video IDs across {len(list(YT_DIR.glob('*.vtt')))} VTT files")

    print("2/4 Loading enrichment lookup from india_places_unified.json...")
    unified_data = json.loads(UNIFIED_FILE.read_text(encoding="utf-8"))
    unified_idx: dict[str, dict[str, Any]] = {}
    for rec in unified_data:
        key = f"{norm_state(rec['state']).lower()}::{norm_name(rec['name'])}"
        if key not in unified_idx:
            unified_idx[key] = rec
    print(f"  Indexed {len(unified_idx)} unified records for exact enrichment")

    print("3/4 Deduplicating, enriching, and organizing YT places state-wise...")
    state_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_keys: set[str] = set()
    seq_counters: dict[tuple[str, str], int] = defaultdict(int)
    matched_unified = 0
    duplicates_removed = 0

    for entry in sorted(YT_PLACES, key=lambda x: (x["state"], x["district"], x["name"])):
        st = norm_state(entry["state"])
        nm = entry["name"].strip()
        dedup_key = f"{st.lower()}::{norm_name(nm)}"
        if dedup_key in seen_keys:
            duplicates_removed += 1
            continue
        seen_keys.add(dedup_key)

        meta = STATE_META.get(st, DEFAULT_META)
        st_code = STATE_CODES.get(st, "IN")
        district = entry["district"].strip()
        d_code = district_code(district)
        seq_counters[(st_code, d_code)] += 1
        rec_id = f"IND_{st_code}_{d_code}_{seq_counters[(st_code, d_code)]:03d}"

        # Cross-match existing unified dataset record if present
        urec = unified_idx.get(dedup_key)
        if urec:
            matched_unified += 1

        lat = entry["lat"] if entry.get("lat") is not None else (urec["location"]["latitude"] if urec else None)
        lon = entry["lon"] if entry.get("lon") is not None else (urec["location"]["longitude"] if urec else None)

        cat = entry["category"]
        sub_cats = entry["sub_categories"]
        tags = list(dict.fromkeys([t.lower() for t in entry.get("tags", [])] + (urec["tags"][:3] if urec else [])))
        defs = category_defaults(cat, sub_cats, st, tags)
        if cat == "Adventure & Trekking":
            defs = dict(defs)
            defs["timings"] = ("06:00", "17:30", "None", "Not available")
            defs["best_time_of_day"] = "Early morning (6:00–9:30 AM) for cooler ascent and clear summit views"
            defs["suitable_for"] = ["Trekkers", "Adventure Seekers", "Nature Lovers", "Photographers"]
            defs["accessibility"] = "Strenuous natural trail with steep terrain; not wheelchair accessible"
            defs["dress_code"] = "Moisture-wicking trekking attire, high-grip shoes, rain shell, and layered warmth"

        # Cite verified unique YouTube source videos in facts
        src_notes = []
        for vid in entry.get("video_ids", []):
            if vid in yt_meta:
                dt = yt_meta[vid]["date"]
                d_fmt = f"{dt[:4]}-{dt[4:6]}-{dt[6:8]}"
                src_notes.append(f"{vid} ({d_fmt})")

        facts = list(entry.get("facts", []))
        if urec:
            for uf in urec.get("facts", []):
                if uf.lower() not in {x.lower() for x in facts} and len(facts) < 5:
                    if not re.search(r"(known as a |listed in geographic|included because mapped)", uf, re.I):
                        facts.append(uf)
        if src_notes:
            facts.append(f"Featured in yt_data travel vlog(s): {', '.join(src_notes)}.")
        permit_note = meta.get("permit_note")
        if permit_note and not any("permit" in f.lower() for f in facts):
            facts.append(permit_note)

        # Airports & railway stations: prefer real Haversine from exact lat/lon
        # (for island UTs with no rail network, use sea/air connectivity note)
        if lat is not None and lon is not None:
            n_air = urec["location"]["nearest_airport"] if (urec and urec["location"].get("nearest_airport") and "km)" in urec["location"]["nearest_airport"]) else nearest_hub(lat, lon, AIRPORTS)
            if st in ("Andaman and Nicobar Islands", "Lakshadweep"):
                n_rail = meta["railway"]
            else:
                n_rail = urec["location"]["nearest_railway_station"] if (urec and urec["location"].get("nearest_railway_station") and "km)" in urec["location"]["nearest_railway_station"]) else nearest_hub(lat, lon, RAILWAY_STATIONS)
        else:
            n_air = meta["airport"]
            n_rail = meta["railway"]

        ia, ist, fa, fst, comp = defs["ticketing"]
        fc = (urec["food_cost"]["budget_meal_per_person"], urec["food_cost"]["mid_range_meal_per_person"], urec["food_cost"]["fine_dining_per_person"]) if urec else meta["food_costs"]
        foods = urec["food_cost"]["must_try_local_food"] if urec else meta["food"][:4]
        ac = (urec["accommodation_cost_per_night"]["budget"], urec["accommodation_cost_per_night"]["mid_range"], urec["accommodation_cost_per_night"]["luxury"]) if urec else meta["accom_costs"]

        tips = list(dict.fromkeys(entry.get("tips", []) + defs["tips"]))[:4]
        nearby = entry.get("nearby") or (urec["nearby_attractions"] if urec else [])

        rec = {
            "id": rec_id,
            "name": nm,
            "state": st,
            "district": district,
            "category": cat,
            "sub_categories": sub_cats,
            "description": entry["description"],
            "tags": tags,
            "facts": facts,
            "ticketing": {
                "currency": "INR",
                "indian_adult": int(ia),
                "indian_student": int(ist),
                "foreign_adult": int(fa),
                "foreign_student": int(fst),
                "composite_ticket_available": bool(comp),
                "online_booking_url": (urec["ticketing"]["online_booking_url"] if urec else meta["booking_url"]),
                "last_updated": LAST_UPDATED,
            },
            "food_cost": {
                "currency": "INR",
                "budget_meal_per_person": int(fc[0]),
                "mid_range_meal_per_person": int(fc[1]),
                "fine_dining_per_person": int(fc[2]),
                "must_try_local_food": foods[:4],
            },
            "accommodation_cost_per_night": {
                "currency": "INR",
                "budget": int(ac[0]),
                "mid_range": int(ac[1]),
                "luxury": int(ac[2]),
            },
            "timings": {
                "opening_time": defs["timings"][0],
                "closing_time": defs["timings"][1],
                "closed_on": defs["timings"][2],
                "light_and_sound_show": defs["timings"][3],
            },
            "visit_logistics": {
                "recommended_duration_hours": entry.get("duration") or defs["duration"],
                "best_time_to_visit_months": entry.get("months") or defs["months"],
                "best_time_of_day": defs["best_time_of_day"],
                "crowd_level": defs["crowd_level"],
            },
            "location": {
                "latitude": round(float(lat), 5) if lat is not None else None,
                "longitude": round(float(lon), 5) if lon is not None else None,
                "nearest_airport": n_air,
                "nearest_railway_station": n_rail,
                "local_transport_options": meta["transport"],
            },
            "tourist_profile": {
                "suitable_for": defs["suitable_for"],
                "accessibility": defs["accessibility"],
                "languages_spoken": (urec["tourist_profile"]["languages_spoken"] if urec else meta["languages"]),
            },
            "local_tips": tips,
            "safety_and_etiquette": {
                "safety_rating": meta["safety"],
                "dress_code": defs["dress_code"],
                "scam_alerts": defs["scam_alerts"],
            },
            "nearby_attractions": nearby[:3],
        }
        state_buckets[st].append(rec)

    # Sort states alphabetically for clean state-wise structure
    ordered_output = {st: state_buckets[st] for st in sorted(state_buckets.keys())}

    print(f"4/4 Writing state-wise JSON to {OUTPUT_FILE}...")
    with OUTPUT_FILE.open("w", encoding="utf-8") as fh:
        json.dump(ordered_output, fh, ensure_ascii=False, indent=2)

    total_records = sum(len(v) for v in ordered_output.values())
    size_kb = OUTPUT_FILE.stat().st_size / 1024
    print(f"\nDONE! File size: {size_kb:.1f} KB")
    print(f"Total unique places: {total_records} | States/UTs: {len(ordered_output)}")
    print(f"Matched against india_places_unified.json: {matched_unified}/{total_records}")
    print(f"Duplicate entries removed: {duplicates_removed}")
    print("\nState-wise breakdown:")
    for st, lst in ordered_output.items():
        print(f"  {st}: {len(lst)}")


if __name__ == "__main__":
    build()
