# Loads Indore food spots from the team's recommendations. Safe to re-run: skips shops that already exist.
import store as store_mod

COUNTRY = "India"
CITY = "Indore"

# Free-text addresses that should be grouped under a cleaner area name ("" = no area).
AREA_ALIASES = {
    "Itwariya": "Itwariya Bazar",
    "Opposite Greater Kailash Hospital": "Greater Kailash",
    "Annapurna branch": "Annapurna",
    "Lane near High Court": "High Court",
    "Krishnapura Pul": "Krishnapura",
    "Several branches": "",
}


def area_for(address):
    head = address.split(",")[0].strip()  # "Sarafa, next to Samosa Corner" -> "Sarafa"
    return AREA_ALIASES.get(head, head)


# (name, area/address, note, [(dish, dish note), ...])
SHOPS = [
    ("Prasiddha Kachori Bhandar", "Itwariya Bazar", "Famous for Bam Kachori. Cash only.", [("Bam Kachori", "The famous one")]),
    ("Ravi Alpahar", "Saket Corner", "Great for breakfast.", [("Aloo Kachori", ""), ("Poha", "")]),
    ("Jhannat Kachori", "", "", [("Kachori", "")]),
    ("Kachori Corner", "Sarafa", "", [("Kachori", "")]),
    ("Lal Balti", "Rambagh", "Original spot; some say overrated nowadays.", [("Kachori", "")]),
    ("Annapurna Sweets", "Maalganj Square", "", [("Matar Kachori", "Also called Chhod Kachori")]),
    ("Samosa Corner", "Sarafa", "", [("Samosa", "")]),
    ("Gelda Chaat House", "Dawa Bazar", "", [("Samosa", ""), ("Poha", "")]),
    ("AMB", "", "", [("Samosa", "")]),
    ("Mausa Jalebi", "Kalani Nagar", "", [("Samosa", "")]),
    ("Guru Sagar Sweets", "Gorakund", "", [("Poha", "")]),
    ("Dev Narayan", "", "", [("Poha", "")]),
    ("Prasiddh Jalebi Bhandar", "Gumasta Nagar", "", [("Poha", ""), ("Jalebi", "")]),
    ("Sharma Sweets", "Vijay Nagar", "", [("Poha", "")]),
    ("Madhuram Sweets", "56 Dukan", "Also a good Nagori Shikanji alternative.", [("Poha", ""), ("Shikanji", "")]),
    ("Head Saab Ke Pohe", "Opposite Greater Kailash Hospital", "", [("Usal Poha", "")]),
    ("Saini Usal Poha", "", "", [("Usal Poha", "")]),
    ("Raj Alpahar", "", "", [("Usal Poha", "")]),
    ("Natraj", "", "", [("Hot Dog", ""), ("Pani Puri", "")]),
    ("Lala Chaat Bhandar", "", "", [("Hot Dog", "")]),
    ("Johnny Hotdog", "56 Dukan", "", [("Hot Dog", "")]),
    ("Rajhans", "", "", [("Dal Bafle", "")]),
    ("Rajkamal", "", "", [("Dal Bafle", "")]),
    ("Neelkanth", "", "", [("Dal Bafle", "")]),
    ("Apna Sweets", "Annapurna branch", "", [("Dal Bafle", ""), ("Pani Puri", "Annapurna branch")]),
    ("Sawariya Khichdi", "Sarafa", "", [("Sabudana Khichdi", "")]),
    ("Sharma Ji", "Sarafa, near the jalebi stall", "", [("Chole Tikiya", "")]),
    ("Sangam Chaat", "Sarafa, next to Samosa Corner", "", [("Pani Puri", "")]),
    ("High Court Chaat Lane", "Lane near High Court", "Street stalls.", [("Dahi Puri", ""), ("Khasta Chaat", "")]),
    ("Janjeerwala Chouraha Pani Puri", "Janjeerwala Chouraha", "Serves hot pani puri.", [("Garam Pani Puri", "")]),
    ("Nagori Shikanji", "", "Best of the lot. Go early (by 3-4 pm) and carry cash.", [("Shikanji", "")]),
    ("JMB", "", "Backup if Nagori is closed.", [("Shikanji", "")]),
    ("Sapna Sandwich", "", "OG sandwich spot.", [("Sandwich", "")]),
    ("Ajanta Sandwich", "", "OG sandwich spot.", [("Sandwich", "")]),
    ("Sawariya Sandwich", "", "OG sandwich spot.", [("Sandwich", "")]),
    ("Tinku's", "", "", [("Cold Coffee", "")]),
    ("Joshi Dahi Bada House", "Sarafa", "", [("Dahi Bade", "")]),
    ("Bhutte Ka Kees Stall", "Sarafa", "", [("Bhutte Ka Kees", "")]),
    ("Coconut Crush Stall (Navin)", "Sarafa", "", [("Coconut Crush", "")]),
    ("Garadu Stall", "Sarafa", "", [("Garadu", "")]),
    ("Jain Garadu", "Krishnapura Pul", "", [("Garadu", "")]),
    ("Perfect Bakery", "Vijay Nagar", "", [("Baked Samosa", "")]),
    ("Lucky Bakery", "Sudama Nagar", "", [("Baked Samosa", "")]),
    ("Parag Bakery", "Several branches", "", [("Baked Samosa", "")]),
    ("Sanchi Point", "Abhay Prashal", "", [("Baked Samosa", "")]),
    ("Namo Sandwich", "Gumasta Nagar", "", [("Baked Samosa", "")]),
    ("Bhanwarilal", "", "", [("Bengali Sweets", ""), ("Sangam Barfi", ""), ("Makhan Bada", "")]),
    ("Babuseth Pedewale", "Itwariya", "", [("Makhan Bada", "")]),
    ("Sheetal Gajak", "Rajani Bhavan", "", [("Gajak", "")]),
    ("Chhota Sarafa Shahi Paratha", "Chhota Sarafa", "", [("Shahi Paratha", "")]),
    ("Vijay Chaat Bhandar", "", "", [("Khopra Patties", "")]),
]


def main():
    store = store_mod.Store()
    new = [
        {
            "name": name, "country": COUNTRY, "city": CITY, "address": address, "area": area_for(address), "lat": None, "lng": None,
            "description": note, "dishes": [{"name": d, "description": dn, "price": ""} for d, dn in dishes],
        }
        for name, address, note, dishes in SHOPS
        if not store.exists(name, COUNTRY, CITY)
    ]
    added = store.bulk_create(new) if new else 0
    print(f"Added {added} shops in {CITY}, {COUNTRY} ({len(SHOPS) - added} already existed).")


if __name__ == "__main__":
    main()
