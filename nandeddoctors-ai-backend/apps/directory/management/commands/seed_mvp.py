from django.core.management.base import BaseCommand
from django.db import transaction

from apps.directory.models import Clinic, Doctor, Specialty

SPECIALTIES = [
    {
        "slug": "general-medicine",
        "name_en": "General Medicine",
        "name_hi": "सामान्य चिकित्सा",
        "name_mr": "सामान्य औषध",
        "icon": "stethoscope",
        "sort_order": 1,
    },
    {
        "slug": "neurology",
        "name_en": "Neurology",
        "name_hi": "न्यूरोलॉजी",
        "name_mr": "न्यूरोलॉजी",
        "icon": "brain",
        "sort_order": 2,
    },
    {
        "slug": "cardiology",
        "name_en": "Cardiology",
        "name_hi": "कार्डियोलॉजी",
        "name_mr": "हृदयरोगशास्त्र",
        "icon": "heart",
        "sort_order": 3,
    },
    {
        "slug": "pediatrics",
        "name_en": "Pediatrics",
        "name_hi": "बाल रोग",
        "name_mr": "बालरोग",
        "icon": "baby",
        "sort_order": 4,
    },
    {
        "slug": "orthopedics",
        "name_en": "Orthopedics",
        "name_hi": "हड्डी रोग",
        "name_mr": "हाडांचे रोग",
        "icon": "bone",
        "sort_order": 5,
    },
    {
        "slug": "dermatology",
        "name_en": "Dermatology",
        "name_hi": "त्वचा रोग",
        "name_mr": "त्वचारोग",
        "icon": "scan",
        "sort_order": 6,
    },
]

