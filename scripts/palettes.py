import hashlib, re, warnings
import json
from pathlib import Path


# Transcribed from the printed HEX labels in the user's reference collection.
palettes={key:['#'+v for v in row.split()] for key,row in [
('Estuary','BFDFD2 257D8B 68BED9 EFCE87 EAA558 ED8D5A'),
('Bathymetry','3E4F94 3E90BF 58B6E9 A6C0E3 D8D3E7 FAF9CB'),
('Fluorite','DCA7EB A0D0D0 EAE936 B7F5DE D5AABE A7C0DF'),
('Porcelain','EEA599 FAC795 FFE9BE E3EDE0 ABD3E1 92B4C8'),
('Pollen','DDDDDD E6B745 D0DD97'),
('Canopy','B8DBB3 72B063 719AAC E29135 94C6CD 4A5F7E'),
('Lilac','B7B7EB 9D9EA3 EAB883 9BBBE1 F09BA0'),
('Garnet','8D2F25 4E1945 CB9475 8CBF87 3E608D 909291')]}


SOURCES = {ink: name for name, card in palettes.items() for ink in card}


def paper_mix(card, source, percent):
    """Flatten a measured fraction of one ink onto white in encoded sRGB."""
    if (source not in (*pool(card), '#000000')
            or type(percent) is not int or percent not in (25, 40, 60, 80)):
        raise ValueError('Use one original card ink or black, and 25, 40, 60 or 80 percent')
    channels = [int(source[j:j+2], 16) for j in (1, 3, 5)]
    return '#' + ''.join(f'{(v*percent+255*(100-percent)+50)//100:02X}' for v in channels)


def tint(spec, source_hex, percent):
    """Register the recipe in the pre-render spec. No translucent objects are exported."""
    if spec.get('strict_colors'):
        return source_hex
    ink = paper_mix(spec['palette'], source_hex, percent)
    spec.setdefault('tints', {})[ink] = [source_hex, percent]
    return ink


def verified_tints(spec):
    recipes = spec.get('tints', {})
    if not isinstance(recipes, dict) or (recipes and spec.get('strict_colors')):
        raise ValueError('Unexpected tint recipes')
    for color, recipe in recipes.items():
        if (not isinstance(recipe, list) or len(recipe) != 2
                or color != paper_mix(spec['palette'], *recipe)):
            raise ValueError('Invalid tint recipe')
    return set(recipes)


def luminance(ink):
    """Relative luminance of an opaque sRGB swatch."""
    rgb = (int(ink[i:i+2], 16)/255 for i in (1, 3, 5))
    linear = (v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in rgb)
    return sum(w*v for w, v in zip((.2126, .7152, .0722), linear))


def foreground(fill):
    """Choose the higher contrast of black and white on a solid background."""
    y = luminance(fill)
    return '#FFFFFF' if 1.05/(y+.05) > (y+.05)/.05 else '#000000'


def _unique_keys(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError(f'Duplicate colour key: {key!r}')
        obj[key] = value
    return obj


def pool(palette):
    """Expand a named restriction or an ordered, explicitly selected list of source inks."""
    if isinstance(palette, str) and palette in palettes:
        return list(palettes[palette])
    if not isinstance(palette, str):
        raise ValueError('Expected a card name or comma-separated source HEX values')
    inks = [part.strip().upper() for part in palette.split(',')]
    if len(set(inks)) != len(inks) or any(not re.fullmatch(r'#[0-9A-F]{6}',ink) for ink in inks):
        raise ValueError('Use distinct #RRGGBB values')
    return inks


def named_colors(path, labels, palette=None):
    """Bind exact names across subsets. An optional named card restricts this project only."""
    raw = Path(path).read_bytes()
    data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_unique_keys)
    if not isinstance(data, dict) or set(data) not in ({'colors'}, {'palette', 'colors'}):
        raise ValueError('Expected colors and optionally palette')
    table = data['colors']
    if not isinstance(table, dict) or not table:
        raise ValueError('Expected a nonempty name-to-HEX object in colors')
    if 'palette' in data and not isinstance(data['palette'], str):
        raise ValueError('Invalid palette')
    card = data.get('palette', palette)
    allowed = pool(card) if card is not None else None
    if palette is not None and card != palette and pool(palette) != allowed:
        raise ValueError('Conflicting palette restrictions')
    colors = {}
    for name, value in table.items():
        if not name or name != name.strip() or not name.isprintable():
            raise ValueError('Use exact nonempty labels without surrounding whitespace')
        if not isinstance(value, str) or not re.fullmatch('#[0-9a-fA-F]{6}',value) or (allowed is not None and value.upper() not in allowed):
            raise ValueError(f'{name!r} must use #RRGGBB within any requested palette')
        colors[name] = value.upper()
    if len(set(colors.values())) != len(colors):
        raise ValueError('Use distinct swatches for distinct names')
    missing = set(labels) - colors.keys()
    if missing:
        raise ValueError(f'Unmapped labels: {sorted(missing)}')
    return dict(palette=card or ','.join(colors.values()), colors=colors, sha256=hashlib.sha256(raw).hexdigest())


