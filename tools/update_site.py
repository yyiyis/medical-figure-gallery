"""Maintain the gallery interface without reserializing embedded data."""
from pathlib import Path
import json
import re
from preview_gallery import improve_previews

root = Path(__file__).resolve().parent.parent
page = root / 'index.html'
document = page.read_text(encoding='utf-8')


def replace_once(old, new):
    global document
    if document.count(old) != 1:
        raise ValueError(f'Expected one match for {old[:100]!r}')
    document = document.replace(old, new, 1)


if (root / 'assets' / 'gallery-style.css').is_file() and 'href="assets/gallery-style.css"' not in document:
    replace_once('</head>', '<link rel="stylesheet" href="assets/gallery-style.css">\n</head>')
    old_scope = '<p>关注人群和临床研究、长期与累积环境暴露，以及代谢组、蛋白组、遗传组和多组学整合。优先收录正式图文摘要，精选正文组图与封面。</p>'
    replace_once(old_scope, '<p>按学科浏览期刊。已收录的图片可在本页查看。</p>')
    replace_once(
        "    const count = registry.groups.reduce((total,group) => total + group.journals.length,0);",
        "    const tracked = registry.groups.flatMap(group => group.journals);\n"
        "    const count = tracked.length;\n"
        "    const covered = tracked.filter(journal => imagesPerJournal.has(journal.name)).length;"
    )
    replace_once(" + imagesPerJournal.size + ' 刊可预览';", " + covered + ' 刊可预览';")

if (root / 'assets' / 'gallery-search.js').is_file() and 'src="assets/gallery-search.js' not in document:
    replace_once('<script>(function gallery() {',
                 '<script src="assets/gallery-search.js"></script>\n<script>(function gallery() {')
    replace_once('placeholder="搜索研究主题、期刊或作图方式"', 'placeholder="搜索，例如 UKB、组学或桑基图"')
    old_render = re.search(r'  function normalized\(text\).*?(?=    for \(const \[type, tab\] of tabs\))',
                           document, re.S)
    if old_render is None:
        raise ValueError('Previous search block missing')
    replace_once(old_render[0], """  const matchesFigure = GallerySearch.setup(items, document.querySelector('#reset'), render);
  function render() {
    const available = scope();
    if (category !== 'all' && !available.some(item => item[0] === category)) category = 'all';
    const results = available.filter(item => (category === 'all' || item[0] === category)
      && (!journal.value || journal.value === item[1]) && matchesFigure(item, search.value));
""")

# Journal names and NLM index abbreviations used for the 2026 extension.
JOURNAL_ADDITIONS = {
    '综合医学': [
        ('eClinicalMedicine', 'EClinicalMedicine'),
        ('BMJ Medicine', 'BMJ Med'),
        ('eBioMedicine', 'EBioMedicine'),
        ('The Lancet Regional Health – Europe', 'Lancet Reg Health Eur'),
        ('The Lancet Regional Health – Americas', 'Lancet Reg Health Am'),
    ],
    '心血管病学': [
        ('JACC: Asia', 'JACC Asia'),
        ('JACC: Cardiovascular Imaging', 'JACC Cardiovasc Imaging'),
        ('JACC: Clinical Electrophysiology', 'JACC Clin Electrophysiol'),
        ('European Journal of Heart Failure', 'Eur J Heart Fail'),
        ('Hypertension', 'Hypertension'),
        ('Circulation: Population Health and Outcomes', 'Circ Popul Health Outcomes'),
    ],
    '流行病学与公共卫生': [
        ('Journal of Clinical Epidemiology', 'J Clin Epidemiol'),
        ('JAMA Health Forum', 'JAMA Health Forum'),
        ('Nature Health', 'issn:3005-0693'),
    ],
    '环境健康': [('Environmental Science & Technology', 'Environ Sci Technol')],
    '老年医学与老龄化研究': [
        ('GeroScience', 'Geroscience'),
        ('Aging Cell', 'Aging Cell'),
        ('npj Aging', 'NPJ Aging'),
    ],
    '内分泌与代谢': [
        ('The Lancet Diabetes & Endocrinology', 'Lancet Diabetes Endocrinol'),
        ('Diabetes Care', 'Diabetes Care'),
    ],
    '神经病学与脑健康': [
        ('JAMA Neurology', 'JAMA Neurol'),
        ('The Lancet Neurology', 'Lancet Neurol'),
        ('Brain Health', 'issn:3142-9963'),
    ],
    '呼吸医学': [
        ('European Respiratory Journal', 'Eur Respir J'),
        ('American Journal of Respiratory and Critical Care Medicine', 'Am J Respir Crit Care Med'),
    ],
    '感染病学': [('Clinical Infectious Diseases', 'Clin Infect Dis')],
    '数字医学': [
        ('PLOS Digital Health', 'PLOS Digit Health'),
        ('Journal of Medical Internet Research', 'J Med Internet Res'),
    ],
}