DOCTORS = [
    {
        "slug": "dr-suresh-iyer",
        "name": "Dr. Suresh Iyer",
        "gender": "male",
        "qualifications": "MBBS, MD (General Medicine), DM (Neurology)",
        "registration_number": "MH/12345/2008",
        "years_experience": 18,
        "languages": ["en", "hi", "mr"],
        "bio_en": "Consultant Neurologist with 18 years of experience. Special interest in headache disorders, stroke care, and epilepsy management. Treats patients across all three local languages.",
        "bio_hi": "न्यूरोलॉजिस्ट। सिरदर्द, मिर्गी, और स्ट्रोक के इलाज में विशेषज्ञ। 18 साल का अनुभव।",
        "bio_mr": "न्यूरोलॉजिस्ट, सिरदुखी व स्ट्रोक उपचारात तज्ञ, १८ वर्षांचा अनुभव.",
        "fee_min": 500,
        "fee_max": 800,
        "phone": "+91-98765-10001",
        "whatsapp": "+91-98765-10001",
        "email": "suresh.iyer@example.com",
        "address_line1": "2nd Floor, Shivaji Complex, Shivaji Nagar",
        "area": "Shivaji Nagar",
        "city": "Nanded",
        "pincode": "431601",
        "latitude": 19.1383,
        "longitude": 77.3210,
        "status": "published",
        "featured": True,
        "specialties": ["neurology", "general-medicine"],
        "clinic": {
            "name": "Iyer Neurology Clinic",
            "address": "2nd Floor, Shivaji Complex",
            "area": "Shivaji Nagar",
            "phone": "+91-98765-10001",
            "latitude": 19.1383,
            "longitude": 77.3210,
        },
    },
    {
        "slug": "dr-neha-kulkarni",
        "name": "Dr. Neha Kulkarni",
        "gender": "female",
        "qualifications": "MBBS, DGO, MS (Gynecology)",
        "registration_number": "MH/23456/2011",
        "years_experience": 14,
        "languages": ["en", "mr", "hi"],
        "bio_en": "Pediatrician + general medicine consultant. Special focus on women's and children's health. Runs weekly vaccination and well-baby clinics.",
        "bio_hi": "बाल रोग और महिला स्वास्थ्य विशेषज्ञ।",
        "bio_mr": "बालरोग आणि महिला आरोग्य तज्ञ.",
        "fee_min": 400,
        "fee_max": 600,
        "phone": "+91-98765-10002",
        "whatsapp": "+91-98765-10002",
        "address_line1": "Opposite Civil Hospital, Mahatma Phule Road",
        "area": "Vazirabad",
        "city": "Nanded",
        "pincode": "431601",
        "latitude": 19.1462,
        "longitude": 77.3070,
        "status": "published",
        "featured": True,
        "specialties": ["pediatrics", "general-medicine"],
        "clinic": {
            "name": "Kulkarni Mother & Child Clinic",
            "address": "Mahatma Phule Road",
            "area": "Vazirabad",
            "phone": "+91-98765-10002",
            "latitude": 19.1462,
            "longitude": 77.3070,
        },
    },
    {
        "slug": "dr-rohit-patil",
        "name": "Dr. Rohit Patil",
        "gender": "male",
        "qualifications": "MBBS, D.Ortho, MS (Orthopedics)",
        "registration_number": "MH/34567/2013",
        "years_experience": 12,
        "languages": ["mr", "hi", "en"],
        "bio_en": "Orthopedic surgeon. Joint replacements, fracture care, and sports injuries. 12 years of surgical experience, most procedures done at SKN Hospital.",
        "bio_hi": "हड्डी रोग विशेषज्ञ, जोड़ प्रतिस्थापन और फ्रैक्चर उपचार।",
        "bio_mr": "हाडांचे तज्ञ, सांधेबदल शस्त्रक्रिया व फ्रॅक्चर उपचार.",
        "fee_min": 600,
        "fee_max": 1000,
        "phone": "+91-98765-10003",
        "whatsapp": "+91-98765-10003",
        "address_line1": "SKN Hospital Annexe, Anand Nagar",
        "area": "Anand Nagar",
        "city": "Nanded",
        "pincode": "431605",
        "latitude": 19.1520,
        "longitude": 77.3340,
        "status": "published",
        "featured": False,
        "specialties": ["orthopedics"],
        "clinic": {
            "name": "Patil Ortho Clinic",
            "address": "SKN Hospital Annexe",
            "area": "Anand Nagar",
            "phone": "+91-98765-10003",
            "latitude": 19.1520,
            "longitude": 77.3340,
        },
    },
    {
        "slug": "dr-asha-rao",
        "name": "Dr. Asha Rao",
        "gender": "female",
        "qualifications": "MBBS, DNB (Cardiology), Fellowship Interventional Cardiology",
        "registration_number": "MH/45678/2010",
        "years_experience": 15,
        "languages": ["en", "hi", "mr"],
        "bio_en": "Interventional cardiologist. Special interest in preventive cardiology, hypertension, and diabetes-related heart disease management for semi-urban populations.",
        "bio_hi": "हृदय रोग विशेषज्ञ। हाई ब्लड प्रेशर और मधुमेह संबंधित हृदय रोग की विशेषज्ञ।",
        "bio_mr": "हृदयरोग तज्ञ, उच्च रक्तदाब व मधुमेहाशी संबंधित हृदयविकारात तज्ञ.",
        "fee_min": 700,
        "fee_max": 1200,
        "phone": "+91-98765-10004",
        "whatsapp": "+91-98765-10004",
        "address_line1": "Heart Care Centre, 1st Floor, Bhagya Nagar Road",
        "area": "Bhagya Nagar",
        "city": "Nanded",
        "pincode": "431602",
        "latitude": 19.1410,
        "longitude": 77.2980,
        "status": "published",
        "featured": True,
        "specialties": ["cardiology", "general-medicine"],
        "clinic": {
            "name": "Rao Heart Care Centre",
            "address": "1st Floor, Bhagya Nagar Road",
            "area": "Bhagya Nagar",
            "phone": "+91-98765-10004",
            "latitude": 19.1410,
            "longitude": 77.2980,
        },
    },
]


class Command(BaseCommand):
    help = "Seed MVP data: 6 specialties, 4 doctors, 4 clinics, M2M links."

    @transaction.atomic
    def handle(self, *args, **opts):
        self.stdout.write("Seeding specialties...")
        spec_by_slug = {}
        for s in SPECIALTIES:
            obj, _ = Specialty.objects.update_or_create(slug=s["slug"], defaults=s)
            spec_by_slug[s["slug"]] = obj

        self.stdout.write("Seeding doctors + clinics...")
        for d in DOCTORS:
            spec_slugs = d.pop("specialties")
            clinic_data = d.pop("clinic")
            doctor, _ = Doctor.objects.update_or_create(slug=d["slug"], defaults=d)
            doctor.specialties.set([spec_by_slug[s] for s in spec_slugs])
            Clinic.objects.update_or_create(
                doctor=doctor,
                name=clinic_data["name"],
                defaults={**clinic_data, "doctor": doctor},
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Done. Specialties: {Specialty.objects.count()}, "
                f"Doctors: {Doctor.objects.count()}, "
                f"Clinics: {Clinic.objects.count()}."
            )
        )
