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