def _line_pool(inks, n, explicit):
    eligible = [ink for ink in inks if 1.05 / (luminance(ink) + .05) >= 3]
    if len(eligible) < n:
        raise ValueError('Too few inks with 3:1 contrast on white. Use darker marks or split the panel')
    strong = [ink for ink in eligible if 1.05 / (luminance(ink) + .05) >= 4.5]
    return strong if len(strong) >= n and not explicit else eligible


def _gaps(inks, lines=False, flow=False, cvd=False, levels=None, *, grayscale=True):
    """Worst channel separation over the intended uses. This is only a screening measure."""
    import numpy as np
    rgb = np.array([list(bytes.fromhex(c[1:])) for c in inks], dtype=int)
    if levels is not None and (not levels or len(set(levels)) != len(levels)
                               or any(v not in (25, 40, 60, 80, 100) for v in levels)):
        raise ValueError('Check the actual fill strengths, using distinct percentages: 100, 80, 60, 40, 25')
    strengths = levels or [100]
    rgb = np.array([(rgb*p+255*(100-p)+50)//100 for p in strengths], dtype=np.uint8)
    # The no-option rendering path also runs in portable subsets without proof_colors.py.
    views = [rgb]
    if grayscale:
        gray = np.array([[round(255 * (12.92*y if y <= .0031308 else 1.055*y**(1/2.4)-.055))
                          for y in (luminance('#'+bytes(c).hex()) for c in t)] for t in rgb])
        views.append(np.repeat(gray[:, :, None], 3, axis=2))
    if cvd:
        from proof_colors import simulate
        views += [simulate(rgb, m) for m in ('deuteranomaly','protanomaly')]
    values = np.stack(views).astype(int)
    gap = np.abs(values[:, :, :, None, :] - values[:, :, None, :, :]).max(axis=-1).min(axis=(0, 1))
    if flow:
        # A ribbon can touch another state's solid node. Compare different strengths too.
        for a in range(len(strengths)):
            for b in range(a+1,len(strengths)):
                cross = np.abs(values[:,a,:,None,:] - values[:,b,None,:,:]).max(axis=-1).min(axis=0)
                gap = np.minimum(gap, np.minimum(cross, cross.T))
    return gap


def _spread(inks, n, role, cvd):
    """Legacy calls with no design get a reproducible technical proof, never a chart preset."""
    if n == 1:
        # A single unassigned solid must remain visible against white and black.
        return [max(inks, key=lambda c: min(1.05/(luminance(c)+.05), (luminance(c)+.05)/.05))]
    if role == 'signed':
        # Seek distinct directions with similar weight, even when printed in grayscale.
        def balance(pair):
            a, b = pair
            return sum(abs(x-y) for x,y in zip(bytes.fromhex(a[1:]),bytes.fromhex(b[1:]))) * (
                1-max(luminance(a),luminance(b)))
        from itertools import combinations
        return list(max(combinations(inks, 2), key=balance))
    gaps = _gaps(inks, lines=role=='lines', flow=role=='flow', cvd=cvd)
    if role == 'highlight':
        # First the less chromatic context, then a discernible accent on white.
        def emphasis(pair):
            a, b = pair
            rgb = bytes.fromhex(inks[a][1:])
            return (255-max(rgb)+min(rgb)) * (1-luminance(inks[b])) * gaps[a,b]
        from itertools import permutations
        return [inks[i] for i in max(permutations(range(len(inks)), 2), key=emphasis)]
    # Maximin with multiple starts. Avoid enumerating every permutation of originals.
    options = []
    for seed in range(len(inks)):
        order = [seed]
        remaining = set(range(len(inks))) - {seed}
        while len(order) < n:
            best = max(remaining, key=lambda i: (min(gaps[i,j] for j in order), gaps[i,order[-1]], -i))
            order.append(best)
            remaining.remove(best)
        distances = [gaps[i,j] for pos,i in enumerate(order) for j in order[:pos]]
        adjacent = [gaps[i,j] for i,j in zip(order,order[1:])]
        options.append(((min(distances), min(adjacent), sum(adjacent), sum(distances)), order))
    return [inks[i] for i in max(options, key=lambda x:x[0])[1]]


def _card_groups(available, n):
    """Keep hard constraints (e.g. line contrast) while trying intact source cards."""
    allowed = set(available)
    for card in palettes.values():
        candidates = [h for h in card if h in allowed]
        if len(candidates) >= n:
            yield candidates


def _separation(inks, role, cvd):
    # The broad-fill proof uses 16 channel levels as a review flag. Here it only
    # controls whether to prefer a card. Gray can inform the score separately.
    if role != 'flow' and not cvd:
        from itertools import combinations
        rgb = [bytes.fromhex(h[1:]) for h in inks]
        return min(max(abs(a-b) for a,b in zip(u,v)) for u,v in combinations(rgb,2))
    gaps = _gaps(inks, flow=role=='flow', cvd=cvd, levels=[100],
                 grayscale=False)
    return min(int(gaps[i,j]) for i in range(len(inks)) for j in range(i))


def _choose(available, n, role, cvd):
    if role == 'lines':
        available = _line_pool(available, n, False)
    if role == 'ordered' and n > 1:
        by_light = sorted(available, key=luminance, reverse=True)
        return [by_light[round(i*(len(by_light)-1)/(n-1))] for i in range(n)]
    return _spread(available, n, role, cvd)


def _card_draft(available, n, role, cvd):
    if role == 'lines':
        available = [c for c in available if 1.05/(luminance(c)+.05) >= 3]
    options = []
    for group in _card_groups(available, n):
        inks = _choose(group, n, role, cvd)
        rgb = _separation(inks, role, cvd)
        if rgb <= 16:
            continue
        light = sorted(map(luminance, inks))
        contrast = min(b-a for a,b in zip(light,light[1:]))
        if role == 'ordered':
            score = contrast
        elif role == 'lines':
            # Prefer a fully high-contrast card when it has enough line inks.
            score = (1.05/(light[-1]+.05) >= 4.5, rgb + 100*contrast)
        elif role == 'signed':
            score = rgb * (1-light[-1])
        elif role == 'highlight':
            base = bytes.fromhex(inks[0][1:])
            score = (255-max(base)+min(base)) * (1-luminance(inks[1])) * rgb
        else:
            score = rgb + 100*contrast
        options.append((score, inks))
    return max(options)[1] if options else None


def resolve(palette, n, *, role='category', labels=(), cvd=False, allow_mix=False):
    """Respect exact inks and card locks. An unassigned draft tries one readable card first."""
    if role not in ('category','ordered','lines','flow','signed','highlight'):
        raise ValueError('Unknown colour role')
    if type(n) is not int or n < 1 or (role in ('signed','highlight') and n != 2):
        raise ValueError('Invalid number of colour roles')
    available = pool(palette) if palette is not None else sorted(SOURCES)
    explicit = palette is not None and palette not in palettes
    # Fill and outlined-mark pools retain pale originals. Only bare lines have a paper cutoff.
    if n > len(available):
        raise ValueError('Not enough distinct source inks for the requested roles')
    if explicit:
        if len(available) != n:
            raise ValueError(f'Provide exactly {n} source inks in role order, or supply a named map for a subset')
        chosen = available
        if role == 'lines':
            if any(1.05 / (luminance(c) + .05) < 3 for c in chosen):
                warnings.warn('Light line on white. Check its actual background, casing and width.')
    else:
        chosen = None
        if palette is None and n > 1 and not allow_mix:
            chosen = _card_draft(available, n, role, cvd)
        if chosen is None:
            chosen = _choose(available, n, role, cvd)
    if role == 'ordered' and any(luminance(a) <= luminance(b) for a,b in zip(chosen,chosen[1:])):
        warnings.warn('Ordered inks do not run from light to dark. Check direction and legend.')
    if labels and len(labels) != n:
        raise ValueError('Supply one label per role')
    return (palette if palette in palettes else ','.join(chosen)), chosen


def resolve_roles(palette, labels, color_map=None):
    if color_map is None:
        return (*resolve(palette,len(labels),labels=labels), None)
    mapping = named_colors(color_map, labels, palette)
    inks = [mapping['colors'][label] for label in labels]
    return ','.join(inks), inks, mapping


def signed_selection(palette=None, color_map=None, *, mapping=None):
    if mapping is None:
        if color_map is None:
            return palette, None
        mapping = named_colors(color_map, [], palette)
    colors = mapping['colors']
    ends = ['negative','positive']
    bins = ['-3','-2','-1','1','2','3']
    if set(ends).intersection(colors) and set(bins).intersection(colors):
        raise ValueError('Use endpoints or six signed bins, not both')
    keys = ends if set(ends) <= colors.keys() else bins
    if not set(keys) <= colors.keys():
        raise ValueError('Supply negative and positive, or -3,-2,-1,1,2,3')
    return ','.join(colors[name] for name in keys), mapping


def _six_by_lightness(available):
    ordered = sorted(available, key=luminance)
    return [ordered[round(i*(len(ordered)-1)/5)] for i in range(6)]


def _signed_draft(available):
    """Choose two coherent ramps from a card, each with a dark, middle and light swatch."""
    from itertools import permutations, product

    def chroma(a, b):
        # Subtract a common brightness shift when comparing channel patterns.
        delta = [x-y for x,y in zip(bytes.fromhex(a[1:]), bytes.fromhex(b[1:]))]
        return max(delta)-min(delta)

    options = []
    for group in _card_groups(available, 6):
        swatches = _six_by_lightness(group)
        if _separation(swatches, 'signed', False) <= 16:
            continue
        for mid, pale in product(permutations(swatches[2:4]), permutations(swatches[4:])):
            bins = [swatches[0], mid[0], pale[0], pale[1], mid[1], swatches[1]]
            neighbors = [(bins[k],bins[k+1]) for k in (0,1,3,4)]
            step = min(abs(luminance(a)-luminance(b)) for a,b in neighbors)
            if step > 0:
                across = sum(chroma(bins[i],bins[-1-i]) for i in range(3))/3
                within = sum(chroma(a,b) for a,b in neighbors)/4
                options.append((across-within+255*step, bins))
    return max(options)[1] if options else None


def signed_scale(palette, strict=False, bars=False, *, allow_mix=False, allow_tints=False):
    """Negative-to-positive bins, white zero handled separately. Never interpolate across zero."""
    explicit = palette is not None and palette not in palettes
    candidates = pool(palette) if explicit else []
    if explicit and len(candidates) not in (2,6):
        raise ValueError('Supply two endpoints or six signed bins in negative-to-positive order')
    if allow_tints and (strict or bars or len(candidates) != 2):
        raise ValueError('--allow-tints requires two explicit signed endpoints without --strict-colors')
    if len(candidates)==6 or (not bars and not explicit):
        if not candidates:
            pool_inks = pool(palette) if palette is not None else sorted(SOURCES)
            if len(pool_inks)<6:
                raise ValueError('Strict signed bins need six distinct originals')
            if palette is not None or not allow_mix:
                candidates = _signed_draft(pool_inks)
            if not candidates:
                selected = _six_by_lightness(pool_inks)
                candidates = selected[::2] + selected[1::2][::-1]
        light = list(map(luminance,candidates))
        if not (light[0]<light[1]<light[2] and light[3]>light[4]>light[5]):
            raise ValueError('For six signed bins, make each side lighter towards zero')
        table = [candidates[0],candidates[-1]] if bars else candidates
        return (palette if palette in palettes else ','.join(table)), table, {}
    key, (negative,positive) = resolve(palette,2,role='signed',allow_mix=allow_mix)
    if bars:
        return key, [negative,positive], {}
    if not allow_tints:
        raise ValueError('Use six HEX values for signed bins, or explicitly request --allow-tints for two endpoints')
    spec = dict(palette=key)
    return key, [negative,tint(spec,negative,60),tint(spec,negative,25),
                 tint(spec,positive,25),tint(spec,positive,60),positive], spec['tints']


def group_colors(labels, palette=None, color_map=None, highlight=None):
    if color_map is not None:
        if highlight is not None:
            raise ValueError('Choose --highlight or --color-map, not both')
        return named_colors(color_map, labels, palette)
    if highlight is None:
        return None
    if highlight not in labels or len(set(labels)) < 2:
        raise ValueError('Choose one existing label among two or more for --highlight')
    name, (base, accent) = resolve(palette,2,role='highlight')
    return dict(palette=name, highlight=highlight, colors={k:accent if k==highlight else base for k in labels})


def _lab(values):
    """Convert opaque sRGB HEX values to CIELAB under D65."""
    import numpy as np
    rgb = np.array([list(bytes.fromhex(h[1:])) for h in values])/255
    linear = np.where(rgb<=.04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)
    xyz = linear @ np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],
                             [.0193339,.1191920,.9503041]]).T / [.95047,1.,1.08883]
    d = 6/29
    x,y,z = np.where(xyz>d**3,np.cbrt(xyz),xyz/(3*d*d)+4/29).T
    return np.column_stack((116*y-16,500*(x-y),200*(y-z)))


