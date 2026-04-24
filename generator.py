"""
Generate 10K realistic maritime documents and build a knowledge graph in MongoDB.
No LLM needed — entities and relationships are deterministic from the templates.
"""
import random
import datetime
from pymongo import MongoClient, UpdateOne, InsertOne

random.seed(42)

# ─── SEED DATA ──────────────────────────────────────────────────────────────────

VESSELS = [
    ("MV Pacific Voyager", "9876543"), ("MV Atlantic Star", "9876544"),
    ("MV Nordic Spirit", "9876545"), ("MV Eastern Promise", "9876546"),
    ("MV Ocean Crown", "9876547"), ("MV Coral Princess", "9876548"),
    ("MV Tiger Bay", "9876549"), ("MV Golden Horizon", "9876550"),
    ("MV Emerald Seas", "9876551"), ("MV Silver Arrow", "9876552"),
    ("MV Dragon Pearl", "9876553"), ("MV Phoenix Rising", "9876554"),
    ("MV Sapphire Wave", "9876555"), ("MV Iron Monarch", "9876556"),
    ("MV Blue Marlin", "9876557"), ("MV Crimson Tide", "9876558"),
    ("MV Jade Fortune", "9876559"), ("MV Neptune Glory", "9876560"),
    ("MV Orion Star", "9876561"), ("MV Polaris Dream", "9876562"),
    ("MV Ruby Empress", "9876563"), ("MV Titan Strength", "9876564"),
    ("MV Valiant Spirit", "9876565"), ("MV Zenith Carrier", "9876566"),
    ("MV Amber Coast", "9876567"), ("MV Caspian Breeze", "9876568"),
    ("MV Destiny Bulk", "9876569"), ("MV Eagle Express", "9876570"),
    ("MV Falcon Pride", "9876571"), ("MV Galaxy Trader", "9876572"),
    ("MV Harmony Sea", "9876573"), ("MV Infinity Wave", "9876574"),
    ("MV Jupiter Star", "9876575"), ("MV Kestrel Wind", "9876576"),
    ("MV Liberty Belle", "9876577"), ("MV Magellan Route", "9876578"),
    ("MV Noble Venture", "9876579"), ("MV Olympus Peak", "9876580"),
    ("MV Pioneer Spirit", "9876581"), ("MV Quest Marine", "9876582"),
    ("MV Ranger Scout", "9876583"), ("MV Stellar Voyager", "9876584"),
    ("MV Thunder Bay", "9876585"), ("MV Unity Carrier", "9876586"),
    ("MV Victory Tide", "9876587"), ("MV Windward Star", "9876588"),
    ("MV Xerxes Gold", "9876589"), ("MV Yamato Spirit", "9876590"),
    ("MV Zephyr Dawn", "9876591"), ("MV Aurora Borealis", "9876592"),
]

OWNERS = [
    "Pacific Maritime Holdings Ltd.", "Oceanic Shipping Corp.",
    "Nordic Tankers AS", "Eastern Star Shipping Pte Ltd",
    "Crown Maritime Group", "Coral Navigation Inc.",
    "Tiger Shipping International", "Golden Fleet Management",
    "Emerald Marine Services", "Silver Line Carriers Ltd.",
    "Dragon Shipping Holdings", "Phoenix Maritime Co.",
    "Sapphire Tanker Management", "Monarch Bulk Carriers",
    "Neptune Shipmanagement Pte Ltd",
]

CHARTERERS = [
    "Global Commodities Trading Pte Ltd", "Asia Pacific Resources Ltd.",
    "EuroTrade Commodities B.V.", "Meridian Trading Corp.",
    "Pinnacle Resources Pte Ltd", "Summit Energy Trading LLC",
    "Vertex Commodities AG", "Atlas Trading International",
    "Beacon Petroleum Corp.", "Centric Resources Pte Ltd",
    "Dynamo Trading Pte Ltd", "Equinox Commodities Ltd.",
    "Frontier Resources LLC", "Genesis Trading AG",
    "Horizon Commodities Pte Ltd", "Imperial Trading Corp.",
    "Keystone Resources B.V.", "Latitude Commodities Pte Ltd",
    "Nexus Trading International", "Omega Resources Ltd.",
]

CONSIGNEES = [
    "European Refining Group B.V.", "Rhine Chemical Industries GmbH",
    "Mediterranean Petrochemicals S.A.", "Baltic Trading House AB",
    "Iberian Energy Solutions S.L.", "Channel Ports Logistics Ltd.",
    "Scandinavian Oil Refinery AS", "Adriatic Import-Export S.r.l.",
    "Danube Industrial Corp.", "Aegean Refining S.A.",
    "Thames Distribution Ltd.", "Elbe Chemical Works GmbH",
    "Seine Trading S.A.S.", "Tagus Port Services Lda.",
    "Vistula Industrial Group Sp. z o.o.", "Bosphorus Trading A.S.",
    "Suez Commodities LLC", "Yangtze Import Corp.",
    "Mekong Distribution Co. Ltd.", "Ganges Trading Pvt. Ltd.",
    "Amazon Commodities Ltda.", "Mississippi Trading Inc.",
    "Congo Resources SARL", "Nile Commodities Co.",
    "Volga Industrial Group LLC",
]

INSURERS = [
    ("Lloyd's Market London - Syndicate 2468", "Lloyd's London"),
    ("Tokio Marine Insurance Singapore", "Tokio Marine"),
    ("MSIG Insurance Singapore", "MSIG"),
    ("Allianz Global Corporate & Specialty", "Allianz"),
    ("Swiss Re Corporate Solutions", "Swiss Re"),
    ("Zurich Insurance Group", "Zurich"),
    ("AXA XL Maritime", "AXA XL"),
    ("Chubb Insurance Singapore", "Chubb"),
    ("QBE Insurance (International)", "QBE"),
    ("Britannia P&I Club", "Britannia P&I"),
]

LOADING_PORTS = [
    ("Singapore", "SG"), ("Shanghai", "CN"), ("Busan", "KR"),
    ("Jebel Ali", "AE"), ("Mumbai", "IN"), ("Tanjung Pelepas", "MY"),
    ("Laem Chabang", "TH"), ("Ho Chi Minh City", "VN"),
    ("Jakarta", "ID"), ("Yokohama", "JP"), ("Kaohsiung", "TW"),
    ("Colombo", "LK"), ("Port Klang", "MY"), ("Mundra", "IN"),
    ("Qingdao", "CN"),
]