# Only replace the registry payload so existing figures and reports stay intact.
registry_script = re.search(r'(<script id="journal-registry"[^>]*>)(.*?)(</script>)', document, re.S)
if not registry_script:
    raise ValueError('Journal registry missing')
registry = json.loads(registry_script[2])
legacy_group = next((group for group in registry['groups'] if group['title'] == '神经病学'), None)
if legacy_group is not None:
    legacy_group['title'] = '神经病学与脑健康'
by_group = {group['title']: group for group in registry['groups']}
existing = {journal['name'] for group in registry['groups'] for journal in group['journals']}
original_count = len(existing)
for group, additions in JOURNAL_ADDITIONS.items():
    for name, index in additions:
        if name in existing:
            continue
        journal = {'name': name, 'pubmed': index}
        if index.startswith('issn:'):
            journal.update(pubmed=None, issn=index.removeprefix('issn:'))
        by_group[group]['journals'].append(journal)
        existing.add(name)
exposome = next(journal for group in registry['groups'] for journal in group['journals']
                if journal['name'] == 'Exposome')
enable_exposome = exposome.get('track') is not True
if enable_exposome:
    exposome['track'] = True
if len(existing) != original_count or legacy_group is not None or enable_exposome:
    updated = '\n' + json.dumps(registry, ensure_ascii=False, indent=2) + '\n'
    document = document[:registry_script.start(2)] + updated + document[registry_script.end(2):]

pending_label = "        else entry.append(el('span','scope-badge','暂无预览'));"
if pending_label not in document:
    old_badge = "        if (previewCount) entry.append(el('span','scope-badge',previewCount + ' 张图'));"
    replace_once(old_badge, old_badge + '\n' + pending_label)
    anchor = "    const covered = tracked.filter(journal => imagesPerJournal.has(journal.name)).length;"
    replace_once(anchor, anchor + "\n" + """    const progress = JSON.parse(document.querySelector('#collection-report').textContent);
    const scanned = new Set((progress.history?.results ?? []).filter(entry => !entry.errors.length).map(entry => entry.name));
    const pending = tracked.filter(journal => !scanned.has(journal.name)).length;
    if (pending) document.querySelector('#coverage-status').append(' 另有 ' + pending + ' 刊待完成历史目录盘点。');""")

if 'GallerySearch.formatDate(item)' not in document:
    replace_once('[types[kind],name,year]', '[types[kind],name,GallerySearch.formatDate(item)]')
    replace_once('[types[kind], journalName, year]', '[types[kind], journalName, GallerySearch.formatDate(item)]')

# Complete the publication month on the archived DETECT-AHEAD figure.
detect_image = 'https://pmc-oa-opendata.s3.amazonaws.com/PMC11296689.1/nihms-2012174-f0002.jpg'
detect_metadata = json.dumps({'width': 1200, 'height': 806}, separators=(',', ':'))
detect_credit = json.dumps('Quer 等，Figure 2（美国国家医学图书馆收录的作者终稿）', ensure_ascii=False)
detect_fields = f'"{detect_image}",{detect_credit},"by-nc-nd",'
previous_detect = detect_fields + detect_metadata
if previous_detect in document:
    updated_detect = json.dumps(
        {'width': 1200, 'height': 806, 'published': '2024-07-24'}, separators=(',', ':')
    )
    replace_once(previous_detect, detect_fields + updated_detect)

