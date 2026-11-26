import json
from datetime import timedelta
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from marketplace.models import Category, City, ContactedSeller, Favorite, Listing, ListingImage, SellerProfile

DEMO_EMAIL = "demo-seller@greenvasa.local"
DEMO_CONTACT_EMAIL = "demo-neighbour@greenvasa.local"

DEMO_CATEGORY_PRODUCTS = {
    "vehicles": [
        ("City commuter scooter", 32000, "Automatic scooter in good running condition, ideal for everyday local trips."),
        ("Hybrid city bicycle", 12500, "Comfortable hybrid bicycle with working gears and recently serviced brakes."),
    ],
    "mobiles-tablets": [
        ("Android smartphone, 128 GB", 14500, "Unlocked smartphone in good condition with charger and protective case."),
        ("Wi-Fi tablet, 10 inch", 12000, "Lightweight tablet suitable for reading, video calls and everyday browsing."),
    ],
    "electronics": [
        ("Mirrorless camera with kit lens", 28000, "Working mirrorless camera with kit lens, battery and charger."),
        ("Bluetooth noise-cancelling headphones", 6500, "Over-ear headphones with Bluetooth connectivity and carry case."),
    ],
    "appliances": [
        ("Compact microwave oven", 4200, "Clean, fully working microwave oven with turntable and power cable."),
        ("Energy-efficient table fan", 900, "Quiet table fan with three speed settings and stable base."),
    ],
    "furniture": [
        ("Two-seat fabric sofa", 8500, "Comfortable two-seat sofa with clean upholstery and sturdy wooden frame."),
        ("Solid wood bedside table", 1800, "Compact bedside table with drawer and shelf, ready for pickup."),
    ],
    "kitchen-dining": [
        ("Stainless steel cookware set", 1600, "Everyday cookware set with three pots and matching lids."),
        ("Ceramic dinner set for four", 1400, "Dinner plates, side plates and bowls in a simple neutral finish."),
    ],
    "home-decor-garden": [
        ("Indoor pothos plant with planter", 450, "Healthy, rooted pothos plant in a reusable ceramic planter."),
        ("Balcony herb garden starter kit", 700, "Planters and hand tools for growing herbs on a sunny balcony."),
    ],
    "books-education": [
        ("Popular science book collection", 800, "A bundle of gently used popular science and nature books."),
        ("Exam preparation guide set", 550, "Clean study guides with no missing pages; edition details in listing."),
    ],
    "sports-fitness": [
        ("Adjustable dumbbell pair", 2200, "Adjustable dumbbells with plates and secure collars for home workouts."),
        ("Football with hand pump", 650, "Well-kept size-five football with a small hand pump."),
    ],
    "kids-baby": [
        ("Wooden building blocks set", 500, "Clean, complete wooden blocks suitable for supervised play."),
        ("Baby stroller, foldable", 2600, "Foldable stroller with safety harness and working brakes."),
    ],
    "fashion-accessories": [
        ("Canvas daypack, 20 litre", 700, "Lightly used canvas daypack with adjustable straps and zipped pockets."),
        ("Woven cotton scarf", 350, "Soft cotton scarf in good condition; see listing for measurements."),
    ],
    "musical-instruments": [
        ("Acoustic guitar with gig bag", 4200, "Playable acoustic guitar with gig bag and spare string set."),
        ("61-key portable keyboard", 3600, "Portable keyboard with power adapter and working keys."),
    ],
    "tools-hardware": [
        ("Cordless drill with charger", 2800, "Working cordless drill with charger and a basic bit set."),
        ("Home hand-tool kit", 900, "Household tool kit with screwdrivers, pliers and measuring tape."),
    ],
    "pets": [
        ("Pet carrier, medium size", 800, "Clean, ventilated carrier suitable for a medium-sized pet."),
        ("Stainless steel pet bowl set", 300, "Pair of washable stainless steel bowls with non-slip bases."),
    ],
    "free": [
        ("Free: ceramic planters, set of three", 0, "Giving away three clean ceramic planters; local pickup only."),
        ("Free: children's storybooks", 0, "A small bundle of children's storybooks in readable condition."),
    ],
    "wanted": [
        ("Wanted: working study desk", 0, "Looking for a sturdy used study desk; please share condition and dimensions."),
        ("Wanted: beginner acoustic guitar", 0, "Looking for an affordable beginner guitar in playable condition."),
    ],
    "services": [
        ("Neighbourhood bicycle repair", 500, "Local bicycle tune-up service; final price depends on parts required."),
        ("Home maths tutoring session", 600, "One-to-one maths tutoring for school students; discuss schedule locally."),
    ],
    "others": [
        ("Decorative wall clock", 450, "Working wall clock with clean face and mounting hook."),
        ("Reusable travel luggage set", 1800, "Two-piece luggage set with working wheels and zips."),
    ],
}

