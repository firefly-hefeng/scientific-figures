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
from palettes import SOURCES, _unique_keys, palettes, paper_mix

# These are starting points, not a quota. Repeated intervals can be essential.
TASKS = {
    'amount': ('bar', 'distribution'), 'composition': ('stack', 'matrix'),
    'transition': ('flow', 'matrix'), 'distribution': ('distribution', 'ecdf', 'density', 'scatter'),
    'threshold': ('ecdf', 'distribution', 'scatter'),
    'interval': ('interval',), 'paired': ('paired', 'scatter', 'distribution'),
    'profile': ('matrix', 'bar'), 'trend': ('line', 'matrix', 'paired'),
    'association': ('scatter', 'matrix', 'density'), 'overlap': ('upset', 'venn'),
    'survival': ('survival', 'line'), 'spatial': ('spatial', 'scatter', 'matrix'),
    'agreement': ('agreement', 'scatter', 'paired'),
    'diagnostic': ('roc', 'calibration', 'matrix', 'line'),
    'change': ('waterfall', 'bar', 'paired', 'distribution', 'ecdf'), 'other': ('other',)
}
COMPARISON = {
    'amount': 'Distinguish totals from independent replicates. With raw values compare spread plus a summary, not just ranked means.',
    'composition': 'Compare whole-to-part profiles against a matrix with denominators. Marginal totals alone do not establish transitions.',
    'transition': 'Check the same IDs at both stages. Compare ribbons with an origin-by-destination matrix and totals. Show missing visits.',
    'distribution': 'Compare individual observations and quantiles with empirical cumulative probabilities. Show independent units and ties.',
    'threshold': 'Align the raw observations and empirical attainment curve in the same units. Count exact ties with the stated rule. Mark the numerator and eligible denominator. A single aggregate count cannot reconstruct the curve.',
    'interval': 'Align effects, bounds and denominators on a shared null. Preserve uncertainty even if this requires the same geometry.',
    'paired': 'Keep pair IDs. Compare endpoints with within-pair differences, retaining missing pairs and the sign convention.',
    'profile': 'Align rows with a second measured quantity or sample annotation. Keep order, scale, zero and missingness explicit.',
    'trend': 'Compare true-time trajectories to aligned profiles or small multiples. Do not join unrelated groups or conceal gaps.',
    'association': 'Compare a joint view with aligned marginals or strata. Retain denominators and avoid implying agreement or causation.',
    'overlap': 'Use exact combinations with aligned counts versus small-set overlaps. Preserve exclusive counts and the none category.',
    'change': 'Compare paired differences with their distribution. If attainment and spread matter more than individual ranks, consider the threshold task. A bridge needs additive terms of the same total.',
    'survival': 'Keep the risk set aligned to actual time. Show censoring and event definition. Do not substitute a distribution of event times.',
    'spatial': 'Check coordinates, orientation and units. Align the map with a measured region or distance profile, preserving sample identity.',
    'agreement': 'Compare measurements to the identity line and show signed differences against pair means. Correlation cannot establish agreement.',
    'diagnostic': 'Distinguish ranking, calibration and threshold counts. ROC needs scores and outcomes, calibration needs probabilities.',
    'other': 'State the primary readout and a genuinely different encoding. Reuse panels only where they preserve a needed comparison.'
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
    if (not isinstance(choice, dict) or not required <= choice.keys() <= required | {'change', 'export_names', 'card', 'exception', 'tints'}
            or not all(_text(choice[k]) for k in choice.keys()-{'colors','export_names'})):
        raise ValueError('color needs reference, reason, colors and optionally a reason for change')
    if choice.get('card') is not None and choice['card'] not in palettes:
        raise ValueError('color.card must name the card printed on the reference')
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


def reference_colors(choice, card):
    """Compare against printed swatches, not a sample of antialiased pixels."""
    expected = card or choice.get('card')
    observed = {ink.upper() for ink in choice.get('colors', {}).values()}
    outside = sorted(observed - set(palettes[expected])) if expected else []
    issues = []
    if card and choice.get('card', card) != card:
        issues.append(f'Use color.card={card} from the reference, not the output card')
    if outside and not choice.get('exception'):
        issues.append(f'Outside reference card {expected}: {outside}. Use its originals or explain color.exception')
    return dict(card=expected, outside=outside, issues=issues,
                matches=not outside if expected and observed else None)


def color_pattern(colors):
    """A soft reminder for repeated cool/warm pairs; never a recommendation or a quota."""
    from colorsys import rgb_to_hsv
    hues = []
    for ink in set(colors):
        h,s,_ = rgb_to_hsv(*(v/255 for v in bytes.fromhex(ink[1:])))
        if s >= .16:
            hues.append(h*360)
    return (len(hues)==2 and any(165 <= h <= 245 for h in hues)
            and any(h <= 45 or h >= 345 for h in hues))


def color_context(records, design=None):
    """Count fresh choices in the recent window, tracking identities over the whole journal."""
    def mapping(row):
        return {role: ink.upper() for role, ink in row.get('color', {}).get('colors', {}).items()}

    def record_roles(uses, uid, assignments):
        for role, ink in assignments.items():
            uses.setdefault(ink, {}).setdefault(uid, []).append(role)

    known, groups, recent_pairs, uses = {}, {}, [], {}
    uid = design.get('id') if design else None
    for index, row in enumerate(records):
        colors = mapping(row)
        fresh = {role: ink for role, ink in colors.items() if known.get(role) != ink}
        known.update(colors)
        if not fresh or index < len(records)-WINDOW or row['id'] == uid:
            continue
        record_roles(uses, row['id'], fresh)
        groups.setdefault(tuple(sorted(set(colors.values()))), []).append(row['id'])
        if color_pattern(colors.values()):
            recent_pairs.append(dict(id=row['id'], roles=list(colors)))

    colors = mapping(design or {})
    new = {r: c for r, c in colors.items() if r not in known}
    inherited = {r: c for r, c in colors.items() if known.get(r) == c}
    changed = {r: {'from': known[r], 'to': c} for r, c in colors.items() if r in known and known[r] != c}
    if design is not None:
        # A plan compares only its own set. A revision cannot repeat itself.
        key = tuple(sorted(set(colors.values())))
        groups = {key: groups[key] + [uid]} if (new or changed) and key in groups else {}
        fresh = {r: c for r, c in colors.items() if r in new or r in changed}
        uses = {ink: by_id for ink, by_id in uses.items() if ink in fresh.values()}
        record_roles(uses, uid, fresh)
    repeated = [dict(inks=list(key), figures=ids) for key, ids in groups.items() if len(ids) > 1]
    # A shared ink can change meaning even when every palette subset differs.
    reassigned = {ink: by_id for ink, by_id in uses.items() if len(by_id) > 1
                  and len({role for names in by_id.values() for role in names}) > 1}
    return dict(recent_cool_warm_pairs=recent_pairs, repeated_sets=repeated,
                reassigned_inks=reassigned,
                new_roles=new, inherited_roles=inherited, changed_roles=changed,
                guidance='Retain existing group colours. Choose new roles from the reference panel. '
                         'Check whether a shared ink could confuse readers. Never rotate for variety.')


def ink_report(sources, actual):
    """Classify original, derived and unplanned colours independently on each master."""
    used = set(actual)
    # Structural grays do not authorize any shade of a categorical fill.
    recipes = {paper_mix(SOURCES[c],c,p):[c,p] for c in sorted(sources) for p in (25,40,60,80)}
    neutral = {'#BFBFBF','#999999','#666666','#333333'}  # 25/40/60/80% black on white
    mixed = (used & recipes.keys()) - sources - neutral
    return dict(originals=sorted(used & SOURCES.keys()), missing=sorted(sources-used),
                tints={ink:recipes[ink] for ink in sorted(mixed)},
                unexpected=sorted(used-sources-neutral-mixed))


def check_color(records, design, actual=None, *, exported=None, medium='SVG'):
    previous = color_history(records)
    choice = design.get('color')
    if not choice:
        # Older plans and illustrations without colour must remain inspectable.
        if actual is not None and actual:
            return ['Declare color.reference, color.reason and color.colors before registering a colour figure']
        return []
    planned = {label: ink.upper() for label,ink in choice['colors'].items()}
    errors = reference_colors(choice, None)['issues']
    for label, ink in planned.items():
        local = choice.get('export_names', {}).get(label,label)
        if exported and local in exported and exported[local] != ink:
            errors.append(f'Exported colour for {label} disagrees with design: {exported[local]} vs {ink}')
        if label in previous and previous[label] != ink and not choice.get('change'):
            errors.append(f'Colour changed for {label}: {previous[label]} -> {ink}. Reuse it or explain color.change')
    if actual is not None:
        report = ink_report(set(planned.values()),actual)
        if report['unexpected']:
            errors.append(f'Unplanned {medium} inks: ' + ', '.join(report['unexpected']))
        if report['missing']:
            errors.append(f'Missing original {medium} inks: ' + ', '.join(report['missing']))
        if report['tints'] and not choice.get('tints'):
            errors.append(f"Unrequested {medium} tints: {list(report['tints'])}. Restore originals or document necessary secondary levels in color.tints")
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


def _read_book(path):
    data = _load(path)
    if (not isinstance(data, dict) or data.get('version') != 1 or not _text(data.get('project'))
            or not isinstance(data.get('records'), list) or
            not all(isinstance(r, dict) and _text(r.get('id')) and _text(r.get('digest')) and
                    isinstance(r.get('families'), list) and all(_text(x) for x in r['families']) and
                    all(_text(r[k]) for k in ('primary','observed') if k in r) and
                    isinstance(r.get('support', []), list) and all(_text(x) for x in r.get('support', []))
                    for r in data['records'])):
        raise ValueError('Invalid series journal, restore it before continuing')
    return data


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
        data = dict(version=1, project=uuid4().hex, records=[]) if fresh else _read_book(path)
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


def roles(design, evidence=None):
    """Separate manuscript intent from nonsemantic PDF evidence and supporting panels."""
    observed = (evidence or {}).get('family', 'other')
    if observed == 'other' and evidence:
        observed = evidence.get('template_family') or observed
    primary = design['family'] if design else observed
    support = {p['family'] for p in design.get('panels', [])} if design else set()
    if evidence:
        support.update(evidence.get('marginals', []))
    return dict(primary=primary, support=sorted(support - {primary, 'other'}), observed=observed)


def main_kinds(row):
    # Old journals have no panel roles. Keep the original conservative interpretation.
    if 'primary' not in row:
        return set(row['families']) - {'other'}
    primary = row['primary']
    observed = row.get('observed', 'other')
    kinds = {primary}
    # A rank-labelled bar is still a bar. Conversely, stairs and scatter clouds
    # alone cannot tell a survival curve from an ECDF, or a map from agreement.
    if primary == 'other' or (observed in ('bar', 'stack', 'interval') and observed not in row.get('support', [])):
        kinds.add(observed)
    return kinds - {'other'}


def planning(design, history):
    main, support = {}, {}
    for row in history:
        for kind in sorted(main_kinds(row)):
            main.setdefault(kind, []).append(row['id'])
        for kind in row.get('support', []):
            support.setdefault(kind, []).append(row['id'])
    choices = TASKS[design['task']]
    # Order only within the scientific question. A repeated cohort comparison
    # with the same units may need identical axes and geometry.
    comparable = any(r.get('task') == design['task'] and r.get('unit') == design.get('unit')
                     and 'unit' in design for r in history)
    if not comparable:
        choices = sorted(choices, key=lambda kind: len(main.get(kind, ())))
    # Show what was being compared so a new session can distinguish intended
    # comparability from repeated use of an unrelated template.
    recent_choices = []
    for row in history:
        item = {k: row[k] for k in ('id','task','unit','readout','primary','observed','bar_orientation') if k in row}
        if row.get('color'):
            item['reference'] = row['color'].get('reference')
        recent_choices.append(item)
    return dict(main_history=main, support_history=support, recent_choices=recent_choices,
                suggestions=list(choices), comparison=COMPARISON[design['task']])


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
                                imported=True, families=families(None, evidence), **roles(None, evidence)))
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
    for kind in main_kinds(roles(design, evidence)):
        matches = [r for r in history if kind in main_kinds(r)]
        if len(matches) >= 2:
            signals.append('recurring:' + kind)
        elif matches and design and matches[-1].get('task') not in (None, design['task']):
            signals.append('changed-task:' + kind)
    if evidence and design and 'interval' in families(None, evidence):
        if 'interval' not in families(design) and design['task'] not in ('interval', 'paired'):
            signals.append('unexpected-intervals')
    return sorted(set(signals))


