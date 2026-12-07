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
# Update selection criteria, cover references, and the default home-page order.
def update_editorial_presentation():
    global document
    if 'id="cover-sources"' in document:
        return

    from html import escape
    from preview_gallery import IMAGE_HOSTS, archive_image
    from scan_gallery import json_section, set_section

    rules = json.loads(r'''[["期刊与题材","优先查 NEJM、The Lancet、JAMA、The BMJ，及 EHJ、JACC、CNS 主刊和医学旗舰子刊。定向查流行病学、公共卫生、环境健康和组学刊源。人群比较、临床问题、生命历程和多组学整合优先。按期卷、图注和出版社原图确认条目类型。","Journals and topics","Start with NEJM, The Lancet, JAMA, The BMJ, EHJ, JACC, Cell, Nature, Science, and their leading medical titles. Search epidemiology, public health, environmental health, and omics journals for specific topics. Priority goes to population comparisons, clinical questions, life-course studies, and multi-omics integration. Verify the issue, caption, and publisher image."],["图文摘要","以原刊标注的 Graphical Abstract、Central Illustration 或 Visual Abstract 为准。原创研究优先选能在一页读出人群、比较和主要结果的图。综述优先选能把多类证据组织成清晰路径的图。同一篇有多个版本时，优先展示信息完整、放大清楚的正式版本。","Graphical abstracts","Use the journal’s designation of graphical abstract, central illustration, or visual abstract. For original studies, favour a one-page account of the population, comparison, and key result. For reviews, look for a clear path through different types of evidence. When several versions exist, choose the legible, complete version of record."],["正文组图","要能说出一个可照着用的画法。例如用一条时间轴对齐暴露窗与随访、用同一比例尺比较不同队列、用同一配色连接暴露和多个结局。各面板应有明确分工。重复同一种曲线或森林图的常规组图通常略过。","Article figures","Each selection should demonstrate a reusable technique, such as aligning exposure and follow-up on a timeline, using a shared scale across cohorts, or using consistent colours to connect exposures with outcomes. Each panel should serve a clear role. Routine grids of similar curves or forest plots are usually passed over."],["期刊封面","从正式期次和封面说明中核对。优先选用科学插画、摄影或视觉隐喻讲清期次主题的封面，常规配图和重复构图略过。同刊同一画法留一例，首批每刊最多展示三例。保留可核实的原刊出处，并明确标识所展示的是整封还是封面原作。","Journal covers","Verify the final issue and its cover note. Favour scientific illustration, photography, or metaphor that conveys the issue’s theme. Pass over generic imagery and repeated compositions. Keep one example per visual approach and up to three per journal in the initial display. Link to the original issue and label the displayed image as either the full cover or the artwork used on it."],["清晰度与许可","新收录图片通常要求短边至少 650 像素。横向正文组图可用至少 2,000 × 500 像素的原图，放大后须能读清最小的轴标和图例。站内展示需核实图件本身的许可和署名，含第三方素材的例子逐件核对。封面授权未核实的精选可从原刊链接查看。","Legibility and reuse","New images generally need a short edge of at least 650 pixels. Wide article figures may use originals of at least 2,000 × 500 pixels if the smallest labels and legends are legible at full size. Verify reuse rights and credit for each image, including third-party material. Selected covers with unverified reuse rights are available through the publisher link."],["整理与更新","文章按首次上线时间归档，封面按期次日期。按 DOI 和图号查重。首页精选按刊源和作图方式搭配，日期排序可在下拉菜单中切换。每张精选配一句说明，点出最值得借鉴的构图、配色、比较或标注。","Dates and home-page selection","Use first online publication dates for articles and issue dates for covers. Check for duplicates by DOI and figure number. Home-page picks combine journals and visual approaches, with date sorting available in the menu. Each selected item describes a specific choice of composition, colour, comparison, or annotation."]]''')
    references = json.loads(r'''[["Nature Aging","2026.11","共同建造一座雕像","把社会条件的累积影响变成多人共同建造雕像的场景。","Building a statue together","A shared sculpture gives social determinants a concrete visual metaphor.","https://www.nature.com/nataging/volumes/6/issues/11"],["Nature Medicine","2025.12","用年轮画生命历程","用年轮的同心结构表现时间累积，再用径向线索引出生物年龄。","Life course in tree rings","Concentric rings convey accumulated time, with radial marks leading into the idea of biological age.","https://www.nature.com/nm/volumes/31/issues/12"],["Cell Reports Medicine","2025.10","极端长寿的双重特征","围绕一位超级百岁老人并置衰老与年轻特征，突出这项研究的核心张力。","Two sides of extreme longevity","The cover centres a supercentenarian and juxtaposes features of advanced age and youth.","https://www.linkedin.com/posts/cell-reports-medicine_october-21-2025-volume-6-issue-10-activity-7386456980804014080-5Etj"],["Nature Medicine","2025.09","让机器人为人画像","以画像这一熟悉场景表达模型如何估计生物年龄。","A robot paints a portrait","The familiar act of painting a portrait conveys how a model estimates biological age.","https://www.nature.com/nm/volumes/31/issues/9"],["The Innovation Medicine","2025 · 3(3)","从统计迷宫走到临床需求","以迷宫与明亮开阔的场景对照，借空间变化表达研究方向的转变。","From a data maze to clinical needs","A maze and an open, sunlit landscape offer a visual contrast between two research priorities.","https://www.the-innovation.org/the-innovation-medicine/cover/2025/3"],["Nature","2024.08","把空间组学变成轨道意象","在深色背景上用环形结构聚焦主题，呼应太空健康研究的观测尺度。","Space omics through an orbital motif","An orbital form on a dark ground gives space health research a concentrated focal point.","https://www.nature.com/nature/volumes/632/issues/8027"],["Science","2024.07","用城市天际线表现空气污染","低能见度与突出的建筑轮廓让读者先看到暴露场景，再进入专题。","Air pollution through a city skyline","Haze and a prominent building silhouette establish the exposure setting before the issue is opened.","https://www.sciencemagazinedigital.org/sciencemagazine/26_july_2024/MobilePagedReplica.action"],["Cell","2020.11","用一张轨道夜景引出航天医学","以地面灯光和前景空间站建立尺度。期刊裁版与 NASA 原始照片可以对照。","An orbital night photograph introduces spaceflight medicine","City lights and spacecraft give the scene scale. Compare the issue’s portrait crop with the NASA original.","https://www.cell.com/cell/issue?pii=S0092-8674%2819%29X0025-2"]]''')
    featured_figures = json.loads(r'''["10.1093/eurheartj/ehaf937","10.1093/eurheartj/ehaf947","10.1038/s41591-024-03483-9","10.1093/eurheartj/ehag066","10.1016/s0140-6736(25)01917-8","10.1093/eurheartj/ehag654","10.1016/j.cell.2024.12.002","10.1093/eurheartj/ehag487","10.1016/j.jacc.2025.07.058","https://www.bmj.com/content/368/bmj.m160#F2","10.1056/nejmsa2414435"]''')
    featured_eid_covers = json.loads(r'''["https://wwwnc.cdc.gov/eid/article/31/5/ac-3105_article","https://wwwnc.cdc.gov/eid/article/30/14/ac-3014_article","https://wwwnc.cdc.gov/eid/article/29/2/ac-2902_article"]''')
    cell_photo = json.loads(r'''["cover","Cell",2020,"航天医学专题的封面原作","期刊封面|航天医学|摄影|组学","Scott Kelly 的轨道夜景通过地面灯光和近处飞行器建立尺度。这里展示 NASA 原始照片，完整排版可从原刊查看。","https://www.cell.com/cell/issue?pii=S0092-8674%2819%29X0025-2","https://eol.jsc.nasa.gov/DatabaseImages/ESC/large/ISS044/ISS044-E-22682.JPG","Scott Kelly · Image courtesy of the Earth Science and Remote Sensing Unit, NASA Johnson Space Center · ISS044-E-22682 · 封面原作","pd",{"issueDate":"2020-11-25","width":4928,"height":3280,"titleEn":"Original photograph used for the spaceflight medicine cover","noteEn":"City lights and spacecraft establish scale in Scott Kelly’s orbital photograph. This is the original NASA photograph. The issue page shows the final cover layout.","rightsSource":"https://eol.jsc.nasa.gov/faq/","artworkSource":"https://eol.jsc.nasa.gov/SearchPhotos/photo.pl?mission=ISS044&roll=E&frame=22682"}]''')

    def lang(text, code):
        return f'<span data-editorial-lang="{code}">{escape(text)}</span>'

    def selection_sections(code, heading_index, body_index):
        sections = ''.join(
            f'<section><h2>{escape(rule[heading_index])}</h2><p>{escape(rule[body_index])}</p></section>'
            for rule in rules
        )
        return f'<div class="selection-sections" data-editorial-lang="{code}">{sections}</div>'

    policy = re.search(r'<details class="scope" id="selection-policy">.*?</details>', document, re.S)
    if policy is None:
        raise ValueError('Selection criteria panel missing')
    replace_once(
        policy[0],
        '<details class="scope" id="selection-policy">\n'
        '    <summary><strong>' + lang('收录标准', 'zh') + lang('Selection criteria', 'en') + '</strong></summary>\n'
        '    <div class="scope-body">' + selection_sections('zh', 0, 1) + selection_sections('en', 2, 3)
        + '</div>\n  </details>',
    )

    cover_links = []
    for journal, date, title, note, title_en, note_en, url in references:
        cover_links.append(
            '<li><span class="cover-issue">' + escape(journal + ' · ' + date) + '</span>'
            f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">'
            + lang(title, 'zh') + lang(title_en, 'en') + '</a>'
            + '<p>' + lang(note, 'zh') + lang(note_en, 'en') + '</p></li>'
        )
    cover_summary = lang('原刊封面精选 · Cell、Nature、Science 等', 'zh') + lang(
        'Selected covers from Cell, Nature, Science, and others', 'en'
    )
    cover_intro = lang('打开出版社的期次或封面介绍，查看完整封面。', 'zh') + lang(
        'Open the publisher’s issue page or cover feature to see the full cover.', 'en'
    )
    status = '  <p id="status" role="status"></p>'
    replace_once(
        status,
        '  <details class="scope" id="cover-sources" hidden>\n'
        '    <summary><strong>' + cover_summary + '</strong></summary>\n'
        '    <div class="scope-body"><p>' + cover_intro + '</p><ul class="cover-links">' + ''.join(cover_links)
        + '</ul></div>\n  </details>\n' + status,
    )
    replace_once('</style>', """
  #cover-sources[hidden] {display:none}
  .cover-links {display:grid; grid-template-columns:repeat(auto-fit,minmax(min(100%,280px),1fr)); gap:14px 22px; list-style:none; padding:0}
  .cover-links li {min-width:0}
  .cover-links a {display:block; font-weight:650}
  .cover-links p {margin:3px 0 0; color:var(--muted)}
  .cover-issue {display:block; color:var(--muted); font-size:.85rem}
</style>""")

    catalogue = json_section(document, 'catalog')
    if not any(row[0] == 'cover' and row[6] == cell_photo[6] for row in catalogue):
        IMAGE_HOSTS.add('eol.jsc.nasa.gov')
        archived = archive_image(cell_photo, root)
        if archived is cell_photo or (archived[10]['width'], archived[10]['height']) != (4928, 3280):
            raise ValueError('The verified NASA cover photograph could not be archived')
        document = set_section(document, 'catalog', catalogue + [archived])

    old_items = "  const items = JSON.parse(document.querySelector('#catalog').textContent);"
    replace_once(
        old_items,
        "  const featuredEidCovers = new Set(" + json.dumps(featured_eid_covers, ensure_ascii=False) + ");\n"
        "  const items = JSON.parse(document.querySelector('#catalog').textContent).filter(item =>\n"
        "    item[0] !== 'cover' || (item[7] && (item[1] !== 'Emerging Infectious Diseases' || featuredEidCovers.has(item[6]))));",
    )
    replace_once(
        '<select id="publication-sort" aria-label="按发表时间排序" aria-controls="gallery">',
        '<select id="publication-sort" aria-label="排序图集" aria-controls="gallery">\n'
        '        <option value="featured">精选优先</option>',
    )
    date_index = "  const publicationDates = new Map(items.map(item => [item, GallerySearch.publicationDate(item)]));"
    replace_once(
        date_index,
        date_index + "\n  const featuredRanks = new Map("
        + json.dumps(featured_figures, ensure_ascii=False) + ".map((key, index) => [key, index]));\n"
        "  const featuredRank = item => featuredRanks.get(item[10]?.doi ?? item[6]) ?? featuredRanks.size;",
    )
    replace_once(
        "    results.sort((a,b) => direction * publicationDates.get(a).localeCompare(publicationDates.get(b)));",
        """    results.sort((a,b) => {
      const priority = sort.value === 'featured' ? featuredRank(a) - featuredRank(b) : 0;
      return priority || direction * publicationDates.get(a).localeCompare(publicationDates.get(b));
    });
    document.querySelector('#cover-sources').hidden = category !== 'cover';""",
    )
    replace_once(
        'src="assets/gallery-search.js?v=publication-sort"',
        'src="assets/gallery-search.js?v=editorial-picks"',
    )
    search_path = root / 'assets' / 'gallery-search.js'
    search = search_path.read_text(encoding='utf-8')
    date_sort_label = "    ['按发表时间排序', 'Sort by publication date'],"
    if search.count(date_sort_label) != 1:
        raise ValueError('Publication sorting translation missing')
    search_path.write_text(search.replace(
        date_sort_label,
        "    ['排序图集', 'Sort the gallery'],\n    ['精选优先', 'Featured first'],",
        1,
    ), encoding='utf-8')


