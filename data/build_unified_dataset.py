#!/usr/bin/env python3
"""
Unified Indian Tourism Dataset Builder & Deep Enrichment Engine.

Converts and merges ALL data sources under /Users/shourya/Desktop/AI_Travel_agent/data:
  1. Indian-places/data/places/*.json (35 valid state/UT files; gracefully notes corrupted assam.json)
  2. Indian-places/OFFBEAT/dataset/india_tourism_dataset.json (100 curated major destinations)
  3. Indian-places/OFFBEAT/dataset/hidden_places_states.json (46 offbeat state destinations)
  4. Indian-places/OFFBEAT/dataset/hidden_places_territories.json (7 offbeat UT destinations)
  5. Indian-places/TravelMateNE/generate_datasets.py (8 NE states, 53 destinations, 22 hidden gems,
     32 authentic NE food items, 27 festivals, airport/permit transport data, budget benchmarks)

Output:
  /Users/shourya/Desktop/AI_Travel_agent/data/india_places_unified.json
"""

from __future__ import annotations

import glob
import json
import math
import os
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path("/Users/shourya/Desktop/AI_Travel_agent/data")
PLACES_DIR = ROOT / "Indian-places" / "data" / "places"
OFFBEAT_DIR = ROOT / "Indian-places" / "OFFBEAT" / "dataset"
TRAVELMATE_PY = ROOT / "Indian-places" / "TravelMateNE" / "generate_datasets.py"
OUTPUT_FILE = ROOT / "india_places_unified.json"

LAST_UPDATED = "2026-12"

# ---------------------------------------------------------------------------
# State codes (2-letter ISO/RTO-style for IND_<ST>_<DST>_<NNN> IDs)
# ---------------------------------------------------------------------------
STATE_CODES: dict[str, str] = {
    "Andaman and Nicobar Islands": "AN",
    "Andhra Pradesh": "AP",
    "Arunachal Pradesh": "AR",
    "Assam": "AS",
    "Bihar": "BR",
    "Chandigarh": "CH",
    "Chhattisgarh": "CG",
    "Dadra and Nagar Haveli and Daman and Diu": "DN",
    "Delhi": "DL",
    "Goa": "GA",
    "Gujarat": "GJ",
    "Haryana": "HR",
    "Himachal Pradesh": "HP",
    "Jammu and Kashmir": "JK",
    "Jharkhand": "JH",
    "Karnataka": "KA",
    "Kerala": "KL",
    "Ladakh": "LA",
    "Lakshadweep": "LD",
    "Madhya Pradesh": "MP",
    "Maharashtra": "MH",
    "Manipur": "MN",
    "Meghalaya": "ML",
    "Mizoram": "MZ",
    "Nagaland": "NL",
    "Odisha": "OD",
    "Puducherry": "PY",
    "Punjab": "PB",
    "Rajasthan": "RJ",
    "Sikkim": "SK",
    "Tamil Nadu": "TN",
    "Telangana": "TS",
    "Tripura": "TR",
    "Uttar Pradesh": "UP",
    "Uttarakhand": "UK",
    "West Bengal": "WB",
}

STATE_ALIASES: dict[str, str] = {
    "andaman and nicobar": "Andaman and Nicobar Islands",
    "andaman & nicobar": "Andaman and Nicobar Islands",
    "andaman & nicobar islands": "Andaman and Nicobar Islands",
    "daman & diu": "Dadra and Nagar Haveli and Daman and Diu",
    "daman and diu": "Dadra and Nagar Haveli and Daman and Diu",
    "dadra and nagar haveli": "Dadra and Nagar Haveli and Daman and Diu",
    "dadra & nagar haveli and daman & diu": "Dadra and Nagar Haveli and Daman and Diu",
    "jammu & kashmir": "Jammu and Kashmir",
    "orissa": "Odisha",
    "pondicherry": "Puducherry",
    "uttaranchal": "Uttarakhand",
    "nct of delhi": "Delhi",
    "new delhi": "Delhi",
    "kerala & karnataka (bordering regions)": "Kerala",
    "madhya pradesh / chhattisgarh border": "Madhya Pradesh",
    "uttar pradesh, gujarat, others": "Uttar Pradesh",
}

# ---------------------------------------------------------------------------
# Curated reference database: Major Indian Airports (name, lat, lon)
# ---------------------------------------------------------------------------
AIRPORTS: list[tuple[str, float, float]] = [
    ("Veer Savarkar International Airport, Port Blair", 11.6412, 92.7297),
    ("Visakhapatnam International Airport", 17.7212, 83.2245),
    ("Vijayawada Airport", 16.5304, 80.7968),
    ("Tirupati Airport", 13.6325, 79.5433),
    ("Rajahmundry Airport", 17.1104, 81.8182),
    ("Kadapa Airport", 14.5100, 78.7728),
    ("Donyi Polo Airport, Itanagar", 26.9682, 93.6584),
    ("Tezpur Airport", 26.7091, 92.7847),
    ("Dibrugarh Airport", 27.4839, 95.0169),
    ("Jorhat Airport", 26.7315, 94.1755),
    ("Silchar Airport", 24.9129, 92.9787),
    ("Lokpriya Gopinath Bordoloi International Airport, Guwahati", 26.1061, 91.5859),
    ("Jay Prakash Narayan International Airport, Patna", 25.5913, 85.0880),
    ("Gaya Airport", 24.7443, 84.9512),
    ("Darbhanga Airport", 26.1912, 85.9154),
    ("Shaheed Bhagat Singh International Airport, Chandigarh", 30.6735, 76.7885),
    ("Swami Vivekananda Airport, Raipur", 21.1804, 81.7388),
    ("Jagdalpur Airport", 19.0736, 82.0372),
    ("Bilaspur Airport", 21.9884, 82.1110),
    ("Indira Gandhi International Airport, Delhi", 28.5562, 77.1000),
    ("Dabolim Airport, Goa", 15.3808, 73.8314),
    ("Manohar International Airport (Mopa), Goa", 15.7358, 73.8648),
    ("Sardar Vallabhbhai Patel International Airport, Ahmedabad", 23.0734, 72.6266),
    ("Surat Airport", 21.1141, 72.7418),
    ("Vadodara Airport", 22.3362, 73.2263),
    ("Rajkot International Airport", 22.3788, 70.9619),
    ("Bhuj Airport", 23.2878, 69.6702),
    ("Jamnagar Airport", 22.4655, 70.0126),
    ("Bhavnagar Airport", 21.7522, 72.1852),
    ("Porbandar Airport", 21.6487, 69.6572),
    ("Keshod Airport", 21.3171, 70.2704),
    ("Gaggal (Kangra) Airport", 32.1651, 76.2634),
    ("Kullu–Manali Airport (Bhuntar)", 31.8767, 77.1544),
    ("Shimla Airport", 31.0818, 77.0679),
    ("Srinagar International Airport", 33.9871, 74.7743),
    ("Jammu Airport", 32.6891, 74.8374),
    ("Kushok Bakula Rimpochee Airport, Leh", 34.1359, 77.5465),
    ("Birsa Munda Airport, Ranchi", 23.3143, 85.3217),
    ("Deoghar Airport", 24.4426, 86.7016),
    ("Kempegowda International Airport, Bengaluru", 13.1986, 77.7066),
    ("Mangaluru International Airport", 12.9613, 74.8901),
    ("Hubballi Airport", 15.3617, 75.0849),
    ("Belagavi Airport", 15.8593, 74.6183),
    ("Mysuru Airport", 12.2300, 76.6552),
    ("Kalaburagi Airport", 17.3095, 76.9685),
    ("Shivamogga Airport", 13.8602, 75.6050),
    ("Cochin International Airport", 10.1520, 76.4019),
    ("Thiruvananthapuram International Airport", 8.4821, 76.9201),
    ("Calicut International Airport, Kozhikode", 11.1368, 75.9553),
    ("Kannur International Airport", 11.9186, 75.5472),
    ("Agatti Airport, Lakshadweep", 10.8237, 72.1760),
    ("Devi Ahilyabai Holkar Airport, Indore", 22.7218, 75.8011),
    ("Raja Bhoj Airport, Bhopal", 23.2875, 77.3374),
    ("Jabalpur Airport", 23.1778, 80.0520),
    ("Gwalior Airport", 26.2933, 78.2278),
    ("Khajuraho Airport", 24.8172, 79.9186),
    ("Chhatrapati Shivaji Maharaj International Airport, Mumbai", 19.0896, 72.8656),
    ("Pune International Airport", 18.5822, 73.9197),
    ("Dr. Babasaheb Ambedkar International Airport, Nagpur", 21.0922, 79.0472),
    ("Aurangabad (Chhatrapati Sambhajinagar) Airport", 19.8627, 75.3981),
    ("Nashik (Ozar) Airport", 20.1194, 73.9136),
    ("Kolhapur Airport", 16.6647, 74.2894),
    ("Shirdi Airport", 19.6887, 74.3788),
    ("Bir Tikendrajit International Airport, Imphal", 24.7600, 93.8967),
    ("Shillong Airport (Umroi)", 25.7036, 91.9787),
    ("Lengpui Airport, Aizawl", 23.8406, 92.6197),
    ("Dimapur Airport", 25.8839, 93.7711),
    ("Biju Patnaik International Airport, Bhubaneswar", 20.2444, 85.8178),
    ("Jharsuguda Airport", 21.9135, 84.0504),
    ("Puducherry Airport", 11.9682, 79.8101),
    ("Sri Guru Ram Dass Jee International Airport, Amritsar", 31.7096, 74.7973),
    ("Jaipur International Airport", 26.8242, 75.8122),
    ("Jodhpur Airport", 26.2511, 73.0489),
    ("Maharana Pratap Airport, Udaipur", 24.6177, 73.8961),
    ("Jaisalmer Airport", 26.8887, 70.8650),
    ("Bikaner Airport", 28.0706, 73.2072),
    ("Kishangarh Airport, Ajmer", 26.5973, 74.8123),
    ("Pakyong Airport, Sikkim", 27.2276, 88.5855),
    ("Bagdogra International Airport", 26.6812, 88.3286),
    ("Chennai International Airport", 12.9941, 80.1709),
    ("Coimbatore International Airport", 11.0300, 77.0434),
    ("Madurai International Airport", 9.8345, 78.0934),
    ("Tiruchirappalli International Airport", 10.7654, 78.7097),
    ("Tuticorin Airport", 8.7242, 78.0259),
    ("Salem Airport", 11.7833, 78.0656),
    ("Rajiv Gandhi International Airport, Hyderabad", 17.2403, 78.4294),
    ("Maharaja Bir Bikram Airport, Agartala", 23.8870, 91.2404),
    ("Chaudhary Charan Singh International Airport, Lucknow", 26.7606, 80.8893),
    ("Lal Bahadur Shastri International Airport, Varanasi", 25.4524, 82.8593),
    ("Agra Airport", 27.1558, 77.9609),
    ("Gorakhpur Airport", 26.7397, 83.4497),
    ("Prayagraj Airport", 25.4401, 81.7339),
    ("Kanpur Airport", 26.4041, 80.4101),
    ("Maharishi Valmiki International Airport, Ayodhya", 26.7495, 82.1506),
    ("Bareilly Airport", 28.4222, 79.4508),
    ("Jolly Grant Airport, Dehradun", 30.1897, 78.1803),
    ("Pantnagar Airport", 29.0334, 79.4737),
    ("Netaji Subhas Chandra Bose International Airport, Kolkata", 22.6547, 88.4467),
    ("Kazi Nazrul Islam Airport, Durgapur", 23.6242, 87.2423),
]