DISCHARGE_PORTS = [
    ("Rotterdam", "NL"), ("Hamburg", "DE"), ("Antwerp", "BE"),
    ("Felixstowe", "GB"), ("Le Havre", "FR"), ("Barcelona", "ES"),
    ("Genoa", "IT"), ("Piraeus", "GR"), ("Gdansk", "PL"),
    ("Gothenburg", "SE"), ("Marseille", "FR"), ("Lisbon", "PT"),
    ("Istanbul", "TR"), ("Houston", "US"), ("Santos", "BR"),
]

CARGO_TYPES = [
    ("Crude Palm Oil", "CPO", 850, 1050, "MT"),
    ("Refined Petroleum Products", "RPP", 500, 700, "MT"),
    ("Liquefied Natural Gas", "LNG", 300, 500, "CBM"),
    ("Iron Ore Fines", "IOF", 50, 90, "MT"),
    ("Thermal Coal", "TC", 60, 100, "MT"),
    ("Wheat (Milling Grade)", "WHT", 250, 400, "MT"),
    ("Raw Sugar", "RSG", 350, 500, "MT"),
    ("Soybean Meal", "SBM", 400, 550, "MT"),
    ("Bauxite Ore", "BAX", 40, 70, "MT"),
    ("Copper Concentrate", "CPC", 5000, 8000, "MT"),
    ("Urea Fertilizer", "URF", 280, 420, "MT"),
    ("Crude Oil", "CRD", 65, 90, "BBL"),
]

GOVERNING_LAWS = [
    "English Law", "Singapore Law", "New York Law",
    "Norwegian Law", "Hong Kong Law",
]

ARBITRATION_VENUES = [
    ("London", "LMAA Terms"), ("Singapore", "SIAC Rules"),
    ("New York", "SMA Rules"), ("Hong Kong", "HKIAC Rules"),
    ("Oslo", "Nordic Arbitration Rules"),
]

CLASSIFICATIONS = [
    "Lloyd's Register", "DNV GL", "Bureau Veritas",
    "American Bureau of Shipping", "ClassNK",
]

BANKS = [
    "DBS Bank Singapore", "HSBC Hong Kong", "Standard Chartered London",
    "BNP Paribas Paris", "Deutsche Bank Frankfurt",
    "Citibank New York", "OCBC Singapore", "UOB Singapore",
]

# Assign each vessel a fixed owner and classification
VESSEL_OWNER_MAP = {v[0]: OWNERS[i % len(OWNERS)] for i, v in enumerate(VESSELS)}
VESSEL_CLASS_MAP = {v[0]: CLASSIFICATIONS[i % len(CLASSIFICATIONS)] for i, v in enumerate(VESSELS)}
VESSEL_TONNAGE = {v[0]: random.randint(25000, 120000) for v in VESSELS}


def _ref(prefix, year, num):
    return f"{prefix}-{year}-{num:04d}"


def _random_date(year=2024, start_month=1, end_month=12):
    month = random.randint(start_month, end_month)
    day = random.randint(1, 28)
    return datetime.datetime(year, month, day)


def generate_voyage(voyage_num: int) -> dict:
    """Generate one voyage with 4 linked documents and their entity/relationship data."""
    vid = f"VOY-{voyage_num:04d}"
    year = random.choice([2023, 2024, 2025])
    base_date = _random_date(year)

    vessel = random.choice(VESSELS)
    vessel_name, imo = vessel
    owner = VESSEL_OWNER_MAP[vessel_name]
    classification = VESSEL_CLASS_MAP[vessel_name]
    tonnage = VESSEL_TONNAGE[vessel_name]

    charterer = random.choice(CHARTERERS)
    consignee = random.choice(CONSIGNEES)
    insurer = random.choice(INSURERS)
    loading = random.choice(LOADING_PORTS)
    discharge = random.choice(DISCHARGE_PORTS)
    cargo_info = random.choice(CARGO_TYPES)
    law = random.choice(GOVERNING_LAWS)
    arb = random.choice(ARBITRATION_VENUES)
    bank = random.choice(BANKS)

    cargo_name, cargo_code, price_low, price_high, unit = cargo_info
    cargo_price = round(random.uniform(price_low, price_high), 2)
    cargo_qty = random.randint(10000, 95000)
    freight_rate = round(random.uniform(8.0, 35.0), 2)
    total_freight = round(freight_rate * cargo_qty, 2)
    insured_value = round(cargo_price * cargo_qty * 1.1, 2)
    demurrage_rate = random.choice([15000, 20000, 25000, 30000, 35000])

    cp_ref = _ref("CP", year, voyage_num)
    bl_ref = _ref("BL", year, voyage_num)
    mi_ref = _ref("MI", year, voyage_num)
    loi_ref = _ref("LOI", year, voyage_num)
    lc_ref = _ref("LC", year, voyage_num)

    shared = dict(
        voyage_id=vid, vessel_name=vessel_name, imo=imo, owner=owner,
        charterer=charterer, consignee=consignee, insurer_name=insurer[0],
        insurer_short=insurer[1], loading_port=loading[0],
        loading_country=loading[1], discharge_port=discharge[0],
        discharge_country=discharge[1], cargo_name=cargo_name,
        cargo_code=cargo_code, cargo_qty=cargo_qty, cargo_unit=unit,
        cargo_price=cargo_price, freight_rate=freight_rate,
        total_freight=total_freight, insured_value=insured_value,
        governing_law=law, arb_city=arb[0], arb_rules=arb[1],
        classification=classification, tonnage=tonnage, bank=bank,
        demurrage_rate=demurrage_rate, cp_ref=cp_ref, bl_ref=bl_ref,
        mi_ref=mi_ref, loi_ref=loi_ref, lc_ref=lc_ref,
        base_date=base_date,
    )

    documents = [
        _make_charter_party(shared),
        _make_bill_of_lading(shared),
        _make_marine_insurance(shared),
        _make_letter_of_indemnity(shared),
    ]

    entities, relationships = _extract_graph(shared)

    return {"documents": documents, "entities": entities, "relationships": relationships}