def propose(card, labels, cvd=False, flow=False, *, lines=False, targets=None, allow_mix=False):
    """Map reference anchors to distinct available originals or screen an unassigned draft."""
    if lines and flow:
        raise ValueError('Choose line or ribbon screening separately')
    n = len(labels)
    if not n or len(set(labels))!=n or any(not s.strip() or s!=s.strip() or not s.isprintable() for s in labels):
        raise ValueError('Supply distinct, complete labels')
    if flow and not 2<=n<=4:
        raise ValueError('A flow needs two to four states')
    if targets is None:
        key, inks = resolve(card,n,role='lines' if lines else 'flow' if flow else 'category',
                            cvd=cvd,allow_mix=allow_mix)
    else:
        import re
        import numpy as np
        from scipy.optimize import linear_sum_assignment
        if card is not None and card not in palettes:
            raise ValueError('Choose explicit ordered HEX or match reference targets, not both')
        if len(targets)!=n or any(not re.fullmatch('#[0-9a-fA-F]{6}', h) for h in targets):
            raise ValueError('Supply one approximate #RRGGBB reference per label')
        allowed = pool(card) if card is not None else sorted(SOURCES)
        locked = {}
        for i, target in enumerate(targets):
            ink = target.upper()
            if ink in locked:
                names = list(labels)
                raise ValueError(f'Duplicate exact reference {ink} for {names[locked[ink]]!r} and {names[i]!r}. '
                                 'Use distinct targets or a shared single-ink plot')
            if ink in SOURCES:
                locked[ink] = i
        if len(allowed)<n:
            raise ValueError('Insufficient source colours')
        if not set(locked).issubset(allowed):
            raise ValueError('Exact reference HEX outside this card. Check the chosen card or specify role colours directly')
        if lines:
            allowed = [h for h in allowed if 1.05/(luminance(h)+.05)>=3]
            if not set(locked).issubset(allowed):
                raise ValueError('Exact reference ink lacks line contrast on white. Use outlined marks or dark casings')
            if len(allowed)<n:
                raise ValueError('Insufficient contrast on white')
        cost = np.linalg.norm(_lab(targets)[:,None,:]-_lab(allowed)[None,:,:],axis=2)
        # Reserve exact originals before matching approximate targets one-to-one.
        for h, i in locked.items():
            cost[i,:] = np.inf
            cost[i,allowed.index(h)] = 0

        def match(group):
            columns = [allowed.index(h) for h in group]
            rows, indexes = linear_sum_assignment(cost[:,columns])
            return [group[j] for j in indexes], cost[rows,np.array(columns)[indexes]]

        inks, distances = match(allowed)
        if card is None and not allow_mix and n>1:
            options = []
            for group in _card_groups(allowed,n):
                if not set(locked).issubset(group):
                    continue
                trial, errors = match(group)
                # Local ΔE76 tolerances. Never trade a large error in one role
                # for small gains elsewhere, even if the average looks good.
                extra = errors-distances
                if (extra.mean() <= 4 and extra.max() <= 8 and
                        _separation(trial, 'flow' if flow else 'category', cvd)>16):
                    options.append((errors.sum(), trial))
            if options:
                inks = min(options)[1]
        key = ','.join(inks)
    return dict(palette=key, colors=dict(zip(labels,inks)))