def _previous(series, prior_dir):
    # Only use the conventional finals directory when starting the local default
    # journal. A separate manuscript with --series must never inherit its neighbours.
    if prior_dir is None and series is None and not DEFAULT.exists() and Path('figures').is_dir():
        prior_dir = Path('figures')
    return prior(prior_dir) if prior_dir else ([], [])


def _merge(records, previous):
    ids = {r['id'] for r in records}
    hashes = {r['digest'] for r in records}
    # Import once, as older context. A second --prior must not reorder current work.
    records[:0] = [r for r in previous if r['id'] not in ids and r['digest'] not in hashes]


def consider(task, series=None, prior_dir=None):
    """Read an atomic snapshot, without creating project files, directories or locks."""
    if task not in TASKS:
        raise ValueError(f'Choose task from {list(TASKS)}')
    path = Path(series or DEFAULT)
    if path.is_symlink():
        raise ValueError('Use a regular project-local journal file')
    previous, skipped = _previous(series, prior_dir)
    records = _read_book(path)['records'] if path.exists() else []
    _merge(records, previous)
    return dict(task=task, skipped=skipped, color_history=color_history(records), color_context=color_context(records),
                reference_check='Inspect the supplied or authorized local reference collection before bundled examples. Look for linked panels that preserve the relationship, not just a matching mark or colour.',
                **planning(dict(task=task), recent(records, None)))


