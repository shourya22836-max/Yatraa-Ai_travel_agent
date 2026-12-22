#!/usr/bin/env python3
"""
Hopping Bug YouTube Transcript Extractor & State-Wise Unified JSON Builder.

Reads ALL 296 .vtt files in `yt_data/yt_data/hoppingbug_transcripts copy`,
deduplicates language tracks (en-en > en-orig > en > hi-orig > hi) down to
138 unique videos, filters out international trips & gear/tutorial videos
(keeping 91 India travel vlogs), deduplicates repeated places across multi-part
episodes, enriches every missing field from `india_places_unified.json` +
geospatial/state benchmarks, injects real transcript-grounded costs/tips/timings,
and outputs a clean STATE-WISE JSON file matching the exact Amber Fort schema.

Output:
  /Users/shourya/Desktop/AI_Travel_agent/data/hoppingbug_places_statewise.json
"""

from __future__ import annotations

import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path("/Users/shourya/Desktop/AI_Travel_agent/data")
HB_DIR = ROOT / "yt_data" / "yt_data" / "hoppingbug_transcripts copy"
UNIFIED_FILE = ROOT / "india_places_unified.json"
OUTPUT_FILE = ROOT / "hoppingbug_places_statewise.json"
LAST_UPDATED = "2026-12"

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

