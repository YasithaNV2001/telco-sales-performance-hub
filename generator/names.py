"""Word lists for fictional partner, person and business names."""

PARTNER_NAME_STEMS = (
    "Apex", "Bluewave", "Coral", "Crestline", "Deltaview", "Evergreen", "Falcon", "Goldleaf",
    "Harbourline", "Horizon", "Indigo", "Jadestone", "Keystone", "Lagoon", "Lotus", "Meridian",
    "Monsoon", "Northstar", "Orchid", "Pinnacle", "Quantum", "Redwood", "Sapphire", "Summit",
    "Teakwood", "Unity", "Vantage", "Westbay", "Zenith", "Cinnamon", "Ironwood", "Silverline",
)

PARTNER_NAME_TYPES = (
    "Communications", "Business Solutions", "Telecom Services", "Networks", "Digital",
)

FIRST_NAMES = (
    "Nimal", "Kasun", "Dilani", "Tharushi", "Ruwan", "Upeksha", "Sanjeewa", "Ishara", "Nadeesha",
    "Pradeep", "Harsha", "Malsha", "Kavindu", "Sachini", "Thilina", "Anjali", "Suresh", "Priyanka",
    "Arjun", "Kavitha", "Rajesh", "Fathima", "Rizwan", "Ayesha", "Imran", "Shalini", "Dinuka",
    "Hiruni", "Lahiru", "Nuwan", "Gayani", "Chathura", "Madhavi", "Janaka", "Roshan", "Sewwandi",
)

LAST_NAMES = (
    "Perera", "Fernando", "de Silva", "Jayasinghe", "Gunawardena", "Herath", "Wijesinghe",
    "Rathnayake", "Abeysekara", "Ekanayake", "Weerasinghe", "Samarasinghe", "Liyanage", "Pathiraja",
    "Ranasinghe", "Hettiarachchi", "Gamage", "Kodikara", "Nanayakkara", "Wanigasekara",
    "Amarasinghe", "Senaratne", "Munasinghe", "Sivakumar", "Rajendran", "Krishnan", "Ganeshan",
    "Thambipillai", "Mohamed", "Nizar", "Farook", "Marikkar",
)

BUSINESS_PREFIXES = (
    "Sunrise", "Lakeside", "Golden", "Hilltop", "Green Valley", "Royal", "Ocean", "Silver", "Palm",
    "Lotus", "Blue Sky", "Island", "Spice", "Citylink", "Unity", "Star", "Pearl", "Diamond",
    "Rainbow", "New Era", "Prime", "Metro", "Galaxy", "Liberty", "Heritage", "Crown", "Victory",
    "Emerald", "Amber", "Harbour", "Riverside", "Mountain", "Lighthouse", "Sunset", "Morning Star",
    "Serendib", "Coconut Grove", "Lagoon", "Peacock", "Cinnamon",
)

# Business-type words per industry; keys must match config.INDUSTRY_SHARES.
INDUSTRY_NOUNS = {
    "Retail": ("Traders", "Stores", "Mart", "Supermarket", "Hardware", "Textiles"),
    "Hospitality": ("Hotel", "Restaurant", "Guest House", "Cafe", "Resort", "Bakery"),
    "Manufacturing": ("Industries", "Garments", "Packaging", "Engineering Works", "Printers", "Foods"),
    "Healthcare": ("Pharmacy", "Medical Centre", "Hospital", "Dental Clinic", "Laboratories", "Opticians"),
    "Education": ("Academy", "International School", "Institute", "Learning Centre", "College", "Tuition Centre"),
    "Financial services": ("Finance", "Investments", "Insurance Brokers", "Credit", "Leasing", "Capital"),
    "Logistics": ("Logistics", "Transport", "Freight", "Couriers", "Shipping", "Distributors"),
    "Professional services": ("Consultants", "Associates", "Law Chambers", "Accountants", "Architects", "Agency"),
    "Construction": ("Constructions", "Builders", "Engineering", "Developers", "Interiors", "Contractors"),
    "Agriculture": ("Plantations", "Agro", "Estates", "Farms", "Exports", "Seeds"),
}