def prepare(source, out, series=None, prior_dir=None, *, reference=None):
    design = _load(source)
    validate(design)
    previous, skipped = _previous(series, prior_dir)
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise ValueError('choose a fresh output directory')
    with journal(series or DEFAULT, create=True) as book:
        _merge(book['records'], previous)
        history = recent(book['records'], design['id'])
        baseline = next((r['digest'] for r in book['records'] if r['id'] == design['id']), None)
        result = dict(project=book['project'], design=design, baseline=baseline, skipped=skipped,
                      recent=history, signals=assess(design, history), **planning(design, history))
        result['color_history'] = color_history(book['records'])
        result['color_issues'] = check_color(book['records'], design)
        result['color_context'] = color_context(book['records'], design)
        if reference:
            result['reference'] = reference
            issues = reference_colors(design.get('color', {}), reference.get('card'))['issues']
            result['color_issues'].extend(e for e in issues if e not in result['color_issues'])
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
    if 'pdf_colors' in record:
        pdf_colors = record['pdf_colors']
        extra = check_color(book['records'], design, pdf_colors['inks'], medium='PDF')
        errors.extend(e for e in extra if e not in errors)
        if pdf_colors['translucent'] or pdf_colors.get('translucent_text'):
            errors.append('Transparent PDF marks or text alter the planned ink on paper')
        requested = {ink.upper() for ink in design.get('color',{}).get('colors',{}).values()}
        label_check = ink_report(requested,pdf_colors.get('text_inks', []))
        if label_check['tints'] or label_check['unexpected']:
            errors.append('Unplanned PDF text colours. Check label inks against the original swatches')
        if ink_report(requested,actual)['tints'] != ink_report(requested,pdf_colors['inks'])['tints']:
            errors.append('Derived inks differ between SVG and PDF')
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
                        and (design['family'] == r['primary'] if 'primary' in r else design['family'] in r['families'])
                        for r in previous)):
            errors.append('Comparability requires a prior matching task, unit and family')
    elif signals:
        errors.append('Render a structural alternative or justify a scientifically necessary repetition')
    if (alternative or keep or reason is not None) and not _text(reason):
        errors.append('Supply --reason describing the actual comparison or reason for reuse')
    result = dict(status='blocked' if errors else 'ready', id=uid, recent=previous, signals=signals,
                  same_palette=same, design=design, keep=keep, reason=reason,
                  **roles(design, evidence),
                  color_context=color_context(book['records'], design),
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
                 **roles(design, record['geometry']),
                 question=design['question'], unit=design['unit'], readout=design['readout'],
                 pdf_sha256=record['print']['pdf_sha256'], keep=decision['keep'], reason=decision['reason'])
    if record['geometry'].get('bar_orientation'):
        saved['bar_orientation'] = record['geometry']['bar_orientation']
    if 'color' in design:
        saved['color'] = design['color']
        saved['actual_inks'] = record['inks']
        if 'pdf_colors' in record:
            saved['pdf_inks'] = record['pdf_colors']['inks']
        if decision.get('reference'):
            saved['reference'] = decision['reference']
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