def _make_charter_party(s):
    d = s["base_date"].strftime("%d %B %Y")
    laycan_start = (s["base_date"] + datetime.timedelta(days=14)).strftime("%d %B %Y")
    laycan_end = (s["base_date"] + datetime.timedelta(days=21)).strftime("%d %B %Y")
    return {
        "_id": s["cp_ref"],
        "type": "charter_party",
        "title": "Voyage Charter Party Agreement",
        "reference": s["cp_ref"],
        "voyage_id": s["voyage_id"],
        "date": s["base_date"],
        "vessel": s["vessel_name"],
        "imo": s["imo"],
        "owner": s["owner"],
        "charterer": s["charterer"],
        "loading_port": s["loading_port"],
        "discharge_port": s["discharge_port"],
        "cargo": {"name": s["cargo_name"], "code": s["cargo_code"], "quantity": s["cargo_qty"], "unit": s["cargo_unit"]},
        "financial": {
            "freight_rate": s["freight_rate"],
            "total_freight": s["total_freight"],
            "demurrage_rate": s["demurrage_rate"],
            "currency": "USD",
        },
        "governing_law": s["governing_law"],
        "arbitration": f"{s['arb_city']} ({s['arb_rules']})",
        "classification": s["classification"],
        "related_documents": [s["bl_ref"], s["mi_ref"], s["loi_ref"]],
        "content": (
            f"VOYAGE CHARTER PARTY AGREEMENT\n"
            f"Reference: {s['cp_ref']}  |  Date: {d}\n"
            f"{'─' * 60}\n\n"

            f"This Voyage Charter Party Agreement (hereinafter \"the Charter Party\") is entered into on {d} "
            f"between {s['owner']} (hereinafter \"the Owner\"), a company duly incorporated and registered, "
            f"the registered owner of the motor vessel {s['vessel_name']} (IMO Number: {s['imo']}), classified "
            f"by {s['classification']} with a gross tonnage of {s['tonnage']:,} GT, and {s['charterer']} "
            f"(hereinafter \"the Charterer\"). The Owner warrants that the Vessel is in every way fitted and "
            f"seaworthy for the intended voyage and that all certificates required by the flag state, classification "
            f"society, and port state control authorities are valid and current as of the date of this agreement.\n\n"

            f"1. DESCRIPTION OF VOYAGE AND LAYCAN\n\n"
            f"The Owner agrees to provide the Vessel {s['vessel_name']} for a single voyage from the port of "
            f"{s['loading_port']} ({s['loading_country']}) to the port of {s['discharge_port']} "
            f"({s['discharge_country']}). The laycan period shall be {laycan_start} to {laycan_end}. "
            f"Should the Vessel fail to tender Notice of Readiness at the loading port within the laycan period, "
            f"the Charterer shall have the option to cancel this Charter Party by giving written notice to the Owner. "
            f"The Vessel shall proceed to the loading port with utmost dispatch and shall not deviate from the "
            f"customary route except to save life or property at sea, or as otherwise permitted under this agreement. "
            f"The expected transit time from the loading port to the discharge port is estimated at {random.randint(12, 35)} days, "
            f"weather and sea conditions permitting.\n\n"

            f"2. CARGO DESCRIPTION AND LOADING\n\n"
            f"The Charterer shall provide a full and complete cargo of {s['cargo_name']} ({s['cargo_code']}), "
            f"approximately {s['cargo_qty']:,} {s['cargo_unit']}, ten percent (10%) more or less at the Charterer's "
            f"option. The cargo shall be loaded at the port of {s['loading_port']} at the Charterer's risk and "
            f"expense. The Charterer warrants that the cargo is lawful merchandise, properly packaged, and suitable "
            f"for carriage by sea. The Master shall supervise the loading and stowage operations and shall have the "
            f"right to refuse any cargo that, in the Master's reasonable judgment, may endanger the Vessel, crew, or "
            f"other cargo. All loading documentation shall reference this Charter Party ({s['cp_ref']}) and the "
            f"corresponding Bill of Lading ({s['bl_ref']}).\n\n"

            f"3. FREIGHT AND PAYMENT TERMS\n\n"
            f"Freight shall be paid at the rate of USD {s['freight_rate']:.2f} per {s['cargo_unit']}, totalling "
            f"approximately USD {s['total_freight']:,.2f} based on the estimated cargo quantity. Freight is deemed "
            f"fully earned upon loading and shall be paid in United States Dollars by telegraphic transfer to the "
            f"Owner's nominated bank account within five (5) banking days of completion of loading. In the event of "
            f"the Vessel being lost after loading, freight shall remain payable in full. Any overpayment or "
            f"underpayment resulting from a difference between the estimated and actual cargo quantity shall be "
            f"settled within thirty (30) days of discharge based on the Bill of Lading ({s['bl_ref']}) figures. "
            f"The Charterer shall not make any deductions from freight without the Owner's prior written consent.\n\n"

            f"4. DEMURRAGE AND DISPATCH\n\n"
            f"The Charterer shall be allowed {random.choice([72, 96, 120])} running hours for loading and "
            f"{random.choice([72, 96, 120])} running hours for discharge, Sundays and holidays excepted unless "
            f"used. Laytime shall commence six (6) hours after the Vessel tenders valid Notice of Readiness, "
            f"whether the berth is available or not. Demurrage shall be payable at the rate of USD "
            f"{s['demurrage_rate']:,} per day or pro rata for any fraction thereof. Dispatch money shall be "
            f"payable at one-half the demurrage rate for any laytime saved. All demurrage claims shall be "
            f"supported by a statement of facts signed by the Master and the terminal representatives, and "
            f"shall be settled within thirty (30) days of receipt of supporting documents.\n\n"

            f"5. INSURANCE OBLIGATIONS\n\n"
            f"The Owner shall maintain Hull and Machinery insurance, Protection and Indemnity coverage through "
            f"a P&I Club that is a member of the International Group, and war risk insurance for the duration "
            f"of this voyage. The Charterer shall procure marine cargo insurance on Institute Cargo Clauses (A) "
            f"— All Risks terms, covering the full insurable value of the cargo, referencing this Charter Party "
            f"({s['cp_ref']}), the Bill of Lading ({s['bl_ref']}), and the Marine Insurance Policy ({s['mi_ref']}). "
            f"The Charterer's cargo insurance has been placed with {s['insurer_name']} under policy reference "
            f"{s['mi_ref']}. In the event of General Average being declared, the provisions of the York-Antwerp "
            f"Rules 2016 shall apply, and the Charterer's insurers shall provide a General Average guarantee "
            f"before release of the cargo.\n\n"

            f"6. INDEMNITY AND LIABILITY\n\n"
            f"The Owner shall indemnify, defend, and hold harmless the Charterer against any and all claims, "
            f"damages, losses, costs, and expenses arising from or in connection with the Owner's negligence, "
            f"breach of warranty, or wilful misconduct, including but not limited to damage to port facilities, "
            f"pollution from the Vessel, or personal injury to third parties caused by the Vessel's crew. The "
            f"Charterer shall indemnify the Owner against all claims arising from the nature, condition, or "
            f"packaging of the cargo, or from the Charterer's failure to comply with applicable regulations "
            f"regarding the cargo. A Letter of Indemnity ({s['loi_ref']}) has been issued by the Charterer in "
            f"favour of the Owner to cover delivery of cargo without presentation of original Bills of Lading, "
            f"supported by a bank guarantee from {s['bank']}.\n\n"

            f"7. GOVERNING LAW AND DISPUTE RESOLUTION\n\n"
            f"This Charter Party shall be governed by and construed in accordance with {s['governing_law']}. "
            f"Any dispute arising out of or in connection with this agreement, including any question regarding "
            f"its existence, validity, or termination, shall be referred to and finally resolved by arbitration "
            f"in {s['arb_city']} in accordance with {s['arb_rules']}. The arbitral tribunal shall consist of "
            f"three (3) arbitrators, one appointed by each party and the third appointed by the two "
            f"party-appointed arbitrators. The language of the arbitration shall be English. The award of the "
            f"tribunal shall be final and binding on both parties.\n\n"

            f"8. SANCTIONS AND COMPLIANCE\n\n"
            f"Both parties warrant and represent that they shall comply with all applicable sanctions laws and "
            f"regulations, including but not limited to those imposed by the United Nations Security Council, "
            f"the European Union, the United States Office of Foreign Assets Control (OFAC), and the Monetary "
            f"Authority of Singapore. Neither party shall be required to perform any obligation under this "
            f"Charter Party if such performance would result in a breach of any applicable sanctions regime. "
            f"Each party shall promptly notify the other if it becomes aware of any sanctions-related issue "
            f"that may affect the performance of this agreement. The Vessel shall not call at any port or "
            f"engage in any trade that would expose either party to sanctions liability.\n\n"

            f"9. FORCE MAJEURE\n\n"
            f"Neither party shall be liable for any failure or delay in performing its obligations under this "
            f"Charter Party to the extent that such failure or delay results from circumstances beyond the "
            f"reasonable control of that party, including but not limited to acts of God, war, terrorism, piracy, "
            f"epidemic, government restrictions, port closures, blockades, embargoes, labour disputes, or severe "
            f"weather conditions. The affected party shall give prompt written notice to the other party of the "
            f"force majeure event and shall use all reasonable endeavours to mitigate its effects.\n\n"

            f"SCHEDULE OF RELATED DOCUMENTS\n\n"
            f"This Charter Party ({s['cp_ref']}) is to be read in conjunction with the following documents "
            f"forming part of the contractual framework for voyage {s['voyage_id']}: Bill of Lading "
            f"{s['bl_ref']}, Marine Insurance Policy {s['mi_ref']}, and Letter of Indemnity {s['loi_ref']}. "
            f"Any amendments to this Charter Party must be made in writing and signed by duly authorised "
            f"representatives of both parties.\n"
        ),
    }


