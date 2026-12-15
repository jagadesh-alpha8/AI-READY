"""Small filters for the leadership and detailed reports (templates/scoring/report_*.html)."""
from django import template
from django.utils.html import format_html

from apps.scoring.capability.presentation import whole as _whole  # half up, as the screens

register = template.Library()


@register.filter
def stars(n, out_of=5):
    """Filled and empty stars, with the count spoken for screen readers."""
    n = max(0, min(int(n or 0), int(out_of)))
    return format_html('<span class="stars" aria-label="{} of {} stars">{}<span class="off">{}</span></span>',
                       n, out_of, '★' * n, '★' * (int(out_of) - n))


@register.filter
def pct(value):
    """A width in percent, clamped to 0-100, for the bars."""
    try:
        return f'{max(0.0, min(100.0, float(value))):.1f}'
    except (TypeError, ValueError):
        return '0'


@register.filter
def whole(value):
    try:
        return str(_whole(value))
    except (TypeError, ValueError):
        return '—'


@register.filter
def tone(value):
    """The bar colour for a score: low under 20, mid under 40."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return 'low'
    return 'low' if v < 20 else 'mid' if v < 40 else ''


@register.filter
def points(value):
    v = max(1, _whole(value))
    return f'{v} point' + ('' if v == 1 else 's')


@register.filter
def cssstr(value):
    """Text for a CSS string (the page footer): no quotes, backslashes or angle brackets, one line."""
    import re
    return re.sub(r'["\\<>\n\r]+', ' ', str(value or '')).strip()


STAR = ('<svg width="{s}mm" height="{s}mm" viewBox="0 0 24 24"><path d="M12 2.6l2.9 6.1 6.6.9-4.8 4.6 1.2 6.6L12 '
        '17.6 6.1 20.8l1.2-6.6L2.5 9.6l6.6-.9z" fill="{fill}" stroke="#B9A23C" stroke-width="1.6" '
        'stroke-linejoin="round"/></svg>')


@register.filter
def starsvg(n, size=4.4):
    """The v5 reports' stars: filled gold for the level, outlined for the rest."""
    from django.utils.safestring import mark_safe
    n = max(0, min(int(n or 0), 5))
    return mark_safe('<span class="stars" aria-label="%d of 5 stars">%s</span>' % (
        n, ''.join(STAR.format(s=size, fill='#B9A23C' if i < n else 'none').replace(
            'stroke="#B9A23C"', 'stroke="#B9A23C"' if i < n else 'stroke="#B9C2CC"') for i in range(5))))


@register.filter
def bar(score, extra=None):
    """The v5 reports' bar on the 0-100 scale with the four level lines; extra (to be confirmed) as a lighter part."""
    from django.utils.safestring import mark_safe
    try:
        s = max(0.0, min(100.0, float(score or 0)))
    except (TypeError, ValueError):
        s = 0.0
    w = 0.0
    try:
        w = max(0.0, min(100.0 - s, float(extra or 0)))
    except (TypeError, ValueError):
        pass
    wait = f'<b class="wait" style="width:{s + w:.1f}%"></b>' if w >= 0.5 else ''
    lines = ''.join(f'<i style="left:{x}%"></i>' for x in (20, 40, 60, 80))
    return mark_safe(f'{wait}<b style="width:{s:.1f}%"></b>{lines}')


@register.filter
def thousands(value):
    try:
        return f'{int(value):,}'
    except (TypeError, ValueError):
        return value


TILES = ['#EEF5D6', '#DCEBA8', '#BFD867', '#8DB600', '#0C4320']


@register.filter
def tilecolour(score):
    """The detailed report's map: white where nothing was found, else the topic's level from light to dark."""
    try:
        s = float(score or 0)
    except (TypeError, ValueError):
        s = 0.0
    return '#FFFFFF' if s <= 0 else TILES[min(4, _whole(s) // 20)]   # the level of the number printed on it


@register.simple_tag
def term(key, **values):
    """A shared label from glossary_v1.json: {% term "where_to_start" %}, {% term "path_to_next" tier=v.level.next %}."""
    from apps.scoring.capability import glossary
    return glossary.label(key, **values)


@register.simple_tag
def status(key):
    """A practice's status as a reader sees it (glossary_v1.json): {% status "partly" %}."""
    from apps.scoring.capability import glossary
    return glossary.status(key)


@register.filter
def lowerfirst(value):
    """The first letter in lower case, for a phrase that continues a sentence ("Complete when a record shows ...").
    Left alone when the first word is an acronym or a name in capitals ("IQAC", "ERP")."""
    text = str(value or '')
    first = text.split(' ', 1)[0]
    if len(first) > 1 and first[1:2].isupper():
        return text
    return text[:1].lower() + text[1:]


@register.simple_tag
def ingage_logo():
    """The InGage logo as a data address, for the reports' covers (Leadership-1, 4 Dec 2026): the PDF is made from a
    page string with no base address, so the image travels inside it."""
    import base64
    from functools import lru_cache
    from pathlib import Path

    @lru_cache(maxsize=1)
    def data():
        path = Path(__file__).resolve().parent.parent / 'capability' / 'assets' / 'ingage-logo.png'
        return 'data:image/png;base64,' + base64.b64encode(path.read_bytes()).decode()
    return data()


#: The medal (15 Dec 2026, option B): a two-tone disc, the darker rim and the lighter face, with a five-point star in
#: the rim's colour, or a cut diamond for Diamond. Drawn in a 50-unit box centred on 0.
_MEDAL_STAR = '0,-9 2.23,-3.07 8.56,-2.78 3.61,1.17 5.29,7.28 0,3.8 -5.29,7.28 -3.61,1.17 -8.56,-2.78 -2.23,-3.07'
_MEDAL_DIAMOND = '0,-9 8,-2.5 0,9 -8,-2.5'


def medal_svg(m, name, size, unit):
    """The medal as SVG, size in the given unit (mm in the reports); the same drawing as the screens' Medal."""
    diamond = m['mark'] == 'diamond'
    shape = (f'<polygon points="{_MEDAL_DIAMOND}" fill="{m["colour"]}" transform="scale(1.35)"/>'
             f'<line x1="-10.8" y1="-3.4" x2="10.8" y2="-3.4" stroke="{m["face"]}" stroke-width="1.2"/>' if diamond
             else f'<polygon points="{_MEDAL_STAR}" fill="{m["colour"]}" transform="scale(1.25)"/>')
    return (f'<svg class="medal" width="{size}{unit}" height="{size}{unit}" viewBox="-25 -25 50 50" role="img" '
            f'aria-label="{name} medal" style="vertical-align:middle;flex:none"><circle r="24" fill="{m["colour"]}"/>'
            f'<circle r="18.5" fill="{m["face"]}"/>{shape}</svg>')


@register.filter
def medal(name, size=5):
    """The medal for a level name (Bronze to Diamond), size in mm. An SVG, so it prints the same in either PDF
    renderer; empty for an unknown name."""
    from django.utils.safestring import mark_safe
    from apps.scoring.capability.glossary import medals
    m = medals().get(name)
    return mark_safe(medal_svg(m, name, size, 'mm')) if m else ''


@register.filter
def plain(name):
    """A medal level's earlier name, kept in small text (Silver: Developing)."""
    from apps.scoring.capability.glossary import medals
    return (medals().get(name) or {}).get('plain', '')
