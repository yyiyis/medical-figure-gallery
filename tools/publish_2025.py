"""Publish individually reviewed figures from the gallery archives."""
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from preview_gallery import MAX_BYTES, archive_image
from scan_gallery import image_size, json_section, request, set_section, update_stamp
from update_weekly import mark_reviewed

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'data/reviews/2025-figures.json'
ARCHIVE_MANIFEST = ROOT / 'data/reviews/2023-2024-priority-figures.json'
SUPPLEMENT_MANIFEST = ROOT / 'data/reviews/curated-supplements.json'
WEEKLY_QUEUE = ROOT / 'data/weekly-review.json'
CATALOGUE = ROOT / 'index.html'


def archive_pdf_cover(row, root):
    source = row[7]
    url = urlsplit(source)
    if row[0] != 'cover' or row[9] != 'by' or url.hostname != 'pmc-oa-opendata.s3.amazonaws.com' or not url.path.endswith('.pdf'):
        raise ValueError(f'Invalid open-license cover PDF: {source}')

    pdf = request(source, limit=MAX_BYTES + 1)
    if not pdf.startswith(b'%PDF-') or len(pdf) > MAX_BYTES:
        raise ValueError(f'Unavailable original cover PDF: {source}')
    rendered = subprocess.run(
        ['pdftoppm', '-f', '1', '-l', '1', '-r', '215', '-png', '-singlefile', '-'],
        input=pdf, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, timeout=30,
    ).stdout
    metadata = dict(row[10])
    if len(rendered) > MAX_BYTES or image_size(rendered) != (metadata['width'], metadata['height']):
        raise ValueError(f'Unexpected cover rendering dimensions: {source}')
    path = Path('assets/reference') / (sha256(rendered).hexdigest()[:24] + '.png')
    (root / path).write_bytes(rendered)
    metadata['sourcePdf'] = source
    archived = list(row)
    archived[7] = path.as_posix()
    archived[10] = metadata
    return archived


def archive_issue_artwork(row, root):
    source, url, licence = row[6], row[7], row[9]
    parts = urlsplit(url)
    nasa = (licence == 'nasa' and parts.hostname == 'assets.science.nasa.gov'
            and parts.path.startswith('/content/dam/science/esd/eo/')
            and source.startswith('https://www.nature.com/')
            and row[10].get('rightsSource') == 'https://science.nasa.gov/earth/faq/')
    if row[0] != 'cover' or parts.scheme != 'https' or not nasa:
        raise ValueError(f'Unrecognized issue artwork source: {source}')
    payload = request(url, limit=MAX_BYTES + 1)
    extension = '.png' if payload.startswith(b'\x89PNG') else '.jpg'
    if len(payload) > MAX_BYTES or (extension == '.jpg' and not payload.startswith(b'\xff\xd8')):
        raise ValueError(f'Unavailable original issue artwork: {source}')
    if image_size(payload) != (row[10]['width'], row[10]['height']):
        raise ValueError(f'Unexpected issue artwork dimensions: {source}')
    path = Path('assets/reference') / (sha256(payload).hexdigest()[:24] + extension)
    (root / path).write_bytes(payload)
    archived = list(row)
    archived[7] = path.as_posix()
    archived[10] = {**row[10], 'backupUrl': url}
    return archived


