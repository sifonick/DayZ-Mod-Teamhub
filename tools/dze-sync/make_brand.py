"""Makes the Patch Atlas branding for the DZE Sync app: brand/logo.png (window header),
brand/icon.png (window icon) and brand/app.ico (the .exe and Start menu icon), from the
Patch Atlas logo. Run by Build-Exe.cmd before PyInstaller; needs Pillow.
If the logo can't be downloaded, the app is built without it."""
import io
import os
import sys
import urllib.request

from PIL import Image

LOGO_URL = os.environ.get("PA_LOGO_URL", "https://1cde1f9f554930438a95fce1bb66ab1d.cdn.bubble.io/"
                          "f1796150162756x299642502611499040/patch-atlas-logo.webp")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brand")


def square(img, size):
    """The logo centred on a transparent square, so wide logos still make a good icon."""
    img = img.copy()
    img.thumbnail((size, size), Image.LANCZOS)
    sq = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sq.paste(img, ((size - img.width) // 2, (size - img.height) // 2), img)
    return sq


def main():
    os.makedirs(OUT, exist_ok=True)
    src = sys.argv[1] if len(sys.argv) > 1 else LOGO_URL
    try:
        if os.path.exists(src):
            data = open(src, "rb").read()
        else:
            req = urllib.request.Request(src, headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=30).read()
        logo = Image.open(io.BytesIO(data)).convert("RGBA")
    except Exception as e:
        print(f"Couldn't get the Patch Atlas logo ({e}); building without it.")
        return 0
    bbox = logo.getbbox()                     # trim empty transparent edges
    if bbox:
        logo = logo.crop(bbox)
    head = logo.copy()
    head.thumbnail((300, 52), Image.LANCZOS)  # header: up to 52 px tall
    head.save(os.path.join(OUT, "logo.png"))
    square(logo, 64).save(os.path.join(OUT, "icon.png"))
    square(logo, 256).save(os.path.join(OUT, "app.ico"),
                           sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print(f"Branding made in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
