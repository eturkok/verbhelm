"""Display language only. Policy, machine codes and stored identifiers are stable."""
import argparse
import re

# Compact locale tags. Policy matching never uses the display locale.
TAG_PATTERN = r"^[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8})*$"
TAG_SCHEMA = {"type": "string", "pattern": TAG_PATTERN, "maxLength": 63}


def display_language(tag):
    if not isinstance(tag, str) or len(tag) > 63 or not re.fullmatch(TAG_PATTERN, tag, re.ASCII):
        raise ValueError("INVALID_LANGUAGE_TAG")
    base = tag.partition("-")[0].lower()
    return base if base in LANGUAGES else "en"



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
    parser.add_argument("--lang", type=display_language, metavar="TAG", default="en")
    return parser.parse_known_args(argv)[0].lang


def parser_for(lang, en, tr, **kwargs):
    parser = argparse.ArgumentParser(description=tr if lang == "tr" else en,
                                     add_help=False, allow_abbrev=False, **kwargs)
    add_help(parser, lang)
    parser.add_argument("--lang", type=display_language, metavar="TAG", default="en",
                        help="Arayüz dili (varsayılan en)" if lang == "tr"
                        else "Display language (default en)")
    return parser


def add_help(parser, lang):
    if lang == "tr":
        parser._optionals.title = "Seçenekler"
        parser._positionals.title = "Komutlar ve girdiler"
    parser.add_argument("-h", "--help", action="help",
                        help="Bu yardımı göster" if lang == "tr" else "Show this help")