update_editorial_presentation()


# Keep the published Chinese name and the language switch in sync.
old_name = '医学期刊图集'
new_name = '医学期刊画廊'
for tag in ('title', 'h1'):
    document = document.replace(f'<{tag}>{old_name}</{tag}>', f'<{tag}>{new_name}</{tag}>', 1)
for old, new in (
    ('<p class="usage-note">本图集整理', '<p class="usage-note">本画廊整理'),
    ('aria-label="搜索图集"', 'aria-label="搜索画廊"'),
    ('aria-label="排序图集"', 'aria-label="排序画廊"'),
    ('src="assets/gallery-search.js?v=editorial-picks"', 'src="assets/gallery-search.js?v=gallery-name"'),
):
    document = document.replace(old, new, 1)

search_path = root / 'assets' / 'gallery-search.js'
search_source = search_path.read_text(encoding='utf-8')
renamed_search = search_source
for old, new in (
    (old_name, new_name),
    ('本图集整理', '本画廊整理'),
    ('搜索图集', '搜索画廊'),
    ('排序图集', '排序画廊'),
):
    renamed_search = renamed_search.replace(f"['{old}", f"['{new}", 1)
if renamed_search != search_source:
    search_path.write_text(renamed_search, encoding='utf-8')

page.write_text(document, encoding='utf-8')