def _make_bill_of_lading(s):
    bl_date = s["base_date"] + datetime.timedelta(days=random.randint(5, 10))
    d = bl_date.strftime("%d %B %Y")
    return {
        "_id": s["bl_ref"],
        "type": "bill_of_lading",
        "title": "Bill of Lading",
        "reference": s["bl_ref"],
        "voyage_id": s["voyage_id"],
        "date": bl_date,
        "vessel": s["vessel_name"],
        "imo": s["imo"],
        "carrier": s["owner"],
        "shipper": s["charterer"],
        "consignee": s["consignee"],
        "loading_port": s["loading_port"],
        "discharge_port": s["discharge_port"],
        "cargo": {"name": s["cargo_name"], "code": s["cargo_code"], "quantity": s["cargo_qty"], "unit": s["cargo_unit"]},
        "financial": {"freight_rate": s["freight_rate"], "total_freight": s["total_freight"], "status": "Prepaid"},
        "governing_law": s["governing_law"],
        "arbitration": f"{s['arb_city']} ({s['arb_rules']})",
        "related_documents": [s["cp_ref"], s["mi_ref"], s["loi_ref"]],
        "content": (
            f"BILL OF LADING\n"
            f"B/L No.: {s['bl_ref']}  |  Date: {d}\n"
            f"{'─' * 60}\n\n"

            f"The Carrier, {s['owner']}, hereby acknowledges receipt of the goods described below in apparent "
            f"good order and condition (unless otherwise stated herein) for carriage by the motor vessel "
            f"{s['vessel_name']} (IMO Number: {s['imo']}) from the port of {s['loading_port']} "
            f"({s['loading_country']}) to the port of {s['discharge_port']} ({s['discharge_country']}), "
            f"subject to the terms and conditions of this Bill of Lading and the Charter Party dated "
            f"{s['base_date'].strftime('%d %B %Y')} between {s['owner']} and {s['charterer']} "
            f"(reference {s['cp_ref']}).\n\n"

            f"SHIPPER AND CONSIGNEE\n\n"
            f"Shipper: {s['charterer']}, acting in its capacity as charterer under Charter Party {s['cp_ref']}. "
            f"Consignee: {s['consignee']}, or to their order. Notify Party: {s['consignee']}, with a copy to "
            f"{s['bank']} as loss payee under Letter of Credit {s['lc_ref']}. The Consignee shall present the "
            f"original Bill of Lading at the discharge port to take delivery of the cargo. In the event that "
            f"original Bills of Lading are not available at the discharge port, delivery may be effected against "
            f"a Letter of Indemnity ({s['loi_ref']}) issued by the Charterer with a bank guarantee from "
            f"{s['bank']}.\n\n"

            f"DESCRIPTION OF GOODS\n\n"
            f"Cargo: {s['cargo_name']} ({s['cargo_code']}), quantity approximately {s['cargo_qty']:,} "
            f"{s['cargo_unit']} as declared by the Shipper. Said to contain the goods as described above. "
            f"The Carrier has not verified the nature, quantity, weight, measure, quality, contents, or value "
            f"of the cargo and accepts no responsibility for any misdescription. The cargo has been loaded on "
            f"board the Vessel on {d} at {s['loading_port']} in the presence of the terminal operators and "
            f"under the supervision of the Master. Cargo was inspected by independent surveyors prior to loading "
            f"and a certificate of quality and quantity has been issued.\n\n"

            f"FREIGHT AND CHARGES\n\n"
            f"Freight has been calculated at the rate of USD {s['freight_rate']:.2f} per {s['cargo_unit']} as "
            f"agreed under Charter Party {s['cp_ref']}, totalling approximately USD {s['total_freight']:,.2f}. "
            f"Freight is prepaid and deemed fully earned upon loading, Vessel and/or cargo lost or not lost. "
            f"All additional port charges, canal dues, and ancillary costs at the loading port are for the "
            f"account of the Charterer, and those at the discharge port are for the account of the Consignee, "
            f"unless otherwise agreed under the Charter Party.\n\n"

            f"INSURANCE\n\n"
            f"The cargo carried under this Bill of Lading is insured under Marine Insurance Policy {s['mi_ref']} "
            f"issued by {s['insurer_name']}, on Institute Cargo Clauses (A) — All Risks terms. The insured "
            f"value of the cargo is USD {s['insured_value']:,.2f}. Any claim for cargo damage or loss shall be "
            f"notified to the underwriters within seventy-two (72) hours of delivery or the date when the cargo "
            f"should have been delivered. Claimants must present this Bill of Lading ({s['bl_ref']}), the Charter "
            f"Party ({s['cp_ref']}), and the insurance certificate as supporting documentation.\n\n"

            f"GENERAL AVERAGE AND LIMITATION OF LIABILITY\n\n"
            f"General Average, if any, shall be adjusted, stated, and settled according to the York-Antwerp Rules "
            f"2016 at {s['arb_city']}, and as to matters not provided for by those rules, according to the laws "
            f"and usages at the port of {s['discharge_port']}. The Carrier's liability shall be determined in "
            f"accordance with the Hague-Visby Rules as incorporated in the Carriage of Goods by Sea legislation "
            f"of the applicable jurisdiction, and shall in no case exceed 666.67 SDR per package or 2 SDR per "
            f"kilogramme of the gross weight of the goods lost or damaged, whichever is higher.\n\n"

            f"GOVERNING LAW AND JURISDICTION\n\n"
            f"This Bill of Lading shall be governed by and construed in accordance with {s['governing_law']}, "
            f"subject to the mandatory application of the Hague-Visby Rules. Any dispute arising under or in "
            f"connection with this Bill of Lading shall be referred to arbitration in {s['arb_city']} in "
            f"accordance with {s['arb_rules']}. This Bill of Lading is issued pursuant to and incorporates all "
            f"terms, conditions, liberties, and exceptions of the Charter Party {s['cp_ref']}, including the "
            f"law and arbitration clause therein.\n"
        ),
    }