DEMO_LISTINGS = [
    # ── Vehicles ──────────────────────────────────────────────────────────────
    (
        "vehicles",
        "Honda Activa 2019, single owner",
        38000,
        "used",
        "Portofino Street",
        {
            "vehicle_brand": "Honda",
            "vehicle_model": "Activa",
            "vehicle_year": 2019,
            "vehicle_km_driven": 21000,
            "vehicle_fuel_type": "petrol",
            "vehicle_owners": 1,
        },
        "Well maintained scooter with all papers. Insurance valid. Test ride welcome.",
    ),
    (
        "vehicles",
        "Royal Enfield Classic 350, 2018",
        95000,
        "used",
        "Dasve Boulevard",
        {
            "vehicle_brand": "Royal Enfield",
            "vehicle_model": "Classic 350",
            "vehicle_year": 2018,
            "vehicle_km_driven": 32000,
            "vehicle_fuel_type": "petrol",
            "vehicle_owners": 2,
        },
        "Regular service done. New tyres. RC and PUC available.",
    ),
    (
        "vehicles",
        "Hero Splendor Plus 2021, 2 owners",
        45000,
        "used",
        "Dasve Circle",
        {
            "vehicle_brand": "Hero",
            "vehicle_model": "Splendor Plus",
            "vehicle_year": 2021,
            "vehicle_km_driven": 18500,
            "vehicle_fuel_type": "petrol",
            "vehicle_owners": 2,
        },
        "Excellent mileage, well serviced. All documents clear.",
    ),
    (
        "vehicles",
        "Yamaha R15 V3 2020 – sports bike",
        1_10_000,
        "used",
        "Hill View Enclave",
        {
            "vehicle_brand": "Yamaha",
            "vehicle_model": "R15 V3",
            "vehicle_year": 2020,
            "vehicle_km_driven": 14000,
            "vehicle_fuel_type": "petrol",
            "vehicle_owners": 1,
        },
        "Track-ready condition. Single owner, never modified. Full service history.",
    ),
    (
        "vehicles",
        "Tata Nexon EV 2022 – electric SUV",
        14_00_000,
        "like_new",
        "South Lake Promenade",
        {
            "vehicle_brand": "Tata",
            "vehicle_model": "Nexon EV",
            "vehicle_year": 2022,
            "vehicle_km_driven": 8200,
            "vehicle_fuel_type": "electric",
            "vehicle_owners": 1,
        },
        "Barely used, still under warranty. Charging cable included. 300 km real-world range.",
    ),
    (
        "vehicles",
        "Trek Marlin 5 mountain bicycle",
        18000,
        "used",
        "Village Walk",
        {
            "vehicle_brand": "Trek",
            "vehicle_model": "Marlin 5",
            "vehicle_year": 2021,
            "vehicle_km_driven": 0,
            "vehicle_fuel_type": "",
            "vehicle_owners": 1,
        },
        "21-speed, hydraulic brakes. Great for the Lavasa hills. Helmet included.",
    ),
    # ── Electronics ───────────────────────────────────────────────────────────
    (
        "electronics",
        "Sony 43 inch smart TV",
        18000,
        "like_new",
        "Portofino Street",
        {"item_brand": "Sony", "item_age": "1 year", "item_warranty": "No"},
        "Bought last year, barely used. Remote and wall mount included.",
    ),
    (
        "electronics",
        "Dell Inspiron laptop – 8 GB RAM, 512 GB SSD",
        22000,
        "used",
        "Dasve Boulevard",
        {"item_brand": "Dell", "item_age": "2 years", "item_warranty": "No"},
        "Good for study and office work. Battery backup about 3 hours.",
    ),
    (
        "electronics",
        "Apple iPhone 13 128 GB – midnight",
        52000,
        "used",
        "Dasve Circle",
        {"item_brand": "Apple", "item_age": "2 years", "item_warranty": "No"},
        "Single owner, no scratches. Original box and charger included. iCloud unlocked.",
    ),
    (
        "electronics",
        "Canon DSLR EOS 1500D with 18-55 mm lens",
        28000,
        "used",
        "Hill View Enclave",
        {"item_brand": "Canon", "item_age": "3 years", "item_warranty": "No"},
        "Shutter count under 5000. Excellent for photography beginners. Extra battery included.",
    ),
    (
        "electronics",
        "Sony WH-1000XM4 noise-cancelling headphones",
        12000,
        "like_new",
        "South Lake Promenade",
        {"item_brand": "Sony", "item_age": "6 months", "item_warranty": "Yes – 6 months left"},
        "Pristine condition, used only at home. Case and all accessories present.",
    ),
    (
        "electronics",
        "iPad Air 5th gen 64 GB Wi-Fi",
        38000,
        "used",
        "Village Walk",
        {"item_brand": "Apple", "item_age": "1.5 years", "item_warranty": "No"},
        "No cracks or scratches. Great for work and study. Apple Pencil 2 available separately.",
    ),
    # ── Appliances ────────────────────────────────────────────────────────────
    (
        "appliances",
        "LG 7 kg front-load washing machine",
        14500,
        "used",
        "Lakeside Enclave",
        {"item_brand": "LG", "item_age": "3 years", "item_warranty": "No"},
        "Three years old and working perfectly. Selling because we are relocating.",
    ),
    (
        "appliances",
        "Samsung 253 L double-door refrigerator",
        12000,
        "used",
        "Dasve Boulevard",
        {"item_brand": "Samsung", "item_age": "4 years", "item_warranty": "No"},
        "Cooling is excellent. Inverter compressor. Pickup only.",
    ),
    (
        "appliances",
        "Voltas 1.5-ton 5-star split AC (2022)",
        22000,
        "used",
        "Apollo Circle",
        {"item_brand": "Voltas", "item_age": "2 years", "item_warranty": "Yes – 1 year left"},
        "Inverter AC, works great. Installation can be arranged. Covers 150 sq ft easily.",
    ),
    (
        "appliances",
        "Philips air fryer – 4.1 L",
        3500,
        "like_new",
        "Portofino Street",
        {"item_brand": "Philips", "item_age": "8 months", "item_warranty": "Yes – 4 months left"},
        "Used only a few times. Manual, basket, and all accessories included.",
    ),
    (
        "appliances",
        "Prestige induction cooktop 2000W",
        1500,
        "used",
        "Hill View Enclave",
        {"item_brand": "Prestige", "item_age": "2 years", "item_warranty": "No"},
        "Works perfectly. Selling as we moved to gas. All 7 preset modes working.",
    ),
    (
        "appliances",
        "Dyson V11 cordless vacuum cleaner",
        18000,
        "used",
        "South Lake Promenade",
        {"item_brand": "Dyson", "item_age": "2 years", "item_warranty": "No"},
        "Powerful suction, all attachments present. Battery holds 40 minutes.",
    ),
    # ── Furniture ─────────────────────────────────────────────────────────────
    (
        "furniture",
        "Wooden 6-seater dining table with chairs",
        9500,
        "used",
        "Dasve Boulevard",
        {"item_brand": "", "item_age": "3 years", "item_warranty": "No"},
        "Solid sheesham wood. Minor scratches on top, otherwise sturdy.",
    ),
    (
        "furniture",
        "Queen size bed with storage",
        11000,
        "used",
        "Portofino Street",
        {"item_brand": "", "item_age": "2 years", "item_warranty": "No"},
        "Storage box underneath. Mattress not included.",
    ),
    (
        "furniture",
        "IKEA KALLAX bookshelf – white (4×4)",
        4500,
        "like_new",
        "Dasve Circle",
        {"item_brand": "IKEA", "item_age": "1 year", "item_warranty": "No"},
        "16-cube shelf. Barely used, no damage. Self-disassembly needed for transport.",
    ),
    (
        "furniture",
        "Office ergonomic chair – mesh back",
        6000,
        "used",
        "Village Walk",
        {"item_brand": "", "item_age": "2 years", "item_warranty": "No"},
        "Lumbar support, adjustable armrests and height. Perfect WFH chair.",
    ),
    (
        "furniture",
        "Sofa set – 3+1+1, fabric, light grey",
        14000,
        "used",
        "Lakeside Enclave",
        {"item_brand": "", "item_age": "3 years", "item_warranty": "No"},
        "Good condition, no tears. Cushions included. Pickup only – disassembly needed.",
    ),
    (
        "furniture",
        "Study desk with hutch and drawer",
        5000,
        "used",
        "Apollo Circle",
        {"item_brand": "", "item_age": "4 years", "item_warranty": "No"},
        "Spacious desktop, overhead shelf, and two drawers. Slight paint wear on top.",
    ),
    # ── Others ────────────────────────────────────────────────────────────────
    (
        "others",
        "Kids cycle – 20 inch, with gears",
        2500,
        "used",
        "Lakeside Enclave",
        {"item_brand": "", "item_age": "2 years", "item_warranty": "No"},
        "Suitable for ages 8 to 12. Recently serviced.",
    ),
    (
        "others",
        "Lego Technic Bugatti Chiron set – 42083",
        6500,
        "like_new",
        "Portofino Street",
        {"item_brand": "Lego", "item_age": "1 year", "item_warranty": "No"},
        "Complete set, all pieces present. Box and instructions included. Never played by kids.",
    ),
    (
        "others",
        "Weber portable charcoal grill",
        4800,
        "used",
        "Dasve Boulevard",
        {"item_brand": "Weber", "item_age": "1.5 years", "item_warranty": "No"},
        "Perfect for balcony BBQs. Cleaned after every use. All accessories included.",
    ),
    (
        "others",
        "Yoga mat set – mat, block, strap, bag",
        900,
        "like_new",
        "Hill View Enclave",
        {"item_brand": "", "item_age": "6 months", "item_warranty": "No"},
        "High-density 6 mm mat. Used only twice. Bag and accessories included.",
    ),
    (
        "others",
        "Crockery set – dinner service for 6",
        2200,
        "used",
        "South Lake Promenade",
        {"item_brand": "", "item_age": "2 years", "item_warranty": "No"},
        "Bone china, 36-piece set. No chips or cracks. Selling on relocation.",
    ),
    (
        "others",
        "Guitar – Yamaha F310 acoustic with case",
        5500,
        "used",
        "Village Walk",
        {"item_brand": "Yamaha", "item_age": "3 years", "item_warranty": "No"},
        "Great beginner/intermediate guitar. New strings just fitted. Hard case included.",
    ),
]


