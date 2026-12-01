"""Publish individually reviewed figures from the gallery archives."""
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from urllib.parse import urlsplit

from preview_gallery import MAX_BYTES, archive_image
from scan_gallery import image_size, json_section, request, set_section

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'data/reviews/2025-figures.json'
ARCHIVE_MANIFEST = ROOT / 'data/reviews/2023-2024-priority-figures.json'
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
        identity = meta['doi'].casefold()
        width, height = meta['width'], meta['height']
        # A wide multipanel figure can remain readable at its original aspect ratio.
        wide_figure = kind == 'figures' and width >= 2000 and height >= 500
        readable = min(width, height) >= 650 or wide_figure
        if (kind not in {'abstract', 'figures', 'cover'} or year not in years or published.year != year
                or journal not in registered or not all((title, tags, note, credit, meta['titleEn'], meta['noteEn']))
                or licence not in {'by', 'by-nc', 'by-nc-nd', 'pd'} or not source.startswith('https://')
                or not image.startswith('https://') or not identity or not readable):
            raise ValueError(f'Invalid reviewed entry: {source}')
        if source in known or identity in known:
            continue
        result = archive_pdf_cover(row, root) if meta.get('pdfCover') else archive_image(row, root)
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
    batches = ((MANIFEST, (2025,)), (ARCHIVE_MANIFEST, (2024, 2023)))
    document = CATALOGUE.read_text(encoding='utf-8')
    updated = document
    for manifest, years in batches:
        if manifest.is_file():
            review = json.loads(manifest.read_text(encoding='utf-8'))
            updated = publish(updated, review, ROOT, years=years)
    if updated != document:
        CATALOGUE.write_text(updated, encoding='utf-8')


if __name__ == '__main__':
    main()