def _make_marine_insurance(s):
    mi_date = s["base_date"] + datetime.timedelta(days=random.randint(2, 5))
    d = mi_date.strftime("%d %B %Y")
    premium = round(s["insured_value"] * random.uniform(0.0006, 0.0015), 2)
    return {
        "_id": s["mi_ref"],
        "type": "marine_insurance",
        "title": "Marine Cargo Insurance Policy",
        "reference": s["mi_ref"],
        "voyage_id": s["voyage_id"],
        "date": mi_date,
        "vessel": s["vessel_name"],
        "imo": s["imo"],
        "assured": s["charterer"],
        "co_assured": s["consignee"],
        "underwriter": s["insurer_name"],
        "insurer_short": s["insurer_short"],
        "loading_port": s["loading_port"],
        "discharge_port": s["discharge_port"],
        "cargo": {"name": s["cargo_name"], "code": s["cargo_code"], "quantity": s["cargo_qty"], "unit": s["cargo_unit"]},
        "financial": {
            "insured_value": s["insured_value"],
            "premium": premium,
            "currency": "USD",
        },
        "loss_payee": s["bank"],
        "governing_law": s["governing_law"],
        "related_documents": [s["cp_ref"], s["bl_ref"], s["loi_ref"]],
        "content": (
            f"MARINE CARGO INSURANCE POLICY\n"
            f"Policy No.: {s['mi_ref']}  |  Date: {d}\n"
            f"{'─' * 60}\n\n"

            f"This Marine Cargo Insurance Policy is issued by {s['insurer_name']} (hereinafter \"the "
            f"Underwriter\") in favour of {s['charterer']} (hereinafter \"the Assured\") and {s['consignee']} "
            f"(hereinafter \"the Co-Assured\"), covering the transit of goods described below from the port of "
            f"{s['loading_port']} ({s['loading_country']}) to the port of {s['discharge_port']} "
            f"({s['discharge_country']}) on board the motor vessel {s['vessel_name']} (IMO: {s['imo']}), "
            f"pursuant to Charter Party {s['cp_ref']} and Bill of Lading {s['bl_ref']}.\n\n"

            f"SUBJECT MATTER INSURED\n\n"
            f"Cargo: {s['cargo_name']} ({s['cargo_code']}), approximate quantity {s['cargo_qty']:,} "
            f"{s['cargo_unit']} as described in Bill of Lading {s['bl_ref']}. The insured value is USD "
            f"{s['insured_value']:,.2f}, being one hundred and ten percent (110%) of the CIF value of the goods, "
            f"inclusive of freight charges as per Charter Party {s['cp_ref']}. The premium payable for this "
            f"policy is USD {premium:,.2f}, due within fourteen (14) days of the inception date. The Loss "
            f"Payee under this policy is {s['bank']}, acting as the issuing bank under Letter of Credit "
            f"{s['lc_ref']}.\n\n"

            f"CONDITIONS OF COVER\n\n"
            f"This policy is subject to the Institute Cargo Clauses (A) — All Risks, the Institute War "
            f"Clauses (Cargo), and the Institute Strikes Clauses (Cargo), as published by the Institute of "
            f"London Underwriters. Cover attaches from the time the goods leave the warehouse or place of "
            f"storage at {s['loading_port']} for the commencement of transit and continues during the ordinary "
            f"course of transit, including loading onto and discharge from the Vessel, until the goods are "
            f"delivered to the Consignee's warehouse at {s['discharge_port']} or until the expiry of sixty (60) "
            f"days after discharge from the Vessel, whichever first occurs. Transit by connecting conveyances, "
            f"including road, rail, and inland waterway, is included within the scope of this cover.\n\n"

            f"EXCLUSIONS\n\n"
            f"This policy does not cover loss, damage, or expense attributable to the wilful misconduct of the "
            f"Assured; ordinary leakage, loss in weight or volume, or ordinary wear and tear; insufficiency or "
            f"unsuitability of packing or preparation; inherent vice or nature of the subject matter insured; "
            f"delay, even though the delay is caused by an insured peril; insolvency or financial default of "
            f"the owners, managers, charterers, or operators of the Vessel; or loss, damage, or expense arising "
            f"from the use of any nuclear, chemical, biological, or electromagnetic weapon. The sanctions "
            f"limitation and exclusion clause applies in accordance with the compliance requirements of Charter "
            f"Party {s['cp_ref']}.\n\n"

            f"CLAIMS PROCEDURE\n\n"
            f"In the event of loss or damage that may give rise to a claim under this policy, the Assured or "
            f"their agents must give notice to the Underwriter or their local settling agent within seventy-two "
            f"(72) hours of discovery of the loss or damage. An independent surveyor shall be appointed by the "
            f"Underwriter to inspect the damaged cargo before disposal or repair. The following documents are "
            f"required to support any claim: (i) this policy or insurance certificate; (ii) the original or copy "
            f"of the Bill of Lading ({s['bl_ref']}); (iii) the Charter Party ({s['cp_ref']}); (iv) commercial "
            f"invoice; (v) packing list; (vi) survey report; and (vii) any other documentation reasonably "
            f"requested by the Underwriter.\n\n"

            f"GENERAL AVERAGE\n\n"
            f"In the event of General Average being declared, the Underwriter shall pay the Assured's "
            f"proportion of General Average contributions, salvage, and special charges, adjusted according to "
            f"the York-Antwerp Rules 2016, as referenced in Charter Party {s['cp_ref']} and Bill of Lading "
            f"{s['bl_ref']}. The Underwriter shall provide a General Average guarantee and/or cash deposit "
            f"as required by the Average Adjusters to secure release of the cargo at the port of "
            f"{s['discharge_port']}. The Assured shall cooperate fully with the Average Adjusters and provide "
            f"all requested documentation in a timely manner.\n\n"

            f"SUBROGATION\n\n"
            f"Upon payment of any claim under this policy, the Underwriter shall be subrogated to all rights "
            f"of recovery of the Assured against any carrier, bailee, or other third party responsible for the "
            f"loss or damage, including but not limited to {s['owner']} as carrier under Bill of Lading "
            f"{s['bl_ref']}. The Assured shall execute all necessary documents and take all necessary steps to "
            f"preserve such rights of recovery. This policy is governed by {s['governing_law']} and forms part "
            f"of the contractual documentation for voyage {s['voyage_id']}, to be read in conjunction with "
            f"Charter Party {s['cp_ref']}, Bill of Lading {s['bl_ref']}, and Letter of Indemnity "
            f"{s['loi_ref']}.\n"
        ),
    }


