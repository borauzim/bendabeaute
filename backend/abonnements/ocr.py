"""Lecture locale de captures. L'OCR ne confirme jamais l'arrivée des fonds."""
import csv
import io
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from collections import OrderedDict
from decimal import Decimal, InvalidOperation
from datetime import date, time
from pathlib import Path
from django.conf import settings
from PIL import Image, ImageOps
from .logic import OFFRES, OPERATEURS, offer_for_amount, credit_amount


def normalized(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.upper()) if not unicodedata.combining(c))


def reference_key(operator, reference):
    value = re.sub(r'[^A-Z0-9]', '', normalized(reference))
    return f'{operator}:{value}' if operator and len(value) >= 4 else None


def correct_beneficiary(value):
    return sorted(re.findall(r'[A-Z]+', normalized(value))) == ['FRANCIS', 'MAPENDO']


def parse_amount(value):
    value = re.sub(r'[\s\u00a0\u202f]', '', value)
    if re.fullmatch(r'\d{1,3}(?:[,.]\d{3})+', value):
        value = value.replace(',', '').replace('.', '')
    elif ',' in value and '.' in value:
        decimal_mark = ',' if value.rfind(',') > value.rfind('.') else '.'
        value = value.replace('.' if decimal_mark == ',' else ',', '').replace(decimal_mark, '.')
    else:
        value = value.replace(',', '.')
    try:
        amount = Decimal(value)
        return credit_amount(amount)
    except InvalidOperation:
        return None


def extract_datetime(text):
    """Heure du reçu, sans inventer un fuseau ni utiliser l'heure du téléphone."""
    lines = [line.strip() for line in normalized(text).splitlines() if line.strip()]
    lines = re.sub(r'\bLE\s*\n\s*(?=\d{1,2}[/.-])', 'LE ', '\n'.join(lines)).splitlines()
    dates, times = set(), set()
    months = {'JANVIER': 1, 'FEVRIER': 2, 'MARS': 3, 'AVRIL': 4, 'MAI': 5, 'JUIN': 6,
              'JUILLET': 7, 'AOUT': 8, 'SEPTEMBRE': 9, 'OCTOBRE': 10, 'NOVEMBRE': 11, 'DECEMBRE': 12}
    for index, line in enumerate(lines):
        is_date = bool(re.search(r'\bDATE\b|\bLE\s+\d{1,2}[/.-]', line))
        is_time = bool(re.search(r'\bHEURE\b|\bTIME\b|\bA\s+\d{1,2}[:H]', line))
        if not (is_date or is_time):
            continue
        context = line
        if not re.search(r'\d', line) and index + 1 < len(lines):
            context += ' ' + lines[index + 1]
        if is_date:
            candidates = []
            candidates += [(int(y), int(m), int(d)) for y, m, d in re.findall(r'(?<!\d)(\d{4})-(\d{2})-(\d{2})(?!\d)', context)]
            candidates += [(int(y), int(m), int(d)) for d, m, y in re.findall(r'(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})(?!\d)', context)]
            for d, month, y in re.findall(r'\b(\d{1,2})\s+(' + '|'.join(months) + r')\s+(\d{4})\b', context):
                candidates.append((int(y), months[month], int(d)))
            for year, month, day in candidates:
                try: dates.add(date(year, month, day).isoformat())
                except ValueError: pass
        # Une date avec son heure sur la même ligne est également un contexte fiable.
        if is_date or is_time:
            for match in re.finditer(r'(?<![\d:])([0-2]?\d)[:H]([0-5]\d)(?::([0-5]\d))?\s*(AM|PM)?\b', context):
                hour, minute, second = int(match[1]), int(match[2]), int(match[3] or 0)
                if match[4]:
                    if not 1 <= hour <= 12: continue
                    hour = hour % 12 + (12 if match[4] == 'PM' else 0)
                try: times.add(time(hour, minute, second).isoformat())
                except ValueError: pass
    detected_date = next(iter(dates)) if len(dates) == 1 else None
    detected_time = next(iter(times)) if len(times) == 1 else None
    return {'date_transfert': detected_date, 'heure_transfert': detected_time,
            'date_heure_transfert': f'{detected_date}T{detected_time}' if detected_date and detected_time else None}


