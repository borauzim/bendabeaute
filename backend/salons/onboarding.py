from django.conf import settings
from utilisateurs.security import digest
from .vendor.qrcodegen import QrCode


def code_recrutement(salon):
    compact = digest(f'{salon.id}:{salon.code_nonce}', 'salon-recrutement')[:12].upper()
    return 'SP-' + '-'.join(compact[i:i + 4] for i in range(0, 12, 4))


def hash_code(code):
    compact = code.upper().replace('SP-', '').replace('-', '').replace(' ', '')
    return digest(compact, 'salon-recrutement-recherche')


def lien_public(salon, request):
    base = getattr(settings, 'SALONPRO_PUBLIC_URL', '').rstrip('/')
    return base + salon.get_absolute_url() if base else request.build_absolute_uri(salon.get_absolute_url())


def qr_svg(url):
    qr = QrCode.encode_text(url, QrCode.Ecc.MEDIUM)
    border = 4
    dimension = qr.get_size() + border * 2
    path = ' '.join(f'M{x + border},{y + border}h1v1h-1z'
                    for y in range(qr.get_size()) for x in range(qr.get_size()) if qr.get_module(x, y))
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dimension} {dimension}" width="320" height="320"><rect width="100%" height="100%" fill="white"/><path d="{path}" fill="black"/></svg>'


def qr_affiche_svg(url, nom):
    """Affiche vectorielle imprimable ; le QR conserve sa marge blanche."""
    from html import escape
    from textwrap import wrap
    from urllib.parse import urlsplit

    lines = wrap(nom, width=26, max_lines=2, placeholder='?') or ['Mon salon']
    titles = ''.join(
        f'<text x="300" y="{128 + index * 34}" text-anchor="middle" font-size="28" font-weight="700">{escape(line)}</text>'
        for index, line in enumerate(lines)
    )
    code = qr_svg(url).replace('<svg ', '<svg x="100" y="224" ', 1).replace('width="320" height="320"', 'width="400" height="400"')
    domain = escape(urlsplit(url).netloc)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="600" height="800" viewBox="0 0 600 800" role="img" aria-labelledby="qr-title qr-description">
