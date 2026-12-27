"""Small text helpers shared by UI modules."""


def is_rtl(text):
    """Return True when the text is mostly Persian/Arabic script."""
    rtl = sum(1 for ch in text if "\u0600" <= ch <= "\u06ff")
    latin = sum(1 for ch in text.lower() if "a" <= ch <= "z")
    return rtl > 0 and rtl >= latin
