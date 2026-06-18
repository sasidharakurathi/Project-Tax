"""
Seed default transaction categories and common Indian bank categorization rules.

Safe to re-run: uses get_or_create so existing rows are not duplicated.
All stdout text is ASCII to avoid cp1252 crash on Windows (see memory note).
"""
from __future__ import annotations

from django.core.management.base import BaseCommand
from django.db import transaction


CATEGORIES = [
    # (slug, name, category_type, is_system)
    # ---- Income ----
    ("salary", "Salary", "income", True),
    ("freelance-income", "Freelance / Consulting Income", "income", True),
    ("interest-income", "Interest Income", "income", True),
    ("dividend", "Dividend", "income", True),
    ("rent-received", "Rent Received", "income", True),
    ("other-income", "Other Income", "income", True),
    # ---- Expense ----
    ("rent-paid", "Rent Paid", "expense", True),
    ("food-dining", "Food & Dining", "expense", True),
    ("utilities", "Utilities (Electricity/Water/Gas)", "expense", True),
    ("transport", "Transport & Fuel", "expense", True),
    ("healthcare", "Healthcare & Medical", "expense", True),
    ("shopping", "Shopping & E-commerce", "expense", True),
    ("education", "Education", "expense", True),
    ("emi-loan", "EMI / Loan Repayment", "expense", True),
    ("insurance-premium", "Insurance Premium", "expense", True),
    ("other-expense", "Other Expense", "expense", True),
    # ---- Investment ----
    ("mutual-fund-sip", "Mutual Fund / SIP", "investment", True),
    ("ppf", "PPF", "investment", True),
    ("nps", "NPS", "investment", True),
    ("fd-rd", "FD / RD", "investment", True),
    ("stocks", "Stocks / Equity", "investment", True),
    ("other-investment", "Other Investment", "investment", True),
    # ---- Tax ----
    ("income-tax", "Income Tax", "tax", True),
    ("advance-tax", "Advance Tax", "tax", True),
    ("gst-payment", "GST Payment", "tax", True),
    # ---- Transfer / Internal ----
    ("atm-withdrawal", "ATM Withdrawal", "transfer", True),
    ("upi-transfer", "UPI Transfer", "transfer", True),
    ("bank-transfer", "Bank Transfer (NEFT/IMPS/RTGS)", "transfer", True),
    ("internal-transfer", "Internal Transfer", "transfer", True),
]