<title id="qr-title">Catalogue de {escape(nom)}</title>
<desc id="qr-description">Scannez le QR code pour découvrir les coiffures et les prix du salon.</desc>
<rect width="600" height="800" fill="#ffffff"/>
<rect x="24" y="24" width="552" height="752" rx="24" fill="#ffffff" stroke="#e5e7eb" stroke-width="2"/>
<rect x="264" y="52" width="72" height="5" rx="2.5" fill="#ff6b0b"/>
<g font-family="Arial, Helvetica, sans-serif" fill="#172239">
<text x="300" y="87" text-anchor="middle" font-size="11" letter-spacing="3" fill="#68758a">BIENVENUE DANS VOTRE SALON</text>
{titles}
<text x="300" y="194" text-anchor="middle" font-size="16" fill="#68758a">Vos coiffures. Vos envies.</text>
<rect x="84" y="208" width="432" height="432" rx="20" fill="#ffffff" stroke="#e9edf2" stroke-width="2"/>
{code}
<text x="300" y="679" text-anchor="middle" font-size="22" font-weight="700">Scannez pour découvrir</text>
<text x="300" y="708" text-anchor="middle" font-size="15" fill="#68758a">Nos coiffures et nos prix · Sans compte</text>
<text x="48" y="751" font-size="15" font-weight="700">Salon<tspan fill="#c64900">Pro</tspan></text>
<text x="552" y="751" text-anchor="end" font-size="11" fill="#68758a">{domain}</text>
</g>
</svg>'''


QR_PAPER_SIZES = {'A5': (148, 210), 'A4': (210, 297), 'A3': (297, 420), 'A2': (420, 594), 'A1': (594, 841)}


def qr_affiche_pdf(url, nom, paper_size='A4', salon_logo=None):
    """Affiche A4 haute r?solution (300 dpi), g?n?r?e sans service externe."""
    from io import BytesIO
    from textwrap import wrap
    from urllib.parse import urlsplit
    from PIL import Image, ImageDraw, ImageFont, ImageOps
    from pathlib import Path

    width_mm, height_mm = QR_PAPER_SIZES[paper_size]
    width, height = round(width_mm / 25.4 * 300), round(height_mm / 25.4 * 300)
    scale = min(width / 2480, height / 3508)
    offset_x, offset_y = (width - 2480 * scale) / 2, (height - 3508 * scale) / 2
    image = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(image)
    ink, muted, orange = '#172239', '#68758a', '#ff6b0b'

    def font(size, bold=False):
        size = max(1, round(size * scale))
        try:
            return ImageFont.truetype('arialbd.ttf' if bold else 'arial.ttf', size)
        except OSError:
            return ImageFont.load_default(size=size)

    def point(x, y):
        return round(offset_x + x * scale), round(offset_y + y * scale)

    def rounded(bounds, radius, **kwargs):
        if 'width' in kwargs:
            kwargs['width'] = max(1, round(kwargs['width'] * scale))
        draw.rounded_rectangle((*point(*bounds[:2]), *point(*bounds[2:])), radius=round(radius * scale), **kwargs)

    def text(value, y, size, color=ink, bold=False):
        draw.text(point(1240, y), value, font=font(size, bold), fill=color, anchor='mt')

    def paste_logo(source, bounds):
        if not source:
            return False
        try:
            if hasattr(source, 'storage'):
                with source.open('rb') as logo_file:
                    with Image.open(logo_file) as original:
                        logo = original.convert('RGBA')
            else:
                with Image.open(source) as original:
                    logo = original.convert('RGBA')
            x1, y1 = point(*bounds[:2])
            x2, y2 = point(*bounds[2:])
            logo = ImageOps.contain(logo, (x2 - x1, y2 - y1), Image.Resampling.LANCZOS)
            image.paste(logo, (x1 + (x2 - x1 - logo.width) // 2, y1 + (y2 - y1 - logo.height) // 2), logo)
            return True
        except (OSError, ValueError):
            # Un ancien fichier absent ne doit pas bloquer le t?l?chargement.
            return False

    rounded((100, 100, 2380, 3408), radius=90, outline='#e5e7eb', width=5)
    brand_logo = Path(settings.ROOT_DIR) / 'frontend' / 'assets' / 'images' / 'icon-512.png'
    brand_font = font(174, True)
    brand_width = draw.textlength('Benda Beauté', font=brand_font) / scale
    brand_left = (2480 - (280 + 65 + brand_width)) / 2
    paste_logo(brand_logo, (brand_left, 210, brand_left + 280, 490))
    draw.text(point(brand_left + 345, 350), 'Benda Beauté', font=brand_font, fill=orange, anchor='lm')
    text('BIENVENUE DANS VOTRE SALON', 535, 38, muted)
    paste_logo(salon_logo, (1140, 610, 1340, 790))
    lines = wrap(nom, width=26, max_lines=2, placeholder='...') or ['Mon salon']
    for index, line in enumerate(lines):
        text(line, 825 + index * 100, 84, bold=True)

    qr = QrCode.encode_text(url, QrCode.Ecc.MEDIUM)
    # Modules entiers, sans interpolation ; marge blanche de quatre modules.
    dimension = qr.get_size() + 8
    module = int(1660 * scale) // dimension
    side = module * dimension
    left = (width - side) // 2
    top = round(offset_y + 1100 * scale + (1660 * scale - side) / 2)
    rounded((350, 1020, 2130, 2800), radius=75, outline='#e9edf2', width=5)
    for y in range(qr.get_size()):
        for x in range(qr.get_size()):
            if qr.get_module(x, y):
                px, py = left + (x + 4) * module, top + (y + 4) * module
                draw.rectangle((px, py, px + module - 1, py + module - 1), fill='black')
    text('Scannez pour d\u00e9couvrir', 2920, 84, bold=True)
    text('Nos coiffures et nos prix \u00b7 Sans compte', 3070, 55, muted)
    domain = urlsplit(url).netloc
    domain_size = 40
    domain_font = font(domain_size)
    while draw.textlength(domain, font=domain_font) > 1400 * scale and domain_size > 18:
        domain_size -= 2
        domain_font = font(domain_size)
    draw.text(point(2280, 3265), domain, font=domain_font, fill=muted, anchor='rs')
    output = BytesIO()
    image.save(output, format='PDF', resolution=300.0, quality=95, subsampling=0, title=f'Catalogue de {nom}', author='Benda Beauté')
    return output.getvalue()
