import hashlib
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


def paper_mix(card, source, percent):
    """Flatten a measured fraction of one ink onto white in encoded sRGB."""
    if (card not in palettes or source not in (*palettes[card], '#000000')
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


def named_colors(path, labels, palette=None):
    """Resolve a project key by exact name. Supersets are valid for filtered plots."""
    raw = Path(path).read_bytes()
    data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_unique_keys)
    if not isinstance(data, dict) or set(data) != {'palette', 'colors'}:
        raise ValueError('Expected a JSON object with palette and colors')
    card, table = data['palette'], data['colors']
    if not isinstance(card, str) or card not in palettes or palette not in (None, card):
        raise ValueError('Unknown palette or conflict with --palette')
    if not isinstance(table, dict) or not table:
        raise ValueError('Expected a nonempty name-to-HEX object in colors')
    colors = {}
    for name, value in table.items():
        if not name.strip() or name != name.strip() or not name.isprintable():
            raise ValueError('Use exact nonempty labels without surrounding whitespace')
        if not isinstance(value, str) or value.upper() not in palettes[card]:
            raise ValueError(f'{name!r} must use an original {card} swatch')
        colors[name] = value.upper()
    if len(set(colors.values())) != len(colors):
        raise ValueError('Use distinct swatches for distinct names')
    missing = set(labels) - colors.keys()
    if missing:
        raise ValueError(f'Unmapped labels: {sorted(missing)}')
    return dict(palette=card, colors=colors, sha256=hashlib.sha256(raw).hexdigest())


def group_colors(labels, palette=None, color_map=None, highlight=None):
    """Never infer a treatment or control. Use neutral context only on request."""
    if color_map is not None:
        if highlight is not None:
            raise ValueError('Choose --highlight or --color-map, not both')
        return named_colors(color_map, labels, palette)
    if highlight is None:
        return None
    card = palette or 'Garnet'
    pairs = {'Garnet': (5, 4), 'Pollen': (0, 1), 'Lilac': (1, 4)}
    if card not in pairs:
        raise ValueError('Highlight requires a neutral swatch. Use Garnet, Pollen or Lilac')
    if highlight not in labels or len(set(labels)) < 2:
        raise ValueError('Choose one existing label among two or more for --highlight')
    neutral, accent = pairs[card]
    return dict(palette=card, highlight=highlight, colors={
        k: palettes[card][accent if k == highlight else neutral] for k in labels})


def _candidate(card, labels, cvd, flow, lines=False):
    """Score an ordered subset of one categorical card."""
    from itertools import permutations
    import numpy as np
    from proof_colors import simulate

    if card not in palettes or not 2 <= len(labels) <= len(palettes[card]):
        raise ValueError('Choose 2 to the number of original swatches on the selected card')
    if len(set(labels)) != len(labels) or any(not s.strip() or s != s.strip() or not s.isprintable() for s in labels):
        raise ValueError('Supply distinct, complete names with no surrounding whitespace')
    swatches = palettes[card]
    # Fine lines need contrast against the page in addition to distinct neighbours.
    if lines:
        swatches = [ink for ink in swatches if 1.05 / (luminance(ink) + .05) >= 3]
        strong = [ink for ink in swatches if 1.05 / (luminance(ink) + .05) >= 4.5]
        if len(strong) >= len(labels):
            swatches = strong
        if len(swatches) < len(labels):
            raise ValueError('Too few inks with 3:1 contrast on white. Try a darker card or split the panel')
    samples = [swatches]
    if not lines:
        samples.extend([paper_mix(card, ink, pct) for ink in swatches] for pct in (80, 60))
    rgb = np.array([[list(bytes.fromhex(c[1:])) for c in row] for row in samples], dtype=np.uint8)
    modes = ['gray'] + (['deuteranomaly', 'protanomaly'] if cvd else [])
    views = np.stack([rgb] + [simulate(rgb, mode) for mode in modes]).astype(int)
    # Match the proof report's largest sRGB-channel gap. This is a screening
    # heuristic, not a perceptual colour difference or an accessibility guarantee.
    gaps = np.abs(views[:, :, :, None, :] - views[:, :, None, :, :]).max(axis=-1)
    worst = gaps.min(axis=(0, 1))
    if flow:
        # A ribbon can end on a different state's node. Test both directions.
        cross = np.abs(views[:, 0, :, None, :] - views[:, 2, None, :, :]).max(axis=-1).min(axis=0)
        worst = np.minimum(worst, np.minimum(cross, cross.T))
    def score(order):
        pairs = [worst[i, j] for n,i in enumerate(order) for j in order[:n]]
        adjacent = [worst[i, j] for i,j in zip(order, order[1:])]
        return min(pairs), min(adjacent), sum(adjacent), sum(pairs)
    chosen = max(permutations(range(len(swatches)), len(labels)), key=score)
    return score(chosen), dict(palette=card, colors=dict(zip(labels, (swatches[i] for i in chosen))))


def propose(card, labels, cvd=False, flow=False, *, lines=False):
    """Use a chosen card or compare discrete cards for an unlocked flow."""
    if lines and flow:
        raise ValueError('Choose line or ribbon screening separately')
    if card is None and not flow:
        raise ValueError('Choose --palette for a category key, or --flow for matched transitions')
    if flow and not 2 <= len(labels) <= 4:
        raise ValueError('A flow needs two to four states')
    cards = [card] if card is not None else [
        name for name, tones in palettes.items() if name != 'Bathymetry' and len(tones) >= len(labels)]
    options = (_candidate(name, labels, cvd, flow, lines) for name in cards)
    return max(options, key=lambda item: item[0])[1]


if __name__ == '__main__':
    import argparse
    cli = argparse.ArgumentParser(description='Propose a single-card key for named categories, then inspect the rendered plots.')
    cli.add_argument('--palette', choices=palettes, help='Required unless comparing cards for a flow')
    cli.add_argument('--lines', action='store_true', help='Choose small marks with at least 3:1 contrast on white')
    cli.add_argument('--flow', action='store_true', help='Also compare source ribbons with other destination nodes')
    cli.add_argument('--labels', nargs='+', required=True, help='All names in display order, including groups omitted in subsets')
    cli.add_argument('--out', required=True, type=Path)
    cli.add_argument('--cvd', action='store_true', help='Include optional simulated views (requires colorspacious)')
    args = cli.parse_args()
    try:
        key = propose(args.palette, args.labels, args.cvd, args.flow, lines=args.lines)
        with args.out.open('x', encoding='utf8') as f:
            json.dump(key, f, ensure_ascii=False, indent=2)
            f.write('\n')
    except (ValueError, OSError, ImportError) as exc:
        cli.error(str(exc))