def _make_letter_of_indemnity(s):
    loi_date = s["base_date"] + datetime.timedelta(days=random.randint(4, 8))
    d = loi_date.strftime("%d %B %Y")
    guarantee_value = round(s["insured_value"] * 1.1, 2)
    return {
        "_id": s["loi_ref"],
        "type": "letter_of_indemnity",
        "title": "Letter of Indemnity",
        "reference": s["loi_ref"],
        "voyage_id": s["voyage_id"],
        "date": loi_date,
        "vessel": s["vessel_name"],
        "imo": s["imo"],
        "from_party": s["charterer"],
        "to_party": s["owner"],
        "consignee": s["consignee"],
        "loading_port": s["loading_port"],
        "discharge_port": s["discharge_port"],
        "cargo": {"name": s["cargo_name"], "code": s["cargo_code"], "quantity": s["cargo_qty"], "unit": s["cargo_unit"]},
        "financial": {"bank_guarantee": guarantee_value, "bank": s["bank"], "currency": "USD"},
        "governing_law": s["governing_law"],
        "arbitration": f"{s['arb_city']} ({s['arb_rules']})",
        "related_documents": [s["cp_ref"], s["bl_ref"], s["mi_ref"]],
        "content": (
            f"LETTER OF INDEMNITY\n"
            f"Reference: {s['loi_ref']}  |  Date: {d}\n"
            f"{'─' * 60}\n\n"

            f"TO: {s['owner']}\n"
            f"FROM: {s['charterer']}\n\n"

            f"Dear Sirs,\n\n"

            f"We refer to the voyage of the motor vessel {s['vessel_name']} (IMO: {s['imo']}) from the port "
            f"of {s['loading_port']} ({s['loading_country']}) to the port of {s['discharge_port']} "
            f"({s['discharge_country']}), carrying a cargo of approximately {s['cargo_qty']:,} "
            f"{s['cargo_unit']} of {s['cargo_name']} ({s['cargo_code']}), shipped under Bill of Lading "
            f"{s['bl_ref']} dated {s['base_date'].strftime('%d %B %Y')}, pursuant to Charter Party "
            f"{s['cp_ref']}.\n\n"

            f"REQUEST FOR DELIVERY WITHOUT ORIGINAL BILL OF LADING\n\n"
            f"The above cargo has arrived at {s['discharge_port']} and the original Bills of Lading have not "
            f"yet been received by the Consignee, {s['consignee']}. We hereby request that you instruct the "
            f"Master of the Vessel to deliver the said cargo to {s['consignee']} or their agents at "
            f"{s['discharge_port']} without production of the original Bill of Lading ({s['bl_ref']}). We "
            f"acknowledge that this request is made at our sole risk and responsibility and that the normal "
            f"requirement for presentation of original Bills of Lading before release of cargo is a fundamental "
            f"condition of the contract of carriage.\n\n"

            f"INDEMNITY\n\n"
            f"In consideration of your complying with our above request, we, {s['charterer']}, hereby "
            f"irrevocably and unconditionally agree to indemnify you, {s['owner']}, your servants and agents, "
            f"and to hold all of you harmless from and against any and all claims, demands, actions, proceedings, "
            f"liabilities, losses, damages, costs, and expenses (including but not limited to legal costs on a "
            f"full indemnity basis) of whatsoever nature which may be brought against you, or which you may "
            f"sustain, incur, suffer, or be put to, by reason of or in connection with the delivery of the "
            f"cargo to {s['consignee']} or to their order at {s['discharge_port']} without presentation of "
            f"the original Bill of Lading ({s['bl_ref']}). This indemnity shall extend to all consequences "
            f"of such delivery, including but not limited to claims by holders of the original Bills of Lading, "
            f"cargo insurers under policy {s['mi_ref']}, or any other party with a legitimate interest in "
            f"the cargo.\n\n"

            f"BANK GUARANTEE\n\n"
            f"In support of this Letter of Indemnity, {s['bank']} has issued an irrevocable and unconditional "
            f"bank guarantee in the amount of USD {guarantee_value:,.2f} (being one hundred and ten percent of "
            f"the insured value under policy {s['mi_ref']}), valid for a period of thirty-six (36) months from "
            f"the date hereof, in favour of {s['owner']}. The bank guarantee shall be callable on first demand "
            f"without requiring proof of the underlying claim. In the event that the bank guarantee expires "
            f"before all potential claims have been settled or time-barred, we undertake to procure a renewal "
            f"of the guarantee on the same terms and conditions.\n\n"

            f"RETURN OF ORIGINAL DOCUMENTS\n\n"
            f"We hereby undertake to deliver the original Bills of Lading ({s['bl_ref']}) to you within ninety "
            f"(90) days of the date of this Letter of Indemnity. Upon delivery of the original Bills of Lading "
            f"duly endorsed, the bank guarantee shall be released and this Letter of Indemnity shall cease to "
            f"have effect, save in respect of any claims that have already been notified prior to such date. "
            f"We shall keep you informed of the status of the original documents and shall notify you immediately "
            f"if it becomes apparent that the ninety-day deadline cannot be met.\n\n"

            f"GOVERNING LAW AND DISPUTE RESOLUTION\n\n"
            f"This Letter of Indemnity shall be governed by and construed in accordance with {s['governing_law']}. "
            f"Any dispute arising out of or in connection with this Letter of Indemnity shall be referred to "
            f"arbitration in {s['arb_city']} in accordance with {s['arb_rules']}. This Letter of Indemnity "
            f"is to be read in conjunction with Charter Party {s['cp_ref']}, Bill of Lading {s['bl_ref']}, "
            f"and Marine Insurance Policy {s['mi_ref']}, all forming part of the contractual documentation for "
            f"voyage {s['voyage_id']}.\n\n"

            f"Yours faithfully,\n"
            f"{s['charterer']}\n"
        ),
    }