if __name__ == '__main__':
    import argparse
    cli = argparse.ArgumentParser(description='Choose explicit original inks, match approximate reference anchors or screen draft colours.')
    cli.add_argument('--palette', help='Restrict to one card or explicitly assign comma-separated HEX values')
    cli.add_argument('--targets', nargs='+', help='One reference HEX per label. Show final DeltaE76 distances on stdout')
    cli.add_argument('--allow-mix', action='store_true', help='Search all available inks without a single-card preference')
    cli.add_argument('--list', action='store_true', help='Show every original ink and its source')
    cli.add_argument('--contrast', action='store_true', help='With --list, show contrast on white for each original ink')
    cli.add_argument('--lines', action='store_true', help='For unoutlined lines on white only. Require at least 3:1 contrast')
    cli.add_argument('--flow', action='store_true', help='Compare ribbons with other destination nodes')
    cli.add_argument('--labels', nargs='+')
    cli.add_argument('--out', type=Path)
    cli.add_argument('--levels', nargs='+', type=int, choices=(100,80,60,40,25),
                     help='Screen actual ink percentages on paper (default 100). Supply other levels only for intentional tints')
    cli.add_argument('--cvd', action='store_true', help='Screen two simulated views (requires colorspacious)')
    args = cli.parse_args()
    if args.list:
        report = palettes
        if args.contrast:
            report = {card: {h: round(1.05/(luminance(h)+.05), 2) for h in inks}
                      for card, inks in palettes.items()}
        print(json.dumps(report,indent=2))
        raise SystemExit(0)
    if args.contrast:
        cli.error('Use --contrast with --list')
    if not args.labels or not args.out:
        cli.error('Supply --labels and --out or use --list')
    if args.palette is None and args.targets is None:
        cli.error('Inspect --list first, then supply selected --palette inks or reference --targets')
    try:
        key = propose(args.palette,args.labels,args.cvd,args.flow,lines=args.lines,targets=args.targets,
                      allow_mix=args.allow_mix)
        inks = list(key['colors'].values())
        if args.targets:
            import numpy as np
            # A single-card match can differ from the unrestricted assignment.
            distances = np.linalg.norm(_lab(args.targets)-_lab(inks), axis=1)
            for label, target, ink, delta in zip(args.labels, args.targets, inks, distances):
                print(f'{label}  {target.upper()} -> {ink} ({SOURCES.get(ink, "custom")})  DeltaE76={delta:.2f}')
        if len(inks)>1 and (args.cvd or args.flow or args.levels):
            gaps = _gaps(inks,lines=args.lines,flow=args.flow,cvd=args.cvd,levels=args.levels)
            for i,a in enumerate(args.labels):
                for j,b in enumerate(args.labels[:i]):
                    if gaps[i,j] <= 16:
                        print('Check adjacent colours and redundant encodings:',a,b)
        with args.out.open('x',encoding='utf8') as f:
            json.dump(key,f,ensure_ascii=False,indent=2)
            f.write('\n')
    except (ValueError, OSError, ImportError) as error:
        cli.error(str(error))
