"""Vérifications sans dépendances ; elles ne remplacent PAS les tests Django/navigateur."""
import ast
import json
import struct
import zlib
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent

class HTMLCheck(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()
        self.references = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs:
            assert attrs['id'] not in self.ids, f'Identifiant HTML dupliqué : {attrs["id"]}'
            self.ids.add(attrs['id'])
        if tag == 'html':
            assert attrs.get('lang') == 'fr', 'Langue française manquante'
        for key in ['src', 'href']:
            if attrs.get(key, '').startswith('/assets/'):
                self.references.append(ROOT / 'frontend' / urlsplit(attrs[key]).path.lstrip('/'))

def png_size(path):
    data = path.read_bytes()
    assert data[:8] == b'\x89PNG\r\n\x1a\n'
    offset = 8
    while offset < len(data):
        size = struct.unpack('!I', data[offset:offset+4])[0]
        kind = data[offset+4:offset+8]
        payload = data[offset+8:offset+8+size]
        crc = struct.unpack('!I', data[offset+8+size:offset+12+size])[0]
        assert crc == zlib.crc32(kind+payload), f'PNG corrompu : {path.name}'
        offset += 12 + size
    return struct.unpack('!II', data[16:24])

def main():
    sources = list((ROOT / 'backend').rglob('*.py')) + list((ROOT / 'tools').glob('*.py'))
    tests = 0
    for path in sources:
        tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
        tests += sum(isinstance(node, ast.FunctionDef) and node.name.startswith('test_') for node in ast.walk(tree))
    pages = list((ROOT / 'frontend').rglob('*.html'))
    for path in pages:
        checker = HTMLCheck()
        checker.feed(path.read_text(encoding='utf-8'))
        for reference in checker.references:
            assert reference.is_file(), f'Asset introuvable : {reference}'
    manifest = json.loads((ROOT / 'frontend/manifest.json').read_text(encoding='utf-8'))
    for icon in manifest['icons']:
        path = ROOT / 'frontend' / icon['src'].lstrip('/')
        width, height = png_size(path)
        assert icon['sizes'] == f'{width}x{height}'
    print(f'Syntaxe Python valide : {len(sources)} fichiers. {tests} tests Django présents (non exécutés).')
    print(f'HTML : {len(pages)} pages analysées, identifiants et assets valides. Manifest et 3 PNG valides.')

if __name__ == '__main__':
    main()