def _extract_graph(s):
    """Extract entities and relationships from a voyage's shared data."""
    entities = [
        (s["cp_ref"], "Document"), (s["bl_ref"], "Document"),
        (s["mi_ref"], "Document"), (s["loi_ref"], "Document"),
        (s["vessel_name"], "Vessel"), (s["owner"], "Party"),
        (s["charterer"], "Party"), (s["consignee"], "Party"),
        (s["insurer_name"], "Insurance"), (s["loading_port"], "Port"),
        (s["discharge_port"], "Port"), (s["cargo_name"], "Cargo"),
        (s["governing_law"], "Legal_Term"), (s["bank"], "Financial_Term"),
        (f"{s['arb_city']} ({s['arb_rules']})", "Legal_Term"),
        (s["classification"], "Regulation"),
    ]

    doc_refs = [s["cp_ref"], s["bl_ref"], s["mi_ref"], s["loi_ref"]]

    relationships = []

    for ref in doc_refs:
        relationships.append((ref, s["vessel_name"], "INVOLVES_VESSEL"))
        relationships.append((ref, s["loading_port"], "SHIPS_FROM"))
        relationships.append((ref, s["discharge_port"], "SHIPS_TO"))
        relationships.append((ref, s["cargo_name"], "CARRIES"))
        relationships.append((ref, s["governing_law"], "GOVERNED_BY"))
        relationships.append((ref, f"{s['arb_city']} ({s['arb_rules']})", "ARBITRATED_IN"))

    relationships.append((s["cp_ref"], s["owner"], "PARTY_OWNER"))
    relationships.append((s["cp_ref"], s["charterer"], "PARTY_CHARTERER"))
    relationships.append((s["bl_ref"], s["owner"], "CARRIER"))
    relationships.append((s["bl_ref"], s["charterer"], "SHIPPER"))
    relationships.append((s["bl_ref"], s["consignee"], "CONSIGNED_TO"))
    relationships.append((s["mi_ref"], s["insurer_name"], "UNDERWRITTEN_BY"))
    relationships.append((s["mi_ref"], s["charterer"], "ASSURED"))
    relationships.append((s["mi_ref"], s["consignee"], "CO_ASSURED"))
    relationships.append((s["mi_ref"], s["bank"], "LOSS_PAYEE"))
    relationships.append((s["loi_ref"], s["charterer"], "INDEMNITOR"))
    relationships.append((s["loi_ref"], s["owner"], "BENEFICIARY"))
    relationships.append((s["loi_ref"], s["consignee"], "DELIVERY_TO"))

    relationships.append((s["vessel_name"], s["owner"], "OWNED_BY"))
    relationships.append((s["vessel_name"], s["classification"], "CLASSIFIED_BY"))

    for i, ref in enumerate(doc_refs):
        for other_ref in doc_refs[i + 1:]:
            relationships.append((ref, other_ref, "REFERENCES"))

    return entities, relationships


