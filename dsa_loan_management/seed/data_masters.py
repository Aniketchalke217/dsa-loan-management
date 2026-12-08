"""Static master data: loan types, document types, products, lenders, lender products and commission rules."""

P_HL_SAL = "Home Loan \u2013 Salaried"
P_HL_SEP = "Home Loan \u2013 Self Employed Professional"
P_HL_SEB = "Home Loan \u2013 Self Employed Business"
P_RESALE = "Property Resale Loan"
P_LAP_R = "Loan Against Residential Property"
P_LAP_C = "Loan Against Commercial Property"
P_BT = "Balance Transfer \u2013 Home Loan"
P_TOPUP = "Home Top-up Loan"
P_IMPR = "Home Improvement Loan"
P_PLOT = "Plot Purchase Loan"
P_CONS = "Home Construction Loan"
P_CPP = "Commercial Property Purchase Loan"
P_LRD = "Lease Rental Discounting \u2013 Legacy"

EXTRA_LOAN_TYPES = [
	("Home Improvement Loan", "Renovation, repair and extension of an existing home."),
	("Plot Purchase Loan", "Purchase of a residential plot for later construction."),
	("Home Construction Loan", "Self-construction on an owned plot, disbursed in stages."),
	("Top-up Loan", "Additional funds on an existing home loan with the same lender."),
	("Commercial Property Loan", "Purchase of shops, offices and other commercial premises."),
	("Lease Rental Discounting", "Loan against rentals from leased commercial property."),
]
LOAN_TYPE_OF = {P_HL_SAL: "Home Loan", P_HL_SEP: "Home Loan", P_HL_SEB: "Home Loan", P_RESALE: "Property Resale",
				P_LAP_R: "Loan Against Property", P_LAP_C: "Loan Against Property", P_BT: "Balance Transfer",
				P_TOPUP: "Top-up Loan", P_IMPR: "Home Improvement Loan", P_PLOT: "Plot Purchase Loan",
				P_CONS: "Home Construction Loan", P_CPP: "Commercial Property Loan", P_LRD: "Lease Rental Discounting"}

# name, category, sensitive
EXTRA_DOC_TYPES = [
	("Property Tax Receipt", "Property", 0), ("Allotment Letter", "Property", 0), ("Builder NOC", "Property", 0),
	("Electricity Bill", "Address", 0), ("Rent Agreement", "Address", 0), ("Appointment Letter", "Employment", 0),
	("Udyam Registration", "Employment", 0), ("GST Registration Certificate", "Employment", 0),
	("Cancelled Cheque", "Banking", 1), ("Form 26AS", "Income", 1), ("Foreclosure Letter", "Credit", 0),
	("Partnership Deed / MOA", "Legal", 0), ("Video KYC Consent", "Identity", 1), ("Title Search Report", "Legal", 0),
]

# kind, loan type, min, max, min tenure, max tenure, indicative rate range, description
PRODUCTS = {
	P_HL_SAL: ("sal", 500000, 50000000, 36, 360, 8.35, 9.90, "Home purchase finance for salaried borrowers with verifiable salary credits."),
	P_HL_SEP: ("sep", 500000, 50000000, 36, 300, 8.60, 10.10, "Home finance for doctors, CAs, architects and other self-employed professionals."),
	P_HL_SEB: ("seb", 500000, 30000000, 36, 300, 8.70, 10.30, "Home finance for business owners assessed on ITR and banking turnover."),
	P_RESALE: ("sal", 500000, 50000000, 36, 300, 8.50, 10.00, "Purchase of a resale flat or house from an existing owner."),
	P_LAP_R: ("lap", 1000000, 100000000, 36, 180, 9.20, 12.50, "Loan against a self-occupied or rented residential property."),
	P_LAP_C: ("lap", 2500000, 150000000, 36, 180, 9.60, 13.50, "Loan against shops, offices and commercial premises."),
	P_BT: ("bt", 500000, 50000000, 24, 300, 8.40, 9.90, "Transfer of an existing home loan to a lender with a lower rate."),
	P_TOPUP: ("sal", 200000, 20000000, 12, 240, 8.90, 10.50, "Top-up over an existing, regularly serviced home loan."),
	P_IMPR: ("sal", 100000, 5000000, 12, 180, 8.90, 10.25, "Home renovation and repair finance."),
	P_PLOT: ("sal", 500000, 20000000, 36, 180, 8.80, 10.00, "Plot purchase finance in approved layouts."),
	P_CONS: ("sal", 500000, 30000000, 36, 300, 8.45, 9.90, "Self-construction finance disbursed against construction stages."),
	P_CPP: ("seb", 2500000, 100000000, 36, 180, 9.60, 14.50, "Purchase of commercial premises for own use or rental."),
	P_LRD: ("lap", 10000000, 250000000, 36, 180, 9.50, 12.00, "Rental-backed loan; no longer offered through this desk."),
}
INACTIVE_PRODUCTS = {P_LRD}