# ---------------------------------------------------------------------------
# Curated reference database: Major Indian Railway Junctions (name, lat, lon)
# ---------------------------------------------------------------------------
RAILWAY_STATIONS: list[tuple[str, float, float]] = [
    ("Visakhapatnam Junction", 17.7222, 83.2896),
    ("Vijayawada Junction", 16.5186, 80.6199),
    ("Tirupati Railway Station", 13.6288, 79.4192),
    ("Guntakal Junction", 15.1669, 77.3679),
    ("Nellore Railway Station", 14.4530, 79.9865),
    ("Rajahmundry Railway Station", 16.9840, 81.7897),
    ("Kurnool City Railway Station", 15.8331, 78.0372),
    ("Naharlagun Railway Station", 27.1055, 93.6946),
    ("Guwahati Railway Station", 26.1828, 91.7510),
    ("Lumding Junction", 25.7524, 93.1731),
    ("Dibrugarh Railway Station", 27.4728, 94.9502),
    ("Jorhat Town Railway Station", 26.7575, 94.2031),
    ("Silchar Railway Station", 24.8333, 92.7789),
    ("New Bongaigaon Junction", 26.4767, 90.5582),
    ("Patna Junction", 25.6022, 85.1376),
    ("Gaya Junction", 24.8035, 84.9994),
    ("Muzaffarpur Junction", 26.1226, 85.3906),
    ("Bhagalpur Junction", 25.2425, 86.9737),
    ("Darbhanga Junction", 26.1539, 85.9016),
    ("Katihar Junction", 25.5450, 87.5700),
    ("Chandigarh Junction", 30.7016, 76.8211),
    ("Raipur Junction", 21.2569, 81.6296),
    ("Bilaspur Junction", 22.0543, 82.1642),
    ("Durg Junction", 21.1904, 81.2849),
    ("Jagdalpur Railway Station", 19.0836, 82.0085),
    ("New Delhi Railway Station", 28.6429, 77.2191),
    ("Vapi Railway Station", 20.3712, 72.9051),
    ("Madgaon Junction, Goa", 15.2689, 73.9690),
    ("Thivim Railway Station, Goa", 15.6169, 73.8414),
    ("Ahmedabad Junction", 23.0273, 72.6009),
    ("Vadodara Junction", 22.3108, 73.1812),
    ("Surat Railway Station", 21.2049, 72.8407),
    ("Rajkot Junction", 22.3118, 70.8022),
    ("Bhuj Railway Station", 23.2557, 69.6761),
    ("Dwarka Railway Station", 22.2442, 68.9685),
    ("Veraval Junction", 20.9163, 70.3629),
    ("Bhavnagar Terminus", 21.7662, 72.1449),
    ("Ambala Cantonment Junction", 30.3398, 76.8371),
    ("Hisar Junction", 29.1539, 75.7229),
    ("Kalka Railway Station", 30.8378, 76.9390),
    ("Pathankot Junction", 32.2643, 75.6421),
    ("Shimla Railway Station", 31.1033, 77.1636),
    ("Una Himachal Railway Station", 31.4685, 76.2708),
    ("Jammu Tawi Railway Station", 32.7069, 74.8801),
    ("Shri Mata Vaishno Devi Katra", 32.9873, 74.9225),
    ("Srinagar Railway Station", 34.0342, 74.7902),
    ("Ranchi Junction", 23.3502, 85.3240),
    ("Dhanbad Junction", 23.7915, 86.4304),
    ("Tatanagar Junction, Jamshedpur", 22.7689, 86.1973),
    ("Jasidih Junction", 24.5137, 86.6458),
    ("KSR Bengaluru City Junction", 12.9781, 77.5695),
    ("Mysuru Junction", 12.3168, 76.6462),
    ("Hubballi Junction", 15.3490, 75.1462),
    ("Mangaluru Central", 12.8626, 74.8423),
    ("Belagavi Railway Station", 15.8497, 74.4977),
    ("Kalaburagi Junction", 17.3297, 76.8206),
    ("Hosapete Junction (Hampi)", 15.2689, 76.3909),
    ("Shivamogga Town", 13.9299, 75.5681),
    ("Ernakulam Junction, Kochi", 9.9699, 76.2912),
    ("Thiruvananthapuram Central", 8.4875, 76.9525),
    ("Kozhikode Railway Station", 11.2476, 75.7810),
    ("Thrissur Railway Station", 10.5179, 76.2089),
    ("Alappuzha Railway Station", 9.4867, 76.3228),
    ("Kannur Railway Station", 11.8745, 75.3694),
    ("Kottayam Railway Station", 9.5916, 76.5318),
    ("Bhopal Junction", 23.2676, 77.4126),
    ("Indore Junction", 22.7177, 75.8686),
    ("Jabalpur Junction", 23.1656, 79.9504),
    ("Gwalior Junction", 26.2155, 78.1820),
    ("Khajuraho Railway Station", 24.8323, 79.9199),
    ("Ujjain Junction", 23.1793, 75.7849),
    ("Satna Junction", 24.5767, 80.8322),
    ("Itarsi Junction", 22.6140, 77.7621),
    ("Chhatrapati Shivaji Maharaj Terminus, Mumbai", 18.9398, 72.8355),
    ("Pune Junction", 18.5289, 73.8744),
    ("Nagpur Junction", 21.1520, 79.0888),
    ("Chhatrapati Sambhajinagar (Aurangabad)", 19.8602, 75.3118),
    ("Nashik Road Railway Station", 19.9475, 73.8427),
    ("Kolhapur (CSMT)", 16.7050, 74.2433),
    ("Ratnagiri Railway Station", 16.9937, 73.3469),
    ("Solapur Railway Station", 17.6599, 75.8919),
    ("Dimapur Railway Station", 25.9081, 93.7266),
    ("Bairabi Railway Station", 24.1844, 92.5333),
    ("Mendipathar Railway Station", 25.9102, 90.6256),
    ("Bhubaneswar Railway Station", 20.2669, 85.8436),
    ("Puri Railway Station", 19.8077, 85.8395),
    ("Cuttack Junction", 20.4625, 85.8990),
    ("Sambalpur Junction", 21.4669, 83.9812),
    ("Rourkela Junction", 22.2279, 84.8634),
    ("Berhampur Railway Station", 19.3075, 84.7941),
    ("Puducherry Railway Station", 11.9234, 79.8278),
    ("Amritsar Junction", 31.6331, 74.8669),
    ("Ludhiana Junction", 30.9120, 75.8482),
    ("Jalandhar City Junction", 31.3260, 75.5950),
    ("Bathinda Junction", 30.2110, 74.9455),
    ("Jaipur Junction", 26.9197, 75.7878),
    ("Jodhpur Junction", 26.2838, 73.0218),
    ("Udaipur City Railway Station", 24.5712, 73.6989),
    ("Jaisalmer Railway Station", 26.9110, 70.9229),
    ("Bikaner Junction", 28.0196, 73.3119),
    ("Ajmer Junction", 26.4566, 74.6378),
    ("Kota Junction", 25.2237, 75.8794),
    ("Sawai Madhopur Junction", 26.0173, 76.3422),
    ("New Jalpaiguri Junction (NJP)", 26.6836, 88.4426),
    ("Chennai Central", 13.0827, 80.2750),
    ("Madurai Junction", 9.9195, 78.1100),
    ("Coimbatore Junction", 10.9967, 76.9669),
    ("Tiruchirappalli Junction", 10.7937, 78.6852),
    ("Kanyakumari Railway Station", 8.0844, 77.5477),
    ("Rameswaram Railway Station", 9.2867, 79.3129),
    ("Thanjavur Junction", 10.7785, 79.1382),
    ("Salem Junction", 11.6691, 78.1128),
    ("Secunderabad Junction", 17.4344, 78.5013),
    ("Hyderabad Deccan (Nampally)", 17.3920, 78.4682),
    ("Warangal Railway Station", 17.9689, 79.6114),
    ("Agartala Railway Station", 23.8165, 91.2810),
    ("Lucknow Charbagh", 26.8318, 80.9190),
    ("Varanasi Junction", 25.3270, 82.9870),
    ("Agra Cantt", 27.1583, 77.9902),
    ("Prayagraj Junction", 25.4461, 81.8295),
    ("Gorakhpur Junction", 26.7485, 83.3812),
    ("Kanpur Central", 26.4539, 80.3512),
    ("Mathura Junction", 27.4767, 77.6746),
    ("Jhansi (VGLJ) Junction", 25.4375, 78.5567),
    ("Ayodhya Cantt", 26.7745, 82.1382),
    ("Bareilly Junction", 28.3489, 79.4196),
    ("Dehradun Railway Station", 30.3126, 78.0342),
    ("Haridwar Junction", 29.9476, 78.1558),
    ("Kathgodam Railway Station", 29.2693, 79.5469),
    ("Rishikesh (Yog Nagari)", 30.1059, 78.2896),
    ("Howrah Junction, Kolkata", 22.5839, 88.3426),
    ("Sealdah Railway Station, Kolkata", 22.5678, 88.3712),
    ("Asansol Junction", 23.6915, 86.9765),
    ("Malda Town", 25.0044, 88.1419),
    ("Durgapur Railway Station", 23.4958, 87.3193),
    ("Kharagpur Junction", 22.3396, 87.3267),
]