RULES = [
    # (pattern, category_slug, priority)
    # ---- Income ----
    (r"SALARY|SAL/\d|SALARIES|EMPLOYER", "salary", 90),
    (r"INTEREST CREDIT|INT CREDIT|SAVINGS INT|SWEEP INT", "interest-income", 85),
    (r"DIVIDEND|DIV PAID", "dividend", 85),
    (r"RENT CREDIT|RENTAL INCOME", "rent-received", 80),
    (r"FREELANCE|CONSULTING|PROFESSIONAL FEE|PROF FEE", "freelance-income", 80),
    # ---- EMI / Loan ----
    (r"EMI|HOME LOAN|CAR LOAN|PERSONAL LOAN|LOAN REPAY", "emi-loan", 88),
    # ---- Insurance ----
    (r"LIC|LIFE INSURANCE|HDFC LIFE|ICICI PRU|BAJAJ ALLIANZ|STAR HEALTH|"
     r"MAX LIFE|TATA AIA|NATIONAL INSURANCE|NEW INDIA ASSURANCE", "insurance-premium", 87),
    # ---- Investments ----
    (r"SIP|MUTUAL FUND|MIRAE|PPFAS|NIPPON|KOTAK MAHINDRA AMC|DSP|MOTILAL|"
     r"HDFC AMC|ICICI AMC|AXIS AMC|UTI AMC|ADITYA BIRLA|FRANKLIN TEMPLETON", "mutual-fund-sip", 86),
    (r"PPF|PUBLIC PROVIDENT FUND", "ppf", 86),
    (r"NPS|NATIONAL PENSION|PRAN|ENPS", "nps", 86),
    (r"FIXED DEPOSIT|FD OPEN|RD OPEN|RECURRING DEPOSIT", "fd-rd", 85),
    (r"ZERODHA|GROWW|UPSTOX|ANGEL BROKING|SHAREKHAN|MOTILAL OSWAL SECURITIES", "stocks", 84),
    # ---- Tax ----
    (r"INCOME TAX|TDS|ADVANCE TAX|SELF ASSESSMENT|CHALLAN 280|ITNS 280", "income-tax", 92),
    (r"ADVANCE TAX|CHALLAN 280|Q\d ADVANCE", "advance-tax", 93),
    (r"GST|IGST|CGST|SGST|GSTIN", "gst-payment", 90),
    # ---- Utilities ----
    (r"ELECTRICITY|BESCOM|MSEDCL|TSSPDCL|TANGEDCO|TNEB|WBSEDCL|DHBVN|UHBVN|"
     r"BSES|TORRENT POWER|CESC|JVVNL|ENERGY BILL", "utilities", 82),
    (r"WATER BILL|JJM|BWSSB|MJP|DJB|JNPT WATER", "utilities", 82),
    (r"GAS BILL|IGL|MGL|MAHANAGAR GAS|INDRAPRASTHA GAS|GAIL|ADANI GAS", "utilities", 82),
    (r"BROADBAND|AIRTEL|JIOFIBER|JIO|BSNL|VODAFONE|VI |TATA SKY|DISH TV|"
     r"TATA PLAY|INTERNET BILL|MOBILE BILL", "utilities", 81),
    # ---- Food & Dining ----
    (r"ZOMATO|SWIGGY|DUNZO|BLINKIT|ZEPTO|INSTAMART|BIGBASKET|GROFERS", "food-dining", 80),
    (r"RESTAURANT|CAFE|HOTEL FOOD|DOMINOS|PIZZA HUT|KFC|MCDONALDS|STARBUCKS|"
     r"SUBWAY|BURGER KING", "food-dining", 78),
    # ---- Transport ----
    (r"UBER|OLA|RAPIDO|METRO RAIL|DMRC|BMTC|APSRTC|IRCTC|INDIAN RAILWAY|"
     r"RAILWAY|MAKE MY TRIP|CLEARTRIP|GOIBIBO", "transport", 80),
    (r"PETROL|DIESEL|FUEL|HP PUMP|IOCL|BHARAT PETROLEUM|HPCL", "transport", 79),
    # ---- Healthcare ----
    (r"APOLLO|MANIPAL|FORTIS|MAX HOSPITAL|MEDANTA|NARAYANA|ASTER|"
     r"MEDPLUS|NETMEDS|PHARMEASY|1MG|PHARMACY|HOSPITAL|CLINIC|DIAGNOSTIC|"
     r"THYROCARE|LALBHAI|PRACTO", "healthcare", 80),
    # ---- Shopping ----
    (r"AMAZON|FLIPKART|MYNTRA|NYKAA|MEESHO|SNAPDEAL|AJIO|TATACLIQ|"
     r"RELIANCE DIGITAL|CROMA|VIJAY SALES", "shopping", 78),
    # ---- Education ----
    (r"SCHOOL FEE|COLLEGE FEE|TUITION|BYJU|UNACADEMY|VEDANTU|COURSERA|UDEMY|"
     r"EXAM FEE|UPSC|JEE|NEET", "education", 80),
    # ---- Rent ----
    (r"RENT PAID|RENT DEBIT|HOUSE RENT|HRA", "rent-paid", 82),
    # ---- ATM ----
    (r"ATM WDL|ATM CASH|CASH WITHDRAWAL|ATM-", "atm-withdrawal", 85),
    # ---- Bank Transfer ----
    # Same direction-blindness issue as UPI below: a "DEP TFR ... NEFT/IMPS/RTGS"
    # credit is money received (e.g. PayPal payouts, client payments), not an
    # internal transfer, so it must outrank the generic NEFT/IMPS/RTGS rule.
    (r"\bDEP\b.{0,15}(NEFT|IMPS|RTGS)", "other-income", 61),
    (r"NEFT|IMPS|RTGS", "bank-transfer", 60),
    # UPI descriptions usually encode direction (UPI/DR/... vs UPI/CR/...,
    # or a WDL/DEP prefix) — money *received* via UPI is income, not a
    # transfer, even though the bank's own narration doesn't say "salary".
    # This must outrank the generic UPI rule below so credits aren't
    # swallowed into "UPI Transfer" and silently dropped from income totals.
    (r"UPI/CR|UPI-CR|\bDEP\b.{0,15}UPI", "other-income", 59),
    (r"UPI/|UPI-|@|VPA", "upi-transfer", 58),
    # ---- Internal (low priority, catches bank-internal credits) ----
    (r"INT REV|SWEEP|REVERSE|REFUND.*BANK|BANK CHARGE|SERVICE CHARGE|SMS CHARGE", "internal-transfer", 40),
]


class Command(BaseCommand):
    help = "Seed default transaction categories and categorization rules."

    def add_arguments(self, parser) -> None:  # noqa: ANN001
        parser.add_argument(
            "--reset-rules",
            action="store_true",
            help="Delete all existing rules before re-seeding (keeps categories).",
        )

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        from apps.banking.models import CategorizationRule, TransactionCategory

        if options["reset_rules"]:
            deleted, _ = CategorizationRule.objects.all().delete()
            self.stdout.write(f"Deleted {deleted} existing rules.")

        cat_map: dict[str, object] = {}
        cats_created = 0
        for slug, name, cat_type, is_system in CATEGORIES:
            obj, created = TransactionCategory.objects.get_or_create(
                slug=slug,
                defaults={"name": name, "category_type": cat_type, "is_system": is_system},
            )
            cat_map[slug] = obj
            if created:
                cats_created += 1

        self.stdout.write(
            f"Categories: {cats_created} created, {len(CATEGORIES) - cats_created} already existed."
        )

        rules_created = 0
        for pattern, cat_slug, priority in RULES:
            cat = cat_map.get(cat_slug)
            if cat is None:
                self.stdout.write(f"  WARNING: unknown category slug '{cat_slug}' in rule '{pattern}'")
                continue
            _, created = CategorizationRule.objects.get_or_create(
                pattern=pattern,
                defaults={"category": cat, "priority": priority, "is_active": True},
            )
            if created:
                rules_created += 1

        self.stdout.write(
            f"Rules: {rules_created} created, {len(RULES) - rules_created} already existed."
        )
        self.stdout.write("seed_categories complete.")