# lender name -> (category, website, head office, default TAT days, [branches (name, code, city, state)], region labels)
LENDERS = {
	"HDFC Bank": ("Bank", "https://www.hdfcbank.com", "HDFC Bank House, Senapati Bapat Marg, Lower Parel, Mumbai 400013", 5,
				  [("Andheri East Home Loan Centre", "HDFC-MUM-014", "Mumbai", "Maharashtra"), ("Thane Naupada", "HDFC-THN-006", "Thane", "Maharashtra"),
				   ("Pune Kothrud", "HDFC-PUN-021", "Pune", "Maharashtra"), ("Nashik College Road", "HDFC-NSK-004", "Nashik", "Maharashtra")]),
	"ICICI Bank": ("Bank", "https://www.icicibank.com", "ICICI Bank Towers, Bandra Kurla Complex, Mumbai 400051", 6,
				   [("BKC Mortgage Hub", "ICIC-MUM-002", "Mumbai", "Maharashtra"), ("Thane Wagle Estate", "ICIC-THN-009", "Thane", "Maharashtra"),
					("Pune Baner", "ICIC-PUN-017", "Pune", "Maharashtra"), ("Nagpur Dharampeth", "ICIC-NGP-003", "Nagpur", "Maharashtra")]),
	"State Bank of India": ("Bank", "https://sbi.co.in", "State Bank Bhavan, Madame Cama Road, Nariman Point, Mumbai 400021", 9,
							[("RACPC Thane", "SBI-RACPC-THN", "Thane", "Maharashtra"), ("RACPC Pune Camp", "SBI-RACPC-PUN", "Pune", "Maharashtra"),
							 ("RACPC Nashik", "SBI-RACPC-NSK", "Nashik", "Maharashtra")]),
	"Axis Bank": ("Bank", "https://www.axisbank.com", "Axis House, Wadia International Centre, Worli, Mumbai 400025", 6,
				  [("Mumbai Lower Parel Mortgages", "AXIS-MUM-011", "Mumbai", "Maharashtra"), ("Pune Viman Nagar", "AXIS-PUN-008", "Pune", "Maharashtra"),
				   ("Surat Adajan", "AXIS-SRT-005", "Surat", "Gujarat")]),
	"Bank of Baroda": ("Bank", "https://www.bankofbaroda.in", "Baroda Corporate Centre, C-26, G-Block, BKC, Mumbai 400051", 8,
					   [("Home Loan Centre Thane", "BOB-HLC-THN", "Thane", "Maharashtra"), ("Home Loan Centre Pune", "BOB-HLC-PUN", "Pune", "Maharashtra"),
						("Home Loan Centre Surat", "BOB-HLC-SRT", "Surat", "Gujarat")]),
	"Kotak Mahindra Bank": ("Bank", "https://www.kotak.com", "27 BKC, C-27, G Block, Bandra Kurla Complex, Mumbai 400051", 6,
							[("Mumbai Nariman Point", "KMB-MUM-001", "Mumbai", "Maharashtra"), ("Pune Bund Garden", "KMB-PUN-004", "Pune", "Maharashtra")]),
	"LIC Housing Finance": ("Housing Finance Company", "https://www.lichousing.com", "Bombay Life Building, 2nd Floor, 45/47 Veer Nariman Road, Mumbai 400001", 7,
							[("Thane Housing Finance Office", "LICHFL-THN", "Thane", "Maharashtra"), ("Pune Bhandarkar Road", "LICHFL-PUN", "Pune", "Maharashtra"),
							 ("Nagpur Civil Lines", "LICHFL-NGP", "Nagpur", "Maharashtra"), ("Kolhapur Station Road", "LICHFL-KOP", "Kolhapur", "Maharashtra")]),
	"Bajaj Housing Finance": ("Housing Finance Company", "https://www.bajajhousingfinance.in", "Cerebrum IT Park, Kalyani Nagar, Pune 411014", 4,
							  [("Pune Kalyani Nagar", "BHFL-PUN-001", "Pune", "Maharashtra"), ("Mumbai Andheri", "BHFL-MUM-003", "Mumbai", "Maharashtra"),
							   ("Nashik Gangapur Road", "BHFL-NSK-002", "Nashik", "Maharashtra")]),
	"PNB Housing Finance": ("Housing Finance Company", "https://www.pnbhousing.com", "Antriksh Bhawan, 22 K G Marg, New Delhi 110001", 6,
							[("Mumbai Goregaon", "PNBHF-MUM-007", "Mumbai", "Maharashtra"), ("Pune Shivajinagar", "PNBHF-PUN-004", "Pune", "Maharashtra")]),
	"Tata Capital Housing Finance": ("Housing Finance Company", "https://www.tatacapital.com", "11th Floor, Tower A, Peninsula Business Park, Lower Parel, Mumbai 400013", 5,
									 [("Mumbai Lower Parel", "TCHFL-MUM-001", "Mumbai", "Maharashtra"), ("Pune Senapati Bapat Road", "TCHFL-PUN-002", "Pune", "Maharashtra")]),
	"Aditya Birla Housing Finance": ("Housing Finance Company", "https://homefinance.adityabirlacapital.com", "One World Centre, Tower 1, Lower Parel, Mumbai 400013", 6,
									 [("Thane Ghodbunder Road", "ABHFL-THN-002", "Thane", "Maharashtra"), ("Surat Ring Road", "ABHFL-SRT-001", "Surat", "Gujarat")]),
	"Saraswat Co-operative Bank": ("Cooperative Bank", "https://www.saraswatbank.com", "Madhuban, 1st Floor, Plot No. 74, G Block, BKC, Mumbai 400051", 8,
								   [("Thane Station Road", "SARB-THN-012", "Thane", "Maharashtra"), ("Nashik Mahatma Nagar", "SARB-NSK-006", "Nashik", "Maharashtra"),
									("Pune Kothrud", "SARB-PUN-019", "Pune", "Maharashtra")]),
	"Cholamandalam Investment and Finance": ("NBFC", "https://www.cholamandalam.com", "Dare House, 2 NSC Bose Road, Chennai 600001", 5,
											[("Mumbai Vikhroli Home Equity", "CIFCL-MUM-004", "Mumbai", "Maharashtra"), ("Pune Hadapsar", "CIFCL-PUN-003", "Pune", "Maharashtra"),
											 ("Nagpur Sitabuldi", "CIFCL-NGP-002", "Nagpur", "Maharashtra")]),
}
LENDER_ABBR = {"HDFC Bank": "hdfc", "ICICI Bank": "icici", "State Bank of India": "sbi", "Axis Bank": "axis", "Bank of Baroda": "bob",
			   "Kotak Mahindra Bank": "kotak", "LIC Housing Finance": "lichfl", "Bajaj Housing Finance": "bhfl", "PNB Housing Finance": "pnbhf",
			   "Tata Capital Housing Finance": "tchfl", "Aditya Birla Housing Finance": "abhfl", "Saraswat Co-operative Bank": "saraswat",
			   "Cholamandalam Investment and Finance": "chola"}
