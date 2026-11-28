from django.db import migrations

# Same starter set as v1. The rest of the v1 questions arrive with import_v1.
NOUNS = [
    ("kinderen", "de", "plural"),
    ("vriend", "de", "person"),
    ("huisje", "het", "diminutive"),
    ("regering", "de", "ing"),
    ("gezondheid", "de", "heid"),
    ("tafel", "de", ""),
    ("huis", "het", ""),
    ("meisje", "het", "diminutive"),
    ("boeken", "de", "plural"),
    ("dokter", "de", "person"),
    ("betaling", "de", "ing"),
    ("vrijheid", "de", "heid"),
    ("hondje", "het", "diminutive"),
    ("auto", "de", ""),
    ("boek", "het", ""),
]


def seed(apps, schema_editor):
    noun = apps.get_model("practice", "DeHetNoun")
    noun.objects.bulk_create(
        [noun(term=t, article=a, rule=r) for t, a, r in NOUNS], ignore_conflicts=True
    )


class Migration(migrations.Migration):
    dependencies = [("practice", "0001_initial")]

    operations = [migrations.RunPython(seed, migrations.RunPython.noop)]
