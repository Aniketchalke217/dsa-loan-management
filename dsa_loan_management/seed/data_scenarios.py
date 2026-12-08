"""Loan-application dossiers. Each one is walked through the real lifecycle by pipeline.py up to its `stage`."""
from .data_masters import *  # noqa: F401,F403


def scheme_of(lender, product):
	return next(s for l, p, s, *_ in LLP if l == lender and p == product)


def L(lender, product, to="submitted", **kw):
	return {"l": lender, "p": product, "s": scheme_of(lender, product), "to": to, **kw}


def S(key, stage, n, dob, emp, et, yrs, inc, emi, res, prop, amt, ten, purpose, product, unit, by, src, age, score=760, bnc=0,
	  rate=8.9, links=(), co=None, gr=None, agent=None, deal=None, **kw):
	return dict(key=key, stage=stage, n=n, dob=dob, emp=emp, et=et, yrs=yrs, inc=inc, emi=emi, res=res, prop=prop, amt=amt, ten=ten,
				purpose=purpose, product=product, unit=unit, by=by, src=src, age=age, score=score, bnc=bnc, rate=rate,
				links=list(links), co=co, gr=gr, agent=agent, deal=deal, **kw)


def P(n, rel, dob, emp, et, yrs, inc, emi=0):
	return dict(n=n, rel=rel, dob=dob, emp=emp, et=et, yrs=yrs, inc=inc, emi=emi)


SAL, SEB, SEP = "Salaried", "Self Employed Business", "Self Employed Professional"
THANE, PUNE, NSKC = ("Thane", "Maharashtra", "400601"), ("Pune", "Maharashtra", "411057"), ("Nashik", "Maharashtra", "422013")