LENDER_CUSTOMER = {k: (k + " Limited" if "Bank" not in k and "Finance" not in k else k) for k in LENDERS}
LENDER_CUSTOMER.update({"HDFC Bank": "HDFC Bank Limited", "ICICI Bank": "ICICI Bank Limited", "Axis Bank": "Axis Bank Limited",
						"Kotak Mahindra Bank": "Kotak Mahindra Bank Limited", "Bank of Baroda": "Bank of Baroda",
						"State Bank of India": "State Bank of India", "LIC Housing Finance": "LIC Housing Finance Limited",
						"Bajaj Housing Finance": "Bajaj Housing Finance Limited", "PNB Housing Finance": "PNB Housing Finance Limited",
						"Tata Capital Housing Finance": "Tata Capital Housing Finance Limited",
						"Aditya Birla Housing Finance": "Aditya Birla Housing Finance Limited",
						"Saraswat Co-operative Bank": "The Saraswat Co-operative Bank Limited",
						"Cholamandalam Investment and Finance": "Cholamandalam Investment and Finance Company Limited"})

# lender contact people: (first, last, designation, region)
LENDER_CONTACTS = [
	("Manish", "Oberoi", "Regional Sales Manager - DSA Channel", "Mumbai Metropolitan Region"), ("Fatima", "Khan", "Home Loan Operations Lead", "Mumbai Metropolitan Region"),
	("Varun", "Khanna", "Area Manager - Mortgages", "Thane & Navi Mumbai"), ("Shalini", "Rao", "Credit Underwriter", "Maharashtra"),
	("Pankaj", "Trivedi", "Chief Manager - RACPC", "Pune & Nashik"), ("Lata", "Bhosale", "Senior Manager - Retail Assets", "Maharashtra"),
	("Arjun", "Menon", "Cluster Head - Home Loans", "Western India"), ("Nandini", "Sawant", "Sales Operations Manager", "Pune & Nashik"),
	("Girish", "Pillai", "Zonal DSA Manager", "Maharashtra & Goa"), ("Heena", "Parekh", "Disbursement Desk", "Gujarat"),
	("Sudhir", "Kamat", "Branch Head - Retail Lending", "Maharashtra"), ("Roshni", "Dalal", "Business Development Manager", "Western India"),
	("Tarun", "Bakshi", "Senior Area Sales Manager", "Mumbai & Thane"), ("Charu", "Naidu", "Credit Operations Manager", "Maharashtra"),
	("Abhijit", "Ghosh", "DSA Relationship Manager", "Mumbai Metropolitan Region"), ("Smita", "Joglekar", "Loan Processing Manager", "Pune"),
	("Kunal", "Shroff", "Sourcing Head", "Pune & Nashik"), ("Reema", "Chopra", "Mortgage Operations", "Maharashtra"),
	("Dhruv", "Mehra", "Regional Business Head", "Western India"), ("Neelam", "Kulshrestha", "Credit Manager", "Maharashtra"),
	("Ravi", "Sundaram", "Area Head - Home Equity", "Mumbai & Pune"), ("Padma", "Venkat", "Senior Underwriter", "Nagpur"),
	("Imtiyaz", "Sayyed", "Co-operative Banking Relationship Manager", "Thane & Nashik"), ("Gauri", "Phansalkar", "Retail Assets Operations", "Maharashtra"),
	("Yashwant", "Dhamdhere", "Channel Sales Manager", "Pune"), ("Bhavna", "Solanki", "Mortgage Sales Manager", "Surat & Gujarat"),
]

