"""Display language only. Policy, machine codes and stored identifiers are stable."""
import argparse

LANGUAGES = ("en", "tr")
SAMPLE = {"en": "sales by channel", "tr": "kanal bazında satış"}
GOAL = {"en": "Suggest sourced tables for a KPI", "tr": "KPI için kaynaklı tablo öner"}
FIXTURE_ALIASES = {SAMPLE["tr"]: SAMPLE["en"], "sipariş adedi": "order count"}
QUESTIONS = {
    "en": {
        "max_age_h": "How many hours old may a verified table be?",
        "max_items": "How many tables should be returned at most (1–3)?",
        "read_only": "Is read-only catalog access sufficient?",
    },
    "tr": {
        "max_age_h": "Kaç saat içinde doğrulanmış tablolar kabul edilsin?",
        "max_items": "En fazla kaç tablo önerilsin? (1–3)",
        "read_only": "Yalnızca katalog okuması yeterli mi?",
    },
}
RULES_TR = {
    "R1": "Yalnızca katalog okumasına izin ver",
    "R2": "Doğrulama yaşını alt ve üst sınırlar dahil kontrol et",
    "R3": "Her tablo için kaynak iste, kaynak kalmazsa öneri verme",
    "R4": "İlk uygun tekil tabloları katalog sırasıyla döndür",
}


def select_language(argv):
    """Read the optional language switch before building localized help."""
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--lang", choices=LANGUAGES, default="en")
    return parser.parse_known_args(argv)[0].lang


def parser_for(lang, en, tr, **kwargs):
    parser = argparse.ArgumentParser(description=tr if lang == "tr" else en,
                                     add_help=False, allow_abbrev=False, **kwargs)
    add_help(parser, lang)
    parser.add_argument("--lang", choices=LANGUAGES, default="en",
                        help="Arayüz dili (varsayılan en)" if lang == "tr"
                        else "Display language (default en)")
    return parser


def add_help(parser, lang):
    if lang == "tr":
        parser._optionals.title = "Seçenekler"
        parser._positionals.title = "Komutlar ve girdiler"
    parser.add_argument("-h", "--help", action="help",
                        help="Bu yardımı göster" if lang == "tr" else "Show this help")