# Use the canonical path for the reviewed Innovation Medicine original.
old_innovation = 'https://data.the-innovation.org//innovation-data/medicine/2026/3/PIC/TIME-2026-0039-Abstract.jpg'
if old_innovation in document:
    replace_once(old_innovation, old_innovation.replace('.org//', '.org/'))


# Keep the public journal list and the weekly search scope aligned.
JOURNAL_SCOPE_ADDITIONS = {'心血管病学': [['Nature Cardiovascular Research', 'Nat Cardiovasc Res'], ['European Heart Journal – Cardiovascular Imaging', 'Eur Heart J Cardiovasc Imaging'], ['Nature Reviews Cardiology', 'Nat Rev Cardiol']], '流行病学与公共卫生': [['The Lancet Global Health', 'Lancet Glob Health'], ['Nature Human Behaviour', 'Nat Hum Behav']], '环境健康': [['One Earth', 'One Earth']], '神经病学与脑健康': [], '呼吸医学': [['The Lancet Respiratory Medicine', 'Lancet Respir Med']], '数字医学': [['Nature Biomedical Engineering', 'Nat Biomed Eng']], '综合医学': [['Med', 'Med (N Y)'], ['Communications Medicine', 'Commun Med (Lond)'], ['Nature Reviews Disease Primers', 'Nat Rev Dis Primers']], '综合科学与生命科学': [['The Innovation Life', None]], '儿科学': [['JAMA Pediatrics', 'JAMA Pediatr'], ['The Lancet Child & Adolescent Health', 'Lancet Child Adolesc Health']], '精神医学': [['Nature Mental Health', 'Nat Ment Health'], ['The Lancet Psychiatry', 'Lancet Psychiatry'], ['JAMA Psychiatry', 'JAMA Psychiatry']], '肿瘤学': [['The Lancet Oncology', 'Lancet Oncol'], ['JAMA Oncology', 'JAMA Oncol']]}
JOURNAL_SCOPE_ISSNS = {'One Earth': '2590-3330', 'The Innovation Life': '2959-8761'}
SUPPLEMENTARY_SOURCES = set(['BMJ Open', 'JACC: Advances', 'JACC: Asia', 'European Heart Journal Open', 'JACC: Clinical Electrophysiology', 'Journal of the American Heart Association', 'Heart', 'Journal of Epidemiology and Community Health', 'Social Science & Medicine', 'Environmental Research', 'Environmental Health', 'GeroScience', 'npj Aging', 'Metabolism', 'Brain Health', 'Thorax', 'Clinical Infectious Diseases', 'PLOS Digital Health', 'Journal of Medical Internet Research', 'Genome Biology', 'Metabolomics', 'Journal of Proteome Research', 'Nature Reviews Cardiology', 'Nature Reviews Disease Primers'])
SELECTION_TEXT = [['期刊怎么选', '重点跟踪综合医学主刊、能代表专科研究的旗舰子刊，以及流行病学、公共卫生、环境健康和组学的重要刊源。排序看它们与图集主题的关系、图形表达的多样性，以及现有图集中同类例子的多少。专题补充刊源用于定向查找有特色的图。', 'How journals are selected', 'Priority goes to major general medical journals, leading specialty titles, and relevant sources in epidemiology, public health, environmental health and omics. Relevance, variety of visual approaches and overlap with the current collection guide the search. Additional journals are checked for particular topics.'], ['文章怎么选', '用期刊目录和文章索引找候选，再回到出版社页面、图注和全文核对。优先查看人群队列、多队列比较、试验或自然实验、疾病负担和组学研究。先问文章有没有一个值得借鉴的表达问题，例如如何画随访时间、并列不同人群，或把多层测量接到同一结局。', 'How papers are selected', 'Journal contents and article indexes provide leads. Publisher pages, captions and full text are checked next. The focus is on cohorts, cross-cohort comparisons, trials and natural experiments, burden-of-disease studies and omics. Each paper should offer a visual problem worth learning from, such as showing follow-up or comparing several populations.'], ['图怎么选', '图文摘要看人群、设计和结果能否顺着图读懂。正文组图看各面板有没有清楚的分工，比较尺度、配色和标注能否迁移到别的研究。封面看构图与主题的关系。重复的模板、常规统计图和泛用素材配图通常略过。', 'How figures are selected', 'Graphical abstracts should make the study population, design and findings easy to follow. For article figures, the panels should have clear roles, with scales, colour or annotation worth adapting to another study. Covers should make a clear visual connection to the issue theme. Repeated templates, routine plots and generic stock images are usually passed over.'], ['发布前核对什么', '逐图打开原件，核对放大后文字是否看得清、出处、署名和图件许可，留意第三方素材的单独版权。文章按首次线上发表日期归年，封面按期次归档。符合条件的原图和中英作图说明一起上线。', 'What is checked before publication', 'The original file is opened to check legibility at full size, attribution and the licence for the specific figure, including third-party material. Articles are dated by first online publication and covers by issue. Eligible originals are published with a short note in Chinese and English.']]
NEW_SCOPE_LABELS = {'儿科学': 'Paediatrics', '精神医学': 'Psychiatry', '肿瘤学': 'Oncology'}


