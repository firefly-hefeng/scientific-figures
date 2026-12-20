"""Project-local planning and cross-round checks for batch_review.py."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile
from uuid import uuid4

import pymupdf as pdf
from mark_profile import different, profile
from palettes import SOURCES, _unique_keys, paper_mix

# These are starting points, not a quota. Repeated intervals can be essential.
TASKS = {
    'amount': ('bar', 'distribution'), 'composition': ('stack', 'matrix'),
    'transition': ('flow', 'matrix'), 'distribution': ('distribution', 'scatter'),
    'interval': ('interval',), 'paired': ('paired', 'scatter'),
    'profile': ('matrix', 'bar'), 'trend': ('line', 'matrix'),
    'association': ('scatter', 'matrix'), 'overlap': ('upset', 'venn'),
    'change': ('waterfall', 'bar', 'paired'), 'other': ('other',)
}
FAMILIES = set().union(*TASKS.values())
WINDOW = 6
DEFAULT = Path('lab-notebook/figure-series.json')


def _load(path):
    return json.loads(Path(path).read_text('utf-8-sig'), object_pairs_hook=_unique_keys)


def _json(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n'


def _digest(obj):
    return sha256(_json(obj).encode('utf8')).hexdigest()


def _text(value):
    return isinstance(value, str) and bool(value.strip()) and len(value) <= 500


def validate_color(choice):
    required = {'reference', 'reason', 'colors'}
    if (not isinstance(choice, dict) or not required <= choice.keys() <= required | {'change', 'export_names'}
            or not all(_text(choice[k]) for k in choice.keys()-{'colors','export_names'})):
        raise ValueError('color needs reference, reason, colors and optionally a reason for change')
    colors = choice['colors']
    if not isinstance(colors, dict) or not colors:
        raise ValueError('Supply source inks keyed by scientific role')
    aliases = choice.get('export_names', {})
    if (not isinstance(aliases, dict) or not aliases.keys() <= colors.keys()
            or any(not _text(k) or not k.isprintable() or k != k.strip() for k in aliases.values())
            or len({aliases.get(k,k) for k in colors}) != len(colors)):
        raise ValueError('Use distinct export_names, keyed by planned scientific roles')
    for name, ink in colors.items():
        if (not _text(name) or name != name.strip() or not name.isprintable() or
                not isinstance(ink, str) or ink.upper() not in SOURCES):
            raise ValueError('Use exact role names and original built-in HEX values')


def color_history(records):
    # Group identity persists beyond the six-figure window used for chart diversity.
    known = {}
    for entry in records:
        if 'color' in entry:
            validate_color(entry['color'])
            for role, value in entry['color']['colors'].items():
                known[role] = value.upper()
    return known


def color_review(design, *, exported=None):
    """Source cards are context. Repeating a card is never a diversity warning."""
    choice = design.get('color') or {}
    colors = choice.get('colors', {})
    aliases = choice.get('export_names', {})
    cards = {}
    for label, ink in colors.items():
        cards.setdefault(SOURCES[ink.upper()], []).append(label)
    matched = [name for name in colors if exported and aliases.get(name,name) in exported]
    manual = [name for name in colors if name not in matched]
    return dict(source_cards=cards, matched_names=matched, manual_names=manual)


def check_color(records, design, actual=None, *, exported=None):
    previous = color_history(records)
    choice = design.get('color')
    if not choice:
        # Older plans and illustrations without colour must remain inspectable.
        if actual is not None and actual:
            return ['Declare color.reference, color.reason and color.colors before registering a colour figure']
        return []
    planned = {label: ink.upper() for label,ink in choice['colors'].items()}
    errors = []
    for label, ink in planned.items():
        local = choice.get('export_names', {}).get(label,label)
        if exported and local in exported and exported[local] != ink:
            errors.append(f'Exported colour for {label} disagrees with design: {exported[local]} vs {ink}')
        if label in previous and previous[label] != ink and not choice.get('change'):
            errors.append(f'Colour changed for {label}: {previous[label]} -> {ink}. Reuse it or explain color.change')
    if actual is not None:
        sources = set(planned.values())
        key = ','.join(sorted(sources))
        permitted = {paper_mix(key,c,p) for c in sources | {'#000000'} for p in (25,40,60,80)}
        unexpected = set(actual) - sources - permitted
        if unexpected:
            errors.append('Unplanned SVG inks: ' + ', '.join(sorted(unexpected)))
        if not any(c in actual or any(paper_mix(key,c,p) in actual for p in (25,40,60,80)) for c in sources):
            errors.append('None of the planned source inks or their paper tints appear in the SVG')
    return errors


def validate(design):
    required = {'id', 'question', 'task', 'unit', 'readout', 'family', 'alternative'}
    if not isinstance(design, dict) or not required <= set(design) <= required | {'panels', 'important', 'color'}:
        raise ValueError('Design needs ' + ', '.join(sorted(required)) + ', optional panels, important and color')
    if not all(_text(design[k]) for k in required) or not re.fullmatch(r'[\w.-]{1,64}', design['id']):
        raise ValueError('Use a stable ID and nonempty text fields (up to 500 characters)')
    if 'color' in design:
        validate_color(design['color'])
    if type(design.get('important', False)) is not bool or not isinstance(design.get('panels', []), list):
        raise ValueError('important must be boolean and panels must be an array')
    for panel in design.get('panels', []):
        if (not isinstance(panel, dict) or set(panel) != {'task', 'family', 'question'}
                or not all(_text(v) for v in panel.values())):
            raise ValueError('Each panel needs task, family and question')
    for item in [design, *design.get('panels', [])]:
        if item['task'] not in TASKS or item['family'] not in FAMILIES:
            raise ValueError(f'Choose task from {list(TASKS)} and family from {sorted(FAMILIES)}')
    if design['alternative'] not in FAMILIES or design['alternative'] == design['family']:
        raise ValueError('Propose a distinct alternative family before drawing')


@contextmanager
def journal(path, *, create=False):
    """Serialize read/compare/replace. Never overwrite a malformed or busy notebook."""
    path = Path(path)
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_name(path.name + '.lock')
    if path.is_symlink():
        raise ValueError('Use a regular project-local journal file')
    try:
        lock.touch(exist_ok=False)
    except FileExistsError:
        raise ValueError(f'Series in use, retry after the other review finishes: {lock}') from None
    try:
        fresh = create and not path.exists()
        data = dict(version=1, project=uuid4().hex, records=[]) if fresh else _load(path)
        if (not isinstance(data, dict) or data.get('version') != 1 or not _text(data.get('project'))
                or not isinstance(data.get('records'), list) or
                not all(isinstance(r, dict) and _text(r.get('id')) and _text(r.get('digest')) and
                        isinstance(r.get('families'), list) and all(_text(x) for x in r['families'])
                        for r in data['records'])):
            raise ValueError('Invalid series journal, restore it before continuing')
        before = _json(data)
        yield data
        if fresh or before != _json(data):
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
                tmp = Path(f.name)
                f.write(_json(data).encode('utf8'))
            try:
                os.replace(tmp, path)
            finally:
                tmp.unlink(missing_ok=True)
    finally:
        lock.unlink()


def families(design, evidence=None):
    kinds = set()
    if design:
        kinds.update(p['family'] for p in [design, *design.get('panels', [])])
    if evidence:
        # A matrix can include an aligned range panel. A raincloud can show
        # quartiles. Neither automatically constitutes another forest plot.
        kind = evidence['family']
        if kind == 'other':
            kind = evidence.get('template_family', kind)
        kinds.add(kind)
        if evidence['horizontal_intervals'] >= 3 and kind in ('other', 'scatter', 'line'):
            kinds.add('interval')
    return sorted(kinds - {'other'})


def prior(directory, exclude=()):
    """Read only adjacent pairs. Never recurse into unrelated projects or ingest raw data."""
    directory = Path(directory)
    if not directory.is_dir():
        raise ValueError('Expected a directory with previous final SVG/PDF pairs')
    exclude = {Path(p).resolve() for p in exclude}
    files = [p for p in directory.glob('*.svg') if p.is_file() and not p.is_symlink()
             and not re.search(r'[-_](?:panel|draft|proof|alternative|tmp)\d*$', p.stem, re.I)
             and p.resolve() not in exclude and p.with_suffix('.pdf').is_file()
             and not p.with_suffix('.pdf').is_symlink()]
    records, skipped = [], []
    for svg in sorted(files, key=lambda p: (p.stat().st_mtime_ns, p.name))[-WINDOW:]:
        try:
            evidence = profile(svg.with_suffix('.pdf'))
            records.append(dict(id=svg.stem, digest=sha256(svg.read_bytes()).hexdigest(),
                                imported=True, families=families(None, evidence)))
        except (OSError, ValueError, pdf.FileDataError) as exc:
            skipped.append(dict(id=svg.stem, error=str(exc)))
    return records, skipped


def recent(records, uid, digest=None):
    seen, hashes, result = {uid}, set(), []
    if digest:
        hashes.add(digest)
    for r in reversed(records):
        if r['id'] in seen or r['digest'] in hashes:
            continue
        seen.add(r['id'])
        hashes.add(r['digest'])
        result.append(r)
        if len(result) == WINDOW:
            break
    return result[::-1]


def assess(design, history, evidence=None):
    signals = []
    if design:
        if design.get('important'):
            signals.append('important-main-figure')
        panels = design.get('panels', [])
        for item in [design, *panels]:
            if item['task'] != 'other' and item['family'] not in TASKS[item['task']]:
                signals.append('check-task-fit:' + item['task'] + '/' + item['family'])
        for kind in {p['family'] for p in panels} - {'other'}:
            if len({p['task'] for p in panels if p['family'] == kind}) > 1:
                signals.append('different-panel-tasks:' + kind)
    for kind in families(design, evidence):
        matches = [r for r in history if kind in r['families']]
        if len(matches) >= 2:
            signals.append('recurring:' + kind)
        elif matches and design and matches[-1].get('task') not in (None, design['task']):
            signals.append('changed-task:' + kind)
    if evidence and design and 'interval' in families(None, evidence):
        if 'interval' not in families(design) and design['task'] not in ('interval', 'paired'):
            signals.append('unexpected-intervals')
    return sorted(set(signals))


def prepare(source, out, series=None, prior_dir=None):
    design = _load(source)
    validate(design)
    # Only use the conventional finals directory when starting the local default
    # journal. A separate manuscript with --series must never inherit its neighbours.
    if prior_dir is None and series is None and not DEFAULT.exists() and Path('figures').is_dir():
        prior_dir = Path('figures')
    previous, skipped = prior(prior_dir) if prior_dir else ([], [])
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise ValueError('choose a fresh output directory')
    with journal(series or DEFAULT, create=True) as book:
        ids = {r['id'] for r in book['records']}
        hashes = {r['digest'] for r in book['records']}
        # Import once, as older context. A second --prior must not reorder current work.
        book['records'][:0] = [r for r in previous if r['id'] not in ids and r['digest'] not in hashes]
        history = recent(book['records'], design['id'])
        baseline = next((r['digest'] for r in book['records'] if r['id'] == design['id']), None)
        result = dict(project=book['project'], design=design, baseline=baseline, skipped=skipped,
                      recent=history, suggestions=TASKS[design['task']], signals=assess(design, history))
        result['color_history'] = color_history(book['records'])
        result['color_issues'] = check_color(book['records'], design)
        result['source_cards'] = color_review(design)['source_cards']
        result['signature'] = _digest(result)
        out.mkdir(exist_ok=True, parents=True)
        with (out/'plan.json').open('x', encoding='utf8') as f:
            f.write(_json(result))
    return result


def read_plan(path):
    result = _load(path)
    if not isinstance(result, dict):
        raise ValueError('Expected a plan.json object')
    signature = result.pop('signature', None)
    if signature != _digest(result):
        raise ValueError('Use the saved plan.json. Re-run --plan if the design changed')
    validate(result['design'])
    return result


def provenance(record, pdf_path):
    """Use only export records bound to both actual masters, never trust a matching filename."""
    if pdf_path.parent.name != 'figures':
        return None
    book = pdf_path.parent.parent/'lab-notebook'
    name = pdf_path.stem
    for suffix in ('bars', 'composition', 'matrix', 'review', 'counts', 'members', 'ledger', 'r'):
        file = book/f'{name}-{suffix}.json'
        if suffix == 'r':
            file = book.parent/'code/options.json'
        if not file.is_file():
            continue
        try:
            details = _load(file)
            if not isinstance(details, dict):
                continue
            key = {'counts':'input_sha256', 'members':'sha256'}.get(suffix, 'source_sha256')
            digest = details.get(key)
            if not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest):
                continue
            if suffix in ('matrix', 'counts', 'members', 'r'):
                stamps = _load(book/f'{name}-layout.json')
            elif suffix == 'review':
                stamps = details.get('layout', {})
            else:
                raw = details.get('figures', details.get('figure_sha256', {}))
                stamps = {ext.strip('.') + '_sha256': val for ext, val in raw.items()}
            if (stamps.get('svg_sha256') != record['svg_sha256'] or
                    stamps.get('pdf_sha256') != record['print']['pdf_sha256']):
                continue
            kinds = dict(bars='bar', review='distribution', counts='venn', members='upset', ledger='waterfall',
                         composition='flow' if details.get('mode') == 'flow' else 'stack',
                         matrix='bar' if details.get('view') == 'bars' else 'matrix')
            if suffix == 'r':
                kinds['r'] = dict(heatmap='matrix',upset='upset',ridge='distribution',
                                  swarm='distribution',alluvial='flow').get(details.get('kind'))
            kind = kinds[suffix]
            if not kind or not isinstance(details.get('unit'), (str, type(None))):
                continue
            result = dict(source_sha256=digest, unit=details.get('unit'), family=kind)
            key = details if suffix == 'r' else details.get('color_key')
            table = key.get('colors') if isinstance(key, dict) else None
            if isinstance(table, dict) and table and all(isinstance(c, str) and c.upper() in SOURCES
                                                         for c in table.values()):
                result['colors'] = {label: c.upper() for label, c in table.items()}
            return result
        except (OSError, ValueError, AttributeError):
            continue
    return None


def inspect(record, pdf_path):
    evidence = profile(pdf_path)
    source = provenance(record, pdf_path)
    if source:
        record['provenance'] = source
        evidence['template_family'] = source['family']
    # Explicit mark IDs are a second channel for dense custom graphics.
    if record['interval_sets'] >= 3 and not evidence['bars']:
        evidence['horizontal_intervals'] = max(record['interval_sets'], evidence['horizontal_intervals'])
        if evidence['family'] == 'other':
            evidence['family'] = 'interval'
    return evidence


def standalone(record, path):
    """Legacy callers get neighbouring context, without creating or updating a project file."""
    history, skipped = prior(path.parent, [path])
    previous = recent(history, path.stem, record['svg_sha256'])
    signals = assess(None, previous, record.get('geometry'))
    return dict(status='untracked', recent=previous, signals=signals, skipped=skipped)


def decide(book, plan, record, alternative, *, reason=None, keep=None, select='primary'):
    """Recheck against the latest journal, even when two figures were planned in parallel."""
    if book['project'] != plan['project']:
        raise ValueError('Plan belongs to a different project journal')
    design = plan['design'].copy()
    if select == 'alternative':
        design['family'], design['alternative'] = design['alternative'], design['family']
    uid = design['id']
    previous = recent(book['records'], uid)
    evidence = record['geometry']
    signals = assess(design, previous, evidence)
    if record.get('palette'):
        same = [r['id'] for r in previous if r.get('palette') == record['palette']]
    else:
        same = []
    actual = record.get('inks', []) if 'color_history' in plan or 'color' in design else []
    errors = check_color(book['records'], design, actual,
                         exported=record.get('provenance', {}).get('colors'))
    current = next((r['digest'] for r in book['records'] if r['id'] == uid), None)
    if current not in (plan.get('baseline'), record['svg_sha256']):
        errors.append('A newer revision exists for this ID. Re-plan against the current figure')
    if any(r['id'] != uid and r['digest'] == record['svg_sha256'] for r in book['records']):
        errors.append('This SVG already belongs to another ID. Keep its original ID')
    source_check = None
    if alternative:
        if keep:
            raise ValueError('Use either a rendered alternative or a justified exception')
        if (record['svg_sha256'] == alternative['svg_sha256']
                or not different(evidence, alternative['geometry'])):
            errors.append('No distinct data structure detected. Reconsider the alternative, not just styling')
        widths = [r['print']['print_width_mm'] for r in (record, alternative)]
        if abs(widths[0]-widths[1]) > .15:
            errors.append('Compare both versions at the same final width with --print-width-mm')
        a, b = record.get('provenance'), alternative.get('provenance')
        source_check = 'manual'
        if a and b:
            if a['source_sha256'] != b['source_sha256'] or a['unit'] != b['unit']:
                errors.append('The paired export records disagree on source data or unit')
                source_check = 'mismatch'
            else:
                source_check = 'matching-source-and-unit'
    elif select != 'primary':
        raise ValueError('Selecting the alternative requires the other rendered candidate')
    elif keep:
        if keep == 'interval' and (design['task'] != 'interval' or design['family'] != 'interval'
                                  or any(p['task'] != 'interval' for p in design.get('panels', []))):
            errors.append('An interval exception requires an interval question')
        if keep == 'comparable' and ('unexpected-intervals' in signals or
                not any(r.get('task') == design['task'] and r.get('unit') == design['unit']
                        and design['family'] in r['families'] for r in previous)):
            errors.append('Comparability requires a prior matching task, unit and family')
    elif signals:
        errors.append('Render a structural alternative or justify a scientifically necessary repetition')
    if (alternative or keep or reason is not None) and not _text(reason):
        errors.append('Supply --reason describing the actual comparison or reason for reuse')
    result = dict(status='blocked' if errors else 'ready', id=uid, recent=previous, signals=signals,
                  same_palette=same, design=design, keep=keep, reason=reason,
                  color_review=color_review(design,exported=record.get('provenance', {}).get('colors')),
                  skipped=plan['skipped'], errors=errors)
    if alternative:
        result['alternative'] = alternative
        result['source_check'] = source_check
    return result


def register(book, decision, record):
    design = decision['design']
    saved = dict(id=design['id'], digest=record['svg_sha256'], task=design['task'],
                 families=families(design, record['geometry']), palette=record['palette'],
                 question=design['question'], unit=design['unit'], readout=design['readout'],
                 pdf_sha256=record['print']['pdf_sha256'], keep=decision['keep'], reason=decision['reason'])
    if 'color' in design:
        saved['color'] = design['color']
        saved['actual_inks'] = record['inks']
    if 'alternative' in decision:
        saved['other_digest'] = decision['alternative']['svg_sha256']
    # A revision replaces its logical figure. Replaying an unchanged figure preserves recency.
    before = book['records']
    if saved in before:
        decision['status'] = 'unchanged'
        return
    book['records'] = [r for r in before if r['id'] != saved['id']]
    book['records'].append(saved)
    decision['status'] = 'recorded'
