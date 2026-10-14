"""Crée .env avec une clé Django locale aléatoire sans afficher le secret."""
from pathlib import Path
import secrets

root = Path(__file__).resolve().parent.parent
target = root / '.env'
if target.exists():
    print('.env existe déjà : conservé sans modification.')
else:
    content = (root / '.env.example').read_text(encoding='utf-8')
    content = content.replace('DJANGO_SECRET_KEY=\n', f'DJANGO_SECRET_KEY={secrets.token_urlsafe(64)}\n', 1)
    with target.open('x', encoding='utf-8') as stream:
        stream.write(content)
    print('.env créé avec une clé Django locale. Configurez SMTP et Google si nécessaire.')