def inspect_text(text, operator, offer):
    text = normalized(text[:16000])
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    reference_candidates = set()
    reference_label = r'(?:REFERENCE(?:\s+(?:DE\s+)?(?:LA\s+)?TRANSACTION)?|REF\.?|(?:IDENTIFIANT|ID|CODE)\b\s*(?:DU\s+|DE\s+LA\s+|DE\s+)?(?:TRANSFERT|TRANSACTION)?|(?:NUMERO|N[°O])\s+(?:DU\s+|DE\s+LA\s+|DE\s+)?(?:TRANSFERT|TRANSACTION)|TRANSACTION\s*(?:ID|N[°O]|CODE))'
    reference_label = r'(?:TID\b|' + reference_label + ')'
    for index, line in enumerate(lines):
        context = line
        # Les références PP/MP des SMS peuvent contenir des points et être repliées.
        for following in lines[index + 1:index + 3]:
            label_only = re.search(reference_label + r'\s*[:#=]?\s*$', context)
            if re.search(reference_label, context) and (label_only or context.endswith('.') or following.startswith('.') or re.match(r'^\d+\.', following)):
                continuation = re.match(r'^([A-Z0-9.-]+)(?:\s|$)', following)
                if continuation:
                    context += continuation[1]
                    if following[len(continuation[1]):].strip():
                        break
                    continue
            break
        match = re.search(reference_label + r'\s*[:#=.-]?\s*([A-Z0-9][A-Z0-9.-]{3,119})\b', context)
        if match and any(c.isdigit() for c in match[1]):
            reference_candidates.add(match[1].rstrip('.'))
    reference = next(iter(reference_candidates)) if len(reference_candidates) == 1 else None
    beneficiary_candidates = []
    wrapped = ' '.join(lines)
    recipient = re.search(r'\bVOUS AVEZ (?:ENVOYE|TRANSFERE)\b(?:(?!\b(?:SOLDE|REFERENCE|REF|VOUS AVEZ)\b).){0,180}?\b(?:A|AU|VERS)\s+(?:\+?243|0)?\d*[ -]*\s*\b(MAPENDO\s+FRANCIS|FRANCIS\s+MAPENDO)\b', wrapped)
    if recipient:
        beneficiary_candidates.append(recipient[1])
    for index, line in enumerate(lines):
        if re.search(r'BENEFICIAIRE|DESTINATAIRE|RECIPIENT|RECEIVER|(?:ENVOYE|TRANSFERE|ENVOI|TRANSFERT).*\b(?:A|VERS)\b', line):
            context = ' '.join(lines[index:index + 3])
            match = re.search(r'\b(?:MAPENDO\s+FRANCIS|FRANCIS\s+MAPENDO)\b', context)
            if match:
                beneficiary_candidates.append(match[0])
    beneficiary = beneficiary_candidates[0] if beneficiary_candidates else None
    amount_candidates = set()
    usd_candidates = set()
    foreign_currency = False
    sms = ' '.join(lines)
    transfers = list(re.finditer(r'\bVOUS\s+AVEZ\s+(ENVOYE|TRANSFERE|RECU)\s+([0-9][0-9 ,.]*?)\s*(CDF|FC|USD)\b', sms))
    for transfer in transfers:
        value = parse_amount(transfer[2])
        if transfer[3] == 'USD':
            foreign_currency = True
            if value is not None:
                usd_candidates.add(value)
        elif value is not None:
            amount_candidates.add(value)
    for index, line in enumerate(lines):
        if not re.search(r'MONTANT|AMOUNT|ENVOYE|TRANSFERE|VOUS AVEZ ENVOYE', line) or re.search(r'FRAIS|SOLDE|BALANCE', line):
            continue
        context = line
        if not re.search(r'\d', line) and index + 1 < len(lines):
            context += ' ' + lines[index + 1]
        if re.search(r'\b(?:USD|DOLLARS?|US\$)\b|\$', context):
            foreign_currency = True
        for match in re.finditer(r'(?<![A-Z0-9])([0-9][0-9 ,.\u00a0\u202f]*[0-9]|[0-9])\s*(CDF|FC|FCD|FRANCS(?:\s+CONGOLAIS)?|USD)\b', context):
            value = parse_amount(match[1])
            if value is not None:
                (usd_candidates if match[2] == 'USD' else amount_candidates).add(value)
    mixed_currency = bool(amount_candidates and usd_candidates)
    currency = 'USD' if usd_candidates and not amount_candidates else 'CDF'
    candidates = usd_candidates if currency == 'USD' else amount_candidates
    amount = next(iter(candidates)) if len(candidates) == 1 and not mixed_currency else None
    detected_offer = offer_for_amount(amount, currency)
    detected_operators = [key for key, pattern in [('AIRTEL', r'AIRTEL'), ('ORANGE', r'ORANGE'), ('MPESA', r'M[ -]?PESA')] if re.search(pattern, text)]
    failed_state = bool(re.search(r'ECHEC|ECHOUE|ANNULE|REFUSE|FAILED|CANCELLED|CANCELED|PENDING|EN ATTENTE', text))
    success_state = bool(re.search(r'REUSSI|EFFECTUE|SUCCESS|COMPLETED', text) or any(item[1] in {'ENVOYE', 'TRANSFERE'} for item in transfers)) and not failed_state
    expected_phone = OPERATEURS[operator]['numero'][1:]
    phones = re.findall(r'(?<!\d)(?:\+?243|0)\s*((?:\d[ -]?){9})(?!\d)', text)
    phone_found = expected_phone in [re.sub(r'\D', '', phone) for phone in phones]
    timing = extract_datetime(text)
    incoming = any(item[1] == 'RECU' for item in transfers)
    multiple_transfers = len(transfers) > 1
    failed = bool(failed_state or incoming or multiple_transfers or mixed_currency or
                  (detected_operators and detected_operators != [operator]))
    checks = {'reference': reference is not None, 'beneficiaire': beneficiary is not None,
              'montant': amount is not None and not mixed_currency,
              'operateur': detected_operators == [operator], 'numero_destinataire': phone_found, 'paiement_reussi': success_state,
              'date': timing['date_transfert'] is not None, 'heure': timing['heure_transfert'] is not None,
              'transfert_sortant': not incoming, 'capture_unique': not multiple_transfers}
    status = 'INCOHERENTE' if failed else 'CONFORME' if all(checks.values()) else 'INCOMPLETE'
    reference_patterns = {'AIRTEL': r'PP\d{6}\.\d{4}\.[A-Z0-9]{4,20}',
                          'ORANGE': r'MP\d{6}\.\d{4}\.[A-Z0-9]{4,20}',
                          'MPESA': r'[A-Z]{2}\d{2}[A-Z0-9]{6,16}'}
    # Signature du SMS des exemples, indépendante des couleurs/thèmes du téléphone.
    receipt_format = bool(reference and re.fullmatch(reference_patterns[operator], reference)
                          and len(transfers) == 1 and transfers[0][1] in {'ENVOYE', 'TRANSFERE'}
                          and re.search(r'\b(?:NOUVEAU SOLDE|SOLDE DISPONIBLE)\b', sms)
                          and (not detected_operators or detected_operators == [operator]))
    reasons = []
    if not receipt_format:
        reasons.append('Le format du reçu de transfert n’est pas reconnu pour l’opérateur choisi.')
    if incoming:
        reasons.append('Ce SMS indique un paiement reçu, pas un transfert envoyé au bénéficiaire.')
    if multiple_transfers:
        reasons.append('La capture contient plusieurs transferts. Envoyez uniquement le reçu concerné.')
    if failed_state:
        reasons.append('Le transfert est indiqué comme échoué, annulé ou encore en attente.')
    if mixed_currency:
        reasons.append('Plusieurs montants envoyés dans des devises différentes sont visibles. Envoyez un seul reçu de transfert.')
    elif amount is None:
        reasons.append('Le montant envoyé est illisible, absent ou ambigu ; les frais et le solde ne comptent pas.')
    for check, message in [
        ('reference', 'La référence du transfert est absente, illisible ou ambiguë.'),
        ('beneficiaire', 'Le bénéficiaire MAPENDO FRANCIS (ou FRANCIS MAPENDO) n’a pas été reconnu.'),
        ('operateur', 'L’opérateur est absent ou ne correspond pas à celui choisi.'),
        ('numero_destinataire', f'Le numéro destinataire attendu est {OPERATEURS[operator]["numero"]}.'),
        ('date', 'La date complète du transfert est absente, illisible ou ambiguë.'),
        ('heure', 'L’heure du transfert est absente, illisible ou ambiguë.'),
    ]:
        if not checks[check]:
            reasons.append(message)
    if not success_state and not (failed_state or incoming):
        reasons.append('La réussite du transfert n’a pas pu être confirmée dans le reçu.')
    return {'reference': reference, 'beneficiaire': beneficiary,
            'montant': str(amount) if amount is not None else None, 'devise': currency,
            'montant_cdf': str(amount) if amount is not None and currency == 'CDF' else None,
            'montant_usd': str(amount) if amount is not None and currency == 'USD' else None,
            'format_capture': receipt_format,
            'raisons_refus': reasons,
            'offre_detectee': detected_offer, 'mois_detectes': OFFRES[detected_offer]['mois'] if detected_offer else None,
            **timing, 'controles': checks, 'statut': status}