def update_selection_interface():
    global document
    registry_section = re.search(r'(<script id="journal-registry"[^>]*>)(.*?)(</script>)', document, re.S)
    registry_data = json.loads(registry_section[2])
    groups_by_title = {group['title']: group for group in registry_data['groups']}
    journals_by_name = {journal['name']: journal for group in registry_data['groups'] for journal in group['journals']}

    for title, journal_specs in JOURNAL_SCOPE_ADDITIONS.items():
        if title not in groups_by_title:
            group = {'title': title, 'journals': []}
            registry_data['groups'].append(group)
            groups_by_title[title] = group
        for journal_name, medline_title in journal_specs:
            if journal_name in journals_by_name:
                continue
            journal = {'name': journal_name, 'pubmed': medline_title}
            if journal_name in JOURNAL_SCOPE_ISSNS:
                journal['issn'] = JOURNAL_SCOPE_ISSNS[journal_name]
            groups_by_title[title]['journals'].append(journal)
            journals_by_name[journal_name] = journal

    for journal_name in SUPPLEMENTARY_SOURCES:
        journals_by_name[journal_name]['collectionTier'] = 'supplementary'

    new_registry = '\n' + json.dumps(registry_data, ensure_ascii=False, indent=2) + '\n'
    document = document[:registry_section.start(2)] + new_registry + document[registry_section.end(2):]

    if 'id="selection-policy"' not in document:
        def lang_span(text, language):
            return f'<span data-editorial-lang="{language}">{text}</span>'

        visible_sections = []
        for lang, title_index, body_index in [('zh', 0, 1), ('en', 2, 3)]:
            sections = ''.join(
                f'<section><h2>{values[title_index]}</h2><p>{values[body_index]}</p></section>'
                for values in SELECTION_TEXT
            )
            visible_sections.append(f'<div class="selection-sections" data-editorial-lang="{lang}">{sections}</div>')
        summary = lang_span('收录标准', 'zh') + lang_span('Selection criteria', 'en')
        methods = (
            '<details class="scope" id="selection-policy">\n'
            f'    <summary><strong>{summary}</strong></summary>\n'
            '    <div class="scope-body">' + ''.join(visible_sections) + '</div>\n'
            '  </details>\n  '
        )
        replace_once('<details class="scope" id="journal-scope">', methods + '<details class="scope" id="journal-scope">')
        editor_css = """
  html[lang="en"] [data-editorial-lang="zh"], html:not([lang="en"]) [data-editorial-lang="en"] {display:none}
  .selection-sections {display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:14px 28px}
  .selection-sections h2 {font-size:1rem; margin:0 0 4px}
  .selection-sections p {line-height:1.65; margin:0}
  #supplementary-scope {margin-top:14px}
  #supplementary-scope > summary {cursor:pointer}
  #supplementary-groups {margin-top:10px}
  @media(max-width:700px) {.selection-sections {grid-template-columns:1fr}}
"""
        replace_once('</style>', editor_css + '</style>')
        old_scope_intro = '<p>按学科浏览期刊。已收录的图片可在本页查看。</p>'
        new_scope_intro = (
            '<p>' + lang_span('按学科浏览重点跟踪期刊。专题补充刊源见下方。', 'zh')
            + lang_span('Browse journals prioritised for monitoring by specialty. Additional sources are listed below.', 'en') + '</p>'
        )
        replace_once(old_scope_intro, new_scope_intro)
        groups_markup = '<div id="scope-groups" class="scope-grid"></div>'
        supplemental = (
            '<details id="supplementary-scope">'
            '<summary>' + lang_span('专题补充刊源', 'zh') + lang_span('Additional sources', 'en')
            + '</summary><div id="supplementary-groups" class="scope-grid"></div></details>'
        )
        replace_once(groups_markup, groups_markup + '\n      ' + supplemental)

        old_start = '    const groups = registry.groups.map(group => {'
        old_heading = "      section.append(el('h2','',group.title),list);"
        old_loop = '      for (const journal of group.journals) {'
        old_render = "    document.querySelector('#scope-groups').replaceChildren(...groups);"
        replace_once(old_start,
                     '''    const groupsFor = tier => registry.groups.flatMap(group => {
      const journals = group.journals.filter(entry => (entry.collectionTier ?? 'priority') === tier);
      if (!journals.length) return [];''')
        title_map = json.dumps(NEW_SCOPE_LABELS, ensure_ascii=False)
        replace_once(old_heading,
                     '''      const heading = el('h2','',group.title);
      const labels = ''' + title_map + ''';
      if (labels[group.title]) {
        const local = el('span','',group.title);
        const translated = el('span','',labels[group.title]);
        local.dataset.editorialLang = 'zh';
        translated.dataset.editorialLang = 'en';
        heading.replaceChildren(local, translated);
      }
      section.append(heading,list);''')
        replace_once(old_loop, '      for (const journal of journals) {')
        replace_once("      return section;\n    });\n" + old_render,
                     '''      return [section];
    });
    document.querySelector('#scope-groups').replaceChildren(...groupsFor('priority'));
    document.querySelector('#supplementary-groups').replaceChildren(...groupsFor('supplementary'));''')


