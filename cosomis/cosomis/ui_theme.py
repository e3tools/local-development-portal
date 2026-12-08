"""Server-side mirror of the settings.UI_COLOR brand palettes.

The browser gets its colours from the --brand-*, --neutral-* and --color-*
tokens in static/css/custom.css. This mirror is for output that cannot read
CSS variables: generated Word/PDF reports, <meta> theme colours and colours
computed in Python (maps, charts, the CDD funnel). Keep the values in sync
with custom.css.

- `ramp` is a light-to-dark run of seven shades of the brand colour, for
  sequential visuals such as the seven CDD funnel stages.
- `categorical` is ten mutually distinguishable colours for category maps.
- `success` / `warning` / `danger` / `muted_light` / `neutral` are the status
  colours (completed / in progress / error / no data / not started).
"""
from django.conf import settings

DEFAULT_UI_COLOR = 'purs'

# Status colours and categorical palette the platform used before the PURS
# palette; the green, blue and red themes keep them.
_LEGACY_STATUS = {
    'success': '#10b981', 'warning': '#f59e0b', 'danger': '#ef4444',
    'muted_light': '#9ca3af', 'neutral': '#cbd5e1',
}


def _legacy_categorical(primary, primary_darker):
    return [primary, '#ef4444', '#c2410c', '#84cc16', '#f59e0b',
            primary_darker, '#10b981', '#f97316', '#b45309', '#ca8a04']


BRAND_PALETTES = {
    # PURS teal / gold / slate - same identity as the PURS showcase site
    # (SITE_VITRINE_PURS, static/website/css/purs-sobre.css).
    'purs': {
        'primary': '#076e66', 'primary_darker': '#044a42', 'primary_soft': '#e6f3f2',
        'ramp': ['#9fd3cd', '#6bbab2', '#3fa39a', '#0a9688', '#076e66', '#055a54', '#044a42'],
        'categorical': ['#076e66', '#ffd700', '#2c3e50', '#b8860b', '#9fcfca',
                        '#044a42', '#dc3545', '#8a97a0', '#0a9688', '#8a6d00'],
        'success': '#076e66', 'warning': '#b8860b', 'danger': '#dc3545',
        'muted_light': '#8a97a0', 'neutral': '#d5dcdf',
    },
    'green': {
        'primary': '#009639', 'primary_darker': '#00562f', 'primary_soft': '#eaf4ec',
        'ramp': ['#7acc96', '#46b67e', '#1aa15a', '#009639', '#00803a', '#006a37', '#00562f'],
        'categorical': _legacy_categorical('#009639', '#00562f'),
        **_LEGACY_STATUS,
    },
    'blue': {
        'primary': '#4f46e5', 'primary_darker': '#3730a3', 'primary_soft': '#eef2ff',
        'ramp': ['#c7d2fe', '#a5b4fc', '#818cf8', '#6366f1', '#4f46e5', '#4338ca', '#3730a3'],
        'categorical': _legacy_categorical('#4f46e5', '#3730a3'),
        **_LEGACY_STATUS,
    },
    'red': {
        'primary': '#b91c1c', 'primary_darker': '#7f1d1d', 'primary_soft': '#fef2f2',
        'ramp': ['#fecaca', '#fca5a5', '#f87171', '#ef4444', '#dc2626', '#b91c1c', '#7f1d1d'],
        'categorical': _legacy_categorical('#b91c1c', '#7f1d1d'),
        **_LEGACY_STATUS,
    },
}


def brand_palette():
    """Palette for the configured UI_COLOR (PURS when unset or unknown)."""
    return BRAND_PALETTES.get(getattr(settings, 'UI_COLOR', DEFAULT_UI_COLOR),
                              BRAND_PALETTES[DEFAULT_UI_COLOR])
