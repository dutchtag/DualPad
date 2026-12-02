"""Translations: Dutch (source), English and Turkish.

Usage:
    t("Profiel '{name}' gemaakt", name=n)   -> translated text, placeholders filled in
    N_("Overzicht")                          -> marks a text for translation without translating it yet
                                                (module-level tables; translate with t() where shown)

The Dutch source text is the key. Translations live in i18n_*.py data modules as
(dutch, english, turkish) tuples. tests/test_i18n.py checks that every t()/N_() text in the code
has both translations with the same {placeholders}.
"""

import locale

LANGUAGES = {"nl": "Nederlands", "en": "English", "tr": "Türkçe"}
_lang = "nl"
_table = None
misses = set()           # texts asked for in en/tr without a translation (used by tests)


_translated = set()      # every en/tr value: t() on an already translated text is a no-op, not a miss


def _load():
    global _table
    if _table is None:
        from . import i18n_core, i18n_ui, i18n_solutions
        _table = {}
        for mod in (i18n_core, i18n_ui, i18n_solutions):
            for nl, en, tr in mod.STRINGS:
                _table[nl] = {"en": en, "tr": tr}
                _translated.update((en, tr))
    return _table


def upper(text):
    """Upper case that respects Turkish (i -> İ, ı -> I)."""
    if _lang == "tr":
        text = text.replace("i", "İ").replace("ı", "I")
    return text.upper()


def system_language():
    """Best guess from Windows: Turkish -> tr, Dutch -> nl, anything else -> en."""
    try:
        import ctypes
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF
        return {0x1F: "tr", 0x13: "nl"}.get(lang_id, "en")
    except Exception:
        code = (locale.getlocale()[0] or "").lower()
        return "tr" if code.startswith("tr") else "nl" if code.startswith(("nl", "dutch")) else "en"


def set_language(code):
    global _lang
    _lang = code if code in LANGUAGES else "nl"


def language():
    return _lang


def N_(text):
    return text


def t(text, **kw):
    if _lang != "nl" and text:
        entry = _load().get(text)
        if entry is not None:
            text = entry[_lang]
        elif text not in _translated:
            misses.add(text)
    return text.format(**kw) if kw else text