# ---------------------------------------------------------------------------
# State-level authoritative tourism knowledge base (all 36 States & UTs)
# ---------------------------------------------------------------------------
STATE_META: dict[str, dict[str, Any]] = {
    "Andaman and Nicobar Islands": {
        "default_district": "South Andaman",
        "booking_url": "https://www.andamantourism.gov.in/",
        "languages": ["Hindi", "English", "Bengali", "Tamil", "Nicobarese"],
        "food": ["Seafood Thali", "Fish Curry", "Grilled Lobster", "Coconut Prawn Curry"],
        "months": ["October", "November", "December", "January", "February", "March", "April"],
        "airport": "Veer Savarkar International Airport, Port Blair",
        "railway": "Chennai Central / Howrah Junction (sea/air connectivity only)",
        "transport": ["Ferry", "Auto-rickshaw", "Scooter/Bike rental", "Cab"],
        "food_costs": (250, 650, 1800),
        "accom_costs": (1500, 4000, 12000),
        "safety": "High",
    },
    "Andhra Pradesh": {
        "default_district": "Visakhapatnam",
        "booking_url": "https://tourism.ap.gov.in/",
        "languages": ["Telugu", "Hindi", "English"],
        "food": ["Pulihora", "Gongura Pachadi", "Andhra Meals", "Pesarattu"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Visakhapatnam International Airport",
        "railway": "Vijayawada Junction",
        "transport": ["APSRTC Bus", "Auto-rickshaw", "Cab/Uber"],
        "food_costs": (140, 450, 1400),
        "accom_costs": (900, 2500, 7000),
        "safety": "High",
    },
    "Arunachal Pradesh": {
        "default_district": "Itanagar Capital Region",
        "booking_url": "https://arunachalilp.gov.in/",
        "languages": ["Hindi", "English", "Nyishi", "Adi", "Monpa"],
        "food": ["Thukpa", "Zan", "Bamboo Shoot Curry", "Apong (Rice Beer)"],
        "months": ["October", "November", "December", "January", "February", "March", "April"],
        "airport": "Donyi Polo Airport, Itanagar",
        "railway": "Naharlagun Railway Station",
        "transport": ["Shared Sumo", "State Bus", "Private SUV/Cab"],
        "food_costs": (180, 450, 1200),
        "accom_costs": (1000, 2600, 6500),
        "safety": "High",
        "permit_note": "Inner Line Permit (ILP) required for Indian tourists; Protected Area Permit (PAP) for foreign nationals.",
    },
    "Assam": {
        "default_district": "Kamrup Metropolitan",
        "booking_url": "https://tourism.assam.gov.in/",
        "languages": ["Assamese", "Bengali", "Hindi", "English"],
        "food": ["Omita Khar", "Masor Tenga", "Assam Laksa", "Pitha"],
        "months": ["October", "November", "December", "January", "February", "March", "April"],
        "airport": "Lokpriya Gopinath Bordoloi International Airport, Guwahati",
        "railway": "Guwahati Railway Station",
        "transport": ["ASTC Bus", "Auto-rickshaw", "Cab/Uber", "River Ferry"],
        "food_costs": (150, 450, 1300),
        "accom_costs": (900, 2500, 7500),
        "safety": "High",
    },
    "Bihar": {
        "default_district": "Patna",
        "booking_url": "https://tourism.bihar.gov.in/",
        "languages": ["Hindi", "Bhojpuri", "Maithili", "English"],
        "food": ["Litti Chokha", "Sattu Paratha", "Thekua", "Khaja"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Jay Prakash Narayan International Airport, Patna",
        "railway": "Patna Junction",
        "transport": ["Auto-rickshaw", "E-rickshaw", "State Bus", "Cab"],
        "food_costs": (120, 400, 1200),
        "accom_costs": (900, 2800, 8000),
        "safety": "Moderate",
    },
    "Chandigarh": {
        "default_district": "Chandigarh",
        "booking_url": "https://chandigarhtourism.gov.in/",
        "languages": ["Hindi", "Punjabi", "English"],
        "food": ["Chole Bhature", "Butter Chicken", "Amritsari Kulcha", "Lassi"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Shaheed Bhagat Singh International Airport, Chandigarh",
        "railway": "Chandigarh Junction",
        "transport": ["CTU City Bus", "Auto-rickshaw", "Cab/Uber"],
        "food_costs": (180, 600, 1800),
        "accom_costs": (1200, 3500, 11000),
        "safety": "High",
    },
    "Chhattisgarh": {
        "default_district": "Raipur",
        "booking_url": "https://chhattisgarhtourism.in/",
        "languages": ["Hindi", "Chhattisgarhi", "English"],
        "food": ["Chila", "Fara", "Muthia", "Bafauri"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Swami Vivekananda Airport, Raipur",
        "railway": "Raipur Junction",
        "transport": ["State Bus", "Auto-rickshaw", "Private Cab"],
        "food_costs": (130, 400, 1200),
        "accom_costs": (900, 2400, 6500),
        "safety": "Moderate",
    },
    "Dadra and Nagar Haveli and Daman and Diu": {
        "default_district": "Daman",
        "booking_url": "https://ddd.gov.in/tourism/",
        "languages": ["Gujarati", "Hindi", "English", "Marathi"],
        "food": ["Seafood Platter", "Prawn Balchao", "Undhiyu", "Khaman Dhokla"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Surat Airport",
        "railway": "Vapi Railway Station",
        "transport": ["Auto-rickshaw", "Scooter rental", "Cab", "Local Bus"],
        "food_costs": (180, 550, 1500),
        "accom_costs": (1200, 3200, 9000),
        "safety": "High",
    },
    "Delhi": {
        "default_district": "New Delhi",
        "booking_url": "https://delhitourism.gov.in/",
        "languages": ["Hindi", "English", "Punjabi", "Urdu"],
        "food": ["Chole Bhature", "Paratha (Paranthe Wali Gali)", "Chaat", "Nihari"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Indira Gandhi International Airport, Delhi",
        "railway": "New Delhi Railway Station",
        "transport": ["Delhi Metro", "Auto-rickshaw", "Cab/Uber", "DTC Bus"],
        "food_costs": (160, 650, 2200),
        "accom_costs": (1200, 4000, 14000),
        "safety": "Moderate",
    },
    "Goa": {
        "default_district": "North Goa",
        "booking_url": "https://goatourism.gov.in/",
        "languages": ["Konkani", "Marathi", "Hindi", "English"],
        "food": ["Goan Fish Curry Rice", "Prawn Balchao", "Pork Vindaloo", "Bebinca"],
        "months": ["November", "December", "January", "February", "March"],
        "airport": "Dabolim Airport, Goa",
        "railway": "Madgaon Junction, Goa",
        "transport": ["Scooter/Bike rental", "Taxi/GoaMiles", "Local Bus"],
        "food_costs": (220, 650, 2000),
        "accom_costs": (1200, 3500, 14000),
        "safety": "High",
    },
    "Gujarat": {
        "default_district": "Ahmedabad",
        "booking_url": "https://www.gujarattourism.com/",
        "languages": ["Gujarati", "Hindi", "English"],
        "food": ["Gujarati Thali", "Dhokla", "Fafda Jalebi", "Undhiyu"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Sardar Vallabhbhai Patel International Airport, Ahmedabad",
        "railway": "Ahmedabad Junction",
        "transport": ["GSRTC Bus", "Auto-rickshaw", "Cab/Uber"],
        "food_costs": (150, 500, 1600),
        "accom_costs": (1200, 3500, 11000),
        "safety": "High",
    },
    "Haryana": {
        "default_district": "Gurugram",
        "booking_url": "https://haryanatourism.gov.in/",
        "languages": ["Hindi", "Haryanvi", "Punjabi", "English"],
        "food": ["Bajra Khichdi", "Kadhi Pakora", "Besan Masala Roti", "Lassi"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Indira Gandhi International Airport, Delhi",
        "railway": "Ambala Cantonment Junction",
        "transport": ["Haryana Roadways Bus", "Auto-rickshaw", "Cab/Uber"],
        "food_costs": (150, 500, 1600),
        "accom_costs": (1000, 3200, 10000),
        "safety": "Moderate",
    },
    "Himachal Pradesh": {
        "default_district": "Shimla",
        "booking_url": "https://himachaltourism.gov.in/",
        "languages": ["Hindi", "Pahari", "English"],
        "food": ["Dham", "Siddu", "Chana Madra", "Trout Fish"],
        "months": ["March", "April", "May", "June", "September", "October", "November"],
        "airport": "Gaggal (Kangra) Airport",
        "railway": "Kalka Railway Station",
        "transport": ["HRTC Bus", "Shared Taxi", "Private Cab"],
        "food_costs": (180, 550, 1500),
        "accom_costs": (1200, 3500, 11000),
        "safety": "High",
    },
    "Jammu and Kashmir": {
        "default_district": "Srinagar",
        "booking_url": "https://www.jktourism.jk.gov.in/",
        "languages": ["Kashmiri", "Dogri", "Urdu", "Hindi", "English"],
        "food": ["Wazwan (Rogan Josh)", "Dum Aloo", "Kahwa", "Yakhni"],
        "months": ["April", "May", "June", "September", "October"],
        "airport": "Srinagar International Airport",
        "railway": "Jammu Tawi Railway Station",
        "transport": ["Private Cab", "Shared Sumo", "JKSRTC Bus", "Auto-rickshaw"],
        "food_costs": (200, 600, 1800),
        "accom_costs": (1300, 4000, 13000),
        "safety": "Moderate",
    },
    "Jharkhand": {
        "default_district": "Ranchi",
        "booking_url": "https://tourism.jharkhand.gov.in/",
        "languages": ["Hindi", "Santali", "Bengali", "English"],
        "food": ["Dhuska", "Litti Chokha", "Rugra", "Pittha"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Birsa Munda Airport, Ranchi",
        "railway": "Ranchi Junction",
        "transport": ["State Bus", "Auto-rickshaw", "Private Cab"],
        "food_costs": (130, 400, 1200),
        "accom_costs": (900, 2500, 7000),
        "safety": "Moderate",
    },
    "Karnataka": {
        "default_district": "Bengaluru Urban",
        "booking_url": "https://www.karnatakatourism.org/",
        "languages": ["Kannada", "Hindi", "English"],
        "food": ["Masala Dosa", "Bisi Bele Bath", "Mysore Pak", "Filter Coffee"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Kempegowda International Airport, Bengaluru",
        "railway": "KSR Bengaluru City Junction",
        "transport": ["KSRTC Bus", "Auto-rickshaw", "Cab/Uber"],
        "food_costs": (150, 550, 1700),
        "accom_costs": (1100, 3500, 12000),
        "safety": "High",
    },
    "Kerala": {
        "default_district": "Ernakulam",
        "booking_url": "https://www.keralatourism.org/",
        "languages": ["Malayalam", "English", "Hindi", "Tamil"],
        "food": ["Sadya", "Appam & Stew", "Kerala Karimeen Pollichathu", "Puttu Kadala"],
        "months": ["September", "October", "November", "December", "January", "February", "March"],
        "airport": "Cochin International Airport",
        "railway": "Ernakulam Junction, Kochi",
        "transport": ["KSRTC Bus", "Auto-rickshaw", "Ferry/Houseboat", "Cab"],
        "food_costs": (160, 550, 1700),
        "accom_costs": (1200, 3800, 13000),
        "safety": "High",
    },
    "Ladakh": {
        "default_district": "Leh",
        "booking_url": "https://ladakh.nic.in/tourism/",
        "languages": ["Ladakhi", "Tibetan", "Hindi", "English"],
        "food": ["Thukpa", "Skyu", "Momos", "Butter Tea"],
        "months": ["May", "June", "July", "August", "September"],
        "airport": "Kushok Bakula Rimpochee Airport, Leh",
        "railway": "Jammu Tawi Railway Station",
        "transport": ["Shared Taxi", "Private SUV", "Bike rental", "HRTC/JKSRTC Bus"],
        "food_costs": (220, 600, 1600),
        "accom_costs": (1500, 4200, 12000),
        "safety": "High",
        "permit_note": "Inner Line Permit required for protected areas like Pangong, Nubra, and Hanle (available online).",
    },
    "Lakshadweep": {
        "default_district": "Lakshadweep",
        "booking_url": "https://www.lakshadweeptourism.com/",
        "languages": ["Malayalam", "Mahl", "English", "Hindi"],
        "food": ["Mus Kavaab", "Tuna Curry", "Octopus Fry", "Coconut Rice"],
        "months": ["October", "November", "December", "January", "February", "March", "April"],
        "airport": "Agatti Airport, Lakshadweep",
        "railway": "Ernakulam Junction, Kochi (ship/air connectivity only)",
        "transport": ["Inter-island Ferry/Boat", "Auto-rickshaw", "Bicycle"],
        "food_costs": (250, 650, 1600),
        "accom_costs": (2500, 6000, 18000),
        "safety": "High",
        "permit_note": "Entry permit from Lakshadweep Administration is mandatory for all visitors.",
    },
    "Madhya Pradesh": {
        "default_district": "Bhopal",
        "booking_url": "https://www.mptourism.com/",
        "languages": ["Hindi", "Bundeli", "Malwi", "English"],
        "food": ["Poha Jalebi", "Dal Bafla", "Bhutte ka Kees", "Mawa Bati"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Raja Bhoj Airport, Bhopal",
        "railway": "Bhopal Junction",
        "transport": ["State Bus", "Auto-rickshaw", "Cab/Uber"],
        "food_costs": (140, 480, 1500),
        "accom_costs": (1000, 3200, 10000),
        "safety": "High",
    },
    "Maharashtra": {
        "default_district": "Mumbai",
        "booking_url": "https://www.maharashtratourism.gov.in/",
        "languages": ["Marathi", "Hindi", "English"],
        "food": ["Vada Pav", "Misal Pav", "Puran Poli", "Poha"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Chhatrapati Shivaji Maharaj International Airport, Mumbai",
        "railway": "Chhatrapati Shivaji Maharaj Terminus, Mumbai",
        "transport": ["MSRTC Bus", "Auto-rickshaw", "Cab/Uber", "Local Train"],
        "food_costs": (160, 580, 1900),
        "accom_costs": (1200, 3800, 13000),
        "safety": "High",
    },
    "Manipur": {
        "default_district": "Imphal West",
        "booking_url": "https://manipurilponline.mn.gov.in/",
        "languages": ["Meitei (Manipuri)", "Hindi", "English"],
        "food": ["Eromba", "Singju", "Chamthong", "Black Rice Kheer (Chak-hao)"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Bir Tikendrajit International Airport, Imphal",
        "railway": "Dimapur Railway Station",
        "transport": ["Shared Sumo/Winger", "Auto-rickshaw", "Private Cab"],
        "food_costs": (160, 450, 1200),
        "accom_costs": (950, 2500, 6500),
        "safety": "Moderate",
        "permit_note": "Inner Line Permit (ILP) required for domestic Indian travellers.",
    },
    "Meghalaya": {
        "default_district": "East Khasi Hills",
        "booking_url": "https://www.meghalayatourism.in/",
        "languages": ["Khasi", "Garo", "English", "Hindi"],
        "food": ["Jadoh", "Dohneiiong", "Tungrymbai", "Pukhlein"],
        "months": ["September", "October", "November", "December", "January", "February", "March", "April", "May"],
        "airport": "Shillong Airport (Umroi)",
        "railway": "Guwahati Railway Station",
        "transport": ["Shared Sumo/Taxi", "Private Cab", "Local Bus"],
        "food_costs": (180, 500, 1400),
        "accom_costs": (1100, 3000, 8500),
        "safety": "High",
    },
    "Mizoram": {
        "default_district": "Aizawl",
        "booking_url": "https://ilp.mizoram.gov.in/",
        "languages": ["Mizo", "English", "Hindi"],
        "food": ["Bai", "Vawksa Rep", "Sawhchiar", "Sanpiau"],
        "months": ["October", "November", "December", "January", "February", "March", "April"],
        "airport": "Lengpui Airport, Aizawl",
        "railway": "Bairabi Railway Station",
        "transport": ["Shared Sumo", "Local Taxi", "State Bus"],
        "food_costs": (170, 450, 1200),
        "accom_costs": (1000, 2600, 6500),
        "safety": "High",
        "permit_note": "Inner Line Permit (ILP) required for domestic visitors.",
    },
    "Nagaland": {
        "default_district": "Kohima",
        "booking_url": "https://ilp.nagaland.gov.in/",
        "languages": ["Nagamese", "English", "Hindi", "Ao", "Angami"],
        "food": ["Smoked Pork with Bamboo Shoot", "Axone Curry", "Galho", "Zutho"],
        "months": ["October", "November", "December", "January", "February", "March", "April", "May"],
        "airport": "Dimapur Airport",
        "railway": "Dimapur Railway Station",
        "transport": ["Shared Sumo", "Local Taxi", "Private SUV"],
        "food_costs": (180, 480, 1300),
        "accom_costs": (1000, 2800, 7500),
        "safety": "High",
        "permit_note": "Inner Line Permit (ILP) required for Indian tourists; foreign nationals register with FRRO.",
    },
    "Odisha": {
        "default_district": "Khordha",
        "booking_url": "https://odishatourism.gov.in/",
        "languages": ["Odia", "Hindi", "English"],
        "food": ["Dalma", "Pakhala Bhata", "Chhena Poda", "Machha Besara"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Biju Patnaik International Airport, Bhubaneswar",
        "railway": "Bhubaneswar Railway Station",
        "transport": ["OSRTC Bus", "Auto-rickshaw", "Cab/Uber"],
        "food_costs": (130, 450, 1400),
        "accom_costs": (950, 2800, 8500),
        "safety": "High",
    },
    "Puducherry": {
        "default_district": "Puducherry",
        "booking_url": "https://tourism.puducherry.gov.in/",
        "languages": ["Tamil", "English", "French", "Hindi"],
        "food": ["Creole Fish Curry", "French Croissants", "South Indian Filter Coffee", "Rava Dosa"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Puducherry Airport",
        "railway": "Puducherry Railway Station",
        "transport": ["Scooter/Bicycle rental", "Auto-rickshaw", "Cab"],
        "food_costs": (180, 600, 1800),
        "accom_costs": (1200, 3500, 10000),
        "safety": "High",
    },
    "Punjab": {
        "default_district": "Amritsar",
        "booking_url": "https://punjabtourism.punjab.gov.in/",
        "languages": ["Punjabi", "Hindi", "English"],
        "food": ["Amritsari Kulcha", "Makki di Roti & Sarson da Saag", "Lassi", "Butter Chicken"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Sri Guru Ram Dass Jee International Airport, Amritsar",
        "railway": "Amritsar Junction",
        "transport": ["PRTC Bus", "Auto-rickshaw", "Cab/Uber"],
        "food_costs": (150, 500, 1600),
        "accom_costs": (1000, 3200, 10000),
        "safety": "High",
    },
    "Rajasthan": {
        "default_district": "Jaipur",
        "booking_url": "https://obms-tourist.rajasthan.gov.in/",
        "languages": ["Hindi", "Rajasthani", "English"],
        "food": ["Dal Baati Churma", "Pyaaz Kachori", "Ghewar", "Laal Maas"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Jaipur International Airport",
        "railway": "Jaipur Junction",
        "transport": ["Auto-rickshaw", "Cab/Uber", "RSRTC Bus"],
        "food_costs": (150, 600, 1800),
        "accom_costs": (1000, 3500, 12000),
        "safety": "High",
    },
    "Sikkim": {
        "default_district": "Gangtok",
        "booking_url": "https://www.sikkimtourism.gov.in/",
        "languages": ["Nepali", "Sikkimese", "Hindi", "English"],
        "food": ["Momos", "Thukpa", "Phagshapa", "Gundruk Soup"],
        "months": ["March", "April", "May", "October", "November", "December"],
        "airport": "Pakyong Airport, Sikkim",
        "railway": "New Jalpaiguri Junction (NJP)",
        "transport": ["Shared Sumo/Bolero", "Private SUV", "Local Taxi"],
        "food_costs": (180, 520, 1500),
        "accom_costs": (1200, 3500, 10500),
        "safety": "High",
        "permit_note": "Special permits required for border areas such as Nathu La, Tsomgo Lake, and Gurudongmar Lake.",
    },
    "Tamil Nadu": {
        "default_district": "Chennai",
        "booking_url": "https://www.tamilnadutourism.tn.gov.in/",
        "languages": ["Tamil", "English", "Hindi"],
        "food": ["Idli & Sambar", "Chettinad Curry", "Madurai Jigarthanda", "Filter Coffee"],
        "months": ["November", "December", "January", "February", "March"],
        "airport": "Chennai International Airport",
        "railway": "Chennai Central",
        "transport": ["TNSTC Bus", "Auto-rickshaw", "Cab/Uber"],
        "food_costs": (130, 480, 1500),
        "accom_costs": (1000, 3200, 10500),
        "safety": "High",
    },
    "Telangana": {
        "default_district": "Hyderabad",
        "booking_url": "https://tourism.telangana.gov.in/",
        "languages": ["Telugu", "Urdu", "Hindi", "English"],
        "food": ["Hyderabadi Dum Biryani", "Haleem", "Mirchi ka Salan", "Irani Chai"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Rajiv Gandhi International Airport, Hyderabad",
        "railway": "Secunderabad Junction",
        "transport": ["TGSRTC Bus", "Auto-rickshaw", "Cab/Uber", "Hyderabad Metro"],
        "food_costs": (150, 550, 1700),
        "accom_costs": (1100, 3500, 11500),
        "safety": "High",
    },
    "Tripura": {
        "default_district": "West Tripura",
        "booking_url": "https://tripuratourism.gov.in/",
        "languages": ["Bengali", "Kokborok", "Hindi", "English"],
        "food": ["Mui Borok", "Wahan Mosdeng", "Bhangui", "Chakhwi"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Maharaja Bir Bikram Airport, Agartala",
        "railway": "Agartala Railway Station",
        "transport": ["Shared Auto/E-rickshaw", "State Bus", "Private Cab"],
        "food_costs": (140, 420, 1100),
        "accom_costs": (900, 2400, 6000),
        "safety": "High",
    },
    "Uttar Pradesh": {
        "default_district": "Lucknow",
        "booking_url": "https://uptourism.gov.in/",
        "languages": ["Hindi", "Urdu", "Awadhi", "Bhojpuri", "English"],
        "food": ["Galouti Kebab", "Agra Petha", "Banarasi Chaat", "Bedmi Puri"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Chaudhary Charan Singh International Airport, Lucknow",
        "railway": "Lucknow Charbagh",
        "transport": ["Auto-rickshaw", "E-rickshaw", "UPSRTC Bus", "Cab/Uber"],
        "food_costs": (130, 500, 1600),
        "accom_costs": (1000, 3300, 11500),
        "safety": "Moderate",
    },
    "Uttarakhand": {
        "default_district": "Dehradun",
        "booking_url": "https://uttarakhandtourism.gov.in/",
        "languages": ["Hindi", "Garhwali", "Kumaoni", "English"],
        "food": ["Kafuli", "Aloo ke Gutke", "Bal Mithai", "Garhwali Thali"],
        "months": ["March", "April", "May", "June", "September", "October", "November"],
        "airport": "Jolly Grant Airport, Dehradun",
        "railway": "Dehradun Railway Station",
        "transport": ["UTC Bus", "Shared Taxi/Sumo", "Private Cab"],
        "food_costs": (160, 500, 1500),
        "accom_costs": (1100, 3400, 11000),
        "safety": "High",
    },
    "West Bengal": {
        "default_district": "Kolkata",
        "booking_url": "https://www.wbtourism.gov.in/",
        "languages": ["Bengali", "Hindi", "English", "Nepali"],
        "food": ["Machher Jhol", "Kosha Mangsho", "Rasgulla & Mishti Doi", "Kolkata Kathi Roll"],
        "months": ["October", "November", "December", "January", "February", "March"],
        "airport": "Netaji Subhas Chandra Bose International Airport, Kolkata",
        "railway": "Howrah Junction, Kolkata",
        "transport": ["WBTC Bus", "Auto-rickshaw", "Cab/Uber", "Kolkata Metro"],
        "food_costs": (140, 520, 1700),
        "accom_costs": (1000, 3300, 11000),
        "safety": "High",
    },
}

DEFAULT_META = {
    "default_district": "Central District",
    "booking_url": "https://www.incredibleindia.gov.in/",
    "languages": ["Hindi", "English"],
    "food": ["Regional Thali", "Street Chaat", "Local Sweets"],
    "months": ["October", "November", "December", "January", "February", "March"],
    "airport": "Nearest Domestic Airport",
    "railway": "Nearest Major Railway Junction",
    "transport": ["Auto-rickshaw", "Cab/Uber", "State Bus"],
    "food_costs": (150, 500, 1500),
    "accom_costs": (1000, 3000, 9000),
    "safety": "High",
}

# Verified exact record override for the canonical reference example
CURATED_OVERRIDES: dict[str, dict[str, Any]] = {
    "rajasthan::amber fort": {
        "id": "IND_RJ_JAI_001",
        "name": "Amber Fort (Amer Fort)",
        "district": "Jaipur",
        "category": "Historical Monument",
        "sub_categories": ["Fort", "UNESCO World Heritage Site", "Architecture"],
        "description": "A majestic 16th-century hilltop fort built of red sandstone and marble, famous for its Sheesh Mahal (Mirror Palace) and blend of Rajput and Mughal architecture.",
        "tags": ["heritage", "photography", "architecture", "family-friendly", "hilltop"],
        "facts": [
            "Built in 1592 by Raja Man Singh I.",
            "Overlooks Maota Lake, which served as the main water source for the fort.",
            "Connected to Jaigarh Fort via a 2 km underground tunnel.",
        ],
        "ticketing": {
            "currency": "INR",
            "indian_adult": 100,
            "indian_student": 20,
            "foreign_adult": 500,
            "foreign_student": 100,
            "composite_ticket_available": True,
            "online_booking_url": "https://obms-tourist.rajasthan.gov.in/",
            "last_updated": LAST_UPDATED,
        },
        "food_cost": {
            "currency": "INR",
            "budget_meal_per_person": 150,
            "mid_range_meal_per_person": 600,
            "fine_dining_per_person": 1800,
            "must_try_local_food": ["Dal Baati Churma", "Pyaaz Kachori", "Ghewar"],
        },
        "accommodation_cost_per_night": {
            "currency": "INR",
            "budget": 1000,
            "mid_range": 3500,
            "luxury": 12000,
        },
        "timings": {
            "opening_time": "08:00",
            "closing_time": "17:30",
            "closed_on": "None",
            "light_and_sound_show": "19:30 (English), 20:30 (Hindi)",
        },
        "visit_logistics": {
            "recommended_duration_hours": 3,
            "best_time_to_visit_months": ["October", "November", "December", "January", "February", "March"],
            "best_time_of_day": "Early morning (8:00 AM) to beat the heat and tour buses",
            "crowd_level": "High on weekends and winter holidays",
        },
        "location": {
            "latitude": 26.9855,
            "longitude": 75.8513,
            "nearest_airport": "Jaipur International Airport (21 km)",
            "nearest_railway_station": "Jaipur Junction (13 km)",
            "local_transport_options": ["Auto-rickshaw", "Cab/Uber", "AC Bus from Hawa Mahal"],
        },
        "tourist_profile": {
            "suitable_for": ["Solo Travelers", "Families", "History Buffs", "Photographers"],
            "accessibility": "Steep climb; jeeps and golf carts available for elderly or wheelchair users",
            "languages_spoken": ["Hindi", "Rajasthani", "English"],
        },
        "local_tips": [
            "Hire a government-approved guide at the ticket counter instead of touts outside.",
            "Avoid elephant rides if you prefer ethical tourism; jeeps are faster and cheaper.",
            "Combine this visit with Jaigarh Fort and Nahargarh Fort on the same day.",
        ],
        "safety_and_etiquette": {
            "safety_rating": "High",
            "dress_code": "Comfortable walking shoes; modest clothing recommended",
            "scam_alerts": ["Overpriced souvenir shops near the exit", "Unofficial guides quoting inflated rates"],
        },
        "nearby_attractions": ["Jaigarh Fort", "Panna Meena ka Kund", "Jal Mahal"],
    },
}

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def norm_state(s: str) -> str:
    s = (s or "").strip()
    low = s.lower()
    if low in STATE_ALIASES:
        return STATE_ALIASES[low]
    for k in STATE_CODES:
        if k.lower() == low:
            return k
    return s


def norm_name(s: str) -> str:
    s = (s or "").lower().strip()
    s = re.sub(r"\([^)]*\)", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def nearest_hub(lat: float, lon: float, hubs: list[tuple[str, float, float]]) -> str:
    best_name, best_d = "", float("inf")
    for name, hlat, hlon in hubs:
        d = haversine_km(lat, lon, hlat, hlon)
        if d < best_d:
            best_d = d
            best_name = name
    road_km = max(1, round(best_d * 1.25))
    return f"{best_name} ({road_km} km)"


def parse_district_from_facts(facts: list[str], state: str) -> str:
    junk_re = re.compile(
        r"(address\s*=|presidency|dominion|british raj|india$|unknown|\||\{\{|\}\}|^tehsil$|^district$)",
        re.I,
    )
    for f in facts:
        if not isinstance(f, str):
            continue
        m = re.search(r"(?:Lies in|Located in)\s+([^,]+)", f, re.I)
        if m:
            cand = m.group(1).strip()
            cand = re.sub(r"\s+(district|tehsil|taluka|taluk|block|subdivision|division|mandal|circle)$", "", cand, flags=re.I).strip()
            if (
                cand
                and len(cand) >= 3
                and len(cand) <= 45
                and not junk_re.search(cand)
                and cand.lower() != state.lower()
                and not re.match(r"^\d+$", cand)
                and not cand.startswith("|")
            ):
                return cand
    return ""


def parse_months_from_text(val: Any) -> list[str]:
    if isinstance(val, list):
        out = [m.strip() for m in val if isinstance(m, str) and m.strip() in MONTH_NAMES]
        if out:
            return out
    if isinstance(val, str):
        # e.g., "November to April" or "October to mid-December"
        found = [m for m in MONTH_NAMES if m.lower() in val.lower()]
        if len(found) == 2:
            i1, i2 = MONTH_NAMES.index(found[0]), MONTH_NAMES.index(found[1])
            if i1 <= i2:
                return MONTH_NAMES[i1 : i2 + 1]
            return MONTH_NAMES[i1:] + MONTH_NAMES[: i2 + 1]
        if found:
            return found
    return []


def parse_duration_hours(val: Any, default_hours: float) -> float:
    if isinstance(val, (int, float)) and val > 0:
        return round(float(val), 1) if float(val) % 1 else int(val)
    if isinstance(val, str):
        s = val.lower()
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", s)]
        if nums:
            avg = sum(nums[:2]) / min(len(nums), 2)
            if "day" in s:
                return int(round(avg * 8))
            if "hour" in s or "hr" in s:
                return round(avg, 1) if avg % 1 else int(avg)
    return int(default_hours) if float(default_hours).is_integer() else round(float(default_hours), 1)


def district_code(district: str) -> str:
    clean = re.sub(r"[^A-Za-z]", "", district).upper()
    if len(clean) >= 3:
        return clean[:3]
    return (clean + "XXX")[:3]


def safe_int(val: Any, default: int) -> int:
    try:
        return int(round(float(val)))
    except Exception:
        return default


def avg_range(rng: Any) -> float | None:
    if isinstance(rng, (list, tuple)) and len(rng) == 2:
        try:
            return (float(rng[0]) + float(rng[1])) / 2.0
        except Exception:
            return None
    return None


def map_category_and_subcats(raw_cat: str, tags: list[str], name: str, desc: str) -> tuple[str, list[str]]:
    rc = (raw_cat or "").lower().strip()
    tset = {t.lower() for t in tags}
    text = f"{name} {desc}".lower()

    sub: list[str] = []

    def add_sub(label: str) -> None:
        if label not in sub:
            sub.append(label)

    if "world-heritage" in tset or "unesco" in text:
        add_sub("UNESCO World Heritage Site")
    if "fort" in tset or re.search(r"\bfort\b|\bquila\b|\bkilla\b|\bdurg\b", text):
        add_sub("Fort")
    if "palace" in tset or "palace" in text or "mahal" in text:
        add_sub("Palace")
    if "museum" in tset or "museum" in text:
        add_sub("Museum")
    if "archaeological-site" in tset or "archaeolog" in text or "ruin" in text:
        add_sub("Archaeological Site")
    if "state-protected" in tset or "protected monument" in text:
        add_sub("State Protected Monument")
    if "temple" in tset or "temple" in text or "mandir" in text:
        add_sub("Temple")
    if "church" in tset or "church" in text or "cathedral" in text or "basilica" in text:
        add_sub("Church")
    if "mosque" in tset or "mosque" in text or "masjid" in text or "dargah" in text:
        add_sub("Mosque / Shrine")
    if "monastery" in tset or "monastery" in text or "gompa" in text:
        add_sub("Monastery")
    if "waterfall" in tset or "waterfall" in text or "falls" in text:
        add_sub("Waterfall")
    if "lake" in tset or "lake" in text or "tso" in text or "tal " in text:
        add_sub("Lake")
    if "mountain" in tset or "peak" in tset or "ridge" in tset or "pass" in tset:
        add_sub("Mountain / Peak")
    if "hill" in tset and "Mountain / Peak" not in sub:
        add_sub("Hill")
    if "cave" in tset or "cave" in text:
        add_sub("Cave")
    if "island" in tset or "island" in text:
        add_sub("Island")
    if "forest" in tset or "forest" in text:
        add_sub("Forest")
    if "dune" in tset or "desert" in text:
        add_sub("Desert / Dunes")
    if "national-park" in tset or "national park" in text:
        add_sub("National Park")
    if "wildlife-sanctuary" in tset or "sanctuary" in text or "reserve" in text:
        add_sub("Wildlife Sanctuary")
    if "beach" in tset or "beach" in text:
        add_sub("Beach")
    if "dam" in tset or "reservoir" in text:
        add_sub("Dam / Reservoir")
    if "spring" in tset or "hot spring" in text:
        add_sub("Spring")

    if rc in ("heritage", "historical", "historical monument"):
        cat = "Historical Monument"
        if not sub:
            add_sub("Heritage Site")
        if "Fort" in sub or "Palace" in sub or "UNESCO World Heritage Site" in sub:
            add_sub("Architecture")
    elif rc in ("spiritual", "religious"):
        cat = "Religious & Spiritual Site"
        if not sub:
            add_sub("Pilgrimage Site")
    elif rc in ("wildlife",):
        cat = "Wildlife & Nature"
        if not sub:
            add_sub("Wildlife Sanctuary")
    elif rc in ("beach", "coastal"):
        cat = "Beach & Coast"
        if not sub:
            add_sub("Beach")
    elif rc in ("hill-station", "hill station"):
        cat = "Hill Station"
        if not sub:
            add_sub("Scenic Hill Town")
    elif rc in ("adventure",):
        cat = "Adventure & Trekking"
        if not sub:
            add_sub("Outdoor Adventure")
    elif rc in ("cultural",):
        cat = "Cultural & Heritage"
        if not sub:
            add_sub("Culture & Traditions")
    elif rc in ("offbeat",):
        cat = "Offbeat Destination"
        if not sub:
            add_sub("Hidden Gem")
    elif rc in ("nature",):
        cat = "Natural Landmark"
        if not sub:
            add_sub("Scenic Nature")
    else:
        cat = "Tourist Attraction"
        if not sub:
            add_sub("Local Landmark")

    return cat, sub[:4]


def category_defaults(cat: str, sub_cats: list[str], state: str, tags: list[str]) -> dict[str, Any]:
    meta = STATE_META.get(state, DEFAULT_META)
    sub_low = " ".join(sub_cats).lower()
    tset = {t.lower() for t in tags}

    months = list(meta["months"])
    if cat == "Natural Landmark" and ("waterfall" in sub_low or "waterfall" in tset):
        months = ["July", "August", "September", "October", "November", "December"]
    elif "hill" in cat.lower() and state not in ("Ladakh", "Jammu and Kashmir"):
        months = ["March", "April", "May", "June", "September", "October", "November"]

    if cat == "Historical Monument":
        is_unesco = "unesco" in sub_low
        is_fort_or_palace = any(k in sub_low for k in ("fort", "palace", "museum"))
        if is_unesco:
            tick = (50, 15, 600, 150, True)
        elif is_fort_or_palace:
            tick = (40, 15, 400, 100, False)
        elif "state protected monument" in sub_low or "archaeological" in sub_low:
            tick = (25, 10, 300, 75, False)
        else:
            tick = (20, 10, 250, 50, False)
        return {
            "ticketing": tick,
            "timings": ("08:00", "17:30", "Monday" if "museum" in sub_low else "None", "Not available"),
            "duration": 2 if not is_unesco else 3,
            "best_time_of_day": "Early morning (8:00–10:30 AM) or late afternoon (3:30–5:30 PM) for softer light and cooler weather",
            "crowd_level": "High on weekends and winter holidays" if is_unesco else "Moderate; quieter on weekdays",
            "suitable_for": ["Solo Travelers", "Families", "History Buffs", "Photographers"],
            "accessibility": "Partial wheelchair access in outer courtyards; steps or uneven stone paths in upper sections",
            "dress_code": "Comfortable walking shoes; modest clothing recommended",
            "scam_alerts": ["Unofficial guides quoting inflated rates", "Overpriced souvenir stalls near the exit"],
            "tips": [
                "Hire a government-approved guide or use an official audio guide for historical context.",
                "Carry drinking water and sun protection, especially between March and June.",
                "Arrive early to avoid midday heat and tour-group queues.",
            ],
            "months": months,
        }

    if cat == "Religious & Spiritual Site":
        return {
            "ticketing": (0, 0, 0, 0, False),
            "timings": ("05:30", "21:00", "None", "Not available"),
            "duration": 1.5,
            "best_time_of_day": "Early morning (6:00–8:30 AM) or evening aarti/prayer hours",
            "crowd_level": "High during festivals, weekends, and morning prayers",
            "suitable_for": ["Families", "Spiritual Seekers", "Solo Travelers", "Senior Citizens"],
            "accessibility": "Mostly flat main precincts; queues and steps are common at older hilltop shrines",
            "dress_code": "Modest traditional or conservative attire; footwear must be removed before entering sanctums",
            "scam_alerts": ["Unofficial priests/touts offering paid VIP darshan", "Overpriced floral/offering kits near entrances"],
            "tips": [
                "Keep shoes at official cloakrooms and carry small denomination cash for donations.",
                "Respect photography restrictions inside main prayer halls and sanctums.",
                "Check festival dates in advance as queues can be significantly longer.",
            ],
            "months": months,
        }

    if cat == "Wildlife & Nature":
        is_np = "national park" in sub_low or "national-park" in tset
        tick = (150, 50, 800, 300, False) if is_np else (50, 20, 400, 150, False)
        return {
            "ticketing": tick,
            "timings": ("06:00", "17:30", "Monsoon months (varies by reserve)", "Not available"),
            "duration": 4 if is_np else 3,
            "best_time_of_day": "Early morning (6:00–9:30 AM) or late afternoon (3:00–5:30 PM) when wildlife is most active",
            "crowd_level": "Moderate to high on weekends and peak winter season",
            "suitable_for": ["Wildlife Enthusiasts", "Families", "Photographers", "Nature Lovers"],
            "accessibility": "Vehicle/jeep safaris available on designated tracks; limited paved access in core forest zones",
            "dress_code": "Earth-toned clothing, sturdy shoes, hat, and binoculars recommended",
            "scam_alerts": ["Unlicensed safari brokers charging inflated vehicle fees"],
            "tips": [
                "Book forest entry permits and safari slots online in advance through the official state portal.",
                "Maintain silence inside reserve zones and never feed or approach wildlife.",
                "Avoid plastic litter; carry reusable water bottles.",
            ],
            "months": months,
        }

    if cat == "Beach & Coast":
        return {
            "ticketing": (0, 0, 0, 0, False),
            "timings": ("00:00", "23:59", "None", "Not available"),
            "duration": 3,
            "best_time_of_day": "Early morning or golden hour (4:30–6:30 PM) for pleasant temperatures and sunsets",
            "crowd_level": "Moderate to high in winter weekends; quiet on weekday mornings",
            "suitable_for": ["Couples", "Families", "Solo Travelers", "Photographers"],
            "accessibility": "Easy access to shoreline promenades; soft sand requires assistance for wheelchairs",
            "dress_code": "Light coastal wear and sun protection; modest clothing away from the beachfront",
            "scam_alerts": ["Unregulated water-sports operators without safety gear", "Inflated shack/parking charges during peak week"],
            "tips": [
                "Check tide timings and lifeguard flags before swimming.",
                "Carry reef-safe sunscreen, sunglasses, and drinking water.",
                "Choose authorized operators for boat trips or water sports.",
            ],
            "months": months,
        }

    if cat == "Hill Station":
        return {
            "ticketing": (0, 0, 0, 0, False),
            "timings": ("00:00", "23:59", "None", "Not available"),
            "duration": 8,
            "best_time_of_day": "Morning to late afternoon for clear mountain views and pleasant walks",
            "crowd_level": "High during summer school holidays and long weekends",
            "suitable_for": ["Families", "Couples", "Nature Lovers", "Photographers"],
            "accessibility": "Hilly terrain with winding roads and stepped viewpoints; cabs reach most main points",
            "dress_code": "Layered clothing and comfortable walking shoes; warm jacket in evenings and winter",
            "scam_alerts": ["Overcharging by un-metered local taxis during peak holiday weekends"],
            "tips": [
                "Start sightseeing early to avoid valley mist and highway traffic.",
                "Book accommodation in advance during May–June and December holidays.",
                "Keep light rain gear handy even outside peak monsoon months.",
            ],
            "months": months,
        }

    if cat == "Natural Landmark":
        is_wf = "waterfall" in sub_low or "waterfall" in tset
        is_cave = "cave" in sub_low or "cave" in tset
        is_peak = "mountain" in sub_low or "peak" in sub_low or "pass" in sub_low
        if is_wf or is_cave:
            tick = (20, 10, 100, 50, False)
            open_t, close_t = "07:00", "17:30"
        else:
            tick = (0, 0, 0, 0, False)
            open_t, close_t = "06:00", "18:00"
        return {
            "ticketing": tick,
            "timings": (open_t, close_t, "None", "Not available"),
            "duration": 2.5 if not is_peak else 4,
            "best_time_of_day": "Morning (7:00–11:00 AM) for clear visibility and fewer visitors",
            "crowd_level": "Low to moderate; busier on weekends and local holidays",
            "suitable_for": ["Nature Lovers", "Adventure Seekers", "Photographers", "Solo Travelers"],
            "accessibility": "Natural terrain with uneven trails; sturdy footwear needed" if (is_wf or is_peak or is_cave) else "Moderate road access to main viewpoints; natural ground around the site",
            "dress_code": "Comfortable outdoor attire, sturdy grip shoes, and weather-appropriate layers",
            "scam_alerts": ["Informal parking attendants charging arbitrary fees at remote trailheads"],
            "tips": [
                "Carry sufficient water, snacks, and cash as remote sites have limited shops or ATMs.",
                "Check local weather and road conditions before visiting, especially during monsoon.",
                "Leave no trace—pack out all waste to keep the site clean.",
            ],
            "months": months,
        }

    if cat == "Offbeat Destination":
        return {
            "ticketing": (0, 0, 0, 0, False),
            "timings": ("06:00", "18:00", "None", "Not available"),
            "duration": 4,
            "best_time_of_day": "Morning to early afternoon when local transport and light are best",
            "crowd_level": "Low year-round; peaceful offbeat experience",
            "suitable_for": ["Solo Travelers", "Offbeat Explorers", "Photographers", "Culture Seekers"],
            "accessibility": "Limited public transit and uneven rural/mountain roads; private vehicle recommended",
            "dress_code": "Modest, comfortable travel attire and good walking shoes",
            "scam_alerts": ["Unverified local homestay listings online—confirm directly via state tourism or locals"],
            "tips": [
                "Download offline maps before departure as mobile network coverage may be patchy.",
                "Carry cash as ATMs and UPI connectivity can be limited in remote areas.",
                "Respect local customs and ask permission before photographing residents.",
            ],
            "months": months,
        }

    return {
        "ticketing": (0, 0, 0, 0, False),
        "timings": ("08:00", "18:00", "None", "Not available"),
        "duration": 2,
        "best_time_of_day": "Morning (8:00–11:00 AM) or late afternoon (3:30–6:00 PM)",
        "crowd_level": "Moderate; higher on weekends and holidays",
        "suitable_for": ["Solo Travelers", "Families", "Photographers"],
        "accessibility": "Standard road access; check on-site pathways for wheelchair suitability",
        "dress_code": "Comfortable clothing and walking shoes",
        "scam_alerts": ["Unmetered autos or taxis quoting inflated fares—agree on fare beforehand"],
        "tips": [
            "Check local opening hours and any permit requirements before setting out.",
            "Carry water, light snacks, and small cash denominations.",
            "Combine with nearby attractions in the same district to optimize travel time.",
        ],
        "months": months,
    }


def load_travelmate_ne() -> dict[str, Any]:
    src = TRAVELMATE_PY.read_text(encoding="utf-8")
    src = src.split("# SAVE ALL FILES")[0]
    src = "\n".join(l for l in src.splitlines() if not l.startswith("os.makedirs"))
    ns: dict[str, Any] = {}
    exec(src, ns)
    return ns


def build_unified_dataset() -> None:
    print("1/6 Loading TravelMateNE embedded datasets...")
    tm = load_travelmate_ne()
    tm_states = {norm_state(s["name"]): s for s in tm.get("states", [])}
    tm_foods_by_state: dict[str, list[str]] = defaultdict(list)
    for fi in tm.get("food_items", []):
        st = norm_state(fi.get("state", ""))
        if fi.get("name") and fi["name"] not in tm_foods_by_state[st]:
            tm_foods_by_state[st].append(fi["name"])
    for st, foods in tm_foods_by_state.items():
        if st in STATE_META:
            # Put authentic TravelMateNE dishes first
            merged = list(dict.fromkeys(foods + STATE_META[st]["food"]))
            STATE_META[st]["food"] = merged[:5]

    print("2/6 Loading OFFBEAT datasets...")
    india_tourism = json.loads((OFFBEAT_DIR / "india_tourism_dataset.json").read_text(encoding="utf-8-sig"))
    hidden_states = json.loads((OFFBEAT_DIR / "hidden_places_states.json").read_text(encoding="utf-8-sig"))
    hidden_uts = json.loads((OFFBEAT_DIR / "hidden_places_territories.json").read_text(encoding="utf-8-sig"))

    # Compute real state-level cost medians/averages from india_tourism_dataset.json
    state_cost_samples: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    it_by_key: dict[str, dict[str, Any]] = {}
    it_by_state: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for rec in india_tourism:
        st = norm_state(rec.get("state", ""))
        rec["_norm_state"] = st
        it_by_state[st].append(rec)
        dname = rec.get("destination_name") or rec.get("district") or ""
        k = f"{st.lower()}::{norm_name(dname)}"
        it_by_key[k] = rec
        for tier, key_prefix in [("budget_category", "b"), ("mid_range_category", "m"), ("luxury_category", "l")]:
            td = rec.get(tier) or {}
            fr = avg_range(td.get("food_range"))
            ar = avg_range(td.get("accommodation_range"))
            if fr:
                state_cost_samples[st][f"{key_prefix}_food"].append(fr)
            if ar:
                state_cost_samples[st][f"{key_prefix}_accom"].append(ar)

    # Update STATE_META costs with data-backed averages from india_tourism_dataset.json
    for st, bucket in state_cost_samples.items():
        if st not in STATE_META:
            continue
        def mean_or(k: str, fallback: float) -> float:
            vals = bucket.get(k)
            return sum(vals) / len(vals) if vals else fallback

        bf = mean_or("b_food", STATE_META[st]["food_costs"][0] * 2.2)
        mf = mean_or("m_food", STATE_META[st]["food_costs"][1] * 2.2)
        lf = mean_or("l_food", STATE_META[st]["food_costs"][2] * 2.2)
        # Convert daily food range (~2-3 meals) to per-meal realistic INR rounded to nearest 10/50
        STATE_META[st]["food_costs"] = (
            max(100, int(round((bf / 2.0) / 10) * 10)),
            max(250, int(round((mf / 1.8) / 50) * 50)),
            max(800, int(round((lf / 1.4) / 100) * 100)),
        )
        ba = mean_or("b_accom", STATE_META[st]["accom_costs"][0])
        ma = mean_or("m_accom", STATE_META[st]["accom_costs"][1])
        la = mean_or("l_accom", STATE_META[st]["accom_costs"][2])
        STATE_META[st]["accom_costs"] = (
            max(600, int(round(ba / 100) * 100)),
            max(1800, int(round(ma / 100) * 100)),
            max(5000, int(round(la / 500) * 500)),
        )

    print("3/6 Loading and merging all place records across every source...")
    # Unified intermediate dict keyed by (state.lower(), norm_name(name))
    records: dict[str, dict[str, Any]] = {}
    skipped_files: list[str] = []
    source_counts = defaultdict(int)

    def upsert(key: str, data: dict[str, Any], source_label: str) -> None:
        source_counts[source_label] += 1
        if key not in records:
            records[key] = data
            return
        cur = records[key]
        # Merge conservatively: keep richer non-empty values
        if len(data.get("description", "")) > len(cur.get("description", "")):
            cur["description"] = data["description"]
        if not cur.get("district") and data.get("district"):
            cur["district"] = data["district"]
        if cur.get("lat") is None and data.get("lat") is not None:
            cur["lat"] = data["lat"]
            cur["lon"] = data["lon"]
        # Merge tags & facts preserving order & uniqueness
        for list_key in ("tags", "facts", "suitable_for", "local_tips", "nearby_attractions", "languages", "food", "months"):
            if data.get(list_key):
                existing = cur.get(list_key) or []
                seen = {x.lower() for x in existing if isinstance(x, str)}
                for item in data[list_key]:
                    if isinstance(item, str) and item.lower() not in seen:
                        existing.append(item)
                        seen.add(item.lower())
                cur[list_key] = existing
        # Prefer curated rich metadata fields
        for k in (
            "raw_category", "accessibility", "crowd_level", "nearest_airport",
            "nearest_railway_station", "best_time_of_day", "duration",
            "safety_rating", "dress_code", "scam_alerts", "food_costs",
            "accom_costs", "permit_note", "booking_url",
        ):
            if data.get(k) and not cur.get(k):
                cur[k] = data[k]
        # Always let curated sources overwrite generic descriptions/category if richer
        if source_label in ("india_tourism_dataset", "travelmate_ne", "hidden_places"):
            if data.get("accessibility"):
                cur["accessibility"] = data["accessibility"]
            if data.get("crowd_level"):
                cur["crowd_level"] = data["crowd_level"]
            if data.get("nearest_airport"):
                cur["nearest_airport"] = data["nearest_airport"]
            if data.get("nearest_railway_station"):
                cur["nearest_railway_station"] = data["nearest_railway_station"]
            if data.get("food_costs"):
                cur["food_costs"] = data["food_costs"]
            if data.get("accom_costs"):
                cur["accom_costs"] = data["accom_costs"]
            if data.get("duration"):
                cur["duration"] = data["duration"]

    # Source A: Indian-places/data/places/*.json
    for fpath in sorted(PLACES_DIR.glob("*.json")):
        raw_text = fpath.read_text(encoding="utf-8", errors="replace")
        try:
            items = json.loads(raw_text)
        except json.JSONDecodeError:
            skipped_files.append(fpath.name)
            print(f"  [WARN] Skipping invalid/placeholder JSON file: {fpath.name} ({len(raw_text)} bytes)")
            continue
        if not isinstance(items, list):
            continue
        for p in items:
            if not isinstance(p, dict) or not p.get("name"):
                continue
            st = norm_state(p.get("state", ""))
            nm = str(p["name"]).strip()
            coords = p.get("coordinates") or {}
            lat = coords.get("lat")
            lon = coords.get("lon", coords.get("lng"))
            facts = [str(x).strip() for x in (p.get("facts") or []) if str(x).strip()]
            tags = [str(x).strip() for x in (p.get("tags") or []) if str(x).strip()]
            dist = parse_district_from_facts(facts, st)
            key = f"{st.lower()}::{norm_name(nm)}"
            upsert(
                key,
                {
                    "name": nm,
                    "state": st,
                    "district": dist,
                    "raw_category": str(p.get("category", "other")),
                    "description": str(p.get("description", "")).strip(),
                    "tags": tags,
                    "facts": facts,
                    "lat": float(lat) if isinstance(lat, (int, float)) else None,
                    "lon": float(lon) if isinstance(lon, (int, float)) else None,
                },
                "places_json",
            )

    # Source B: OFFBEAT hidden_places_states.json & hidden_places_territories.json
    for item in hidden_states + hidden_uts:
        st = norm_state(item.get("state", ""))
        nm = str(item.get("name", "")).strip()
        if not nm:
            continue
        coords = item.get("coordinates") or {}
        lat = coords.get("lat")
        lon = coords.get("lng", coords.get("lon"))
        tags = ["offbeat"]
        for k in ("region_type", "tourism_type"):
            if item.get(k):
                for part in re.split(r"[,&/]", str(item[k])):
                    pt = part.strip().lower().replace(" ", "-")
                    if pt and pt not in tags:
                        tags.append(pt)
        if item.get("family_friendly"):
            tags.append("family-friendly")
        acts = item.get("activities") or []
        facts = []
        if item.get("region_type"):
            facts.append(f"Known as a {item['region_type']} destination in {st}.")
        if item.get("rating"):
            facts.append(f"Average traveler rating: {item['rating']}/5.")
        if acts:
            facts.append("Popular activities: " + ", ".join(acts) + ".")
        suit = ["Offbeat Explorers", "Nature Lovers", "Photographers"]
        if item.get("family_friendly"):
            suit.append("Families")
        crowd = str(item.get("crowd_level", "")).strip()
        crowd_desc = f"{crowd} (offbeat destination)" if crowd else "Low year-round"
        acc = f"Transport access rated {item['transport_access']}" if item.get("transport_access") else ""
        budget_costs = None
        br = str(item.get("budget_range", ""))
        nums = [int(x) for x in re.findall(r"\d+", br)]
        if len(nums) >= 2:
            mid_daily = (nums[0] + nums[1]) / 2
            budget_costs = (max(800, int(round(mid_daily * 0.45 / 100) * 100)), int(round(mid_daily * 0.85 / 100) * 100), int(round(mid_daily * 2.5 / 500) * 500))
        key = f"{st.lower()}::{norm_name(nm)}"
        upsert(
            key,
            {
                "name": nm,
                "state": st,
                "district": str(item.get("district", "")).strip(),
                "raw_category": "offbeat",
                "description": str(item.get("description", "")).strip(),
                "tags": tags,
                "facts": facts,
                "lat": float(lat) if isinstance(lat, (int, float)) else None,
                "lon": float(lon) if isinstance(lon, (int, float)) else None,
                "months": parse_months_from_text(item.get("best_season")),
                "crowd_level": crowd_desc,
                "suitable_for": suit,
                "accessibility": acc,
                "accom_costs": budget_costs,
            },
            "hidden_places",
        )

    # Source C: OFFBEAT india_tourism_dataset.json (100 major curated destinations)
    for rec in india_tourism:
        st = rec["_norm_state"]
        nm = str(rec.get("destination_name") or rec.get("district") or st).strip()
        coords = rec.get("coordinates") or {}
        lat = coords.get("latitude")
        lon = coords.get("longitude")
        na = rec.get("nearest_airport") or {}
        nr = rec.get("nearest_railway_station") or {}
        airport_str = f"{na['name']} ({na['distance_km']} km)" if na.get("name") and na.get("distance_km") is not None else ""
        rail_str = f"{nr['name']} ({nr['distance_km']} km)" if nr.get("name") and nr.get("distance_km") is not None else ""

        tags = [str(t).lower().replace("_", "-") for t in (rec.get("trip_types") or [])][:8]
        facts = []
        if rec.get("altitude_m") is not None:
            facts.append(f"Located at an altitude of about {rec['altitude_m']} m.")
        if rec.get("unique_experiences"):
            facts.append(str(rec["unique_experiences"]))
        if rec.get("local_culture"):
            facts.append(str(rec["local_culture"]))
        if rec.get("festivals_events"):
            facts.append(f"Major festivals & events: {rec['festivals_events']}")

        bc = rec.get("budget_category") or {}
        mc = rec.get("mid_range_category") or {}
        lc = rec.get("luxury_category") or {}
        f_costs = None
        a_costs = None
        if avg_range(bc.get("food_range")) and avg_range(mc.get("food_range")) and avg_range(lc.get("food_range")):
            f_costs = (
                max(100, int(round((avg_range(bc["food_range"]) / 2.0) / 10) * 10)),
                max(250, int(round((avg_range(mc["food_range"]) / 1.8) / 50) * 50)),
                max(800, int(round((avg_range(lc["food_range"]) / 1.4) / 100) * 100)),
            )
        if avg_range(bc.get("accommodation_range")) and avg_range(mc.get("accommodation_range")) and avg_range(lc.get("accommodation_range")):
            a_costs = (
                max(600, int(round(avg_range(bc["accommodation_range"]) / 100) * 100)),
                max(1800, int(round(avg_range(mc["accommodation_range"]) / 100) * 100)),
                max(5000, int(round(avg_range(lc["accommodation_range"]) / 500) * 500)),
            )

        ideal_for = [str(x).replace("_", " ").title() for x in (rec.get("ideal_for") or [])]
        sr_num = rec.get("safety_rating")
        sr_str = "High" if isinstance(sr_num, (int, float)) and sr_num >= 7 else "Moderate"
        tips = []
        if rec.get("special_considerations"):
            tips.append(str(rec["special_considerations"]))
        if rec.get("suggested_itinerary"):
            tips.append("Suggested itinerary: " + str(rec["suggested_itinerary"]))
        if rec.get("sustainability_notes"):
            tips.append(str(rec["sustainability_notes"]))

        raw_cat = "heritage"
        tl = " ".join(tags)
        if "beach" in tl:
            raw_cat = "beach"
        elif "hill-station" in tl or "mountain" in tl:
            raw_cat = "hill-station"
        elif "wildlife" in tl or "tiger" in tl:
            raw_cat = "wildlife"
        elif "pilgrimage" in tl or "spiritual" in tl:
            raw_cat = "spiritual"
        elif "offbeat" in tl:
            raw_cat = "offbeat"
        elif "nature" in tl or "backwaters" in tl:
            raw_cat = "nature"

        district_raw = str(rec.get("district", "")).strip()
        if "multiple" in district_raw.lower():
            m_paren = re.search(r"\(([^,)]+)", district_raw)
            district_clean = m_paren.group(1).strip() if m_paren else ""
            if district_clean.lower() == "kasargod":
                district_clean = "Kasaragod"
            if not district_clean and "mathura" in nm.lower():
                district_clean = "Mathura"
        else:
            district_clean = re.sub(r"\s+region$", "", district_raw.split(",")[0].strip(), flags=re.I)

        nearby = list(dict.fromkeys((rec.get("primary_attractions") or []) + (rec.get("hidden_gems") or [])))[:3]
        key = f"{st.lower()}::{norm_name(nm)}"
        upsert(
            key,
            {
                "name": nm,
                "state": st,
                "district": district_clean,
                "raw_category": raw_cat,
                "description": str(rec.get("unique_experiences") or rec.get("user_reviews_summary") or f"{nm} is a prominent destination in {st}.").strip(),
                "tags": tags,
                "facts": facts,
                "lat": float(lat) if isinstance(lat, (int, float)) else None,
                "lon": float(lon) if isinstance(lon, (int, float)) else None,
                "nearest_airport": airport_str,
                "nearest_railway_station": rail_str,
                "food": list(rec.get("local_cuisine_must_try") or []),
                "languages": list(rec.get("language_spoken") or []),
                "food_costs": f_costs,
                "accom_costs": a_costs,
                "duration": parse_duration_hours(f"{rec.get('ideal_days', 2)} days", 16),
                "crowd_level": f"Peak during {rec['peak_tourist_season']}" if rec.get("peak_tourist_season") else "",
                "suitable_for": ideal_for,
                "accessibility": f"Rated {rec['accessibility']}; road connectivity: {rec.get('road_connectivity', 'Good')}" if rec.get("accessibility") else "",
                "safety_rating": sr_str,
                "dress_code": str(rec.get("local_customs") or ""),
                "scam_alerts": [str(rec["safety_notes"])] if rec.get("safety_notes") else [],
                "local_tips": tips,
                "nearby_attractions": nearby,
                "permit_note": str(rec["permits_details"]) if rec.get("permits_required") and rec.get("permits_details") else "",
            },
            "india_tourism_dataset",
        )

    # Source D: TravelMateNE destinations (53) + hidden_gems (22) — restores Assam & enriches NE India!
    for dest in tm.get("destinations", []):
        st = norm_state(dest.get("state", ""))
        nm = str(dest.get("name", "")).strip()
        if not nm:
            continue
        desc = " ".join(x for x in [dest.get("short_description", ""), dest.get("detailed_description", "")] if x).strip()
        facts = []
        if dest.get("activities"):
            facts.append("Key activities: " + ", ".join(dest["activities"]) + ".")
        if dest.get("precautions"):
            facts.append("Visitor note: " + str(dest["precautions"]))
        permit_note = ""
        if st in tm_states and tm_states[st].get("permit_required"):
            permit_note = str(tm_states[st].get("permit_details", ""))
        key = f"{st.lower()}::{norm_name(nm)}"
        upsert(
            key,
            {
                "name": nm,
                "state": st,
                "district": str(dest.get("district", "")).split("&")[0].strip(),
                "raw_category": str(dest.get("category", "nature")).lower(),
                "description": desc,
                "tags": [str(dest.get("category", "nature")).lower().replace(" ", "-")] + [a.lower().replace(" ", "-") for a in (dest.get("activities") or [])[:4]],
                "facts": facts,
                "lat": float(dest["latitude"]) if isinstance(dest.get("latitude"), (int, float)) else None,
                "lon": float(dest["longitude"]) if isinstance(dest.get("longitude"), (int, float)) else None,
                "months": parse_months_from_text(dest.get("best_season")),
                "duration": parse_duration_hours(dest.get("duration"), 6),
                "accessibility": str(dest.get("accessibility", "")),
                "suitable_for": list(dest.get("traveller_types") or []),
                "local_tips": [str(dest["precautions"])] if dest.get("precautions") else [],
                "permit_note": permit_note,
            },
            "travelmate_ne",
        )

    for hg in tm.get("hidden_gems", []):
        st = norm_state(hg.get("state", ""))
        nm = str(hg.get("name", "")).strip()
        if not nm:
            continue
        desc = " ".join(x for x in [hg.get("description", ""), hg.get("why_worth_visiting", "")] if x).strip()
        facts = []
        if hg.get("activities"):
            facts.append("Activities: " + ", ".join(hg["activities"]) + ".")
        if hg.get("responsible_tourism"):
            facts.append("Responsible tourism: " + str(hg["responsible_tourism"]))
        key = f"{st.lower()}::{norm_name(nm)}"
        upsert(
            key,
            {
                "name": nm,
                "state": st,
                "district": "",
                "raw_category": "offbeat",
                "description": desc,
                "tags": ["offbeat", "lesser-known"] + [a.lower().replace(" ", "-") for a in (hg.get("activities") or [])[:3]],
                "facts": facts,
                "lat": None,
                "lon": None,
                "accessibility": str(hg.get("accessibility", "")),
                "local_tips": [str(hg["responsible_tourism"])] if hg.get("responsible_tourism") else [],
                "permit_note": str(tm_states[st].get("permit_details", "")) if st in tm_states and tm_states[st].get("permit_required") else "",
            },
            "travelmate_ne_hidden",
        )

    print(f"  Merged into {len(records)} unique records from sources: {dict(source_counts)}")

    # -----------------------------------------------------------------------
    # 4/6 Build Spatial Grid Index per State for:
    #     (a) real nearby_attractions (3 closest places in same state)
    #     (b) real district inference (nearest district-tagged neighbor within 40 km)
    # -----------------------------------------------------------------------
    print("4/6 Building spatial grid index for districts & nearby attractions...")
    CELL = 0.25  # ~28 km latitude cell
    state_grid: dict[str, dict[tuple[int, int], list[tuple[str, str, float, float, str]]]] = defaultdict(lambda: defaultdict(list))
    for k, r in records.items():
        if r.get("lat") is not None and r.get("lon") is not None:
            st = r["state"]
            cell = (int(r["lat"] // CELL), int(r["lon"] // CELL))
            state_grid[st][cell].append((k, r["name"], r["lat"], r["lon"], r.get("district", "")))

    def spatial_neighbors(key: str, st: str, lat: float, lon: float) -> tuple[str, list[str]]:
        grid = state_grid.get(st)
        if not grid:
            return "", []
        cx, cy = int(lat // CELL), int(lon // CELL)
        cands: list[tuple[float, str, str]] = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for nk, nnm, nlat, nlon, ndist in grid.get((cx + dx, cy + dy), ()):
                    if nk == key:
                        continue
                    # Fast equirectangular distance approximation (accurate within <50km)
                    dlat = (nlat - lat) * 111.0
                    dlon = (nlon - lon) * 111.0 * math.cos(math.radians(lat))
                    d2 = dlat * dlat + dlon * dlon
                    cands.append((d2, nnm, ndist))
        cands.sort(key=lambda x: x[0])
        inferred_dist = ""
        nearby: list[str] = []
        seen_names = {norm_name(records[key]["name"])}
        for d2, nnm, ndist in cands:
            if not inferred_dist and ndist and d2 <= 40.0 * 40.0:
                inferred_dist = ndist
            nn = norm_name(nnm)
            if len(nearby) < 3 and nn and nn not in seen_names:
                nearby.append(nnm)
                seen_names.add(nn)
            if inferred_dist and len(nearby) >= 3:
                break
        return inferred_dist, nearby

    # Also build a fallback list of top places per state for records without coordinates
    state_fallback_nearby: dict[str, list[str]] = defaultdict(list)
    for k, r in records.items():
        st = r["state"]
        if len(state_fallback_nearby[st]) < 6:
            state_fallback_nearby[st].append(r["name"])

    # -----------------------------------------------------------------------
    # 5/6 Build final schema-compliant JSON records with deep enrichment
    # -----------------------------------------------------------------------
    print("5/6 Enriching and generating target JSON schema records...")
    seq_counters: dict[tuple[str, str], int] = defaultdict(int)
    reserved_ids: set[str] = {ov["id"] for ov in CURATED_OVERRIDES.values()}
    output_list: list[dict[str, Any]] = []
    stats = defaultdict(int)

    # Sort deterministically: state, district, name
    sorted_items = sorted(records.items(), key=lambda kv: (kv[1]["state"], kv[1].get("district", "ZZZ"), kv[1]["name"]))

    for key, r in sorted_items:
        # Exact canonical override (e.g., Amber Fort -> IND_RJ_JAI_001)
        if key in CURATED_OVERRIDES:
            ov = CURATED_OVERRIDES[key]
            output_list.append({
                "id": ov["id"],
                "name": ov["name"],
                "state": r["state"],
                "district": ov["district"],
                "category": ov["category"],
                "sub_categories": ov["sub_categories"],
                "description": ov["description"],
                "tags": ov["tags"],
                "facts": ov["facts"],
                "ticketing": ov["ticketing"],
                "food_cost": ov["food_cost"],
                "accommodation_cost_per_night": ov["accommodation_cost_per_night"],
                "timings": ov["timings"],
                "visit_logistics": ov["visit_logistics"],
                "location": ov["location"],
                "tourist_profile": ov["tourist_profile"],
                "local_tips": ov["local_tips"],
                "safety_and_etiquette": ov["safety_and_etiquette"],
                "nearby_attractions": ov["nearby_attractions"],
            })
            stats["curated_override"] += 1
            continue

        st = r["state"]
        meta = STATE_META.get(st, DEFAULT_META)
        st_code = STATE_CODES.get(st, "IN")
        lat, lon = r.get("lat"), r.get("lon")

        inferred_dist = ""
        inferred_nearby: list[str] = []
        if lat is not None and lon is not None:
            inferred_dist, inferred_nearby = spatial_neighbors(key, st, lat, lon)
            stats["with_coords"] += 1
        else:
            stats["without_coords"] += 1

        district = r.get("district") or inferred_dist or meta["default_district"]
        if r.get("district"):
            stats["dist_direct"] += 1
        elif inferred_dist:
            stats["dist_spatial"] += 1
        else:
            stats["dist_state_default"] += 1

        d_code = district_code(district)
        while True:
            seq_counters[(st_code, d_code)] += 1
            rec_id = f"IND_{st_code}_{d_code}_{seq_counters[(st_code, d_code)]:03d}"
            if rec_id not in reserved_ids:
                break
        reserved_ids.add(rec_id)

        cat, sub_cats = map_category_and_subcats(r.get("raw_category", ""), r.get("tags", []), r["name"], r.get("description", ""))
        defs = category_defaults(cat, sub_cats, st, r.get("tags", []))

        # Airport & railway via real Haversine distance when coords exist
        if lat is not None and lon is not None:
            n_air = r.get("nearest_airport") or nearest_hub(lat, lon, AIRPORTS)
            n_rail = r.get("nearest_railway_station") or nearest_hub(lat, lon, RAILWAY_STATIONS)
        else:
            n_air = r.get("nearest_airport") or meta["airport"]
            n_rail = r.get("nearest_railway_station") or meta["railway"]

        # Costs
        fc = r.get("food_costs") or meta["food_costs"]
        ac = r.get("accom_costs") or meta["accom_costs"]
        foods = r.get("food") or meta["food"]

        # Ticketing
        ia, ist, fa, fst, comp = defs["ticketing"]

        # Description & Facts guarantees (no empty strings/lists)
        desc = r.get("description") or f"{r['name']} is a {cat.lower()} located in {district}, {st}, India."
        facts = list(r.get("facts") or [])
        if not facts:
            facts = [f"Located in {district} district, {st}.", f"Categorized as {cat} ({', '.join(sub_cats)})."]
        permit_note = r.get("permit_note") or meta.get("permit_note")
        if permit_note and not any("permit" in fx.lower() for fx in facts):
            facts.append(permit_note)

        tips = list(dict.fromkeys((r.get("local_tips") or []) + defs["tips"]))[:4]
        if permit_note and not any("permit" in tp.lower() for tp in tips):
            tips.insert(0, permit_note)
            tips = tips[:4]

        nearby = r.get("nearby_attractions") or inferred_nearby
        if not nearby:
            nearby = [x for x in state_fallback_nearby[st] if norm_name(x) != norm_name(r["name"])][:3]

        tags = list(dict.fromkeys([t.lower() for t in (r.get("tags") or []) if t]))
        if not tags:
            tags = [cat.lower().replace(" & ", "-").replace(" ", "-")]

        out_rec = {
            "id": rec_id,
            "name": r["name"],
            "state": st,
            "district": district,
            "category": cat,
            "sub_categories": sub_cats,
            "description": desc,
            "tags": tags,
            "facts": facts,
            "ticketing": {
                "currency": "INR",
                "indian_adult": safe_int(ia, 0),
                "indian_student": safe_int(ist, 0),
                "foreign_adult": safe_int(fa, 0),
                "foreign_student": safe_int(fst, 0),
                "composite_ticket_available": bool(comp),
                "online_booking_url": r.get("booking_url") or meta["booking_url"],
                "last_updated": LAST_UPDATED,
            },
            "food_cost": {
                "currency": "INR",
                "budget_meal_per_person": safe_int(fc[0], 150),
                "mid_range_meal_per_person": safe_int(fc[1], 500),
                "fine_dining_per_person": safe_int(fc[2], 1500),
                "must_try_local_food": foods[:4],
            },
            "accommodation_cost_per_night": {
                "currency": "INR",
                "budget": safe_int(ac[0], 1000),
                "mid_range": safe_int(ac[1], 3000),
                "luxury": safe_int(ac[2], 9000),
            },
            "timings": {
                "opening_time": defs["timings"][0],
                "closing_time": defs["timings"][1],
                "closed_on": defs["timings"][2],
                "light_and_sound_show": defs["timings"][3],
            },
            "visit_logistics": {
                "recommended_duration_hours": r.get("duration") or defs["duration"],
                "best_time_to_visit_months": r.get("months") or defs["months"],
                "best_time_of_day": r.get("best_time_of_day") or defs["best_time_of_day"],
                "crowd_level": r.get("crowd_level") or defs["crowd_level"],
            },
            "location": {
                "latitude": round(lat, 5) if lat is not None else None,
                "longitude": round(lon, 5) if lon is not None else None,
                "nearest_airport": n_air,
                "nearest_railway_station": n_rail,
                "local_transport_options": meta["transport"],
            },
            "tourist_profile": {
                "suitable_for": r.get("suitable_for") or defs["suitable_for"],
                "accessibility": r.get("accessibility") or defs["accessibility"],
                "languages_spoken": r.get("languages") or meta["languages"],
            },
            "local_tips": tips,
            "safety_and_etiquette": {
                "safety_rating": r.get("safety_rating") or meta["safety"],
                "dress_code": r.get("dress_code") or defs["dress_code"],
                "scam_alerts": r.get("scam_alerts") or defs["scam_alerts"],
            },
            "nearby_attractions": nearby[:3],
        }
        output_list.append(out_rec)

    print(f"6/6 Writing {len(output_list)} unified records to {OUTPUT_FILE}...")
    with OUTPUT_FILE.open("w", encoding="utf-8") as fh:
        json.dump(output_list, fh, ensure_ascii=False, indent=2)

    size_mb = OUTPUT_FILE.stat().st_size / (1024 * 1024)
    print(f"\nDONE! File size: {size_mb:.2f} MB")
    print("Total records written:", len(output_list))
    print("Unique states/UTs:", len({x["state"] for x in output_list}))
    print("Stats:", dict(stats))
    print("Skipped/corrupted source files:", skipped_files)


if __name__ == "__main__":
    build_unified_dataset()
