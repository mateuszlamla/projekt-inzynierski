import io
import re
import sqlite3
from contextlib import closing

import pytest
from PIL import Image

from app.constants.fonts import BRAND_FONTS
from app.services.brand.colors import MIN_CONTRAST, _contrast_with_white, readable_on_white
from app.services.brand.store import Brand, BrandStore
from app.services.reports.pdf import html_to_pdf
from app.services.reports.renderer import render_report_html

URL = "/api/brand"
REPORT = {"title": "Raport", "sections": [{"type": "text", "content": "Akapit"}]}


def image(fmt="PNG", size=(40, 20)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, "#336699").save(buf, format=fmt)
    return buf.getvalue()


def upload_logo(client, content, name="logo.png"):
    return client.put(f"{URL}/logo", files={"file": (name, content)})


def test_default_profile_and_fonts(client):
    body = client.get(URL).json()

    assert body["brand"] == {
        "name": "",
        "primary_color": None,
        "font": None,
        "report_primary_color": None,
        "report_font": None,
        "logo_url": None,
    }
    assert [f["value"] for f in body["fonts"]] == list(BRAND_FONTS)


def test_update_changes_only_given_fields(client):
    client.put(URL, json={"name": "  Żabka & Syn ", "primary_color": "#FF0000"})
    brand = client.put(URL, json={"font": "dejavu-serif"}).json()["brand"]

    assert (brand["name"], brand["primary_color"]) == ("Żabka & Syn", "#ff0000")
    assert brand["font"] == "dejavu-serif"
    assert client.get(URL).json()["brand"] == brand


@pytest.mark.parametrize(
    "payload",
    [
        {"primary_color": "red"},
        {"primary_color": "#fff"},
        {"primary_color": "#ff0000\n"},
        {"primary_color": "#ff0000;} body{display:none"},
        {"font": "comic-sans"},
        {"report_primary_color": "#ff0000;} body{display:none"},
        {"report_font": "comic-sans"},
        {"name": "x" * 81},
        {"name": None},
    ],
)
def test_invalid_values_are_rejected(client, payload):
    assert client.put(URL, json=payload).status_code == 422
    assert client.get(URL).json()["brand"]["primary_color"] is None


def test_null_restores_default_color_and_font(client):
    client.put(URL, json={"name": "Firma", "primary_color": "#ff0000", "font": "lato"})
    brand = client.put(URL, json={"primary_color": None, "font": None}).json()["brand"]

    assert (brand["name"], brand["primary_color"], brand["font"]) == ("Firma", None, None)


def test_app_and_report_appearance_are_independent(client):
    client.put(URL, json={"primary_color": "#ff0000", "font": "lato"})
    client.put(URL, json={"report_primary_color": "#0000ff", "report_font": "roboto"})
    brand = client.put(URL, json={"primary_color": None}).json()["brand"]

    assert (brand["primary_color"], brand["font"]) == (None, "lato")
    assert (brand["report_primary_color"], brand["report_font"]) == ("#0000ff", "roboto")


def test_old_shared_appearance_is_copied_to_report(tmp_path):
    path = str(tmp_path / "app.db")
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(
            "CREATE TABLE brand (id INTEGER PRIMARY KEY CHECK (id = 1), name TEXT NOT NULL, "
            "primary_color TEXT NOT NULL, font TEXT NOT NULL, logo BLOB, logo_type TEXT, "
            "updated_at TEXT NOT NULL)"
        )
        conn.execute("INSERT INTO brand VALUES (1, 'Firma', '#ff0000', 'lato', NULL, NULL, '')")

    brand = BrandStore(path).get()

    assert (brand.name, brand.primary_color, brand.font) == ("Firma", "#ff0000", "lato")
    assert (brand.report_primary_color, brand.report_font) == ("#ff0000", "lato")

    # Kolejny start nie przepisuje wartości drugi raz
    BrandStore(path).update(report_primary_color="", report_font="")
    brand = BrandStore(path).get()

    assert (brand.primary_color, brand.report_primary_color, brand.report_font) == (
        "#ff0000",
        "",
        "",
    )


