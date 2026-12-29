"""Deterministic fictional business identities for the RaahiFin demonstration.

The names are plausible combinations, not a directory of real companies or people.
No real account, phone number or payable UPI address is generated.
"""
CITIES = ("Bengaluru","Mumbai","Delhi","Chennai","Hyderabad","Pune","Kolkata","Ahmedabad","Jaipur","Nagpur")
# One distinct transport-business stem per city and ownership group.
COMPANY_STEMS = (
    ("Kaveri Meridian","Nandi Crest","Sampige Transit","Malnad Swift","Tungabhadra Link","Hoysala Route","Hemavathi Cargo","Sandal Ridge","Bannergate","Sharavathi Bridge"),
    ("Konkan Crest","Raigad Link","Saptasagar Transit","Vasai Horizon","Mahalaxmi Trail","Harbour Cross","Palghar Swift","Ratnagiri Connect","Karjat Valley","Maratha Freight"),
    ("Aravali Northway","Yamuna Crest","Indraprastha Link","Ridgeview Transit","Saraswati Route","Nirman Highway","Ashoka Junction","Saket Trail","Rohini Express","Uday North"),
    ("Vaigai Crossroads","Palar Connect","Marina Freight","Mylapore Link","Chola Transit","Ponni Crest","Kanchi Route","Vellore Swift","Sangam South","Thendral Trail"),
    ("Deccan Aangan","Musinadi Crest","Golconda Link","Kakatiya Routes","Charminar Transit","Manjeera Freight","Pragathi Swift","Srisailam Trail","Godavari Connect","Telangana Horizon"),
    ("Sahyadri Traverse","Bhima Crest","Mulshi Route","Shivneri Link","Sinhagad Transit","Maval Freight","Indrayani Swift","Pavana Trail","Tulja Connect","Western Ghatway"),
    ("Hooghly Horizon","Bengal Crest","Ganga Transit","Rupnarayan Link","Howrah Bridgeway","Duronto Route","Sundarban Freight","Subarnarekha Swift","Sagar Trail","Anubandh East"),
    ("Sabarmati Trail","Narmada Crest","Aravalli Link","Saurashtra Transit","Kankaria Route","Mahi Freight","Girnar Swift","Gujarat Gateway","Rann Connect","Navrang Corridor"),
    ("Marudhara Crest","Amber Trail","Banas Link","Mewar Transit","Rajputana Route","Shekhawati Freight","Pushkar Swift","Desert Meridian","Pinkgate Connect","Dhundhar Horizon"),
    ("Vidarbha Setu","Wardha Crest","Pench Link","Satpura Transit","Kanhan Route","Orange Trail","Wainganga Swift","Gondwana Freight","Melghat Connect","Central Meridian"),
)
COMPANY_TYPES = (
    "Roadlines","Logistics","Freight Carriers","Transport Services",
    "Highway Carriers","Cargo Movers","Express Transport","Freight Lines",
    "Road Transport","Cargo Logistics",
)
OWNER_FIRST = ("Vikram","Sanjay","Manish","Karthik","Srinivas","Nitin","Subhash","Paresh","Mahendra","Ravindra")
OWNER_LAST = ("Rao","Patil","Agarwal","Subramanian","Reddy","Deshmukh","Chatterjee","Shah","Shekhawat","Joshi")
FINANCE_FIRST = ("Anita","Meera","Rajiv","Priya","Deepa","Sandeep","Aditi","Neha","Anuj","Kavita")
FINANCE_LAST = ("Kulkarni","Mehta","Gupta","Iyer","Naidu","Jadhav","Sen","Desai","Choudhary","Bhosale")
BANKS = ("SBI","HDFC Bank","Canara Bank","ICICI Bank","Axis Bank","Bank of Baroda","Union Bank","Indian Bank")
MERCHANT_STEMS = (
    ("Nandi","Sahyadri","Vishwakarma","Sundaram","Venkata","Triveni","Bengal","Shivam","Aravali","Vidarbha"),
    ("Greenway","Coastal","Northgate","Kaveri","Deccan","Hillview","Eastern","Riverbend","Desert","Central"),
    ("Durga","Pragati","Aarav","Senthil","Lakshmi","Shree Sai","Uday","Navkar","Maruti","Ganesh"),
    ("Aarohan","Konkan","Shakti","Vetri","Pranav","Pioneer","Utkal","Shubham","Rajputana","Samruddhi"),
    ("Lakshmi","Seaview","Northpoint","Sangam","Nizam","Western","Bayview","Sardar","Pink City","Central"),
)
MERCHANT_SUFFIXES=("Truck Care","Fuel Centre","Tyre Service","Loading Services","Truck Plaza")
CUSTOMER_STEMS=("Aarohan","Pragati","Vistara","Vaidehi","Saanjh","Nirmaya","Aarunya","Navodaya","Samvahan","Sumeru")
CUSTOMER_TYPES=("Consumer Products","Agro Foods","Engineering Works","Packaging Industries","Retail Distribution","Industrial Materials")
# Registration-format demonstration identifiers. They remain fictional records.
RTO={"Bengaluru":"KA 01","Mumbai":"MH 02","Delhi":"DL 01","Chennai":"TN 02","Hyderabad":"TS 09","Pune":"MH 12","Kolkata":"WB 02","Ahmedabad":"GJ 01","Jaipur":"RJ 14","Nagpur":"MH 31"}


def company_identity(i):
    k=i-1
    city_idx=k%10
    group=(k//10)%10
    return (f"{COMPANY_STEMS[city_idx][group]} {COMPANY_TYPES[(group+city_idx)%10]}",
            f"{OWNER_FIRST[(city_idx+2*group)%10]} {OWNER_LAST[(city_idx+group)%10]}",
            f"{FINANCE_FIRST[(city_idx+2*group)%10]} {FINANCE_LAST[(city_idx+group)%10]}")


def masked_bank(i,j):
    return f"{BANKS[(i+j)%len(BANKS)]} ••{3000+j}"


def merchant_identity(i,j,city,category):
    group={"Repair":0,"Fuel":1,"Tyre":2,"Loading":3,"Parking":4}[category]
    city_idx=CITIES.index(city) if city in CITIES else j%10
    stem=MERCHANT_STEMS[group][(city_idx+(i-1)//10)%10]
    name=f"{stem} {MERCHANT_SUFFIXES[group]}"
    # The fictional handle ends in the reserved .invalid domain and cannot represent a real beneficiary.
    return name, f"rf{i:03}m{j+1:02}@raahifin.invalid"


def customer_identity(i,j):
    return f"{CUSTOMER_STEMS[(i+j-1)%len(CUSTOMER_STEMS)]} {CUSTOMER_TYPES[j%len(CUSTOMER_TYPES)]}"


def registration(i,j,city):
    group=(i-1)//10
    series=chr(65+(group//26)%26)+chr(65+group%26)
    return f"{RTO.get(city,'KA 01')} {series} {1001+j:04}"