def read_receipt(image_bytes, operator, offer):
    engine = settings.SALONPRO_OCR_ENGINE
    executable = shutil.which(settings.TESSERACT_CMD)
    if engine == 'auto':
        engine = 'tesseract' if executable else 'windows' if os.name == 'nt' else 'none'
    if engine not in {'tesseract', 'windows'}:
        return {'statut': 'INDISPONIBLE', 'moteur': None, 'message': 'Lecture automatique indisponible ; votre capture reste vérifiable par l’administration.'}
    try:
        with tempfile.TemporaryDirectory(prefix='salonpro-ocr-') as directory:
            path = Path(directory) / 'capture.png'
            with Image.open(io.BytesIO(image_bytes)) as source:
                image = ImageOps.exif_transpose(source).convert('RGB')
                image.thumbnail((2400, 2400))
                image.save(path, format='PNG')
            if engine == 'windows':
                if os.name != 'nt':
                    raise OSError('Moteur Windows indisponible')
                command = ['powershell.exe', '-NoLogo', '-NoProfile', '-NonInteractive', '-File',
                           str(Path(__file__).with_name('windows_ocr.ps1')), '-ImagePath', str(path)]
            else:
                if not executable:
                    raise OSError('Tesseract indisponible')
                command = [executable, str(path), 'stdout', '-l', settings.TESSERACT_LANG, '--psm', '6', 'tsv']
            result = subprocess.run(command, capture_output=True, timeout=25, check=True,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0) if os.name == 'nt' else 0)
            text = result.stdout.decode('utf-8-sig', errors='replace')
            confidence = None
            if engine == 'tesseract':
                rows = csv.DictReader(io.StringIO(text), delimiter='\t'); groups = OrderedDict(); confidences = []
                for row in rows:
                    if row.get('text', '').strip():
                        key = tuple(row.get(field) for field in ['page_num', 'block_num', 'par_num', 'line_num'])
                        groups.setdefault(key, []).append(row['text'])
                        confidences.append(float(row.get('conf', 0)))
                text = '\n'.join(' '.join(words) for words in groups.values())
                confidence = round(sum(confidences) / len(confidences), 1) if confidences else 0
            analysis = inspect_text(text, operator, offer)
            if confidence is not None and confidence < 80 and analysis['statut'] == 'CONFORME':
                analysis['statut'] = 'INCOMPLETE'
                analysis['raisons_refus'].append('La capture est trop peu lisible pour une lecture fiable. Envoyez une capture plus nette.')
            return {**analysis, 'moteur': engine, 'confiance': confidence}
    except (OSError, subprocess.SubprocessError, ValueError):
        return {'statut': 'INDISPONIBLE', 'moteur': engine, 'message': 'Lecture automatique indisponible ; votre capture reste vérifiable par l’administration.'}
