"""
Czcionki do wyboru w profilu marki. Muszą mieć polskie znaki i być zainstalowane w obrazie
backendu (Dockerfile), bo WeasyPrint korzysta z czcionek systemowych.
"""

BRAND_FONTS = {
    "dejavu-sans": {"label": "DejaVu Sans", "css": '"DejaVu Sans", sans-serif'},
    "dejavu-serif": {"label": "DejaVu Serif", "css": '"DejaVu Serif", serif'},
    "lato": {"label": "Lato", "css": 'Lato, "DejaVu Sans", sans-serif'},
    "open-sans": {"label": "Open Sans", "css": '"Open Sans", "DejaVu Sans", sans-serif'},
    "roboto": {"label": "Roboto", "css": 'Roboto, "DejaVu Sans", sans-serif'},
}
