"""Build the reproducible 400-entry SalonPro catalogue and image prompt manifest."""
import json
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FEMALE = [
('Box braids classiques', 'Tresses', 'neat medium-width classic box braids with clearly visible square partings'),
('Tresses sans nœuds', 'Tresses', 'knotless braids with seamless natural roots'),
('Tresses collées droites', 'Tresses', 'straight parallel cornrows, show the entire scalp pattern'),
('Tresses collées courbes', 'Tresses', 'curved cornrow rows forming smooth arcs across the scalp'),
('Tresses en zigzag', 'Tresses', 'zigzag scalp partings and tidy cornrow braids'),
('Tresses fulani', 'Tresses', 'Fulani-inspired cornrows and individual braids at the sides'),
('Vanilles à deux brins', 'Tresses', 'two-strand Senegalese twists with distinct rope texture'),
('Passion twists', 'Tresses', 'loose wavy passion twists with soft natural texture'),
('Microtresses', 'Tresses', 'fine delicate microbraids with tidy sections'),
('Nattes en couronne', 'Tresses', 'a crown braid encircling the head, full crown clearly visible'),
('Locks naturelles', 'Locks', 'neat naturally textured dreadlocks, realistic roots'),
('Mini locks', 'Locks', 'fine small natural locs arranged neatly'),
('Afro naturel', 'Naturel', 'a shaped natural afro, individual tightly curled texture visible'),
('Twist-out naturel', 'Naturel', 'defined natural twist-out curls'),
('Boucles définies', 'Naturel', 'defined natural curls with glossy healthy texture'),
('Carré lisse', 'Coupes', 'a precision straight bob haircut with clean edges'),
('Carré bouclé', 'Coupes', 'a curly bob haircut, defined curls and balanced silhouette'),
('Coupe courte texturée', 'Coupes', 'a short textured pixie haircut with a clearly visible silhouette'),
('Chignon tressé', 'Coiffage', 'an elegant simple braided bun with scalp and bun visible'),
('Queue de cheval tressée', 'Coiffage', 'braids gathered into a tidy ponytail, show the scalp and ponytail'),
]
MALE = [
('Dégradé bas', 'Coupes', 'a low fade haircut with a neat textured natural top'),
('Dégradé moyen', 'Coupes', 'a mid fade haircut with a neatly shaped natural top'),
('Dégradé haut', 'Coupes', 'a high fade haircut with a sharply defined natural top'),
('Taper fade', 'Coupes', 'a taper fade haircut with subtle temple and nape transitions'),
('Burst fade', 'Coupes', 'a burst fade haircut with a curved fade around the ears'),
('Dégradé arrondi', 'Coupes', 'a drop fade haircut curving naturally around the back'),
('Coupe César', 'Coupes', 'a Caesar haircut with a short straight textured fringe'),
('French crop', 'Coupes', 'a textured French crop with a distinct short fringe'),
('Coupe militaire', 'Coupes', 'a neat buzz cut with an even short length'),
('Coupe crew cut', 'Coupes', 'a clean crew cut with a slightly longer top'),
('Flat top', 'Coupes', 'a precise flat top haircut with a flat horizontal silhouette'),
('Afro sculpté', 'Naturel', 'a sculpted natural afro with crisp soft edges'),
('Boucles naturelles', 'Naturel', 'defined natural curls and clean side contours'),
('Coils au peigne', 'Naturel', 'neat small natural coils with individually defined curls'),
('Vanilles courtes', 'Tresses', 'neat two-strand twists on short natural hair'),
('Tresses collées droites', 'Tresses', 'straight parallel cornrows with visible partings'),
('Tresses collées en zigzag', 'Tresses', 'cornrow braids with zigzag scalp partings'),
('Box braids', 'Tresses', 'neat individual box braids with square scalp sections'),
('Locks courtes', 'Locks', 'short natural locs with realistic texture and neat roots'),
('Locks attachées', 'Locks', 'natural locs tied into a neat small top knot'),
]
FEMALE_VARIANTS = [('Classique', 'natural black hair, classic balanced volume'), ('Volume léger', 'natural black hair, a lighter airy volume adapted to this style'), ('Volume généreux', 'natural black hair, a fuller carefully shaped volume adapted to this style'), ('Raie latérale', 'natural black hair, clearly visible side part or side-oriented scalp pattern adapted to this style'), ('Finition arrondie', 'natural black hair, a visibly rounded silhouette adapted to this style')]
MALE_VARIANTS = [('Classique', 'classic medium top length for this haircut, clean contours'), ('Dessus court', 'shorter top length appropriate to this style, clean contours'), ('Dessus volumineux', 'fuller top volume appropriate to this style, clean contours'), ('Raie latérale', 'a clearly visible neat side part or side parting in the braiding pattern'), ('Contours naturels', 'soft natural rounded hairline contours and natural texture')]
GROUPS = [('FEMME_ADULTE', 'Femmes adultes', 'one fictional adult woman aged 25 to 45', FEMALE, FEMALE_VARIANTS), ('FILLE', 'Filles', 'one fictional girl aged 6 to 12 wearing a plain everyday top, age-appropriate child hairstyle and natural appearance', FEMALE, FEMALE_VARIANTS), ('HOMME_ADULTE', 'Hommes adultes', 'one fictional adult man aged 25 to 45', MALE, MALE_VARIANTS), ('GARCON', 'Garçons', 'one fictional boy aged 6 to 12 wearing a plain everyday top, age-appropriate child hairstyle and natural appearance', MALE, MALE_VARIANTS)]

def slug(text):
    normalized = unicodedata.normalize('NFKD', text).encode('ascii','ignore').decode().lower()
    return '-'.join(''.join(c if c.isalnum() else ' ' for c in normalized).split())

def entries():
    rows=[]
    for public, label, subject, bases, variants in GROUPS:
        for name, category, hairstyle in bases:
            for variant, variation in variants:
                code = 'photo-' + slug(public) + '-' + slug(name) + '-' + slug(variant)
                prompt = f'Use case: photorealistic-natural. Asset: standalone square SalonPro hairstyle catalogue photograph. Subject: {subject}; diverse African skin tones, natural appearance. Hairstyle: {hairstyle}. Distinct variation: {variation}. Composition: three-quarter side or rear portrait, choose the view that clearly demonstrates the scalp pattern and complete silhouette of this specific hairstyle; head and hair entirely inside the frame, enough shoulder or upper-body framing for longer hair. Scene: neutral soft cream professional salon background, realistic hair strands, soft studio lighting, everyday clothing. Exactly one photo of one person, no text, no logo, no watermark, no grid, no collage. Show this specific hairstyle accurately; emphasize the hair rather than the face.'
                rows.append(dict(code=code, nom=f'{name} · {variant}', categorie=category, public=public, description=f'{name}, {variant.lower()}. {label}.', prompt=prompt, file=f'{code}.webp'))
    rows[0]['prompt'] = 'Use case: photorealistic-natural. Asset: SalonPro hairstyle catalogue, standalone square photographic portrait. One fictional adult Black woman, three-quarter rear portrait showing long classic neat medium-width box braids, natural black hair, full hairstyle visible including scalp and ends in frame. Neutral softly lit salon background, professional realistic hair texture, plain everyday top, no text no logos no watermark. This is image femme-adulte-tresses-classiques-001 for a hairstyle catalogue; generate exactly one photograph, no grid or collage.'
    assert len(rows)==400 and len({r['code'] for r in rows})==400
    return rows

if __name__ == '__main__':
    target=ROOT / 'tools/catalogue/coiffures-400.json'
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(entries(),ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'{len(entries())} coiffures et prompts enregistrés : {target}')