# ---------------------------------------------------------------------------
# All unique Indian travel destinations verified from hoppingbug_transcripts copy
# ---------------------------------------------------------------------------
HB_PLACES: list[dict[str, Any]] = [
    # ==================== ARUNACHAL PRADESH ====================
    {
        "state": "Arunachal Pradesh", "name": "Bhalukpong", "district": "West Kameng",
        "category": "Offbeat Destination", "sub_categories": ["Border Town", "River Rafting", "Nature"],
        "lat": 27.0117, "lon": 92.6345,
        "video_ids": ["aDa2jMDAvow"],
        "description": "Peaceful riverside town straddling the Assam–Arunachal Pradesh border along the Kameng River, framed by forested foothills and river-boat access points.",
        "facts": ["Key entry gateway on the Assam–Arunachal border; boat access extends roughly 18 km along the river corridor."],
        "tips": ["Arrange Inner Line Permit (ILP) before crossing the checkpoint into Arunachal Pradesh.", "Ideal peaceful overnight halt before ascending toward Bomdila, Dirang, or Tawang."],
        "tags": ["offbeat", "river", "border-town", "northeast"],
        "nearby": ["Kaziranga National Park", "Dirang", "Nameri National Park"],
    },

    # ==================== ASSAM ====================
    {
        "state": "Assam", "name": "Kamakhya Temple", "district": "Kamrup Metropolitan",
        "category": "Religious & Spiritual Site", "sub_categories": ["Shakti Peeth", "Temple", "Architecture"],
        "lat": 26.1664, "lon": 91.7055,
        "video_ids": ["XN_Hdw7LP6U", "o5mmIPUY8uY"],
        "description": "Revered ancient Shakti Peeth perched atop Nilachal Hill overlooking Guwahati and the Brahmaputra River, famous for distinctive Nilachala architecture and spiritual energy.",
        "facts": ["Paired in Hopping Bug's Guwahati heritage vlog with Umananda Temple on Peacock Island."],
        "tips": ["Arrive very early in the morning to minimize darshan queues.", "Remove footwear at official counters and dress modestly inside the temple complex."],
        "tags": ["temple", "shakti-peeth", "guwahati", "spiritual"],
        "duration": 2.5,
        "nearby": ["Umananda Temple", "Mayong Village", "Majuli Island"],
    },
    {
        "state": "Assam", "name": "Umananda Temple", "district": "Kamrup Metropolitan",
        "category": "Religious & Spiritual Site", "sub_categories": ["River Island Temple", "Shiva Temple"],
        "lat": 26.1961, "lon": 91.7450,
        "video_ids": ["XN_Hdw7LP6U"],
        "description": "Historic 17th-century Shiva temple sitting on Peacock Island—the world's smallest inhabited river island—in the middle of the Brahmaputra River off Guwahati.",
        "facts": ["Reached exclusively by a short ferry ride across the Brahmaputra from Kachari Ghat in Guwahati."],
        "tips": ["Take the government ferry across early before heat and queue times build.", "Combine with Kamakhya Temple on the same day in Guwahati."],
        "tags": ["temple", "river-island", "ferry", "guwahati"],
        "duration": 2,
        "nearby": ["Kamakhya Temple", "Mayong Village", "Kaziranga National Park"],
    },
    {
        "state": "Assam", "name": "Mayong Village", "district": "Morigaon",
        "category": "Offbeat Destination", "sub_categories": ["Cultural Village", "Folklore", "Heritage"],
        "lat": 26.2564, "lon": 92.0439,
        "video_ids": ["Dy5ZaLkLN1w"],
        "description": "Intriguing riverside village east of Guwahati historically famed in Assamese folklore as India's 'Land of Black Magic and Witchcraft', surrounded by Pobitora wetlands.",
        "facts": ["Features a small museum displaying ancient manuscripts, artifacts, and traditional healing folklore."],
        "tips": ["Hire a local guide to understand the folklore and historical manuscripts rather than relying on rumors.", "Combine easily with nearby Pobitora Wildlife Sanctuary for rhino sightings."],
        "tags": ["offbeat", "folklore", "village", "assam", "culture"],
        "duration": 3,
        "nearby": ["Kamakhya Temple", "Kaziranga National Park", "Umananda Temple"],
    },
    {
        "state": "Assam", "name": "Haflong (Dima Hasao)", "district": "Dima Hasao",
        "category": "Hill Station", "sub_categories": ["Hill Town", "Trekking", "Offbeat"],
        "lat": 25.1636, "lon": 93.0169,
        "video_ids": ["KPtJIpi4zmg", "o5mmIPUY8uY"],
        "description": "Assam's only hill station nestled in the Barail Range, known for misty green ridges, nearby Jatinga's bird mystery, and scenic treks to Tumjang Peak.",
        "facts": ["Base for trekking Tumjang Peak in Dima Hasao district.", "Sri Krishna Hotel (~15 min drive from Haflong) serves as a noted lunch stop on the Tumjang route."],
        "tips": ["Start the Tumjang Peak hike early for clear panoramic cloud-line views.", "Carry cash and rain gear—mountain weather shifts fast in Dima Hasao."],
        "tags": ["hill-station", "offbeat", "trekking", "assam"],
        "duration": 12,
        "nearby": ["Kaziranga National Park", "Shillong", "Majuli Island"],
    },
    {
        "state": "Assam", "name": "Kaziranga National Park", "district": "Golaghat",
        "category": "Wildlife & Nature", "sub_categories": ["UNESCO World Heritage Site", "National Park", "Tiger Reserve"],
        "lat": 26.5775, "lon": 93.1711,
        "video_ids": ["-RQg8pqIVf0", "o5mmIPUY8uY"],
        "description": "UNESCO World Heritage grassland sanctuary along the Brahmaputra floodplain, famed for great one-horned rhinoceroses, Royal Bengal tigers, elephants, and rich birdlife.",
        "facts": ["Featured in Hopping Bug's safari episode searching for Bengal tigers across the park ranges."],
        "tips": ["Book morning jeep/elephant safari slots well ahead of peak winter weekends.", "Park closes during monsoon floods (May–October)—plan visits between November and April."],
        "tags": ["wildlife", "safari", "rhino", "tiger", "unesco"],
        "months": ["November", "December", "January", "February", "March", "April"],
        "duration": 8,
        "nearby": ["Majuli Island", "Mayong Village", "Bhalukpong"],
    },
    {
        "state": "Assam", "name": "Majuli Island", "district": "Majuli",
        "category": "Cultural & Heritage", "sub_categories": ["River Island", "Satras (Monasteries)", "Offbeat"],
        "lat": 26.9539, "lon": 94.1656,
        "video_ids": ["bsayM2O63RM", "o5mmIPUY8uY"],
        "description": "The world's largest river island sitting amid the mighty Brahmaputra River, celebrated for Neo-Vaishnavite satras, mask-making, bamboo crafts, and tranquil rural sunsets.",
        "facts": ["Historical river erosion reduced Majuli's landmass by roughly 70% over decades.", "Sunsets in eastern Assam happen unusually early—around 4:50 PM in winter."],
        "tips": ["Plan ferries and outdoor sightseeing around early sunset (~4:50 PM in winter).", "Rent a bicycle or scooter to visit satras and local artisan villages at an unhurried pace."],
        "tags": ["river-island", "culture", "satra", "offbeat", "sunset"],
        "duration": 16,
        "nearby": ["Kaziranga National Park", "Haflong (Dima Hasao)", "Bhalukpong"],
    },

    # ==================== GOA ====================
    {
        "state": "Goa", "name": "Fontainhas (Latin Quarter)", "district": "North Goa",
        "category": "Cultural & Heritage", "sub_categories": ["Heritage Quarter", "Portuguese Architecture", "Photography"],
        "lat": 15.4982, "lon": 73.8318,
        "video_ids": ["lm1t4fk-dQ4"],
        "description": "Panaji's colorful Portuguese-era Latin Quarter lined with pastel ochre, blue, and terracotta villas, tiled roofs, balconies, and intimate bakeries.",
        "facts": ["Featured alongside Parra Road as one of Goa's most photogenic streets."],
        "tips": ["Walk early in the morning for soft light and quiet lanes before traffic arrives.", "Respect residents' privacy—these are lived-in heritage homes."],
        "tags": ["heritage", "architecture", "photography", "panaji"],
        "duration": 2,
        "nearby": ["Parra Road", "Old Goa Churches", "Cola Beach"],
    },
    {
        "state": "Goa", "name": "Parra Road", "district": "North Goa",
        "category": "Tourist Attraction", "sub_categories": ["Scenic Street", "Palm Avenue", "Photography"],
        "lat": 15.5734, "lon": 73.7901,
        "video_ids": ["lm1t4fk-dQ4"],
        "description": "Iconic palm-fringed village lane near Mapusa and Assagao framed by tall coconut trees and red-roofed Goan homes.",
        "facts": ["Popularized in films and travel vlogs as one of North Goa's prettiest countryside drives."],
        "tips": ["Visit right after sunrise to avoid crowds blocking traffic and keep the narrow village lane safe.", "Follow local village photography etiquette and avoid parking in front of driveways."],
        "tags": ["scenic-road", "photography", "north-goa", "palm-trees"],
        "duration": 1,
        "nearby": ["Fontainhas (Latin Quarter)", "Old Goa Churches", "Offbeat North Goa"],
    },
    {
        "state": "Goa", "name": "Old Goa Churches", "district": "North Goa",
        "category": "Historical Monument", "sub_categories": ["UNESCO World Heritage Site", "Church", "Architecture"],
        "lat": 15.5009, "lon": 73.9116,
        "video_ids": ["4gKv8itIZeo"],
        "description": "Grand complex of 16th–17th century Indo-Portuguese basilicas and cathedrals—including Basilica of Bom Jesus and Se Cathedral—set amidst manicured gardens.",
        "facts": ["Showcased with drone vistas in Hopping Bug's North Goa church tour."],
        "tips": ["Wear modest clothing covering shoulders and knees when entering active churches.", "Visit early morning for serene interiors and cooler walking weather."],
        "tags": ["unesco", "church", "heritage", "north-goa", "architecture"],
        "duration": 3,
        "nearby": ["Fontainhas (Latin Quarter)", "Parra Road", "Cola Beach"],
    },
    {
        "state": "Goa", "name": "Offbeat North Goa", "district": "North Goa",
        "category": "Offbeat Destination", "sub_categories": ["Hidden Spots", "Villages", "Backwaters"],
        "lat": 15.5600, "lon": 73.8400,
        "video_ids": ["ZciOqlQ-tlY", "M0tCGEFh1i0", "TScZewj4oO0", "Qsy4UDMkuvE"],
        "description": "Quiet interior islands, mangrove roads, heritage chapels, and lesser-visited beaches of North Goa far from the crowded Calangute–Baga party belt.",
        "facts": ["Explored during Hopping Bug's month-long slow-living stay in Goa with local guidance."],
        "tips": ["Rent a scooter and explore interior villages early morning or post-rain for lush green landscapes.", "Check tides and ferry schedules if crossing to river islands like Divar or Chorao."],
        "tags": ["offbeat", "north-goa", "slow-travel", "hidden-gem"],
        "duration": 6,
        "nearby": ["Parra Road", "Fontainhas (Latin Quarter)", "Old Goa Churches"],
    },
    {
        "state": "Goa", "name": "Cola Beach", "district": "South Goa",
        "category": "Beach & Coast", "sub_categories": ["Hidden Beach", "Lagoon", "Camping"],
        "lat": 15.0510, "lon": 73.9912,
        "video_ids": ["zU6fcYv9LvE", "_lr0G31CILw"],
        "description": "Secluded crescent beach in South Goa tucked behind rocky palms and a tranquil emerald freshwater lagoon separated from the Arabian Sea by a thin sandbar.",
        "facts": ["Celebrated for rustic cliff/beachside camping huts and quiet sunset horizons.", "Reputed accommodation caution: Hopping Bug reported a confirmed Booking.com room at Blue Lagoon being refused on arrival, with pitching a personal tent also disallowed."],
        "tips": ["The last approach road is rough and rocky—ride/drive slowly, especially on scooters.", "Confirm room availability directly by phone before arrival even if booked online, and carry cash for seasonal hut openings."],
        "scam_alerts": ["Overbooking/room denial reported on online bookings (e.g., Blue Lagoon)—confirm directly by phone beforehand", "Private pitching of personal tents is restricted near managed beachfront properties"],
        "tags": ["hidden-beach", "south-goa", "lagoon", "camping", "sunset"],
        "duration": 6,
        "nearby": ["Palolem Beach", "Agonda Beach", "Fontainhas (Latin Quarter)"],
    },

    # ==================== HIMACHAL PRADESH ====================
    {
        "state": "Himachal Pradesh", "name": "Kandaghat", "district": "Solan",
        "category": "Hill Station", "sub_categories": ["Quiet Hill Town", "Pine Forests", "Heritage Rail"],
        "lat": 30.9718, "lon": 77.1072,
        "video_ids": ["2dcAcbgD_8M"],
        "description": "Calm, less-commercialized hill town in Solan district on the Kalka–Shimla heritage highway offering pine-scented trails, views, and relaxed weekend retreats.",
        "facts": ["Highlighted as a peaceful alternative to bustling Shimla and Kasauli.", "Lies on the historic Kalka–Shimla Heritage Railway line built in 1903."],
        "tips": ["Great base for slow weekend stays and short nature walks away from crowded Shimla mall roads."],
        "tags": ["hill-station", "offbeat", "quiet", "himachal", "heritage-rail"],
        "nearby": ["Shimla", "Solang Valley", "Manali"],
    },
    {
        "state": "Himachal Pradesh", "name": "Manali", "district": "Kullu",
        "category": "Hill Station", "sub_categories": ["Mountain Town", "Cultural Festival", "Gateway"],
        "lat": 32.2396, "lon": 77.1887,
        "video_ids": ["neZVekz6Sfw", "2fTNtixTuPQ"],
        "description": "Popular Himalayan valley town in Kullu ringed by cedar forests and snow peaks, serving as the western gateway to Solang Valley, Atal Tunnel, and Spiti Valley.",
        "facts": ["Endpoint of the Spiti Valley roadtrip loop descending via Kunzum Pass and Chandratal."],
        "tips": ["Expect traffic jams near Manali during peak summer/long weekends; leave early for Solang Valley or Rohtang/Atal Tunnel."],
        "tags": ["hill-station", "himalayas", "gateway", "himachal"],
        "nearby": ["Solang Valley", "Chandratal Lake", "Chicham Bridge"],
    },
    {
        "state": "Himachal Pradesh", "name": "Solang Valley", "district": "Kullu",
        "category": "Natural Landmark", "sub_categories": ["Alpine Valley", "Snow Activities", "Paragliding"],
        "lat": 32.3166, "lon": 77.1575,
        "video_ids": ["KLl4_MJKSZY"],
        "description": "Scenic high-altitude side valley north of Manali renowned for dramatic sun-to-snow seasonal transitions, paragliding, cable cars, and winter skiing.",
        "facts": ["Dramatic weather shifts turn sunlit green slopes snowy within short mountain intervals."],
        "tips": ["Start early from Manali to beat highway congestion and enjoy fresh morning snow or clear paragliding thermals."],
        "tags": ["valley", "snow", "adventure", "manali", "himachal"],
        "months": ["December", "January", "February", "March", "April", "May", "June", "October"],
        "duration": 4,
        "nearby": ["Manali", "Chandratal Lake", "Kaza"],
    },
    {
        "state": "Himachal Pradesh", "name": "Chitkul", "district": "Kinnaur",
        "category": "Offbeat Destination", "sub_categories": ["Last Village", "Baspa Valley", "High Altitude"],
        "lat": 31.3510, "lon": 78.4368,
        "video_ids": ["lqSpdB0x9wM"],
        "description": "Picturesque timber-and-slate village in Kinnaur's Baspa Valley (~3,450 m)—widely known as the last inhabited Indian village near the Indo–Tibet border.",
        "facts": ["Stop 1 of Hopping Bug's Spiti Valley roadtrip loop through Kinnaur."],
        "tips": ["Carry warm windproof layers year-round and plan an acclimatization night before driving deeper into Spiti."],
        "tags": ["offbeat", "last-village", "kinnaur", "himalayas", "spiti-circuit"],
        "months": ["April", "May", "June", "September", "October"],
        "duration": 6,
        "nearby": ["Kalpa", "Nako", "Tabo Monastery"],
    },
    {
        "state": "Himachal Pradesh", "name": "Kalpa", "district": "Kinnaur",
        "category": "Hill Station", "sub_categories": ["Apple Orchards", "Kinner Kailash Views"],
        "lat": 31.5359, "lon": 78.2501,
        "video_ids": ["g1WUt5w6zjI"],
        "description": "High hillside village above Reckong Peo famous for apple orchards and awe-inspiring sunrise views across the jagged Kinner Kailash massif.",
        "facts": ["Key acclimatization and staging point on the Kalpa–to–Kaza Spiti roadtrip highway."],
        "tips": ["Refuel fully down in Reckong Peo/Powari before setting out along the highway toward Nako and Kaza."],
        "tags": ["kinner-kailash", "kinnaur", "apple-orchards", "spiti-circuit"],
        "months": ["April", "May", "June", "September", "October"],
        "duration": 6,
        "nearby": ["Chitkul", "Nako", "Tabo Monastery"],
    },
    {
        "state": "Himachal Pradesh", "name": "Nako", "district": "Kinnaur",
        "category": "Offbeat Destination", "sub_categories": ["High Altitude Lake", "Village", "Monastery"],
        "lat": 31.8801, "lon": 78.6285,
        "video_ids": ["g1WUt5w6zjI"],
        "description": "Peaceful high-altitude stone village (~3,662 m) perched above the Sutlej/Spiti gorge featuring a tranquil reflection lake and ancient Tibetan-style monastery.",
        "facts": ["Road conditions and traveler infrastructure on the Kalpa–Nako–Kaza highway have improved significantly compared to earlier decades."],
        "tips": ["Watch for landslide-prone sections like Malling Nallah; start early each morning while slopes are stable."],
        "tags": ["lake", "village", "offbeat", "spiti-circuit", "himalayas"],
        "months": ["May", "June", "September", "October"],
        "duration": 3,
        "nearby": ["Kalpa", "Tabo Monastery", "Dhankar Monastery"],
    },
    {
        "state": "Himachal Pradesh", "name": "Tabo Monastery", "district": "Lahaul and Spiti",
        "category": "Historical Monument", "sub_categories": ["Ancient Monastery", "Buddhist Murals", "Heritage"],
        "lat": 32.0947, "lon": 78.3802,
        "video_ids": ["g1WUt5w6zjI"],
        "description": "Over 1,000-year-old mud-brick Tibetan Buddhist monastery founded in 996 CE in Spiti Valley, often called the 'Ajanta of the Himalayas' for preserved frescoes and stupas.",
        "facts": ["Located directly along the Kinnaur-to-Kaza roadtrip corridor."],
        "tips": ["Flash photography is strictly prohibited inside the ancient main prayer halls to protect centuries-old murals."],
        "tags": ["monastery", "heritage", "spiti", "buddhism", "architecture"],
        "months": ["May", "June", "September", "October"],
        "duration": 2,
        "nearby": ["Dhankar Monastery", "Pin Valley", "Nako"],
    },
    {
        "state": "Himachal Pradesh", "name": "Dhankar Monastery", "district": "Lahaul and Spiti",
        "category": "Historical Monument", "sub_categories": ["Cliffside Monastery", "Viewpoint"],
        "lat": 32.0897, "lon": 78.2124,
        "video_ids": ["g1WUt5w6zjI"],
        "description": "Dramatic cliff-perched former capital monastery of Spiti (~3,894 m) overlooking the confluence of the Spiti and Pin rivers.",
        "facts": ["Side detour climbing steeply off the main Tabo–Kaza highway."],
        "tips": ["Pair the monastery with the 1-hour uphill hike to Dhankar Lake if already well acclimatized."],
        "tags": ["monastery", "cliff", "spiti", "photography", "heritage"],
        "months": ["May", "June", "September", "October"],
        "duration": 2.5,
        "nearby": ["Tabo Monastery", "Pin Valley", "Kaza"],
    },
    {
        "state": "Himachal Pradesh", "name": "Pin Valley", "district": "Lahaul and Spiti",
        "category": "National Park" if False else "Wildlife & Nature", "sub_categories": ["Cold Desert Valley", "National Park", "Offbeat"],
        "lat": 32.0200, "lon": 78.0000,
        "video_ids": ["g1WUt5w6zjI"],
        "description": "Lush green high-altitude side valley branching off Spiti River famed for dramatic riverbeds, Kungri Monastery, Ibex and Snow Leopard habitat, and Mud Village.",
        "facts": ["Part of the Kalpa-to-Kaza extended itinerary explored in Hopping Bug's Spiti series."],
        "tips": ["Check road clearance across seasonal stream crossings before driving up to Mud Village."],
        "tags": ["valley", "offbeat", "spiti", "wildlife", "himalayas"],
        "months": ["May", "June", "September", "October"],
        "duration": 8,
        "nearby": ["Dhankar Monastery", "Kaza", "Tabo Monastery"],
    },
    {
        "state": "Himachal Pradesh", "name": "Kaza", "district": "Lahaul and Spiti",
        "category": "Hill Station", "sub_categories": ["Spiti Capital", "High Altitude Town", "Gateway"],
        "lat": 32.2276, "lon": 78.0711,
        "video_ids": ["g1WUt5w6zjI", "Yj6BRwda3kw", "zKegUHs_rio"],
        "description": "Central hub of Spiti Valley (~3,650 m) along the Spiti River offering cafés, stays, the valley's sole high-altitude fuel pump, and access to Key, Kibber, Komic, and Chicham.",
        "facts": ["Primary base for day circuits to Chicham Bridge, Komic, Hikkim, and Langza, and departure point for Chandratal Lake."],
        "tips": ["Always top up your fuel tank at Kaza before continuing toward Chandratal Lake and Manali."],
        "tags": ["spiti", "high-altitude", "gateway", "roadtrip"],
        "months": ["May", "June", "September", "October"],
        "duration": 12,
        "nearby": ["Chicham Bridge", "Komic Village", "Chandratal Lake"],
    },
    {
        "state": "Himachal Pradesh", "name": "Chicham Bridge", "district": "Lahaul and Spiti",
        "category": "Tourist Attraction", "sub_categories": ["High-Altitude Bridge", "Gorge Viewpoint"],
        "lat": 32.3375, "lon": 78.0029,
        "video_ids": ["Yj6BRwda3kw"],
        "description": "Soaring suspension bridge across a 1,000-ft deep Himalayan gorge near Kibber (~4,145 m)—one of Asia's highest motorable bridges connecting Chicham and Kibber villages.",
        "facts": ["Featured on the Kaza high-altitude village loop alongside Komic."],
        "tips": ["Drive cautiously across narrow approach bends and watch for wildlife including Himalayan blue sheep."],
        "tags": ["bridge", "spiti", "high-altitude", "photography"],
        "months": ["May", "June", "September", "October"],
        "duration": 1,
        "nearby": ["Komic Village", "Kaza", "Chandratal Lake"],
    },
    {
        "state": "Himachal Pradesh", "name": "Komic Village", "district": "Lahaul and Spiti",
        "category": "Offbeat Destination", "sub_categories": ["Highest Village", "Monastery", "Spiti"],
        "lat": 32.2305, "lon": 78.1059,
        "video_ids": ["Yj6BRwda3kw"],
        "description": "High-altitude whitewashed Himalayan village (~4,587 m) widely famed as one of the world's highest villages connected by a motorable road, home to Tangyud Monastery.",
        "facts": ["Explored as part of the day loop from Kaza with Chicham Bridge and Hikkim."],
        "tips": ["Walk slowly—thin oxygen at ~4,587 m makes short slopes feel strenuous; carry water and sunblock."],
        "tags": ["highest-village", "spiti", "monastery", "offbeat"],
        "months": ["May", "June", "September", "October"],
        "duration": 2,
        "nearby": ["Hikkim Village", "Kaza", "Chicham Bridge"],
    },
    {
        "state": "Himachal Pradesh", "name": "Hikkim Village", "district": "Lahaul and Spiti",
        "category": "Offbeat Destination", "sub_categories": ["Highest Post Office", "High Altitude Village", "Spiti"],
        "lat": 32.2389, "lon": 78.0273,
        "video_ids": ["Yj6BRwda3kw"],
        "description": "Remote Spiti Valley hamlet (~4,400 m) famous for housing the world's highest operating post office, where travelers mail stamped postcards home across the Himalayas.",
        "facts": ["Referenced in Hopping Bug's Kaza day loop alongside Chicham Bridge and Komic Village."],
        "tips": ["Carry pre-written postcards, cash for stamps, and double-check opening hours—post office service pauses during heavy winter snow."],
        "tags": ["post-office", "spiti", "offbeat", "high-altitude"],
        "months": ["May", "June", "September", "October"],
        "duration": 1.5,
        "nearby": ["Komic Village", "Kaza", "Chicham Bridge"],
    },
    {
        "state": "Himachal Pradesh", "name": "Chandratal Lake", "district": "Lahaul and Spiti",
        "category": "Natural Landmark", "sub_categories": ["Alpine Lake", "Camping", "High Altitude"],
        "lat": 32.4820, "lon": 77.6170,
        "video_ids": ["zKegUHs_rio", "2fTNtixTuPQ"],
        "description": "Crescent-shaped high-altitude 'Moon Lake' (~4,250 m) nestled on the Samudra Tapu plateau near Kunzum Pass, famous for mirror reflections and starry night skies.",
        "facts": ["Accessed via a rough unpaved detour off Batal along the Kaza–Manali route."],
        "tips": ["Expect very rough water-crossings and boulders on the Batal–Chandratal–Gramphu stretch; high-clearance vehicles strongly advised.", "Pack thermal layers—overnight temperatures near the camps plunge close to freezing even in summer."],
        "tags": ["lake", "camping", "spiti", "high-altitude", "adventure"],
        "months": ["June", "July", "August", "September"],
        "duration": 8,
        "nearby": ["Kaza", "Manali", "Chicham Bridge"],
    },

    # ==================== KARNATAKA ====================
    {
        "state": "Karnataka", "name": "Hampi", "district": "Vijayanagara",
        "category": "Historical Monument", "sub_categories": ["UNESCO World Heritage Site", "Ruins", "Architecture"],
        "lat": 15.3350, "lon": 76.4600,
        "video_ids": ["u26Vr7Rm9g8"],
        "description": "Extraordinary UNESCO-listed boulder-strewn capital of the medieval Vijayanagara Empire featuring iconic stone chariots (depicted on the ₹50 note), temples, and ruins.",
        "facts": ["The iconic Vittala Temple Stone Chariot is pictured on India's ₹50 currency note."],
        "tips": ["Summer heat can be intense—explore temples at sunrise (6:00–9:30 AM) and late afternoon.", "Rent a scooter or bicycle to cover the sprawling UNESCO ruins cleanly."],
        "tags": ["unesco", "ruins", "heritage", "architecture", "photography"],
        "duration": 16,
        "nearby": ["Yana Caves", "Gokarna (Om Beach)", "Shivamogga"],
    },
    {
        "state": "Karnataka", "name": "Gokarna (Om Beach)", "district": "Uttara Kannada",
        "category": "Beach & Coast", "sub_categories": ["Beach Town", "Om-Shaped Cove", "Sunset"],
        "lat": 14.5197, "lon": 74.3226,
        "video_ids": ["hTVLCPZKtks", "mH-BgZo3Ty8"],
        "description": "Relaxed coastal temple-and-beach town celebrated for its naturally Om-shaped cove, cliffside beach-hopping trails, and tranquil Arabian Sea sunsets.",
        "facts": ["Om Beach naturally forms the shape of the sacred 'Om' symbol when viewed from surrounding headlands or aerials."],
        "tips": ["Hike the coastal cliff trail linking Kudle, Om, Half Moon, and Paradise beaches before sunset.", "Check tide levels and avoid swimming near rocky cliff edges."],
        "tags": ["beach", "sunset", "cliff-trail", "coastal", "karnataka"],
        "duration": 10,
        "nearby": ["Yana Caves", "Murudeshwar", "Hampi"],
    },
    {
        "state": "Karnataka", "name": "Yana Caves", "district": "Uttara Kannada",
        "category": "Natural Landmark", "sub_categories": ["Karst Rock Formations", "Forest Trek", "Temple"],
        "lat": 14.5882, "lon": 74.5665,
        "video_ids": ["jEHIHyqVusA"],
        "description": "Towering jagged black crystalline limestone rock spires rising dramatically out of dense Western Ghats evergreen forest near Kumta and Gokarna.",
        "facts": ["Popular roadtrip stop paired with Murudeshwar along Karnataka's coastal highway."],
        "tips": ["Wear sturdy grip shoes—forest steps get slick during and after monsoon.", "Carry leech socks or salt spray if visiting during wet monsoon months."],
        "tags": ["caves", "limestone", "forest", "offbeat", "karnataka"],
        "duration": 3,
        "nearby": ["Gokarna (Om Beach)", "Murudeshwar", "Shivamogga"],
    },
    {
        "state": "Karnataka", "name": "Murudeshwar", "district": "Uttara Kannada",
        "category": "Religious & Spiritual Site", "sub_categories": ["Coastal Temple", "Giant Statue", "Sea Views"],
        "lat": 14.0940, "lon": 74.4849,
        "video_ids": ["jEHIHyqVusA"],
        "description": "Dramatic Arabian Sea temple town crowned by the world's second-tallest Shiva statue and a soaring 20-story Raja Gopura surrounded on three sides by ocean.",
        "facts": ["Classic coastal highway pair with Yana Caves and Gokarna."],
        "tips": ["Ride the elevator up the Raja Gopura for sweeping coastline views.", "Visit near late afternoon for cooler temple stones and dramatic sunset silhouettes."],
        "tags": ["temple", "coastal", "statue", "photography"],
        "duration": 3,
        "nearby": ["Yana Caves", "Gokarna (Om Beach)", "Kudremukh Peak Trek"],
    },
    {
        "state": "Karnataka", "name": "Shivamogga (Shimoga)", "district": "Shivamogga",
        "category": "Wildlife & Nature", "sub_categories": ["Lion Safari", "Elephant Camp", "Malnad"],
        "lat": 13.9299, "lon": 75.5681,
        "video_ids": ["KKuCTLeSdqs"],
        "description": "Lush Malnad gateway famed for Tyavarekoppa Lion & Tiger Safari, Sakrebyle Elephant Camp, rivers, and rolling Western Ghats forests.",
        "facts": ["Explored in Hopping Bug's Karnataka roadtrip series showcasing wildlife safaris and local experiences."],
        "tips": ["Visit Sakrebyle Elephant Camp early in the morning (around 8:30 AM) during bathing hours."],
        "tags": ["wildlife", "safari", "elephants", "malnad"],
        "duration": 8,
        "nearby": ["Chikmagalur", "Kudremukh Peak Trek", "Shettihalli Rosary Church"],
    },
    {
        "state": "Karnataka", "name": "Mysuru (Mysore)", "district": "Mysuru",
        "category": "Cultural & Heritage", "sub_categories": ["Heritage City", "Offbeat Spots", "Palace"],
        "lat": 12.2958, "lon": 76.6394,
        "video_ids": ["ONdIcqaA2XY"],
        "description": "Regal heritage city famed for palaces, silks, yoga, and surprisingly rich offbeat neighborhoods, lakes, and local cafés beyond the main palace circuit.",
        "facts": ["Showcased with local resident recommendations in Hopping Bug's offbeat Mysuru guide."],
        "tips": ["Spend an extra day exploring lesser-known heritage streets and sunrise viewpoints around Chamundi foothills."],
        "tags": ["heritage", "culture", "offbeat", "food"],
        "duration": 10,
        "nearby": ["Shivanasamudra Falls", "Hogenakkal Falls", "Savandurga Hills Trek"],
    },
    {
        "state": "Karnataka", "name": "Shettihalli Rosary Church", "district": "Hassan",
        "category": "Historical Monument", "sub_categories": ["Abandoned Church", "Reservoir Ruins", "Offbeat"],
        "lat": 12.8780, "lon": 76.0285,
        "video_ids": ["dnno9fztt7s"],
        "description": "Haunting 19th-century French Gothic church ruins beside the Hemavati Reservoir—submerged dramatically every monsoon and emerging like a skeleton each dry season.",
        "facts": ["Often paired as a day trip from Bengaluru with Manjarabad Star Fort near Sakleshpur."],
        "tips": ["Visit July–October for dramatic half-submerged views or December–March to walk right inside the nave."],
        "tags": ["abandoned", "church", "offbeat", "photography", "day-trip"],
        "duration": 1.5,
        "nearby": ["Manjarabad Star Fort", "Agani Peak Trek", "Chikmagalur"],
    },
    {
        "state": "Karnataka", "name": "Manjarabad Star Fort", "district": "Hassan",
        "category": "Historical Monument", "sub_categories": ["Star-Shaped Fort", "Tipu Sultan Heritage"],
        "lat": 12.9175, "lon": 75.7582,
        "video_ids": ["dnno9fztt7s"],
        "description": "Unique 18th-century star-shaped hilltop fort built by Tipu Sultan overlooking the misty Western Ghats near Sakleshpur.",
        "facts": ["Distinctive eight-pointed European-style star geometry stands out strikingly from above."],
        "tips": ["Pair with Shettihalli Rosary Church for an easy Western Ghats day trip.", "Climb the stone steps early morning for misty valley panoramas."],
        "tags": ["fort", "star-fort", "history", "sakleshpur"],
        "duration": 1.5,
        "nearby": ["Agani Peak Trek", "Shettihalli Rosary Church", "Chikmagalur"],
    },
    {
        "state": "Karnataka", "name": "Skandagiri Night Trek", "district": "Chikkaballapur",
        "category": "Adventure & Trekking", "sub_categories": ["Night Trek", "Cloud Sunrise", "Fort Ruins"],
        "lat": 13.4177, "lon": 77.6836,
        "video_ids": ["ul-MGlZ01ho"],
        "description": "Popular pre-dawn hill-fort trek roughly 60 km north of Bengaluru celebrated for dramatic above-the-clouds sunrise vistas over Nandi Hills.",
        "facts": ["Featured in Hopping Bug's FPV drone night-trek vlog near Bengaluru."],
        "tips": ["Online forest trekking permit is mandatory via the Karnataka Ecotourism portal—slots sell out on weekends.", "Carry a strong headlamp, warm jacket, and water for the steep dark ascent."],
        "tags": ["night-trek", "sunrise", "clouds", "bangalore-weekend"],
        "duration": 6,
        "nearby": ["Savandurga Hills Trek", "Madhugiri Betta Trek", "Shivanasamudra Falls"],
    },
    {
        "state": "Karnataka", "name": "Chikmagalur", "district": "Chikkamagaluru",
        "category": "Hill Station", "sub_categories": ["Coffee Country", "Misty Peaks", "Weekend Getaway"],
        "lat": 13.3161, "lon": 75.7720,
        "video_ids": ["aEYdDQuH4Pc", "zjVPnI2bO7Y"],
        "description": "Karnataka's coffee heartland nestled in the Baba Budangiri hills, renowned for cloud-wrapped peaks, waterfalls, birdwatching, and lush plantation homestays.",
        "facts": ["Highlighted as one of the top weekend roadtrips from Bengaluru with coffee-estate drives and viewpoints."],
        "tips": ["Book coffee-estate homestays in advance on long weekends.", "Combine Mullayanagiri Peak, Jhari Waterfalls, and Kemmangundi Z Point across 2–3 days."],
        "tags": ["coffee", "hill-station", "weekend-trip", "karnataka"],
        "duration": 16,
        "nearby": ["Mullayanagiri Peak", "Jhari Waterfalls", "Kemmangundi (Z Point Trek)"],
    },
    {
        "state": "Karnataka", "name": "Mullayanagiri Peak", "district": "Chikkamagaluru",
        "category": "Natural Landmark", "sub_categories": ["Highest Peak in Karnataka", "Viewpoint"],
        "lat": 13.3909, "lon": 75.7214,
        "video_ids": ["aEYdDQuH4Pc", "zjVPnI2bO7Y"],
        "description": "Highest peak in Karnataka (~1,930 m) rising above Chikmagalur with dramatic cloud sweeps, winding ridge roads, and a final stone-staircase ascent to a summit shrine.",
        "facts": ["Often blanketed in dense shifting clouds during monsoon and early mornings."],
        "tips": ["Go early morning on weekdays to avoid steep traffic jams along the narrow ridge approach.", "Carry windproof layers—summit winds are brisk."],
        "tags": ["peak", "highest-peak", "clouds", "chikmagalur"],
        "duration": 3,
        "nearby": ["Jhari Waterfalls", "Chikmagalur", "Kemmangundi (Z Point Trek)"],
    },
    {
        "state": "Karnataka", "name": "Jhari Waterfalls", "district": "Chikkamagaluru",
        "category": "Natural Landmark", "sub_categories": ["Waterfall", "Jeep Ride"],
        "lat": 13.4163, "lon": 75.7478,
        "video_ids": ["aEYdDQuH4Pc", "zjVPnI2bO7Y"],
        "description": "Cascading twin-stream waterfall tucked deep inside private coffee plantations near Attigundi in Chikmagalur, nicknamed 'Buttermilk Falls' for its frothy white plume.",
        "facts": ["Final rugged off-road stretch requires a local 4x4 jeep ride costing roughly ₹700 per jeep."],
        "tips": ["Share the ₹700 local jeep transfer with fellow travelers if visiting in a small group.", "Avoid swimming during heavy monsoon surges."],
        "tags": ["waterfall", "off-road-jeep", "chikmagalur", "nature"],
        "duration": 2.5,
        "nearby": ["Mullayanagiri Peak", "Chikmagalur", "Kemmangundi (Z Point Trek)"],
    },
    {
        "state": "Karnataka", "name": "Kemmangundi (Z Point Trek)", "district": "Chikkamagaluru",
        "category": "Adventure & Trekking", "sub_categories": ["Grassland Ridge", "Trekking", "Offbeat"],
        "lat": 13.5419, "lon": 75.7644,
        "video_ids": ["Ox0P13T6a18"],
        "description": "Scenic hilltop ridge trail near Kemmangundi weaving past misty grasslands, shola forests, and Shanti Falls to dramatic drop-off views at Z Point.",
        "facts": ["Described as a hidden paradise near Chikmagalur."],
        "tips": ["Start early before fog rolls over the ridge and carry rain gear during post-monsoon months."],
        "tags": ["trekking", "offbeat", "ridge", "chikmagalur"],
        "duration": 4,
        "nearby": ["Chikmagalur", "Mullayanagiri Peak", "Jhari Waterfalls"],
    },
    {
        "state": "Karnataka", "name": "Kudremukh Peak Trek", "district": "Chikkamagaluru",
        "category": "Adventure & Trekking", "sub_categories": ["Mountain Peak", "Shola Forest", "National Park"],
        "lat": 13.1286, "lon": 75.2686,
        "video_ids": ["k-tJToWKPJw"],
        "description": "Iconic 22 km round-trip trek inside Kudremukh National Park climbing ~1,894 m across rolling emerald grasslands and stream crossings to a horse-face-shaped ridge.",
        "facts": ["Exact fee breakdown reported on-site: ₹575/person trek entry, optional ₹1,000 guide fee, and ₹300/camera fee.", "Typical ascent takes ~3 hours 15 minutes (~9 km trail from Mullodi base); the last 15 minutes are steep and vertical."],
        "tips": ["Stay overnight near Mullodi trailhead (e.g., Arun Homestay) to start the trek at dawn.", "Budget ₹575/person entry + ₹1,000 if hiring a guide + ₹300 per camera, and secure permits ahead of time."],
        "ticketing": {"indian_adult": 575, "indian_student": 575, "foreign_adult": 575, "foreign_student": 575, "composite_ticket_available": False},
        "tags": ["trekking", "western-ghats", "national-park", "grasslands"],
        "months": ["October", "November", "December", "January", "February"],
        "duration": 8,
        "nearby": ["Chikmagalur", "Agani Peak Trek", "Shivamogga (Shimoga)"],
    },
    {
        "state": "Karnataka", "name": "Shivanasamudra Falls", "district": "Mandya",
        "category": "Natural Landmark", "sub_categories": ["Segmented Waterfall", "River Island"],
        "lat": 12.2997, "lon": 77.1773,
        "video_ids": ["iypx2h2Sj7I"],
        "description": "Powerful twin-branched Kaveri River waterfalls (Gaganachukki and Bharachukki) roughly 3 hours from Bengaluru, famed for thundering monsoon cascades and scenic backroads.",
        "facts": ["Featured alongside a lesser-known scenic spot roughly 3 hours from Bengaluru."],
        "tips": ["Visit between July and November for peak water volume; weekdays are far calmer than Sundays."],
        "tags": ["waterfall", "bangalore-day-trip", "kaveri", "nature"],
        "months": ["July", "August", "September", "October", "November"],
        "duration": 4,
        "nearby": ["Mysuru (Mysore)", "Hogenakkal Falls", "Savandurga Hills Trek"],
    },
    {
        "state": "Karnataka", "name": "Savandurga Hills Trek", "district": "Ramanagara",
        "category": "Adventure & Trekking", "sub_categories": ["Monolith Hill", "Day Trek"],
        "lat": 12.9197, "lon": 77.2929,
        "video_ids": ["VJitGTtvxfE"],
        "description": "One of Asia's largest single-rock monolith hills (1,226 m) located roughly 50 km west of Bengaluru off Mysore Road, offering a steep 2-hour rock climb and sweeping views.",
        "facts": ["Elevation: 1,226 m above sea level; ~50 km from Bengaluru via Mysore Road turnoff."],
        "tips": ["Rock slab becomes extremely slippery in rain—wear high-traction trekking shoes and check weather before ascending.", "Start early morning to avoid heat reflecting off bare granite."],
        "tags": ["monolith", "trekking", "bangalore-day-trip", "granite"],
        "duration": 4,
        "nearby": ["Madhugiri Betta Trek", "Skandagiri Night Trek", "Shivanasamudra Falls"],
    },
    {
        "state": "Karnataka", "name": "Madhugiri Betta Trek", "district": "Tumakuru",
        "category": "Adventure & Trekking", "sub_categories": ["Monolith Fort", "Steep Climb", "Day Trek"],
        "lat": 13.6621, "lon": 77.2096,
        "video_ids": ["_kTFXBw_X9I"],
        "description": "Steep, thrilling monolith hill-fort trek roughly 100 km north of Bengaluru—often billed as one of the most challenging and steep day treks in Karnataka.",
        "facts": ["Features exposed granite climbs assisted by metal railings along the steepest upper stretches leading to the ruined fort."],
        "tips": ["Avoid carrying heavy backpacks on the steep exposed sections; use railings carefully.", "Skip this trek during wet/rainy weather as the granite slope turns dangerously slick."],
        "tags": ["monolith", "fort", "steep-trek", "adventure", "bangalore-day-trip"],
        "duration": 5,
        "nearby": ["Savandurga Hills Trek", "Skandagiri Night Trek", "Hampi"],
    },
    {
        "state": "Karnataka", "name": "Agani Peak Trek", "district": "Hassan",
        "category": "Adventure & Trekking", "sub_categories": ["Offbeat Peak", "Western Ghats", "Grasslands"],
        "lat": 12.9760, "lon": 75.6762,
        "video_ids": ["LD2x92nGqJ0"],
        "description": "Quiet, offbeat Western Ghats peak near Sakleshpur (~28 km scenic drive from Sakleshpur town) rewarding hikers with sweeping ridge lines and virtually zero crowds.",
        "facts": ["Starting point sits roughly 28 km (about 1 hour drive) from Sakleshpur."],
        "tips": ["Carry ample drinking water and offline maps—trails are far quieter than mainstream treks."],
        "tags": ["offbeat", "trekking", "sakleshpur", "western-ghats"],
        "duration": 5,
        "nearby": ["Manjarabad Star Fort", "Shettihalli Rosary Church", "Kudremukh Peak Trek"],
    },

    # ==================== KERALA ====================
    {
        "state": "Kerala", "name": "Munnar", "district": "Idukki",
        "category": "Hill Station", "sub_categories": ["Tea Plantations", "Mist Hills"],
        "lat": 10.0889, "lon": 77.0595,
        "video_ids": ["_X67Lb9ewyE", "86A8esAsOp4", "jfCXj6iFUtc", "YUcK4BajPlE"],
        "description": "Iconic Western Ghats hill station (~150 km from Madurai) carpeted in rolling emerald tea gardens, winding hairpins, and cool misty ridges.",
        "facts": ["Connected to Madurai by a scenic ~150 km (~5 hour) mountain drive featured in Hopping Bug's South India bike tour."],
        "tips": ["Honk and stay strictly left on blind ghat curves—oncoming buses cut corners along the Madurai–Munnar–Thekkady road.", "Start early to catch Kolukkumalai sunrise nearby and avoid traffic bottlenecks leaving Munnar town."],
        "tags": ["tea-gardens", "hill-station", "kerala", "roadtrip"],
        "duration": 16,
        "nearby": ["Kolukkumalai Sunrise Point", "Thekkady", "Madurai"],
    },
    {
        "state": "Kerala", "name": "Kolukkumalai Sunrise Point", "district": "Idukki",
        "category": "Natural Landmark", "sub_categories": ["Highest Tea Estate", "Sunrise Viewpoint", "Off-Road"],
        "lat": 10.0825, "lon": 77.2248,
        "video_ids": ["fkVbDSO-svY"],
        "description": "Cloud-topping sunrise ridge beside the world's highest organic tea plantation (~2,170 m) near Munnar, famous for dramatic golden waves over a sea of clouds.",
        "facts": ["Reached via a thrilling pre-dawn rugged jeep ride up steep rocky tea-estate tracks from Suryanelli."],
        "tips": ["Book a 4x4 jeep from Suryanelli starting around 4:00 AM and carry a warm windproof jacket for the biting pre-dawn breeze."],
        "tags": ["sunrise", "tea-estate", "clouds", "off-road", "munnar"],
        "duration": 4,
        "nearby": ["Munnar", "Thekkady", "Madurai"],
    },
    {
        "state": "Kerala", "name": "Thekkady", "district": "Idukki",
        "category": "Hill Station", "sub_categories": ["Spice Town", "Wildlife Gateway"],
        "lat": 9.6031, "lon": 77.1615,
        "video_ids": ["86A8esAsOp4", "WkC0UgM-DO4"],
        "description": "Fragrant Cardamom Hills spice town bordering Tamil Nadu, serving as the lively base for Periyar Tiger Reserve boat safaris and spice plantations.",
        "facts": ["Key inland link connecting Munnar's tea estates down to Kumarakom's backwaters."],
        "tips": ["Reserve Periyar boating tickets online early—morning and afternoon slots fill quickly."],
        "tags": ["spices", "wildlife", "hill-town", "kerala"],
        "duration": 8,
        "nearby": ["Periyar Tiger Reserve", "Munnar", "Kumarakom"],
    },
    {
        "state": "Kerala", "name": "Periyar Tiger Reserve", "district": "Idukki",
        "category": "Wildlife & Nature", "sub_categories": ["Tiger Reserve", "Lake Boat Safari", "National Park"],
        "lat": 9.4622, "lon": 77.2368,
        "video_ids": ["I2hQywe3XKs"],
        "description": "Renowned Western Ghats wildlife sanctuary surrounding serene Periyar Lake, famed for boat safaris offering sightings of wild elephants, bison, and birds.",
        "facts": ["Boat rides on Periyar Lake are the flagship visitor activity alongside guided forest walks."],
        "tips": ["Book the earliest morning boat slot on the official KTDC/Kerala Forest website for calmer water and better wildlife sightings."],
        "tags": ["wildlife", "boat-safari", "elephants", "kerala"],
        "duration": 4,
        "nearby": ["Thekkady", "Munnar", "Kumarakom"],
    },
    {
        "state": "Kerala", "name": "Kumarakom", "district": "Kottayam",
        "category": "Natural Landmark", "sub_categories": ["Backwaters", "Vembanad Lake", "Bird Sanctuary"],
        "lat": 9.6175, "lon": 76.4301,
        "video_ids": ["WkC0UgM-DO4", "qELrFznRVxQ"],
        "description": "Tranquil backwater village set along expansive Vembanad Lake famous for luxury resorts, serene sunrise shikaras, and migratory bird sanctuaries.",
        "facts": ["Connects easily along the coastal-backwater corridor between Thekkady and Kochi."],
        "tips": ["Choose an early-morning shikara or kayak ride through narrow village canals for quieter views than large houseboats."],
        "tags": ["backwaters", "lake", "relaxation", "kerala"],
        "duration": 8,
        "nearby": ["Alappuzha (Alleppey Backwaters)", "Kochi (Vypin Island)", "Thekkady"],
    },
    {
        "state": "Kerala", "name": "Kochi (Vypin Island)", "district": "Ernakulam",
        "category": "Cultural & Heritage", "sub_categories": ["Port City", "Seafood", "Toddy Shops"],
        "lat": 10.0261, "lon": 76.2248,
        "video_ids": ["qELrFznRVxQ", "JJDJbJK6Dks", "jfCXj6iFUtc", "R6IZ4ML9m7A"],
        "description": "Coastal harbor hub of Ernakulam linked by ferry and bridges to Vypin Island, famed for fresh Kerala seafood, authentic toddy shops, and colonial Fort Kochi charm.",
        "facts": ["Hopping Bug highlights Vypin Island's traditional toddy shops serving fresh coastal curries and palm toddy, plus Hotel Paris for recommended local biryani."],
        "tips": ["Try lunch at a local toddy shop on Vypin Island for authentic karimeen, prawn roast, and tapioca, or visit Hotel Paris for biryani.", "Exercise caution flying drones near coastal backwaters/trees and leave early to clear Kochi bridge traffic."],
        "tags": ["food", "seafood", "toddy-shop", "coastal", "kochi"],
        "duration": 8,
        "nearby": ["Alappuzha (Alleppey Backwaters)", "Kumarakom", "Munnar"],
    },
    {
        "state": "Kerala", "name": "Alappuzha (Alleppey Backwaters)", "district": "Alappuzha",
        "category": "Natural Landmark", "sub_categories": ["Backwaters", "Houseboat", "Lagoons"],
        "lat": 9.4981, "lon": 76.3388,
        "video_ids": ["hHOSN9RkaEg", "R6IZ4ML9m7A", "YUcK4BajPlE"],
        "description": "Iconic palm-fringed network of tranquil canals and lagoons famous for overnight traditional wooden houseboats (kettuvallams) and fresh home-cooked Kerala meals.",
        "facts": ["Featured in Hopping Bug's dedicated houseboat overnight experience episode."],
        "tips": ["Book DTPC-licensed houseboats and confirm whether A/C runs full-day or night-only before boarding."],
        "tags": ["houseboat", "backwaters", "kerala", "iconic"],
        "duration": 16,
        "nearby": ["Kumarakom", "Kochi (Vypin Island)", "Jatayu Earth Centre"],
    },
    {
        "state": "Kerala", "name": "Muzhappilangad Drive-in Beach", "district": "Kannur",
        "category": "Beach & Coast", "sub_categories": ["Drive-in Beach", "Coastal Drive", "Sunset"],
        "lat": 11.7924, "lon": 75.4517,
        "video_ids": ["-pcywlcnMI4", "YUcK4BajPlE"],
        "description": "India's longest drive-in beach (~4 km of firm packed sand along the Malabar Coast in Kannur) allowing cars and bikes to cruise gently right beside Arabian Sea waves.",
        "facts": ["Explored as part of Hopping Bug's pet-friendly Kerala road trip across Kannur, Kochi, Munnar, and Alleppey."],
        "tips": ["Drive slowly in designated lanes—check tides and rinse salt water off vehicle undercarriages afterward."],
        "tags": ["drive-in-beach", "kannur", "coastal", "sunset"],
        "duration": 2.5,
        "nearby": ["Kochi (Vypin Island)", "Gokarna (Om Beach)", "Murudeshwar"],
    },
    {
        "state": "Kerala", "name": "Jatayu Earth Centre", "district": "Kollam",
        "category": "Tourist Attraction", "sub_categories": ["Sculpture Park", "Cable Car", "Hilltop Viewpoint"],
        "lat": 8.8655, "lon": 76.8669,
        "video_ids": ["nmrvTyk5oLc"],
        "description": "Dramatic hilltop nature park in Chadayamangalam crowned by the world's largest bird sculpture—depicting mythical Jatayu—accessible by cable car or stone steps.",
        "facts": ["Paired with Padmanabhaswamy Temple in Hopping Bug's southern Kerala finale."],
        "tips": ["Visit late afternoon for cooler hilltop breeze and dramatic sunset light over the sculpture."],
        "tags": ["sculpture", "cable-car", "viewpoint", "kerala"],
        "duration": 3,
        "nearby": ["Padmanabhaswamy Temple", "Alappuzha (Alleppey Backwaters)", "Kumarakom"],
    },
    {
        "state": "Kerala", "name": "Padmanabhaswamy Temple", "district": "Thiruvananthapuram",
        "category": "Religious & Spiritual Site", "sub_categories": ["Historic Temple", "Dravidian Architecture"],
        "lat": 8.4828, "lon": 76.9436,
        "video_ids": ["nmrvTyk5oLc"],
        "description": "Opulent, ancient Dravidian-and-Kerala-style shrine dedicated to Lord Vishnu in the heart of Thiruvananthapuram, famed for intricate gold gopuram carvings.",
        "facts": ["Strict traditional dress code enforced for all entrants."],
        "tips": ["Traditional attire is mandatory (mundu/dhoti for men; saree, half-saree, or salwar with dupatta for women); mobile phones and cameras are strictly prohibited inside."],
        "tags": ["temple", "architecture", "heritage", "trivandrum"],
        "duration": 2,
        "nearby": ["Jatayu Earth Centre", "Alappuzha (Alleppey Backwaters)", "Kumarakom"],
    },

    # ==================== LADAKH ====================
    {
        "state": "Ladakh", "name": "Leh", "district": "Leh",
        "category": "Hill Station", "sub_categories": ["High Altitude Town", "Monasteries", "Gateway"],
        "lat": 34.1526, "lon": 77.5771,
        "video_ids": ["rVLn1C3fXdM", "CVzSVisFh3Y"],
        "description": "High-altitude Himalayan town (~3,500 m) accessed by direct flights (such as Bengaluru–Leh) or epic mountain highways, serving as the staging base for Pangong Tso.",
        "facts": ["Flying directly into Leh jumps from low elevation straight to ~11,500–12,000 ft in a single day."],
        "tips": ["Rest at least 24–48 hours on arrival when flying in directly to acclimatize properly.", "Arrange Inner Line Permits before heading out to Pangong Tso."],
        "tags": ["high-altitude", "ladakh", "acclimatization", "gateway"],
        "months": ["May", "June", "July", "August", "September"],
        "duration": 16,
        "nearby": ["Pangong Tso", "Chandratal Lake", "Kaza"],
    },
    {
        "state": "Ladakh", "name": "Pangong Tso", "district": "Leh",
        "category": "Natural Landmark", "sub_categories": ["High Altitude Lake", "Roadtrip"],
        "lat": 33.7595, "lon": 78.6674,
        "video_ids": ["rVLn1C3fXdM"],
        "description": "Electric-blue high-altitude lake (~4,225 m) east of Leh reached by crossing Chang La pass, celebrated for surreal reflections and barren mountain ridges.",
        "facts": ["Featured in Hopping Bug's Ladakh Series Part 5 bike ride from Leh."],
        "tips": ["Carry thermal layers, valid Inner Line Permit, and spare fuel before leaving Leh/Karu."],
        "tags": ["lake", "high-altitude", "ladakh", "bike-trip"],
        "months": ["May", "June", "July", "August", "September"],
        "duration": 8,
        "nearby": ["Leh", "Chandratal Lake", "Kaza"],
    },

    # ==================== MAHARASHTRA ====================
    {
        "state": "Maharashtra", "name": "Sula Vineyards", "district": "Nashik",
        "category": "Tourist Attraction", "sub_categories": ["Vineyard", "Wine Tasting", "Luxury Stay"],
        "lat": 20.0066, "lon": 73.6884,
        "video_ids": ["ockuAAMLq8A"],
        "description": "India's largest wine-producing vineyard estate on the outskirts of Nashik (~3.5 hours drive from Mumbai), offering guided winery tours, tastings, restaurants, and boutique stays.",
        "facts": ["On-site vineyard stays range roughly from ₹7,000 to ₹22,000 per night.", "Wines are aged between 2–3 months up to 22 months in temperature-controlled vaults depending on flavor profile."],
        "tips": ["Spend 2 days to enjoy the tasting rooms, sunset amphitheatre, and quiet hillside stay.", "Easy 3.5-hour roadtrip weekend getaway from Mumbai."],
        "tags": ["vineyard", "wine-tasting", "weekend-getaway", "luxury", "nashik"],
        "duration": 10,
        "nearby": ["Trimbakeshwar Temple", "Pandavleni Caves", "Igatpuri"],
    },

    # ==================== MANIPUR ====================
    {
        "state": "Manipur", "name": "Loktak Lake", "district": "Bishnupur",
        "category": "Natural Landmark", "sub_categories": ["Freshwater Lake", "Floating Phumdis", "Homestay"],
        "lat": 24.5539, "lon": 93.8147,
        "video_ids": ["JXnO3ev5AQA", "w_RCdnMU2oU"],
        "description": "South Asia's largest freshwater lake famous for mysterious floating circular biomass rings (phumdis), fishing huts, and Keibul Lamjao National Park.",
        "facts": ["Hopping Bug highlights staying 2 nights directly on floating phumdi homestays in the middle of the lake."],
        "tips": ["Inner Line Permit (ILP) required for domestic Indian visitors.", "Stay at least 1–2 nights in a phumdi homestay to experience misty dawns and golden sunsets on the water."],
        "tags": ["lake", "phumdis", "offbeat", "manipur", "homestay"],
        "duration": 16,
        "nearby": ["Dzukou Valley", "Imphal", "Kohima"],
    },
    {
        "state": "Manipur", "name": "Dzukou Valley", "district": "Senapati",
        "category": "Adventure & Trekking", "sub_categories": ["Alpine Valley", "Trekking", "Offbeat"],
        "lat": 25.5653, "lon": 94.0769,
        "video_ids": ["6S_ymWLcsG8"],
        "description": "Sweeping emerald valley straddling the Manipur–Nagaland border, celebrated as one of Northeast India's most breathtaking trekking landscapes.",
        "facts": ["Typical ascent takes ~3 hours total, starting with a steep ~40-minute initial climb."],
        "tips": ["Carry enough drinking water, rain layers, and energy snacks—minimal commercial services exist inside the valley.", "Arrange ILP permits for Manipur/Nagaland depending on your entry trailhead."],
        "tags": ["trekking", "valley", "offbeat", "northeast", "photography"],
        "months": ["June", "July", "August", "September", "October", "November"],
        "duration": 10,
        "nearby": ["Jakhama", "Khonoma Village", "Loktak Lake"],
    },

    # ==================== MEGHALAYA ====================
    {
        "state": "Meghalaya", "name": "Umiam Lake (Barapani)", "district": "Ri-Bhoi",
        "category": "Natural Landmark", "sub_categories": ["Lake", "Viewpoint", "Gateway"],
        "lat": 25.6596, "lon": 91.9036,
        "video_ids": ["U8wBg28_EQc", "R-YuZ7uFgKE"],
        "description": "Expansive reservoir carved into the lush Khasi hills along the Guwahati–Shillong highway, providing dramatic panoramic stops on Day 1 in Meghalaya.",
        "facts": ["First iconic sightseeing stop driving uphill from Guwahati into Meghalaya."],
        "tips": ["Stop at the main highway viewpoint mid-morning for vivid blue reflections before clouds thicken."],
        "tags": ["lake", "meghalaya", "scenic-drive", "photography"],
        "duration": 1.5,
        "nearby": ["Shillong", "Shillong Golf Club", "Laitlum Grand Canyon"],
    },
    {
        "state": "Meghalaya", "name": "Shillong", "district": "East Khasi Hills",
        "category": "Hill Station", "sub_categories": ["Capital City", "Cafe Culture", "Music Hub"],
        "lat": 25.5788, "lon": 91.8933,
        "video_ids": ["CSFg-_vgp_Y", "d9QAZhRmF-A", "R-YuZ7uFgKE", "2V7DuM-xXMw", "U8wBg28_EQc", "nVsMBT4j7Zc"],
        "description": "Meghalaya's lively highland capital—known as the 'Rock Capital of India'—bursting with indie music, charming hillside lanes, and standout specialty cafés.",
        "facts": ["Top 5 Shillong café tour highlights: Dylan's Cafe (cool theme, average food), ML05 Cafe (pizzas/burgers, car/bike enthusiast vibe), Sunset Cafe (top sunset views), and Centre Point at Police Bazaar (live music & shopping).", "Hotel Gateway Shillong and Guwahati's Gateway Grandeur were used as transit stays."],
        "tips": ["Popular cafés like Sunset Cafe restrict public Wi-Fi passwords—carry a Jio SIM with mobile data if working remotely.", "Allow 3–3.5 hours when driving back to Guwahati Airport to avoid missing flights."],
        "tags": ["cafes", "music", "hill-station", "shillong", "meghalaya"],
        "duration": 12,
        "nearby": ["Ward's Lake", "Cathedral of Mary Help of Christians", "Shillong Golf Club"],
    },
    {
        "state": "Meghalaya", "name": "Ward's Lake", "district": "East Khasi Hills",
        "category": "Natural Landmark", "sub_categories": ["City Lake", "Boating", "Gardens"],
        "lat": 25.5762, "lon": 91.8842,
        "video_ids": ["CSFg-_vgp_Y"],
        "description": "Peaceful horseshoe-shaped artificial lake set amidst lush gardens and walking bridges just ~0.5 km from Shillong's Police Bazaar.",
        "facts": ["Featured in Hopping Bug's 4-hour Shillong city tour right after Shillong Golf Club."],
        "tips": ["Rent a paddle boat mid-morning for tranquil city-center views and stroll the wooden bridge."],
        "tags": ["lake", "boating", "shillong", "family-friendly"],
        "duration": 1.5,
        "nearby": ["Shillong", "Shillong Golf Club", "Cathedral of Mary Help of Christians"],
    },
    {
        "state": "Meghalaya", "name": "Cathedral of Mary Help of Christians", "district": "East Khasi Hills",
        "category": "Religious & Spiritual Site", "sub_categories": ["Cathedral", "Architecture", "Laitumkhrah"],
        "lat": 25.5701, "lon": 91.8942,
        "video_ids": ["CSFg-_vgp_Y"],
        "description": "Iconic sky-blue hilltop Catholic cathedral located in Shillong's Laitumkhrah neighborhood (~2–3 km from Police Bazaar), prized for peaceful ambience and stained-glass interiors.",
        "facts": ["Final stop in Hopping Bug's quick 4-hour Shillong itinerary before returning to Guwahati Airport."],
        "tips": ["Dress modestly and keep quiet during prayer services; enjoy panoramic Laitumkhrah ridge views from the courtyard."],
        "tags": ["cathedral", "architecture", "shillong", "spiritual"],
        "duration": 1,
        "nearby": ["Ward's Lake", "Shillong", "Shillong Golf Club"],
    },
    {
        "state": "Meghalaya", "name": "Shillong Golf Club", "district": "East Khasi Hills",
        "category": "Tourist Attraction", "sub_categories": ["Heritage Course", "Green Space", "Scenic Walk"],
        "lat": 25.5882, "lon": 91.8944,
        "video_ids": ["CSFg-_vgp_Y"],
        "description": "One of India's oldest and most scenic golf courses set amid rolling pine-dotted meadows just 2–3 km from Shillong's Police Bazaar.",
        "facts": ["Easy morning stop fitting cleanly inside a 4-hour quick Shillong city tour."],
        "tips": ["Visit in the early morning when lawns are quiet and sun breaks through the clouds."],
        "tags": ["scenic", "shillong", "quiet", "morning-walk"],
        "duration": 1.5,
        "nearby": ["Shillong", "Umiam Lake (Barapani)", "Laitlum Grand Canyon"],
    },
    {
        "state": "Meghalaya", "name": "Laitlum Grand Canyon", "district": "East Khasi Hills",
        "category": "Natural Landmark", "sub_categories": ["Canyon Viewpoint", "Cloud Valley"],
        "lat": 25.4480, "lon": 91.9082,
        "video_ids": ["nVsMBT4j7Zc"],
        "description": "Dramatic cliff-edge amphitheater ~30 km from Shillong overlooking steep terraced green gorges where swirling clouds often fill the valley floor.",
        "facts": ["Located roughly 30 km from Shillong; sunset arrives early around 5:30 PM."],
        "tips": ["Visit in the early morning for magical cloud cover and fewer crowds.", "Leave with ample daylight if pairing Laitlum with Krang Suri Falls (~3 hour drive onward)."],
        "tags": ["canyon", "clouds", "viewpoint", "shillong", "photography"],
        "duration": 2,
        "nearby": ["Shillong", "Krang Suri Falls", "Kongthong (Whistling Village)"],
    },
    {
        "state": "Meghalaya", "name": "Krang Suri Falls", "district": "West Jaintia Hills",
        "category": "Natural Landmark", "sub_categories": ["Waterfall", "Turquoise Pool"],
        "lat": 25.2747, "lon": 92.1920,
        "video_ids": ["nVsMBT4j7Zc"],
        "description": "Famed turquoise-blue waterfall in the Jaintia Hills near Jowai, prized for glowing mineral-clear pools and peaceful hillside viewpoints.",
        "facts": ["Paired with Laitlum Grand Canyon on Day 1 of Hopping Bug's Meghalaya series (~3 hr drive between them)."],
        "tips": ["Depart Laitlum early enough to reach Krang Suri before 5:00–5:30 PM dusk.", "Carry swimwear and dry clothes for the pool."],
        "tags": ["waterfall", "turquoise", "swimming", "meghalaya"],
        "duration": 3,
        "nearby": ["Phe Phe Falls", "Dawki (Umngot River)", "Laitlum Grand Canyon"],
    },
    {
        "state": "Meghalaya", "name": "Cherrapunji (Sohra)", "district": "East Khasi Hills",
        "category": "Hill Station", "sub_categories": ["Waterfalls", "Plateau", "Clouds"],
        "lat": 25.2702, "lon": 91.7323,
        "video_ids": ["EqScqYj1OEs"],
        "description": "Cloud-drenched cliff plateau (~60 km from Shillong) celebrated as one of the wettest places on Earth, boasting roaring waterfalls like Nohkalikai and Seven Sisters.",
        "facts": ["Dense clouds frequently shroud waterfalls—patience or early-morning windows improve visibility."],
        "tips": ["Pack waterproof covers for electronics and start waterfall hopping early in the morning."],
        "tags": ["waterfalls", "clouds", "sohra", "meghalaya"],
        "duration": 8,
        "nearby": ["Double Decker Living Root Bridge", "Kongthong (Whistling Village)", "Mawlynnong"],
    },
    {
        "state": "Meghalaya", "name": "Double Decker Living Root Bridge", "district": "East Khasi Hills",
        "category": "Natural Landmark", "sub_categories": ["Living Root Bridge", "Trekking", "Iconic"],
        "lat": 25.2512, "lon": 91.6710,
        "video_ids": ["URvCJqwBUag", "R-YuZ7uFgKE"],
        "description": "Ingenious two-story bio-engineered bridge in Nongriat woven from living rubber-tree roots by generations of Khasi villagers.",
        "facts": ["Most travelers take ~2 hours to hike down (or ~1 hour at a brisk pace) along steep stone staircases from Tyrna."],
        "tips": ["Start early, wear non-slip shoes, and carry minimal baggage—the return climb up 3,000+ steps is demanding."],
        "tags": ["root-bridge", "trekking", "nongriat", "meghalaya"],
        "duration": 6,
        "nearby": ["Cherrapunji (Sohra)", "Mawlynnong", "Kongthong (Whistling Village)"],
    },
    {
        "state": "Meghalaya", "name": "Dawki (Umngot River)", "district": "West Jaintia Hills",
        "category": "Natural Landmark", "sub_categories": ["Crystal-Clear River", "Boating", "Border Town"],
        "lat": 25.1846, "lon": 92.0209,
        "video_ids": ["Kquk-S7u0Rw", "YSOK8wjqn7c"],
        "description": "India–Bangladesh border river celebrated for its startlingly transparent emerald waters where wooden boats appear suspended in mid-air.",
        "facts": ["Paired easily with nearby Phe Phe Falls (~1.5 hour drive between them)."],
        "tips": ["Visit in crisp dry months (October–March) for glassy transparent water—monsoon turns the river silty.", "Confirm boat rates clearly before starting."],
        "tags": ["river", "boating", "clear-water", "photography", "meghalaya"],
        "duration": 2.5,
        "nearby": ["Phe Phe Falls", "Mawlynnong", "Krang Suri Falls"],
    },
    {
        "state": "Meghalaya", "name": "Phe Phe Falls", "district": "West Jaintia Hills",
        "category": "Natural Landmark", "sub_categories": ["Two-Tier Waterfall", "Offbeat", "Swimming"],
        "lat": 25.3372, "lon": 92.1892,
        "video_ids": ["YSOK8wjqn7c"],
        "description": "Clean, secluded two-tiered turquoise waterfall in the Jaintia Hills roughly 1.5 hours from Dawki, surrounded by lush forest slopes and crisp cold pools.",
        "facts": ["Highlighted for remarkably clean water—less crowded than Krang Suri Falls."],
        "tips": ["Leave time for the uphill walk back from the waterfall basin and the ~1.5 hr drive onward to Dawki before sunset."],
        "tags": ["waterfall", "offbeat", "clean-water", "jaintia-hills"],
        "duration": 3,
        "nearby": ["Krang Suri Falls", "Dawki (Umngot River)", "Laitlum Grand Canyon"],
    },
    {
        "state": "Meghalaya", "name": "Kongthong (Whistling Village)", "district": "East Khasi Hills",
        "category": "Offbeat Destination", "sub_categories": ["Cultural Village", "UNESCO-nominated", "Whistling Language"],
        "lat": 25.2498, "lon": 91.8442,
        "video_ids": ["OP3_GFGhlXY"],
        "description": "Cliffside Khasi village of ~750 residents where every villager is given a unique musical whistling tune (jingrwai iawbei) composed by their mother as their lifelong name.",
        "facts": ["Around 750 residents each hold their own distinct whistling melody; local crops include pineapple, jackfruit, orange, and black pepper."],
        "tips": ["Engage respectfully with villagers and stay in community homestays to support local culture.", "Roads into the cliff village are scenic but winding—start early."],
        "tags": ["offbeat", "whistling-village", "culture", "unique", "meghalaya"],
        "duration": 4,
        "nearby": ["Cherrapunji (Sohra)", "Mawlynnong", "Laitlum Grand Canyon"],
    },
    {
        "state": "Meghalaya", "name": "Mawlynnong", "district": "East Khasi Hills",
        "category": "Offbeat Destination", "sub_categories": ["Cleanest Village", "Living Root Bridge", "Eco Tourism"],
        "lat": 25.2022, "lon": 91.9163,
        "video_ids": ["FM4U7fhDTUI"],
        "description": "Idyllic Khasi hill village hailed by Discover Magazine (2003) as Asia's cleanest village, sustained by weekly Saturday community cleaning drives involving kids and elders.",
        "facts": ["Every Saturday morning, village youth and elders sweep pathways together to keep the community spotless."],
        "tips": ["Avoid littering, use woven bamboo bins, and walk to nearby Riwai living root bridge.", "Pair with Dawki and Phe Phe Falls for a full southern Meghalaya loop."],
        "tags": ["cleanest-village", "eco-tourism", "root-bridge", "meghalaya"],
        "duration": 2.5,
        "nearby": ["Dawki (Umngot River)", "Kongthong (Whistling Village)", "Double Decker Living Root Bridge"],
    },
    {
        "state": "Meghalaya", "name": "Mawryngkhang Bamboo Bridge Trek", "district": "East Khasi Hills",
        "category": "Adventure & Trekking", "sub_categories": ["Bamboo Cliff Trek", "Thrill", "Offbeat"],
        "lat": 25.3315, "lon": 91.9648,
        "video_ids": ["AG1V512EK-4"],
        "description": "Adrenaline-pumping cliffside trekking trail in Wahkhen village suspended along handcrafted bamboo walkways bolted over dramatic river gorges and ridges.",
        "facts": ["Trailhead sits roughly a 2.5-hour scenic drive from Cherrapunji; widely nicknamed Meghalaya's scariest trek."],
        "tips": ["Not recommended for severe vertigo or knee issues—steep exposed climbs require moderate-to-high fitness.", "Go on dry sunny days with high-grip footwear; bamboo gets slick in rain."],
        "tags": ["bamboo-trek", "thrill", "offbeat", "adventure", "meghalaya"],
        "duration": 4,
        "nearby": ["Laitlum Grand Canyon", "Kongthong (Whistling Village)", "Cherrapunji (Sohra)"],
    },

    # ==================== NAGALAND ====================
    {
        "state": "Nagaland", "name": "Hornbill Festival (Kisama Heritage Village)", "district": "Kohima",
        "category": "Cultural & Heritage", "sub_categories": ["Annual Festival", "Tribal Heritage", "Cultural"],
        "lat": 25.6056, "lon": 94.1157,
        "video_ids": ["U2L_AO5fcGY", "LJjbitsSUsE"],
        "description": "Nagaland's iconic 'Festival of Festivals' held every December at Kisama Heritage Village near Kohima celebrating the dances, crafts, cuisine, and unity bonfires of all Naga tribes.",
        "facts": ["Featured traditional Unity Dance and towering 20-foot bonfire in Hopping Bug's 2018 edition."],
        "tips": ["Book accommodation in Kohima months in advance for the December 1–10 festival dates.", "Carry valid Inner Line Permit (ILP) before entering Nagaland."],
        "tags": ["festival", "hornbill", "tribal-culture", "nagaland"],
        "months": ["December"],
        "duration": 8,
        "nearby": ["Jakhama", "Khonoma Village", "Dzuleke"],
    },
    {
        "state": "Nagaland", "name": "Jakhama", "district": "Kohima",
        "category": "Offbeat Destination", "sub_categories": ["Hill Village", "Dzukou Gateway"],
        "lat": 25.6003, "lon": 94.1292,
        "video_ids": ["4HCH-mtxCdM"],
        "description": "Scenic Angami Naga hillside town south of Kohima serving as a primary gateway toward both Dzukou Valley treks and the winding forested road to Dzuleke.",
        "facts": ["Starting point for Hopping Bug's Nagaland Episode 1 road journey to Dzuleke."],
        "tips": ["Check drone/camera rules locally and respect village community guidelines."],
        "tags": ["offbeat", "village", "nagaland", "northeast"],
        "nearby": ["Dzuleke", "Khonoma Village", "Hornbill Festival (Kisama Heritage Village)"],
    },
    {
        "state": "Nagaland", "name": "Dzuleke", "district": "Kohima",
        "category": "Offbeat Destination", "sub_categories": ["Eco Village", "Pine Valley", "Homestay"],
        "lat": 25.6197, "lon": 93.9612,
        "video_ids": ["4HCH-mtxCdM", "6tg61GZBZUg"],
        "description": "Serene, unspoiled Angami eco-village nestled deep inside misty pine valleys west of Kohima, prized for crisp silence, mountain streams, and warm family homestays.",
        "facts": ["Often paired with Khonoma Village in an offbeat Nagaland cultural circuit."],
        "tips": ["Carry cash and download offline maps—mobile connectivity is patchy in the valley.", "Stay in a community homestay to enjoy authentic Naga home-cooked meals."],
        "tags": ["offbeat", "eco-village", "nagaland", "quiet"],
        "duration": 8,
        "nearby": ["Khonoma Village", "Jakhama", "Hornbill Festival (Kisama Heritage Village)"],
    },
    {
        "state": "Nagaland", "name": "Khonoma Village", "district": "Kohima",
        "category": "Cultural & Heritage", "sub_categories": ["Asia's First Green Village", "Eco Tourism", "Angami Heritage"],
        "lat": 25.6540, "lon": 94.0273,
        "video_ids": ["6tg61GZBZUg", "gF11Thj7nJw"],
        "description": "Historic 700-year-old Angami village famed as Asia's first officially declared 'Green Village', where villagers voluntarily banned hunting and logging to protect biodiversity.",
        "facts": ["Features terraced paddy fields, stone morungs (youth dormitories), and community-led wildlife conservation."],
        "tips": ["Hire a local village guide to learn about Khonoma's historic resistance and conservation rules.", "Support local weavers and homestay hosts."],
        "tags": ["green-village", "eco-tourism", "history", "nagaland"],
        "duration": 6,
        "nearby": ["Dzuleke", "Jakhama", "Hornbill Festival (Kisama Heritage Village)"],
    },

    # ==================== PUDUCHERRY ====================
    {
        "state": "Puducherry", "name": "Puducherry (Pondicherry)", "district": "Puducherry",
        "category": "Beach & Coast", "sub_categories": ["French Quarter", "Coastal Town", "Cafes"],
        "lat": 11.9416, "lon": 79.8083,
        "video_ids": ["mzYq4dWJQXg", "R4ZQhWgcf8Y"],
        "description": "Charming coastal Union Territory blending pastel French Quarter lanes, seaside promenades, cafés, and easy highway access south toward Madurai (~250+ km).",
        "facts": ["Starting point of the Pondicherry-to-Madurai leg in Hopping Bug's South India Royal Enfield tour."],
        "tips": ["Start before 9:00 AM if driving onward to Madurai to avoid daytime Tamil Nadu heat."],
        "tags": ["coastal", "french-quarter", "cafes", "roadtrip"],
        "duration": 10,
        "nearby": ["Madurai", "Hogenakkal Falls", "Kodaikanal"],
    },

    # ==================== RAJASTHAN ====================
    {
        "state": "Rajasthan", "name": "Jaisalmer", "district": "Jaisalmer",
        "category": "Historical Monument", "sub_categories": ["Living Fort", "Desert City", "Architecture"],
        "lat": 26.9157, "lon": 70.9083,
        "video_ids": ["sojZoPlQ64s"],
        "description": "Golden sandstone desert city rising out of the Thar Desert, celebrated for its UNESCO living fort, carved havelis, Gadisar Lake, Kuldhara ruins, and Sam Sand Dunes.",
        "facts": ["Featured in Hopping Bug's comprehensive Golden City guide covering Kuldhara Village, Gadisar Lake, and Sam Sand Dunes."],
        "tips": ["Explore Jaisalmer Fort alleys and havelis on foot in the morning; head to Sam Sand Dunes late afternoon for sunset.", "Check desert camp prices and reviews carefully before booking."],
        "tags": ["desert", "golden-city", "fort", "unesco", "rajasthan"],
        "duration": 16,
        "nearby": ["Kuldhara Village", "Gadisar Lake", "Sam Sand Dunes"],
    },
    {
        "state": "Rajasthan", "name": "Kuldhara Village", "district": "Jaisalmer",
        "category": "Historical Monument", "sub_categories": ["Abandoned Village", "Folklore", "Heritage"],
        "lat": 26.8669, "lon": 70.7859,
        "video_ids": ["sojZoPlQ64s"],
        "description": "Eerie abandoned Paliwal Brahmin stone village ~18 km west of Jaisalmer shrouded in legend—part of an 84-village network deserted overnight during Diwan Salim Singh's reign.",
        "facts": ["Highlighted in Hopping Bug's Jaisalmer guide citing the 84 abandoned Paliwal villages and Salim Singh folklore."],
        "tips": ["Visit early morning or late afternoon en route to Sam Sand Dunes to escape harsh desert midday sun."],
        "tags": ["abandoned", "heritage", "folklore", "jaisalmer", "offbeat"],
        "duration": 1.5,
        "nearby": ["Sam Sand Dunes", "Jaisalmer", "Gadisar Lake"],
    },
    {
        "state": "Rajasthan", "name": "Gadisar Lake", "district": "Jaisalmer",
        "category": "Natural Landmark", "sub_categories": ["Desert Reservoir", "Boating", "Chhatris"],
        "lat": 26.9068, "lon": 70.9225,
        "video_ids": ["sojZoPlQ64s"],
        "description": "Historic carved-sandstone rainwater reservoir on the edge of Jaisalmer framed by golden shrines and chhatris—formerly the city's sole drinking-water source until 1974.",
        "facts": ["Served as Jaisalmer's drinking-water lifeline until 1974; now a popular sunrise and boating spot."],
        "tips": ["Arrive at sunrise for glassy golden reflections across the sandstone pavilions; avoid drinking lake water."],
        "tags": ["lake", "boating", "sunrise", "jaisalmer", "heritage"],
        "duration": 1.5,
        "nearby": ["Jaisalmer", "Kuldhara Village", "Sam Sand Dunes"],
    },
    {
        "state": "Rajasthan", "name": "Sam Sand Dunes", "district": "Jaisalmer",
        "category": "Natural Landmark", "sub_categories": ["Sand Dunes", "Desert Camping", "Sunset"],
        "lat": 26.8287, "lon": 70.5112,
        "video_ids": ["sojZoPlQ64s"],
        "description": "Sweeping golden rolling dunes of the Thar Desert ~40 km west of Jaisalmer renowned for sunset camel/jeep safaris, folk music evenings, and desert camps.",
        "facts": ["Overnight desert camp stay featured in Hopping Bug's Jaisalmer travel guide."],
        "tips": ["Compare camp inclusions (meals, folk show, jeep safari) up front and dress in warm layers for chilly desert nights."],
        "tags": ["dunes", "desert-camp", "sunset", "jaisalmer"],
        "duration": 8,
        "nearby": ["Kuldhara Village", "Jaisalmer", "Gadisar Lake"],
    },
    {
        "state": "Rajasthan", "name": "Jaipur", "district": "Jaipur",
        "category": "Historical Monument", "sub_categories": ["Pink City", "UNESCO World Heritage Site", "Palaces & Forts"],
        "lat": 26.9124, "lon": 75.7873,
        "video_ids": ["qg_CKsC-YVc"],
        "description": "Vibrant capital of Rajasthan—the Pink City—celebrated for Amber Fort, Hawa Mahal, City Palace, Jal Mahal, and colorful bazaars.",
        "facts": ["Showcased in Hopping Bug's cinematic Pink City film featuring epic hilltop and heritage vistas."],
        "tips": ["Use the Rajasthan Tourism composite ticket if visiting Amber Fort, Hawa Mahal, Jantar Mantar, and Nahargarh within two days."],
        "tags": ["pink-city", "heritage", "forts", "photography", "rajasthan"],
        "duration": 16,
        "nearby": ["Amber Fort (Amer Fort)", "Jaisalmer", "Jal Mahal"],
    },

    # ==================== SIKKIM ====================
    {
        "state": "Sikkim", "name": "Gangtok", "district": "Gangtok",
        "category": "Hill Station", "sub_categories": ["Capital City", "Monasteries", "Permit Hub"],
        "lat": 27.3389, "lon": 88.6065,
        "video_ids": ["g2l5vZAWM0k", "Wfj9-sMNXrQ"],
        "description": "Cosmopolitan hill capital of Sikkim perched above misty valleys with vibrant MG Marg, Buddhist monasteries, cable cars, and permit offices for North & East Sikkim.",
        "facts": ["Primary base for arranging Protected Area Permits to Lachen, Gurudongmar Lake, Lachung, and Yumthang.", "Local small-car full-day sightseeing quoted at ~₹1,800 (or ~₹3,000 including Rumtek Monastery, negotiated to ₹2,500)."],
        "tips": ["Negotiate full-day local cab rates upfront (~₹1,800–₹2,500 depending on Rumtek inclusion).", "Submit passport-size photos and valid ID proofs a day prior via your registered tour operator to secure North Sikkim permits."],
        "tags": ["capital", "sikkim", "hill-station", "permits"],
        "duration": 12,
        "nearby": ["Hanuman Tok", "Enchey Monastery", "Rumtek Monastery"],
    },
    {
        "state": "Sikkim", "name": "Hanuman Tok", "district": "Gangtok",
        "category": "Religious & Spiritual Site", "sub_categories": ["Hilltop Temple", "Kanchenjunga Viewpoint"],
        "lat": 27.3627, "lon": 88.6285,
        "video_ids": ["g2l5vZAWM0k"],
        "description": "Serene hilltop temple maintained by the Indian Army overlooking Gangtok (~2,200 m), prized for sweeping unobstructed morning views of Mount Kanchenjunga.",
        "facts": ["Visited as a flagship Gangtok local sightseeing stop in Hopping Bug's Sikkim Ep 1."],
        "tips": ["Visit early morning for the sharpest Kanchenjunga visibility before valley clouds move in."],
        "tags": ["temple", "viewpoint", "kanchenjunga", "gangtok"],
        "duration": 1.5,
        "nearby": ["Enchey Monastery", "Gangtok", "Rumtek Monastery"],
    },
    {
        "state": "Sikkim", "name": "Enchey Monastery", "district": "Gangtok",
        "category": "Religious & Spiritual Site", "sub_categories": ["Historic Monastery", "Tibetan Buddhism"],
        "lat": 27.3358, "lon": 88.6192,
        "video_ids": ["g2l5vZAWM0k"],
        "description": "200-year-old Nyingma Tibetan Buddhist monastery nestled atop a quiet ridge above Gangtok, formerly the royal family's sacred prayer seat.",
        "facts": ["Approximately 200 years old and closely associated with Sikkim's former royal lineage."],
        "tips": ["Respect silence inside prayer halls and pair cleanly with Hanuman Tok on a morning Gangtok cab loop."],
        "tags": ["monastery", "heritage", "gangtok", "buddhism"],
        "duration": 1,
        "nearby": ["Hanuman Tok", "Gangtok", "Rumtek Monastery"],
    },
    {
        "state": "Sikkim", "name": "Rumtek Monastery", "district": "Gangtok",
        "category": "Religious & Spiritual Site", "sub_categories": ["Major Monastery", "Tibetan Buddhism", "Architecture"],
        "lat": 27.2886, "lon": 88.5615,
        "video_ids": ["g2l5vZAWM0k"],
        "description": "One of Sikkim's largest and most important Kagyu Buddhist monasteries across the valley from Gangtok (~24 km), famed for golden stupas and ornate Tibetan architecture.",
        "facts": ["Adding Rumtek Monastery to a full-day Gangtok small-cab loop raises quoted price from ~₹1,800 to ~₹3,000 (negotiable near ₹2,500)."],
        "tips": ["Carry photo ID for security gate entry and allow ~3–4 hours round-trip from central Gangtok."],
        "tags": ["monastery", "sikkim", "architecture", "spiritual"],
        "duration": 2.5,
        "nearby": ["Gangtok", "Enchey Monastery", "Hanuman Tok"],
    },
    {
        "state": "Sikkim", "name": "Lachen", "district": "Mangan",
        "category": "Hill Station", "sub_categories": ["Alpine Village", "Gurudongmar Base"],
        "lat": 27.7161, "lon": 88.5571,
        "video_ids": ["dMdScZEdnak", "Wfj9-sMNXrQ"],
        "description": "Scenic mountain hamlet in North Sikkim perched at ~2,750 m, serving as the essential overnight acclimatization base before visiting Gurudongmar Lake.",
        "facts": ["Road journey from Gangtok winds past misty waterfalls and steep river gorges."],
        "tips": ["Sleep well and stay hydrated in Lachen before the pre-dawn climb to Gurudongmar Lake (~5,430 m)."],
        "tags": ["north-sikkim", "alpine", "roadtrip", "sikkim"],
        "months": ["March", "April", "May", "October", "November", "December"],
        "duration": 8,
        "nearby": ["Gurudongmar Lake", "Lachung", "Gangtok"],
    },
    {
        "state": "Sikkim", "name": "Gurudongmar Lake", "district": "Mangan",
        "category": "Natural Landmark", "sub_categories": ["Sacred Alpine Lake", "High Altitude"],
        "lat": 28.0258, "lon": 88.7097,
        "video_ids": ["F-OPY--bl3s", "dMdScZEdnak", "Wfj9-sMNXrQ"],
        "description": "One of India's highest sacred glacial lakes (~5,430 m / 17,800–18,000 ft) surrounded by towering snow peaks near the Tibetan plateau in North Sikkim.",
        "facts": ["Requires pre-dawn (~5:00 AM) departure from Lachen as daylight fades early around 4:30 PM.", "Accessing the lakeside involves roughly 80–90 stone steps down from the parking area."],
        "tips": ["On the 80–90 steps down to the lake, walk slowly and talk less to conserve oxygen; limit stay to 20–30 minutes.", "Protected Area Permit mandatory (Indian nationals only for upper Gurudongmar stretch)."],
        "tags": ["high-altitude", "lake", "sacred", "north-sikkim"],
        "months": ["April", "May", "June", "October", "November"],
        "duration": 3,
        "nearby": ["Lachen", "Yumthang Valley", "Zero Point (Yumesamdong)"],
    },
    {
        "state": "Sikkim", "name": "Lachung", "district": "Mangan",
        "category": "Hill Station", "sub_categories": ["Alpine Village", "River Valley"],
        "lat": 27.6891, "lon": 88.7430,
        "video_ids": ["COu00J665QY", "Wfj9-sMNXrQ"],
        "description": "Picturesque mountain village (~2,700 m) at the confluence of Lachen and Lachung rivers, serving as the cozy staging point for Yumthang Valley and Zero Point.",
        "facts": ["Starting hub for early-morning rides into Yumthang Valley and Zero Point; the entire town shuts down by ~8:00–8:30 PM."],
        "tips": ["Finish dinner early—shops and eateries across Lachung close by 8:00–8:30 PM.", "Allow ~5 hours for the drive from Yumthang/Lachung back down to Gangtok."],
        "tags": ["north-sikkim", "valley", "gateway", "sikkim"],
        "months": ["March", "April", "May", "October", "November", "December"],
        "duration": 8,
        "nearby": ["Yumthang Valley", "Zero Point (Yumesamdong)", "Lachen"],
    },
    {
        "state": "Sikkim", "name": "Yumthang Valley", "district": "Mangan",
        "category": "Natural Landmark", "sub_categories": ["Valley of Flowers", "Hot Springs", "Alpine"],
        "lat": 27.8267, "lon": 88.6958,
        "video_ids": ["COu00J665QY"],
        "description": "Stunning high-altitude meadow (~3,564 m) north of Lachung framed by soaring snow ridges, glacial streams, and vivid spring rhododendrons.",
        "facts": ["Paired directly with Zero Point (Yumesamdong) in North Sikkim Ep 3."],
        "tips": ["Start early from Lachung for clear skies and quieter valley walks; snow gear can be rented on the way in winter."],
        "tags": ["valley", "flowers", "snow", "north-sikkim"],
        "months": ["March", "April", "May", "October", "November"],
        "duration": 4,
        "nearby": ["Zero Point (Yumesamdong)", "Lachung", "Gurudongmar Lake"],
    },
    {
        "state": "Sikkim", "name": "Zero Point (Yumesamdong)", "district": "Mangan",
        "category": "Natural Landmark", "sub_categories": ["Snow Point", "High Altitude"],
        "lat": 27.8825, "lon": 88.6939,
        "video_ids": ["COu00J665QY"],
        "description": "Windswept end-of-road snow valley (~15,750 ft / 4,800 m) above Yumthang near the Tibetan border, ringed by jagged glacial peaks and dramatic ice landscapes.",
        "facts": ["Stated altitude of ~15,750 ft where thin oxygen is noticeable even on short walks.", "Leave by ~2:30–3:00 PM if driving straight back to Gangtok (~5 hours)."],
        "tips": ["Carry waterproof snow boots/gloves and limit stay time if feeling dizzy from altitude."],
        "tags": ["snow", "high-altitude", "zero-point", "north-sikkim"],
        "months": ["March", "April", "May", "October", "November"],
        "duration": 2,
        "nearby": ["Yumthang Valley", "Lachung", "Gurudongmar Lake"],
    },

    # ==================== TAMIL NADU ====================
    {
        "state": "Tamil Nadu", "name": "Madurai", "district": "Madurai",
        "category": "Religious & Spiritual Site", "sub_categories": ["Temple City", "Heritage", "Food Hub"],
        "lat": 9.9252, "lon": 78.1198,
        "video_ids": ["mzYq4dWJQXg", "_X67Lb9ewyE"],
        "description": "Ancient cultural heart of southern Tamil Nadu famed for Meenakshi Amman Temple's towering painted gopurams, bustling night markets, and flavorful street food.",
        "facts": ["Key junction between Pondicherry (~250+ km) and the uphill Western Ghats climb to Munnar (~150 km / ~5 hrs)."],
        "tips": ["Explore Meenakshi Temple early morning or evening; mobile phones are restricted inside.", "Try local Madurai Jigarthanda and traditional mess meals."],
        "tags": ["temple", "heritage", "food", "tamil-nadu"],
        "duration": 8,
        "nearby": ["Kodaikanal", "Munnar", "Puducherry (Pondicherry)"],
    },
    {
        "state": "Tamil Nadu", "name": "Kodaikanal", "district": "Dindigul",
        "category": "Hill Station", "sub_categories": ["Mist Lakes", "Pine Forests", "Viewpoints"],
        "lat": 10.2381, "lon": 77.4892,
        "video_ids": ["jHpHt6ZeU_s"],
        "description": "Classic Palani Hills retreat nicknamed the 'Princess of Hill Stations', renowned for star-shaped Kodai Lake, Upper Lake Viewpoint, Altaf's Cafe sunset spot, Pine Forest, and Pillar Rocks.",
        "facts": ["Entry ticket near central lake viewpoints: ₹20/person plus ₹30/camera; short ridge hikes take ~30–45 minutes.", "Altaf's Cafe is featured as a classic sunset spot above town."],
        "tips": ["Carry small cash for ₹20 entry and ₹30 camera tickets at regulated viewpoints.", "Walk slightly past the main Upper Lake Viewpoint for quieter views, or visit Altaf's Cafe at sunset."],
        "ticketing": {"indian_adult": 20, "indian_student": 20, "foreign_adult": 20, "foreign_student": 20, "composite_ticket_available": False},
        "tags": ["hill-station", "lake", "viewpoints", "tamil-nadu"],
        "duration": 12,
        "nearby": ["Pillar Rocks", "Pine Forest (Kodaikanal)", "Poondi Village"],
    },
    {
        "state": "Tamil Nadu", "name": "Pillar Rocks", "district": "Dindigul",
        "category": "Natural Landmark", "sub_categories": ["Rock Pillars", "Viewpoint", "Mist Valley"],
        "lat": 10.2072, "lon": 77.4694,
        "video_ids": ["jHpHt6ZeU_s"],
        "description": "Three towering vertical granite boulders rising dramatically ~400 ft above misty Kodaikanal valleys, wrapped in swirling fog and surrounding pine slopes.",
        "facts": ["Featured in Hopping Bug's Kodaikanal guide noting frequent mist/fog and heavy crowds."],
        "tips": ["Visit early morning or patiently wait for fog banks to clear for dramatic pillar silhouettes."],
        "tags": ["viewpoint", "granite", "fog", "kodaikanal"],
        "duration": 1.5,
        "nearby": ["Pine Forest (Kodaikanal)", "Kodaikanal", "Poondi Village"],
    },
    {
        "state": "Tamil Nadu", "name": "Pine Forest (Kodaikanal)", "district": "Dindigul",
        "category": "Natural Landmark", "sub_categories": ["Pine Woods", "Photography"],
        "lat": 10.2194, "lon": 77.4616,
        "video_ids": ["jHpHt6ZeU_s"],
        "description": "Dense towering plantation of soaring pine trees lining sloping hills on the road between Kodaikanal town and Pillar Rocks.",
        "facts": ["Lined with local snack/souvenir stalls outside and typically crowded on weekends."],
        "tips": ["Step slightly deeper past the entrance gate on weekdays for quiet, photogenic pine-trunk light."],
        "tags": ["forest", "pine", "photography", "kodaikanal"],
        "duration": 1.5,
        "nearby": ["Pillar Rocks", "Kodaikanal", "Poondi Village"],
    },
    {
        "state": "Tamil Nadu", "name": "Poondi Village", "district": "Dindigul",
        "category": "Offbeat Destination", "sub_categories": ["Mountain Village", "Terraced Farms", "Quiet"],
        "lat": 10.1818, "lon": 77.3389,
        "video_ids": ["vpbYfIRkA4I"],
        "description": "Peaceful agricultural mountain village deep in the upper Palani Hills (~30 km from Kodaikanal), offering sweeping terraced slopes and gateway access to Mannavanur and Kookal lakes.",
        "facts": ["Located roughly 30 km from Kodaikanal; paired with nearby Poombarai Village (~20 km from Kodaikanal), Mannavanur Lake, and Kookal Lake."],
        "tips": ["Carry cash and fuel up in Kodaikanal—village shops and fuel access are limited."],
        "tags": ["offbeat", "village", "kodaikanal", "quiet"],
        "duration": 6,
        "nearby": ["Poombarai Village", "Mannavanur Lake", "Kookal Lake"],
    },
    {
        "state": "Tamil Nadu", "name": "Poombarai Village", "district": "Dindigul",
        "category": "Offbeat Destination", "sub_categories": ["Terraced Village", "Palani Hills"],
        "lat": 10.2498, "lon": 77.4063,
        "video_ids": ["vpbYfIRkA4I"],
        "description": "Picturesque terraced farming village perched in the Palani Hills (~20 km from Kodaikanal), famed for panoramic stepped garlic farms and Kuzhanthai Velappar Temple.",
        "facts": ["Sits ~20 km from Kodaikanal along the scenic road linking town out to Poondi Village and Mannavanur Lake."],
        "tips": ["Stop at the highway ridge viewpoint overlooking the colorful stepped houses and terraced fields."],
        "tags": ["village", "terraced-farms", "offbeat", "kodaikanal"],
        "duration": 2,
        "nearby": ["Poondi Village", "Mannavanur Lake", "Kodaikanal"],
    },
    {
        "state": "Tamil Nadu", "name": "Mannavanur Lake", "district": "Dindigul",
        "category": "Natural Landmark", "sub_categories": ["Highland Lake", "Grasslands", "Offbeat"],
        "lat": 10.2145, "lon": 77.3452,
        "video_ids": ["vpbYfIRkA4I"],
        "description": "Serene highland lake nestled among rolling emerald meadows and pine groves near Poondi, ideal for peaceful walks and coracle/kayak rides.",
        "facts": ["Quiet alternative to bustling central Kodaikanal Lake."],
        "tips": ["Visit mid-morning for gentle sunlight across the meadows and cool breezes."],
        "tags": ["lake", "meadows", "offbeat", "kodaikanal"],
        "duration": 2.5,
        "nearby": ["Poondi Village", "Kookal Lake", "Kodaikanal"],
    },
    {
        "state": "Tamil Nadu", "name": "Kookal Lake", "district": "Dindigul",
        "category": "Natural Landmark", "sub_categories": ["Forest Lake", "Offbeat", "Birdwatching"],
        "lat": 10.2735, "lon": 77.3586,
        "video_ids": ["vpbYfIRkA4I"],
        "description": "Tranquil hidden lake cradled amidst shola forests and eucalyptus groves near Kookal village beyond Kodaikanal.",
        "facts": ["Paired with Poondi Village and Mannavanur Lake on a scenic offbeat circuit."],
        "tips": ["Keep noise low and leave no plastic—surrounding forests host rich birdlife and bison."],
        "tags": ["lake", "offbeat", "forest", "kodaikanal"],
        "duration": 2,
        "nearby": ["Mannavanur Lake", "Poondi Village", "Kodaikanal"],
    },
    {
        "state": "Tamil Nadu", "name": "Hogenakkal Falls", "district": "Dharmapuri",
        "category": "Natural Landmark", "sub_categories": ["Waterfall", "Coracle Ride", "Kaveri Gorge"],
        "lat": 12.1180, "lon": 77.7770,
        "video_ids": ["4dyVu8-BtoE"],
        "description": "Dramatic Kaveri River cascade splitting over rugged carbonatite rocks on the Tamil Nadu–Karnataka border, famed for circular bamboo coracle boat rides.",
        "facts": ["Popular weekend roadtrip from Bengaluru featured in Hopping Bug's day-trip vlog."],
        "tips": ["Post-monsoon (October–February) offers safer water levels for coracle rides than peak flood surges.", "Confirm coracle boat fees at the official government counter."],
        "tags": ["waterfall", "coracle", "bangalore-weekend", "tamil-nadu"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "duration": 4,
        "nearby": ["Shivanasamudra Falls", "Mysuru (Mysore)", "Puducherry (Pondicherry)"],
    },

    # ==================== WEST BENGAL ====================
    {
        "state": "West Bengal", "name": "Darjeeling", "district": "Darjeeling",
        "category": "Hill Station", "sub_categories": ["UNESCO Toy Train", "Tea Gardens", "Kanchenjunga Views"],
        "lat": 27.0410, "lon": 88.2663,
        "video_ids": ["aAKTmorgCYY"],
        "description": "Queen of the Hills celebrated for its heritage Himalayan Toy Train, aromatic tea estates, misty viewpoints, and easy day-trip excursions to Mirik and Pine Forest.",
        "facts": ["Featured in Hopping Bug's 2-day itinerary pairing Darjeeling town with Mirik when local attractions close on holidays."],
        "tips": ["Book Darjeeling Himalayan Railway Joy Ride tickets online well in advance.", "Check weekly closure days for local sightseeing spots and keep Mirik as a flexible backup day trip."],
        "tags": ["toy-train", "tea-gardens", "hill-station", "darjeeling"],
        "duration": 16,
        "nearby": ["Mirik", "Gangtok", "Kalimpong"],
    },
    {
        "state": "West Bengal", "name": "Mirik", "district": "Darjeeling",
        "category": "Hill Station", "sub_categories": ["Lake Town", "Pine Forest Viewpoint", "Tea Estates"],
        "lat": 26.8886, "lon": 88.1846,
        "video_ids": ["aAKTmorgCYY"],
        "description": "Serene hill town west of Darjeeling featuring Sumendu Lake, aromatic orange orchards, rolling tea estates, and the viral Pine Forest viewpoint along the scenic highway.",
        "facts": ["Visited on Day 1 of Hopping Bug's 2-day Darjeeling trip via the popular Pine Forest stopover."],
        "tips": ["Stop at the scenic Pine Forest viewpoint on the drive between Darjeeling and Mirik for crisp morning photos.", "Dress warmly—temperatures drop sharply even in sunny mountain mornings."],
        "tags": ["lake", "pine-forest", "hill-station", "darjeeling", "offbeat"],
        "duration": 6,
        "nearby": ["Darjeeling", "Gangtok", "Kurseong"],
    },
]


def load_hb_meta() -> dict[str, dict[str, str]]:
    by_vid: dict[str, dict[str, str]] = defaultdict(dict)
    meta: dict[str, tuple[str, str]] = {}
    for f in sorted(os.listdir(HB_DIR)):
        if not f.endswith(".vtt"):
            continue
        m = re.match(r"^(\d{8})_([A-Za-z0-9_-]{11})_(.*)\.([a-zA-Z-]+)\.vtt$", f)
        if not m:
            continue
        dt, vid, title, lang = m.groups()
        by_vid[vid][lang] = str(HB_DIR / f)
        meta[vid] = (dt, title)
    out: dict[str, dict[str, str]] = {}
    for vid, langs in by_vid.items():
        dt, title = meta[vid]
        best_lang = next((l for l in ("en-en", "en-orig", "en", "hi-orig", "hi") if l in langs), "")
        out[vid] = {"date": dt, "title": title, "lang": best_lang}
    return out


def build() -> None:
    print("1/4 Scanning all VTT files in hoppingbug_transcripts copy...")
    hb_meta = load_hb_meta()
    print(f"  Found {len(hb_meta)} unique video IDs across {len(list(HB_DIR.glob('*.vtt')))} VTT files")

    print("2/4 Loading enrichment lookup from india_places_unified.json...")
    unified_data = json.loads(UNIFIED_FILE.read_text(encoding="utf-8"))
    unified_idx: dict[str, dict[str, Any]] = {}
    for rec in unified_data:
        k = f"{norm_state(rec['state']).lower()}::{norm_name(rec['name'])}"
        if k not in unified_idx:
            unified_idx[k] = rec
    print(f"  Indexed {len(unified_idx)} unified records")

    print("3/4 Deduplicating, enriching, and organizing Hopping Bug places state-wise...")
    state_buckets: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_keys: set[str] = set()
    seq_counters: dict[tuple[str, str], int] = defaultdict(int)
    matched_unified = 0
    dups_removed = 0

    for entry in sorted(HB_PLACES, key=lambda x: (x["state"], x["district"], x["name"])):
        st = norm_state(entry["state"])
        nm = entry["name"].strip()
        dk = f"{st.lower()}::{norm_name(nm)}"
        if dk in seen_keys:
            dups_removed += 1
            continue
        seen_keys.add(dk)

        meta = STATE_META.get(st, DEFAULT_META)
        st_code = STATE_CODES.get(st, "IN")
        district = entry["district"].strip()
        d_code = district_code(district)
        seq_counters[(st_code, d_code)] += 1
        rec_id = f"IND_{st_code}_{d_code}_{seq_counters[(st_code, d_code)]:03d}"

        urec = unified_idx.get(dk)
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

        src_notes = []
        for vid in entry.get("video_ids", []):
            if vid in hb_meta:
                dt = hb_meta[vid]["date"]
                src_notes.append(f"{vid} ({dt[:4]}-{dt[4:6]}-{dt[6:8]})")

        facts = list(entry.get("facts", []))
        if urec:
            for uf in urec.get("facts", []):
                if uf.lower() not in {x.lower() for x in facts} and len(facts) < 5:
                    if not re.search(r"(known as a |listed in geographic|included because mapped)", uf, re.I):
                        facts.append(uf)
        if src_notes:
            facts.append(f"Featured in hoppingbug_transcripts copy vlog(s): {', '.join(src_notes)}.")
        permit_note = meta.get("permit_note")
        if permit_note and not any("permit" in f.lower() for f in facts):
            facts.append(permit_note)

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
        if entry.get("ticketing"):
            tk = entry["ticketing"]
            ia = tk.get("indian_adult", ia)
            ist = tk.get("indian_student", ist)
            fa = tk.get("foreign_adult", fa)
            fst = tk.get("foreign_student", fst)
            comp = tk.get("composite_ticket_available", comp)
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
                "scam_alerts": entry.get("scam_alerts") or defs["scam_alerts"],
            },
            "nearby_attractions": nearby[:3],
        }
        state_buckets[st].append(rec)

    ordered = {st: state_buckets[st] for st in sorted(state_buckets.keys())}
    print(f"4/4 Writing state-wise JSON to {OUTPUT_FILE}...")
    with OUTPUT_FILE.open("w", encoding="utf-8") as fh:
        json.dump(ordered, fh, ensure_ascii=False, indent=2)

    total = sum(len(v) for v in ordered.values())
    print(f"\nDONE! File size: {OUTPUT_FILE.stat().st_size / 1024:.1f} KB")
    print(f"Total unique places: {total} | States/UTs: {len(ordered)}")
    print(f"Matched against india_places_unified.json: {matched_unified}/{total}")
    print(f"Duplicates removed: {dups_removed}")
    print("\nState-wise breakdown:")
    for st, lst in ordered.items():
        print(f"  {st}: {len(lst)}")


if __name__ == "__main__":
    build()