def publish(document, review, root, *, years=(2025,)):
    catalogue = json_section(document, 'catalog')
    registry = json_section(document, 'journal-registry')
    registered = {journal['name'] for group in registry['groups'] for journal in group['journals']}
    by_link = {row[6]: row for row in catalogue}
    for item in review['dateCorrections']:
        existing = by_link[item['source']]
        value = date.fromisoformat(item['published'])
        existing[2] = value.year
        if len(existing) == 10:
            existing.append({})
        existing[10].update(doi=item['doi'], published=value.isoformat())

    known = {identifier for row in catalogue for identifier in (
        row[6], row[10].get('doi', '').casefold() if len(row) > 10 else ''
    ) if identifier}
    added = []
    (root / 'assets/reference').mkdir(parents=True, exist_ok=True)
    for row in review['figures']:
        kind, journal, year, title, tags, note, source, image, credit, licence, meta = row
        published = date.fromisoformat(meta['issueDate'] if kind == 'cover' else meta['published'])
        identity = (meta.get('doi') or (source if kind == 'cover' else '')).casefold()
        width, height = meta['width'], meta['height']
        # A wide multipanel figure can remain readable at its original aspect ratio.
        wide_figure = kind == 'figures' and width >= 2000 and height >= 500
        readable = min(width, height) >= 650 or wide_figure
        if (kind not in {'abstract', 'figures', 'cover'} or year not in years or published.year != year
                or journal not in registered or not all((title, tags, note, credit, meta['titleEn'], meta['noteEn']))
                or (licence not in {'by', 'by-nc', 'by-nc-nd', 'pd'}
                    and not (licence == 'nasa' and kind == 'cover' and meta.get('issueArtwork')))
                or not source.startswith('https://')
                or not image.startswith('https://') or not identity or not readable):
            raise ValueError(f'Invalid reviewed entry: {source}')
        if source in known or identity in known:
            continue
        if meta.get('pdfCover'):
            result = archive_pdf_cover(row, root)
        elif meta.get('issueArtwork'):
            result = archive_issue_artwork(row, root)
        else:
            result = archive_image(row, root)
        if result is row or (result[10]['width'], result[10]['height']) != (meta['width'], meta['height']):
            raise ValueError(f'Missing or changed publisher original: {source}')
        known.update((source, identity))
        added.append(result)

    for year in sorted({row[2] for row in added}, reverse=True):
        first = next((i for i, row in enumerate(catalogue) if row[2] == year), len(catalogue))
        catalogue[first:first] = sorted(
            (row for row in added if row[2] == year),
            key=lambda row: row[10].get('published', row[10].get('issueDate', '')),
            reverse=True,
        )
    coverage = ', '.join(str(year) for year in years)
    print(f'Added {len(added)} individually reviewed figures for {coverage}.', flush=True)
    return set_section(document, 'catalog', catalogue)


def main():
    batches = (
        (MANIFEST, (2025,)),
        (ARCHIVE_MANIFEST, (2024, 2023)),
        (SUPPLEMENT_MANIFEST, (2026, 2025, 2024, 2023, 2022, 2021, 2020)),
    )
    document = CATALOGUE.read_text(encoding='utf-8')
    updated = document
    for manifest, years in batches:
        if manifest.is_file():
            review = json.loads(manifest.read_text(encoding='utf-8'))
            updated = publish(updated, review, ROOT, years=years)
    if SUPPLEMENT_MANIFEST.is_file():
        updated = updated.replace(
            "    if (license !== 'pd') line.append",
            "    if (license === 'nasa') line.append(link('NASA Earth Science', 'https://science.nasa.gov/earth/faq/'), ' · ');\n"
            "    else if (license !== 'pd') line.append",
        ) if "license === 'nasa'" not in updated else updated
        supplement = json.loads(SUPPLEMENT_MANIFEST.read_text(encoding='utf-8'))
        if supplement.get('weeklyDecisions'):
            queue = json.loads(WEEKLY_QUEUE.read_text(encoding='utf-8'))
            new_decisions = mark_reviewed(updated, queue, supplement['weeklyDecisions'])
            if new_decisions:
                progress = json_section(updated, 'collection-report')
                latest = dict(progress['latest'])
                latest.update(
                    stamp=datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M'),
                    pending_review=len(queue['items']),
                    candidates=sum(decision['decision'] == 'published' for decision in new_decisions),
                )
                progress['latest'] = latest
                updated = set_section(updated, 'collection-report', progress)
                updated = update_stamp(updated, progress['history'], latest)
                WEEKLY_QUEUE.write_text(json.dumps(queue, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    if updated != document:
        CATALOGUE.write_text(updated, encoding='utf-8')


if __name__ == '__main__':
    main()