SCENARIOS = [
	# ---- early pipeline -------------------------------------------------------------------------------------------------
	S("S01", "draft", "Vishal Ghadge", "1988-06-12", "Capgemini Technology Services India Ltd", SAL, 6.5, 118000, 0, ("Thane", "Maharashtra", "400601"),
	  (8200000, "Thane", "Maharashtra", "400610"), 6200000, 240, "Purchase of 2 BHK flat on Ghodbunder Road", P_HL_SAL, "THN", "rohit", "Website", 3, deal="Qualification"),
	S("S02", "collecting", "Pallavi Kharat", "1991-02-24", "Tata Consultancy Services Ltd", SAL, 4.2, 112000, 8500, ("Pune", "Maharashtra", "411057"),
	  (7400000, "Pune", "Maharashtra", "411057"), 5500000, 300, "Purchase of ready-possession flat in Wakad", P_HL_SAL, "PUN", "omkar", "Referral", 9, deal="Qualification"),
	S("S03", "verifying", "Imtiaz Bagwan", "1985-11-03", "Bajaj Auto Ltd", SAL, 9.0, 132000, 12000, ("Pune", "Maharashtra", "411018"),
	  (9500000, "Pune", "Maharashtra", "411017"), 7000000, 240, "Purchase of row house in Nigdi", P_HL_SAL, "PUN", "shruti", "DSA Agent", 14, agent="Madhuri Gokhale",
	  co=P("Zubeida Bagwan", "Spouse", "1988-04-17", "Pimpri Chinchwad Municipal Corporation", SAL, 7.0, 54000), deal="Qualification"),
	S("S04", "bureau_pending", "Mayuri Salvi", "1990-08-19", "Self-practising dentist \u2013 Salvi Dental Care", SEP, 7.0, 198000, 22000, ("Thane", "Maharashtra", "400602"),
	  (11500000, "Thane", "Maharashtra", "400602"), 8000000, 240, "Purchase of flat in Naupada", P_HL_SEP, "THN", "tanvi", "Social Media", 18, score=768, deal="Proposal/Quotation"),
	S("S05", "risk", "Dattatray Pingale", "1983-01-30", "Pingale Hardware & Sanitaryware", SEB, 11.0, 210000, 15000, ("Pune", "Maharashtra", "411028"),
	  (13500000, "Pune", "Maharashtra", "411028"), 9000000, 240, "Purchase of 3 BHK in Hadapsar", P_HL_SEB, "PUN", "shruti", "Walk-in", 22, score=744, rate=9.2,
	  co=P("Rekha Pingale", "Spouse", "1986-12-02", "Pingale Hardware & Sanitaryware", SEB, 6.0, 40000), deal="Proposal/Quotation"),
	S("S06", "int_rejected", "Santosh Jagtap", "1986-05-09", "Jagtap Civil Contractors (proprietorship)", SAL, 1.5, 62000, 21000, ("Thane", "Maharashtra", "421201"),
	  (5200000, "Thane", "Maharashtra", "421201"), 4200000, 240, "Purchase of 1 BHK in Dombivli East", P_HL_SAL, "THN", "rohit", "Telecalling", 40, score=618, bnc=3, rate=9.3, deal="Qualification"),
	S("S07", "approved", "Nisha Kulkarni", "1992-10-07", "Infosys Ltd", SAL, 5.8, 145000, 0, ("Nashik", "Maharashtra", "422013"),
	  (9200000, "Nashik", "Maharashtra", "422013"), 6500000, 240, "Purchase of flat near Gangapur Road", P_HL_SAL, "NSK", "harshad", "Website", 30, score=782,
	  co=P("Aniruddha Kulkarni", "Spouse", "1990-03-22", "Wipro Ltd", SAL, 6.2, 95000), deal="Negotiation",
	  links=[L("HDFC Bank", P_HL_SAL, "draft"), L("ICICI Bank", P_HL_SAL, "draft")]),
	# ---- lender stage ---------------------------------------------------------------------------------------------------
	S("S08", "lender", "Zeeshan Pathan", "1989-04-01", "Pathan Textile Traders", SEB, 8.0, 165000, 11000, ("Pune", "Maharashtra", "411028"),
	  (8800000, "Pune", "Maharashtra", "411028"), 6000000, 240, "Purchase of flat in Hadapsar", P_HL_SEB, "FR1", "amit", "DSA Agent", 35, score=751, rate=9.2, agent="Sunil Yadav",
	  links=[L("ICICI Bank", P_HL_SEB, "submitted")], deal="Negotiation"),
	S("S09", "lender", "Kalpana Deore", "1987-09-15", "Mahindra & Mahindra Ltd (Nashik Plant)", SAL, 10.0, 125000, 6500, ("Nashik", "Maharashtra", "422101"),
	  (7000000, "Nashik", "Maharashtra", "422101"), 5200000, 240, "Purchase of flat in Nashik Road", P_HL_SAL, "NSK", "harshad", "Referral", 33, score=771,
	  links=[L("HDFC Bank", P_HL_SAL, "query")], deal="Negotiation"),
	S("S10", "lender", "Swapnil Gawade", "1984-07-22", "Larsen & Toubro Ltd (Construction)", SAL, 12.0, 185000, 9000, ("Thane", "Maharashtra", "400615"),
	  (14500000, "Thane", "Maharashtra", "400615"), 10000000, 240, "Purchase of 3 BHK in Majiwada", P_HL_SAL, "THN", "tanvi", "Website", 48, score=749, rate=8.9,
	  co=P("Rutuja Gawade", "Spouse", "1989-01-14", "Hiranandani Hospital", SAL, 6.0, 70000, 4000), deal="Negotiation",
	  links=[L("HDFC Bank", P_HL_SAL, "review"), L("Axis Bank", P_HL_SAL, "rejected", reason="Combined obligations exceed Axis policy FOIR cap for this income band."),
			 L("State Bank of India", P_HL_SAL, "withdrawn", reason="Customer chose a faster sanction timeline with another lender.")]),
	S("S11", "lender", "Manoj Hegde", "1982-12-05", "Hegde's Udupi Restaurant & Caterers", SEB, 14.0, 230000, 18000, ("Nashik", "Maharashtra", "422101"),
	  (12000000, "Nashik", "Maharashtra", "422101"), 7500000, 240, "Purchase of bungalow in Nashik Road", P_HL_SEB, "FR2", "pratik", "Franchise", 52, score=758, rate=9.3,
	  links=[L("Bajaj Housing Finance", P_HL_SEB, "sanctioned")], deal="Won"),
	S("S12", "lender", "Anuja Barve", "1990-03-09", "Sun Pharmaceutical Industries Ltd", SAL, 8.0, 172000, 0, ("Navi Mumbai", "Maharashtra", "400703"),
	  (16000000, "Navi Mumbai", "Maharashtra", "400703"), 11000000, 240, "Purchase of 3 BHK in Vashi", P_HL_SAL, "FR4", "tushar", "Franchise", 58, score=790, rate=8.9,
	  co=P("Kedar Barve", "Spouse", "1987-11-11", "Reliance Industries Ltd", SAL, 9.0, 120000),
	  links=[L("PNB Housing Finance", P_HL_SAL, "agreement")], deal="Won"),
	S("S13", "lender", "Chetan Zade", "1988-02-18", "Hindustan Petroleum Corporation Ltd", SAL, 9.5, 108000, 5000, ("Nagpur", "Maharashtra", "440010"),
	  (6800000, "Nagpur", "Maharashtra", "440010"), 4800000, 240, "Purchase of flat in Dharampeth", P_HL_SAL, "NGP", "pranav", "Website", 62, score=765,
	  links=[L("LIC Housing Finance", P_HL_SAL, "ready")], deal="Won"),
	S("S14", "lender", "Sharad Gaikwad", "1979-09-27", "Gaikwad Dairy & Agro Products", SEB, 12.0, 195000, 14000, ("Pune", "Maharashtra", "412105"),
	  (9000000, "Pune", "Maharashtra", "412105"), 3500000, 180, "Self-construction of bungalow on owned plot, Alandi Road", P_CONS, "PUN", "omkar", "DSA Agent", 105,
	  score=748, agent="Madhuri Gokhale", links=[L("Bank of Baroda", P_CONS, "partial", tr=[0.4, 0.35])], deal="Won"),
	S("S15", "lender", "Ritu Sharma", "1991-05-30", "Accenture Solutions Pvt Ltd", SAL, 7.0, 154000, 0, ("Thane", "Maharashtra", "400607"),
	  (9100000, "Thane", "Maharashtra", "400607"), 6800000, 300, "Purchase of 2 BHK in Kolshet Road", P_HL_SAL, "THN", "rohit", "Website", 95, score=801, rate=8.6,
	  co=P("Gaurav Sharma", "Spouse", "1989-08-03", "Deloitte India", SAL, 8.0, 110000), links=[L("HDFC Bank", P_HL_SAL, "disbursed", tr=[1.0])], deal="Won"),
	S("S16", "lender", "Anant Sabnis", "1977-01-11", "Sabnis Engineering Works", SEB, 18.0, 240000, 20000, ("Nashik", "Maharashtra", "422005"),
	  (11000000, "Nashik", "Maharashtra", "422005"), 4500000, 180, "Self-construction on plot at Mhasrul", P_CONS, "NSK", "harshad", "DSA Agent", 140,
	  score=756, agent="Vandana Deshpande", links=[L("LIC Housing Finance", P_CONS, "disbursed", tr=[0.4, 0.35, 0.25])], deal="Won"),
	S("S17", "lender", "Ganesh Ramteke", "1981-07-04", "Ramteke Agro Traders", SEB, 13.0, 260000, 17000, ("Nagpur", "Maharashtra", "440012"),
	  (9500000, "Nagpur", "Maharashtra", "440012"), 3800000, 120, "Business expansion loan against residential property", P_LAP_R, "VID", "nilesh", "Franchise", 120,
	  score=732, rate=11.0, links=[L("Cholamandalam Investment and Finance", P_LAP_R, "disbursed", tr=[0.6, 0.4])], deal="Won"),
	S("S18", "lender", "Sonali Meshram", "1989-11-19", "State Bank of India (Nagpur Circle)", SAL, 8.5, 98000, 7000, ("Nagpur", "Maharashtra", "440022"),
	  (6200000, "Nagpur", "Maharashtra", "440022"), 4400000, 240, "Purchase of flat in Manish Nagar", P_HL_SAL, "NGP", "rupali", "Telecalling", 85, score=772,
	  links=[L("Kotak Mahindra Bank", P_HL_SAL, "disbursed", tr=[1.0])], deal="Won"),
	S("S19", "lender", "Rajiv Patankar", "1978-03-23", "Patankar Auto Components", SEB, 15.0, 220000, 42000, ("Kolhapur", "Maharashtra", "416008"),
	  (8400000, "Kolhapur", "Maharashtra", "416008"), 3200000, 180, "Balance transfer of existing home loan from a private lender", P_BT, "KOP", "ketaki", "Franchise", 110,
	  score=739, rate=8.6, links=[L("Axis Bank", P_BT, "disbursed", tr=[1.0])], deal="Won"),
	S("S20", "lender", "Harish Wani", "1986-10-02", "Persistent Systems Ltd", SAL, 8.0, 138000, 0, ("Pune", "Maharashtra", "411028"),
	  (10500000, "Pune", "Maharashtra", "411028"), 2500000, 120, "Top-up on existing HDFC home loan for home extension", P_TOPUP, "FR1", "amit", "DSA Agent", 100,
	  score=779, rate=9.2, agent="Sunil Yadav", links=[L("HDFC Bank", P_TOPUP, "disbursed", tr=[0.6, 0.4])], deal="Won"),
	S("S21", "referred_back", "Pramod Chavhan", "1984-06-16", "Sai Constructions (partnership)", SEB, 6.0, 120000, 8000, ("Pune", "Maharashtra", "411045"),
	  (8600000, "Pune", "Maharashtra", "411045"), 6000000, 240, "Purchase of flat in Baner", P_HL_SEB, "PUN", "gaurav", "Referral", 26, score=735, rate=9.3, deal="Negotiation"),
	S("S22", "on_hold", "Divya Shetty", "1993-12-28", "Cipla Ltd", SAL, 3.5, 88000, 0, ("Nashik", "Maharashtra", "422002"),
	  (6500000, "Nashik", "Maharashtra", "422002"), 4600000, 240, "Purchase of flat, builder title clearance pending", P_HL_SAL, "NSK", "harshad", "Social Media", 45, deal="Qualification"),
	S("S23", "cancelled", "Sunil Ahire", "1987-08-08", "Thane Municipal Transport", SAL, 10.0, 71000, 6000, ("Thane", "Maharashtra", "400604"),
	  (5600000, "Thane", "Maharashtra", "400604"), 4000000, 240, "Purchase of flat in Kopri", P_HL_SAL, "THN", "tanvi", "Telecalling", 60, deal="Lost"),
	S("S24", "lender", "Hardik Trivedi", "1985-02-14", "Trivedi Diamond Exports", SEB, 9.0, 280000, 25000, ("Navsari", "Gujarat", "396445"),
	  (13000000, "Surat", "Gujarat", "395007"), 8500000, 240, "Purchase of flat in Vesu, Surat", P_HL_SEB, "NVS", "jignesh", "Franchise", 70, score=712, rate=9.8,
	  links=[L("Aditya Birla Housing Finance", P_HL_SEB, "rejected", reason="Business vintage and turnover documentation did not meet scheme norms; cash-heavy banking.")], deal="Lost"),
	S("S25", "lender", "Vandana Deshmane", "1980-04-25", "Deshmane Medical & Surgical Stores", SEB, 16.0, 235000, 9000, ("Jalna", "Maharashtra", "431203"),
	  (11000000, "Jalna", "Maharashtra", "431203"), 5000000, 144, "Working-capital loan against residential property", P_LAP_R, "JLN", "anand", "Franchise", 130,
	  score=741, rate=10.2, links=[L("Bajaj Housing Finance", P_LAP_R, "disbursed", tr=[1.0])], deal="Won"),
	S("S26", "lender", "Farid Shaikh", "1986-09-01", "Mumbai Port Authority", SAL, 11.0, 142000, 0, ("Thane", "Maharashtra", "400610"),
	  (10200000, "Mumbai", "Maharashtra", "400074"), 7200000, 240, "Resale purchase in Mulund West", P_RESALE, "THN", "sandeep", "DSA Agent", 125, score=767,
	  agent="Rajendra Kamble", co=P("Nasreen Shaikh", "Spouse", "1989-07-07", "Kasturba Hospital", SAL, 7.0, 60000), links=[L("ICICI Bank", P_RESALE, "disbursed", tr=[1.0])], deal="Won"),
	S("S27", "lender", "Meenal Joshi", "1990-01-20", "Kirloskar Brothers Ltd", SAL, 7.5, 112000, 0, ("Pune", "Maharashtra", "411052"),
	  (7000000, "Pune", "Maharashtra", "411052"), 4600000, 240, "Purchase of flat in Karve Nagar", P_HL_SAL, "PUN", "shruti", "Website", 150, score=788, rate=8.5,
	  links=[L("State Bank of India", P_HL_SAL, "disbursed", tr=[1.0])], deal="Won"),
	S("S28", "lender", "Yogita Bhamre", "1991-07-13", "Mahindra Logistics Ltd", SAL, 5.5, 86000, 3500, ("Nashik", "Maharashtra", "422011"),
	  (5800000, "Nashik", "Maharashtra", "422011"), 3900000, 240, "Purchase of flat in Satpur", P_HL_SAL, "NSK", "harshad", "Referral", 135, score=753,
	  links=[L("Saraswat Co-operative Bank", P_HL_SAL, "disbursed", tr=[1.0])], deal="Won"),
]

EXTRA_LEADS = [  # leads that have not (yet) become applications
	("Pooja Rane", "Website", "THN", "tanvi", "New", "Enquired about home loan for 1 BHK in Thane West, budget 45L"),
	("Akash Sonawane", "Telecalling", "NSK", "komal", "Contacted", "Salaried at Bosch Nashik, wants eligibility check for 55L"),
	("Mehul Parikh", "Referral", "SRT", "jignesh", "Nurture", "Plans to buy after Diwali; wants LAP rate comparison"),
	("Smita Thakur", "Social Media", "PUN", "rutuja", "Contacted", "Home improvement loan 12L for kitchen and bathroom renovation"),
	("Deepak Wankhede", "Walk-in", "NGP", "ankita", "New", "Plot purchase loan enquiry, Besa layout"),
	("Fatima Sheikh", "Builder", "THN", "priyanka", "Unqualified", "Income below lender minimum; guided to build savings history"),
]