def test_profile_survives_restart(tmp_path):
    path = str(tmp_path / "nowy" / "app.db")
    BrandStore(path).update(name="Firma", logo=b"x", logo_type="image/png")

    brand = BrandStore(path).get()

    assert (brand.name, brand.logo, brand.logo_type) == ("Firma", b"x", "image/png")


@pytest.mark.parametrize(("fmt", "mime"), [("PNG", "image/png"), ("JPEG", "image/jpeg")])
def test_logo_upload_and_download(client, fmt, mime):
    content = image(fmt)
    # Typ wynika z zawartości, nie z nazwy pliku
    logo_url = upload_logo(client, content, "logo.txt").json()["brand"]["logo_url"]

    res = client.get(logo_url)

    assert res.content == content
    assert res.headers["content-type"] == mime


def test_new_logo_has_new_url(client):
    first = upload_logo(client, image()).json()["brand"]["logo_url"]
    second = upload_logo(client, image("JPEG")).json()["brand"]["logo_url"]

    assert first != second


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"<svg xmlns='http://www.w3.org/2000/svg'/>", "PNG lub JPG"),
        (image("GIF"), "PNG lub JPG"),
        (image()[:20], "PNG lub JPG"),
        (b"", "PNG lub JPG"),
        (image(size=(4001, 1)), "4000 px"),
        (b"0" * (1024 * 1024 + 1), "1 MB"),
    ],
)
def test_invalid_logo_is_rejected(client, content, message):
    res = upload_logo(client, content)

    assert res.status_code == 422
    assert message in res.json()["detail"]
    assert client.get(f"{URL}/logo").status_code == 404


def test_delete_logo_and_reset(client):
    client.put(URL, json={"name": "Firma"})
    upload_logo(client, image())

    brand = client.delete(f"{URL}/logo").json()["brand"]
    assert (brand["name"], brand["logo_url"]) == ("Firma", None)

    assert client.delete(URL).json()["brand"]["name"] == ""


def test_report_uses_brand(client):
    client.put(
        URL,
        json={
            "name": "A <b> & C",
            "report_primary_color": "#7c3aed",
            "report_font": "dejavu-serif",
        },
    )
    upload_logo(client, image())

    html = client.post("/api/reports/preview", json=REPORT).text

    assert "--color-primary: #7c3aed;" in html
    assert '--font-body: "DejaVu Serif", serif;' in html
    assert "<span>A &lt;b&gt; &amp; C</span>" in html
    assert 'src="data:image/png;base64,' in html


def test_report_ignores_app_appearance(client):
    client.put(URL, json={"primary_color": "#7c3aed", "font": "dejavu-serif"})

    html = client.post("/api/reports/preview", json=REPORT).text

    assert "--color-primary: #0f766e;" in html
    assert '--font-body: "DejaVu Sans", sans-serif;' in html


def test_report_without_brand_keeps_default_look(client):
    html = client.post("/api/reports/preview", json=REPORT).text

    assert set(re.findall(r"--color-primary(?:-text)?: ([^;]+);", html)) == {"#0f766e"}
    assert 'class="brand"' not in html


def test_pdf_with_logo_and_every_font():
    report = {"title": "Zażółć", "datasets": [], "sections": []}
    for font in BRAND_FONTS:
        brand = Brand(name="Firma", report_font=font, logo=image(), logo_type="image/png")
        assert html_to_pdf(render_report_html(report, brand=brand)).startswith(b"%PDF")


@pytest.mark.parametrize("color", ["#ffff00", "#ffffff", "#f59e0b", "#00ff00", "#000000"])
def test_text_color_is_readable(color):
    text = readable_on_white(color)

    channels = tuple(int(text[i : i + 2], 16) / 255 for i in (1, 3, 5))
    assert _contrast_with_white(channels) >= MIN_CONTRAST


def test_dark_brand_color_is_not_changed():
    assert readable_on_white("#0f766e") == "#0f766e"