# (lender, product, scheme, rate_min, rate_max, processing fee %)
LLP = [
	("HDFC Bank", P_HL_SAL, "HDFC Home Loans \u2013 Salaried Regular", 8.35, 9.40, 0.50),
	("HDFC Bank", P_HL_SEP, "HDFC Home Loans \u2013 Self Employed Professional", 8.60, 9.70, 0.50),
	("HDFC Bank", P_LAP_R, "HDFC Loan Against Property \u2013 Residential", 9.30, 11.50, 1.00),
	("HDFC Bank", P_TOPUP, "HDFC Home Loan Top-up", 8.90, 10.20, 0.50),
	("ICICI Bank", P_HL_SAL, "ICICI Home Loan \u2013 Salaried", 8.40, 9.50, 0.50),
	("ICICI Bank", P_HL_SEB, "ICICI Home Loan \u2013 Self Employed", 8.75, 9.85, 0.50),
	("ICICI Bank", P_RESALE, "ICICI Resale Property Loan", 8.50, 9.60, 0.50),
	("State Bank of India", P_HL_SAL, "SBI Regular Home Loan", 8.25, 9.15, 0.35),
	("State Bank of India", P_PLOT, "SBI Realty Plot Loan", 8.80, 9.90, 0.35),
	("State Bank of India", P_IMPR, "SBI Home Improvement Loan", 8.90, 10.00, 0.35),
	("Axis Bank", P_HL_SAL, "Axis Fast Forward Home Loan", 8.45, 9.55, 1.00),
	("Axis Bank", P_BT, "Axis Home Loan Balance Transfer", 8.40, 9.40, 0.50),
	("Axis Bank", P_LAP_R, "Axis Loan Against Property", 9.45, 11.75, 1.00),
	("Bank of Baroda", P_HL_SAL, "Baroda Home Loan", 8.40, 9.35, 0.50),
	("Bank of Baroda", P_CONS, "Baroda Home Construction Loan", 8.50, 9.50, 0.50),
	("Kotak Mahindra Bank", P_HL_SAL, "Kotak Home Loan \u2013 Salaried", 8.55, 9.65, 0.50),
	("Kotak Mahindra Bank", P_LAP_C, "Kotak Commercial Property LAP", 9.60, 12.00, 1.00),
	("LIC Housing Finance", P_HL_SAL, "LIC HFL Home Loan \u2013 Salaried", 8.35, 9.45, 0.40),
	("LIC Housing Finance", P_HL_SEP, "LIC HFL Home Loan \u2013 Professionals", 8.55, 9.65, 0.40),
	("LIC Housing Finance", P_PLOT, "LIC HFL Plot Loan", 8.90, 10.00, 0.40),
	("LIC Housing Finance", P_CONS, "LIC HFL Self-Construction Loan", 8.45, 9.55, 0.40),
	("Bajaj Housing Finance", P_HL_SEB, "Bajaj HFL Home Loan \u2013 Business Owners", 8.70, 10.20, 0.75),
	("Bajaj Housing Finance", P_LAP_R, "Bajaj HFL LAP \u2013 Residential", 9.20, 11.50, 1.00),
	("Bajaj Housing Finance", P_BT, "Bajaj HFL Home Loan Balance Transfer", 8.50, 9.75, 0.50),
	("PNB Housing Finance", P_HL_SAL, "PNB HFL Roshni \u2013 Salaried", 8.60, 9.80, 0.50),
	("PNB Housing Finance", P_RESALE, "PNB HFL Resale Property Loan", 8.75, 9.90, 0.50),
	("PNB Housing Finance", P_BT, "PNB HFL Balance Transfer", 8.55, 9.70, 0.50),
	("Tata Capital Housing Finance", P_HL_SAL, "Tata Capital Home Loan \u2013 Salaried", 8.60, 9.80, 0.50),
	("Tata Capital Housing Finance", P_TOPUP, "Tata Capital Home Loan Top-up", 9.00, 10.50, 0.50),
	("Aditya Birla Housing Finance", P_HL_SEB, "ABHFL Home Loan \u2013 Self Employed", 8.80, 10.30, 0.75),
	("Aditya Birla Housing Finance", P_LAP_R, "ABHFL Loan Against Property", 9.50, 12.00, 1.00),
	("Saraswat Co-operative Bank", P_HL_SAL, "Saraswat Bank Home Loan", 8.45, 9.40, 0.25),
	("Saraswat Co-operative Bank", P_IMPR, "Saraswat Bank Home Renovation Loan", 8.95, 10.25, 0.25),
	("Cholamandalam Investment and Finance", P_LAP_R, "Cholamandalam Home Equity \u2013 Residential", 10.50, 14.00, 1.50),
	("Cholamandalam Investment and Finance", P_LAP_C, "Cholamandalam Home Equity \u2013 Commercial", 10.75, 14.50, 1.50),
	("Cholamandalam Investment and Finance", P_CPP, "Cholamandalam Commercial Property Purchase", 10.90, 14.50, 1.50),
]