def generate_all(db, num_voyages=2500, progress_callback=None):
    """Generate all documents and build the knowledge graph. Returns stats."""
    import time
    t0 = time.time()

    docs_col = db["documents"]
    graph_col = db["knowledge_graph"]

    docs_col.drop()
    graph_col.drop()

    all_documents = []
    entity_map = {}
    rel_buffer = []

    for v in range(1, num_voyages + 1):
        voyage = generate_voyage(v)

        all_documents.extend(voyage["documents"])

        for ename, etype in voyage["entities"]:
            if ename not in entity_map:
                entity_map[ename] = {"_id": ename, "type": etype, "source_documents": set(), "relationships": []}
            for doc in voyage["documents"]:
                entity_map[ename]["source_documents"].add(doc["_id"])

        for src, tgt, rtype in voyage["relationships"]:
            if src not in entity_map:
                entity_map[src] = {"_id": src, "type": "Unknown", "source_documents": set(), "relationships": []}
            entity_map[src]["relationships"].append({"target": tgt, "type": rtype})
            if tgt not in entity_map:
                entity_map[tgt] = {"_id": tgt, "type": "Unknown", "source_documents": set(), "relationships": []}

        if progress_callback and v % 500 == 0:
            progress_callback(v, num_voyages)

    t1 = time.time()
    gen_time = round(t1 - t0, 2)

    BATCH = 1000
    for i in range(0, len(all_documents), BATCH):
        docs_col.insert_many(all_documents[i:i + BATCH])

    t2 = time.time()
    doc_insert_time = round(t2 - t1, 2)

    graph_docs = []
    for ename, edata in entity_map.items():
        seen = set()
        unique_rels = []
        for r in edata["relationships"]:
            key = f"{r['target']}|{r['type']}"
            if key not in seen:
                seen.add(key)
                unique_rels.append(r)
        graph_docs.append({
            "_id": edata["_id"],
            "type": edata["type"],
            "source_documents": list(edata["source_documents"]),
            "relationships": unique_rels,
        })

    for i in range(0, len(graph_docs), BATCH):
        graph_col.insert_many(graph_docs[i:i + BATCH])

    t3 = time.time()
    graph_insert_time = round(t3 - t2, 2)

    docs_col.create_index("type")
    docs_col.create_index("vessel")
    docs_col.create_index("voyage_id")
    docs_col.create_index("owner")
    docs_col.create_index("charterer")
    docs_col.create_index("loading_port")
    docs_col.create_index("discharge_port")
    graph_col.create_index("type")
    graph_col.create_index("source_documents")
    graph_col.create_index("relationships.target")

    t4 = time.time()

    total_rels = sum(len(e["relationships"]) for e in graph_docs)

    return {
        "documents_generated": len(all_documents),
        "voyages": num_voyages,
        "entities_in_graph": len(graph_docs),
        "relationships_in_graph": total_rels,
        "timing": {
            "generation_seconds": gen_time,
            "document_insert_seconds": doc_insert_time,
            "graph_insert_seconds": graph_insert_time,
            "index_creation_seconds": round(t4 - t3, 2),
            "total_seconds": round(t4 - t0, 2),
        },
    }


# ─── CLI ────────────────────────────────────────────────────────────────────────
# Run directly as `python generator.py` to rebuild documents + knowledge graph
# without spinning up the FastAPI backend. The `/api/generate` endpoint in app.py
# still works (it's a thin wrapper around generate_all above) — this is just the
# no-backend path for the same job.

def main() -> int:
    import argparse
    import os
    import time
    from dotenv import load_dotenv

    parser = argparse.ArgumentParser(
        description="Generate maritime documents and build the knowledge graph in MongoDB. "
                    "Drops and recreates the `documents` and `knowledge_graph` collections.",
    )
    parser.add_argument(
        "--voyages",
        type=int,
        default=2500,
        help="Number of voyages to generate. Each voyage = 4 documents. Default: 2500 (= 10K docs).",
    )
    parser.add_argument(
        "--db",
        type=str,
        default="maritime_demo",
        help="MongoDB database name. Default: maritime_demo.",
    )
    parser.add_argument(
        "--mongodb-uri",
        type=str,
        default=None,
        help="MongoDB connection string. Defaults to $MONGODB_URI from .env.",
    )
    parser.add_argument(
        "--yes",
        "-y",
        action="store_true",
        help="Skip the 'this will drop the collections' confirmation prompt.",
    )
    args = parser.parse_args()

    load_dotenv()
    uri = args.mongodb_uri or os.environ.get("MONGODB_URI")
    if not uri:
        parser.error("MONGODB_URI is not set. Add it to .env or pass --mongodb-uri.")

    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    try:
        client.admin.command("ping")
    except Exception as e:
        raise SystemExit(f"MongoDB connection failed: {e}")
    print(f"Connected to MongoDB → database: {args.db}")

    db = client[args.db]

    # Safety: this drops `documents` and `knowledge_graph`. Prompt unless -y.
    if not args.yes:
        existing_docs = db["documents"].estimated_document_count()
        existing_graph = db["knowledge_graph"].estimated_document_count()
        if existing_docs or existing_graph:
            print(
                f"WARNING: {args.db}.documents has {existing_docs} docs, "
                f"{args.db}.knowledge_graph has {existing_graph} entities. "
                "Both collections will be DROPPED."
            )
            answer = input("Continue? [y/N] ").strip().lower()
            if answer not in ("y", "yes"):
                print("Aborted.")
                return 1

    def progress(done: int, total: int) -> None:
        print(f"  [progress] {done}/{total} voyages generated")

    print(f"Generating {args.voyages} voyages (~{args.voyages * 4} documents)...")
    started = time.time()
    stats = generate_all(db, num_voyages=args.voyages, progress_callback=progress)
    elapsed = time.time() - started

    print("\nDone.")
    print(f"  documents        : {stats['documents_generated']:,}")
    print(f"  voyages          : {stats['voyages']:,}")
    print(f"  graph entities   : {stats['entities_in_graph']:,}")
    print(f"  graph relations  : {stats['relationships_in_graph']:,}")
    print(f"  timing breakdown : {stats['timing']}")
    print(f"  wall clock       : {elapsed:.1f}s")

    client.close()
    return 0


if __name__ == "__main__":
    import sys
    sys.exit(main())
