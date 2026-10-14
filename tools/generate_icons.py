"""Logo partagé : symbole ✂ de la page de connexion, sur dégradé orange."""
import base64
import math
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / 'frontend/assets/images'
FONT = Path(os.getenv('SALONPRO_LOGO_FONT', str(Path(os.getenv('WINDIR', 'C:/Windows')) / 'Fonts/seguisym.ttf')))


def logo_image(size, maskable=False):
    scale = 3
    width = size * scale
    image = Image.new('RGBA', (width, width))
    # Même dégradé à 145 degrés que .brand-icon dans la page de connexion.
    start, end = (255, 148, 29), (255, 91, 8)
    dx, dy = math.sin(math.radians(145)), -math.cos(math.radians(145))
    pixels = image.load()
    for y in range(width):
        for x in range(width):
            amount = (x * dx + y * dy) / ((width - 1) * (dx + dy))
            pixels[x, y] = tuple(round(a + (b - a) * amount) for a, b in zip(start, end)) + (255,)
    if not maskable:
        mask = Image.new('L', (width, width))
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, width - 1), radius=width * 13 / 42, fill=255)
        image.putalpha(mask)
    font = ImageFont.truetype(str(FONT), round(width * 32 / 42))
    draw = ImageDraw.Draw(image)
    # Centrage dans la ligne de texte, comme le symbole de l’interface.
    draw.text((width / 2, width / 2), '✂', font=font, anchor='mm', fill='white')
    return image.resize((size, size), Image.Resampling.LANCZOS)


if __name__ == '__main__':
    logo_image(192).save(ASSETS / 'icon-192.png')
    logo_image(512).save(ASSETS / 'icon-512.png')
    logo_image(512, maskable=True).save(ASSETS / 'icon-maskable-512.png')
    data = base64.b64encode((ASSETS / 'icon-512.png').read_bytes()).decode('ascii')
    (ASSETS / 'icon.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><image width="512" height="512" href="data:image/png;base64,' + data + '"/></svg>', encoding='utf-8')
    print('Logo identique pour la connexion, les emails et la PWA.')