# lender-level commission (percent of disbursed). slabs: (min, max or None, pct)
LENDER_PAYOUT = {
	"HDFC Bank": (0.60, [(1, 5000000, 0.60), (5000001, 10000000, 0.55), (10000001, None, 0.50)]),
	"ICICI Bank": (0.55, [(1, 7500000, 0.55), (7500001, None, 0.45)]),
	"State Bank of India": (0.30, []), "Axis Bank": (0.50, []), "Bank of Baroda": (0.35, []),
	"Kotak Mahindra Bank": (0.50, []),
	"LIC Housing Finance": (0.45, [(1, 10000000, 0.45), (10000001, None, 0.40)]),
	"Bajaj Housing Finance": (0.80, [(1, 5000000, 0.90), (5000001, 10000000, 0.80), (10000001, None, 0.70)]),
	"PNB Housing Finance": (0.55, []), "Tata Capital Housing Finance": (0.60, []),
	"Aditya Birla Housing Finance": (0.70, []), "Saraswat Co-operative Bank": (0.30, []),
	"Cholamandalam Investment and Finance": (1.20, [(1, 10000000, 1.30), (10000001, None, 1.10)]),
}
# product specific overrides: (lender, product, pct)
PRODUCT_PAYOUT = [("Axis Bank", P_BT, 0.30), ("Bajaj Housing Finance", P_BT, 0.45), ("HDFC Bank", P_LAP_R, 0.90), ("Kotak Mahindra Bank", P_LAP_C, 0.85)]

PEOPLE_FIRST = ["Aarav", "Vivaan"]  # unused placeholder to keep import surface stable