update_selection_interface()



if 'id="source-only-label"' not in document:
    previous_label = '<label><input id="all-sources" type="checkbox">包含仅有出处的条目</label>'
    current_label = (
        '<label id="source-only-label"><input id="all-sources" type="checkbox">'
        '<span data-editorial-lang="zh">同时显示只有原文链接的条目</span>'
        '<span data-editorial-lang="en">Also show entries with a source link only</span></label>'
    )
    replace_once(previous_label, current_label)

def publish_priority_2025(document, root):
    manifest = root / 'data/reviews/2025-priority-figures.json'
    if not manifest.is_file():
        return document

    from publish_2025 import publish
    return publish(document, json.loads(manifest.read_text(encoding='utf-8')), root)

# Render tag lists from recent reviews and pipe-separated tags from earlier entries.
legacy_tag_renderer = "    for (const keyword of keywords.split('|')) tags.append(el('li','',keyword));"
if legacy_tag_renderer in document:
    replace_once(legacy_tag_renderer, "    const entries = Array.isArray(keywords) ? keywords : keywords.split('|');\n    for (const keyword of entries) tags.append(el('li','',keyword));")

# Keep date display, date sorting, and both interface languages on the same data.
def update_publication_sort():
    sort_id = 'publication-sort'
    if f'id="{sort_id}"' in document:
        return

    search_path = root / 'assets' / 'gallery-search.js'
    search_source = search_path.read_text(encoding='utf-8')
    old_date = r"""  function formatDate(item) {
    const [kind, , year, , , , url, , , , extra] = item;
    const reviewed = lookup(reviewedDates, url, extra);
    const published = kind === 'cover' ? extra?.issueDate || reviewed : extra?.published || reviewed;
    const match = /^(\d{4})-(0[1-9]|1[0-2])(?:-\d{2})?$/.exec(published ?? '');
    return match ? match[1] + '年' + Number(match[2]) + '月' : String(year ?? '');
  }"""
    new_date = r"""  function publicationDate(item) {
    const [kind, , year, , , , url, , , , extra] = item;
    const reviewed = lookup(reviewedDates, url, extra);
    const published = kind === 'cover' ? extra?.issueDate || reviewed : extra?.published || reviewed;
    return /^\d{4}-(0[1-9]|1[0-2])(?:-\d{2})?$/.test(published ?? '')
      ? published
      : String(year ?? '');
  }
  function formatDate(item) {
    const [year, month] = publicationDate(item).split('-');
    return month ? year + '年' + Number(month) + '月' : year;
  }"""
    export = '  globalThis.GallerySearch = {describe,matches,setup,formatDate};'
    translations = '  const exact = new Map([\n'
    if any(search_source.count(part) != 1 for part in (old_date, export, translations)):
        raise ValueError('Expected one publication-date or translation definition')
    search_source = search_source.replace(old_date, new_date, 1)
    search_source = search_source.replace(export, export.replace('formatDate', 'formatDate,publicationDate'), 1)
    search_source = search_source.replace(
        translations,
        translations
        + "    ['按发表时间排序', 'Sort by publication date'],\n"
        + "    ['发表时间 · 从新到旧', 'Publication date · Newest first'],\n"
        + "    ['发表时间 · 从旧到新', 'Publication date · Oldest first'],\n",
        1,
    )

    reset_button = '      <button class="plain" id="reset" type="button">清除筛选</button>'
    replace_once(
        reset_button,
        f'''      <select id="{sort_id}" aria-label="按发表时间排序" aria-controls="gallery">
        <option value="newest">发表时间 · 从新到旧</option>
        <option value="oldest">发表时间 · 从旧到新</option>
      </select>
''' + reset_button,
    )
    journal_control = "  const journal = document.querySelector('#journal');"
    replace_once(journal_control, journal_control + f"\n  const sort = document.querySelector('#{sort_id}');")
    setup = "  const matchesFigure = GallerySearch.setup(items, document.querySelector('#reset'), render);"
    replace_once(setup, setup + "\n  const publicationDates = new Map(items.map(item => [item, GallerySearch.publicationDate(item)]));")
    results_end = '      && (!journal.value || journal.value === item[1]) && matchesFigure(item, search.value));'
    replace_once(results_end, results_end + """
    const direction = sort.value === 'oldest' ? 1 : -1;
    results.sort((a,b) => direction * publicationDates.get(a).localeCompare(publicationDates.get(b)));""")
    on_journal_change = "  journal.addEventListener('change',render);"
    replace_once(on_journal_change, on_journal_change + "\n  sort.addEventListener('change',render);")

    # Row order keeps the next date next to the previous one on wide screens.
    replace_once(
        '  #gallery {column-width:480px; column-gap:20px}',
        '  #gallery {display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,480px),1fr)); gap:20px; align-items:start}',
    )
    replace_once('column-count:1; column-width:auto; max-width:1180px',
                 'grid-template-columns:minmax(0,1fr); max-width:1180px')
    replace_once('width:100%; break-inside:avoid; overflow:hidden; margin:0 0 20px;',
                 'width:100%; min-width:0; overflow:hidden; margin:0;')
    replace_once(
        'src="assets/gallery-search.js"',
        'src="assets/gallery-search.js?v=publication-sort"',
    )
    search_path.write_text(search_source, encoding='utf-8')


update_publication_sort()



document = improve_previews(document, root)
document = publish_priority_2025(document, root)
page.write_text(document, encoding='utf-8')