class Command(BaseCommand):
    help = "Create demo listings for local testing. Refuses to run unless DEBUG is on or --force is given."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true", help="Run even when DEBUG is off.")
        parser.add_argument("--clear", action="store_true", help="Delete existing demo listings first.")

    def handle(self, *args, **options):
        from django.conf import settings

        if not settings.DEBUG and not options["force"]:
            raise CommandError("Demo data is only created in DEBUG mode. Use --force to override.")
        try:
            city = City.objects.get(slug="lavasa")
        except City.DoesNotExist as exc:
            raise CommandError("Run `python manage.py migrate` first so the Lavasa city exists.") from exc

        user, _ = get_user_model().objects.get_or_create(
            username=DEMO_EMAIL, defaults={"email": DEMO_EMAIL, "first_name": "Demo Seller"}
        )
        seller, _ = SellerProfile.objects.get_or_create(
            user=user,
            defaults={"name": "Demo Seller", "phone": "+919000000099", "city": city, "area": "Lavasa"},
        )
        if options["clear"]:
            seller.listings.all().delete()
        seller.listings.update(is_demo=True)
        demo_image_map = self._load_demo_image_map()

        created = 0
        skipped = 0
        seeded_category_counts = {}
        for slug, title, price, condition, area, extra, description in DEMO_LISTINGS:
            if seeded_category_counts.get(slug, 0) >= 2:
                continue
            category = Category.objects.filter(slug=slug).first()
            if not category:
                self.stdout.write(self.style.WARNING(f"  Skipping '{title}' – category '{slug}' not found."))
                skipped += 1
                continue
            listing, was_created = Listing.objects.get_or_create(
                seller=seller,
                title=title,
                defaults={
                    "city": city,
                    "category": category,
                    "price": price,
                    "condition": condition,
                    "area": area,
                    "description": description,
                    "status": Listing.Status.ACTIVE,
                    "is_demo": True,
                    **extra,
                },
            )
            created += was_created
            if not listing.is_demo:
                listing.is_demo = True
                listing.save(update_fields=["is_demo"])
            self._attach_demo_image(listing, demo_image_map)
            seeded_category_counts[slug] = seeded_category_counts.get(slug, 0) + 1

        for category in Category.objects.filter(is_active=True, parent__isnull=True):
            products = DEMO_CATEGORY_PRODUCTS.get(category.slug)
            if not products:
                raise CommandError(f"No demo products are configured for category '{category.slug}'.")
            active_count = Listing.objects.filter(
                seller=seller,
                category=category,
                status=Listing.Status.ACTIVE,
                is_demo=True,
            ).count()
            for title, price, description in products[active_count:2]:
                listing, was_created = Listing.objects.update_or_create(
                    seller=seller,
                    title=title,
                    defaults={
                        "city": city,
                        "category": category,
                        "price": price,
                        "condition": Listing.Condition.USED,
                        "area": seller.area or "Lavasa",
                        "description": description,
                        "status": Listing.Status.ACTIVE,
                        "is_demo": True,
                    },
                )
                created += was_created
                self._attach_demo_image(listing, demo_image_map)
                active_count += 1

        demo_dashboard_listings = [
            (
                "home-decor-garden",
                "Balcony herb garden starter set",
                0,
                "like_new",
                "Portofino Street",
                Listing.Status.ACTIVE,
                5,
                "A few planters and a small set of gardening tools. Free to a neighbour who will use them.",
            ),
            (
                "furniture",
                "Compact study desk with chair",
                3500,
                "used",
                "Dasve Boulevard",
                Listing.Status.SOLD,
                30,
                "A sturdy desk and matching chair, in good condition.",
            ),
            (
                "appliances",
                "Electric kettle, 1.5 litre",
                600,
                "used",
                "South Lake Promenade",
                Listing.Status.ACTIVE,
                30,
                "Working electric kettle, clean and ready for pickup.",
            ),
        ]
        now = timezone.now()
        for slug, title, price, condition, area, status, days_left, description in demo_dashboard_listings:
            category = Category.objects.filter(slug=slug).first()
            if not category:
                skipped += 1
                continue
            _, was_created = Listing.objects.update_or_create(
                seller=seller,
                title=title,
                defaults={
                    "city": city,
                    "category": category,
                    "price": price,
                    "condition": condition,
                    "area": area,
                    "description": description,
                    "status": status,
                    "expires_at": now + timedelta(days=days_left),
                    "is_demo": True,
                },
            )
            created += was_created
            self._attach_demo_image(_, demo_image_map)

        neighbour_user, _ = get_user_model().objects.get_or_create(
            username=DEMO_CONTACT_EMAIL,
            defaults={"email": DEMO_CONTACT_EMAIL, "first_name": "Demo Neighbour"},
        )
        neighbour, _ = SellerProfile.objects.get_or_create(
            user=neighbour_user,
            defaults={
                "name": "Demo Neighbour",
                "phone": "+919000000098",
                "city": city,
                "area": "South Lake Promenade",
            },
        )
        books = Category.objects.filter(slug="books-education").first()
        if books:
            neighbour_listing, was_created = Listing.objects.get_or_create(
                seller=neighbour,
                title="Neighbour's bookshelf and book bundle",
                defaults={
                    "city": city,
                    "category": books,
                    "price": 1800,
                    "condition": Listing.Condition.USED,
                    "area": neighbour.area,
                    "description": "A wooden bookshelf and a bundle of well-kept books.",
                    "status": Listing.Status.ACTIVE,
                    "is_demo": True,
                },
            )
            created += was_created
            self._attach_demo_image(neighbour_listing, demo_image_map)
            Favorite.objects.get_or_create(user=user, listing=neighbour_listing)
            ContactedSeller.objects.update_or_create(
                user=user,
                listing=neighbour_listing,
                defaults={"method": ContactedSeller.Method.WHATSAPP},
            )

        for listing in seller.listings.filter(is_demo=True).select_related("category").prefetch_related("details"):
            self._attach_demo_image(listing, demo_image_map)

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo seller ready; {created} new listing(s) created, plus dashboard sample data"
                + (f", {skipped} skipped (category missing)." if skipped else ".")
            )
        )

    @staticmethod
    def _load_demo_image_map():
        from django.conf import settings

        path = Path(settings.MEDIA_ROOT) / "demo" / "demo_images.json"
        if not path.exists():
            return []
        with path.open(encoding="utf-8") as image_map:
            data = json.load(image_map)
        if not isinstance(data, dict) or not isinstance(data.get("images", []), list):
            raise CommandError(f"Invalid demo image map: {path}")
        return data.get("images", [])

    @staticmethod
    def _attach_demo_image(listing, image_map):
        if listing.images.exists():
            return
        from django.conf import settings

        details = " ".join(
            detail.value for detail in listing.details.all()
        )
        listing_text = f"{listing.title} {listing.description} {details}".casefold()
        matching_images = []
        for image in image_map:
            keywords = image.get("keywords", [])
            matched_keywords = [
                keyword for keyword in keywords
                if isinstance(keyword, str) and keyword.strip() and keyword.casefold() in listing_text
            ]
            if not matched_keywords:
                continue
            path = Path(settings.MEDIA_ROOT) / image["file"]
            if not path.is_file():
                continue
            matching_images.append(
                (
                    max(map(len, matched_keywords)),
                    image.get("category") == listing.category.slug,
                    path,
                )
            )
        if matching_images:
            _, _, image_path = max(matching_images, key=lambda match: (match[0], match[1]))
        else:
            default_image = next(
                (
                    image for image in image_map
                    if image.get("category") == listing.category.slug and image.get("default")
                ),
                None,
            )
            if not default_image:
                return
            image_path = Path(settings.MEDIA_ROOT) / default_image["file"]
            if not image_path.is_file():
                return
        ListingImage.objects.create(
            listing=listing,
            image=ContentFile(image_path.read_bytes(), name=image_path.name),
        )
