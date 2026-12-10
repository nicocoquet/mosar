import csv
import html
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

from statistics_data import rpct
from statistics_publication import downloads_for, download_prefix
from statistics_scopes import current_scope

BLUES = ["#07558c", "#367fb8", "#67a9df", "#a7d5f5", "#8fc1e8", "#bdddf4", "#4d91c7", "#245f92"]
OPEN = {"open": "#07558c", "restricted": "#a7d5f5"}


def esc(value):
    return html.escape(str(value), quote=True)


def fmt_pct(value, total, lang):
    value = rpct(value, total)
    return f"{value} %" if lang == "fr" else f"{value}%"


def icon(ext):
    """Inline decorative SVG; the format remains accessible HTML text below."""
    shapes = {
        "csv": '<path d="M8 3h19l11 11v31H8z"/><path d="M27 3v11h11"/><path d="M15 23h16M15 29h16M15 35h11"/>',
        "xlsx": '<rect x="8" y="5" width="30" height="39" rx="2"/><path d="M8 17h30M8 27h30M8 37h30M23 17v27"/>',
        "jpg": '<rect x="6" y="7" width="34" height="34" rx="3"/><circle cx="17" cy="17" r="3"/><path d="m9 35 11-11 7 7 5-5 6 9"/>',
        "svg": '<path d="M8 3h19l11 11v31H8z"/><path d="M27 3v11h11"/><circle cx="16" cy="33" r="2"/><circle cx="30" cy="23" r="2"/><circle cx="30" cy="37" r="2"/><path d="M18 32c5-11 10-10 10-9M18 34c5 7 9 5 10 3"/>',
    }
    return (
        '<span class="chart-download-icon" aria-hidden="true">'
        '<svg viewBox="0 0 46 48" focusable="false" fill="none" '
        'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        + shapes[ext] + '</svg></span>'
    )


def actions(chart_id, lang):
    """Group downloads by dataset or chart, including composite cards."""
    base = download_prefix(lang)
    scope = current_scope()

    if chart_id == "annee-creation":
        groups = [
            ("Données (années)" if lang == "fr" else "Data (years)", "annee-creation", ("csv", "xlsx")),
            ("Données (décennies)" if lang == "fr" else "Data (decades)", "annee-creation-decennies", ("csv", "xlsx")),
            ("Graphique" if lang == "fr" else "Chart", "annee-creation", ("jpg", "svg")),
        ]
    elif chart_id == "disciplines-revues":
        groups = [
            ("Données (secteurs)" if lang == "fr" else "Data (sectors)", "secteurs-revues", ("csv", "xlsx")),
            ("Données (disciplines)" if lang == "fr" else "Data (disciplines)", "disciplines-revues", ("csv", "xlsx")),
            ("Graphique (secteurs)" if lang == "fr" else "Chart (sectors)", "secteurs-revues", ("jpg", "svg")),
            ("Graphique (disciplines)" if lang == "fr" else "Chart (disciplines)", "disciplines-revues", ("jpg", "svg")),
        ]
    else:
        groups = [
            ("Données" if lang == "fr" else "Data", chart_id, ("csv", "xlsx")),
            ("Graphique" if lang == "fr" else "Chart", chart_id, ("jpg", "svg")),
        ]

    result = []
    for label, file_id, formats in groups:
        links = []
        for ext in formats:
            description = (
                "Télécharger " + label.lower() if lang == "fr"
                else "Download " + label.lower()
            )
            download = f'download="{scope}-{file_id}.{ext}"' if scope else "download"
            links.append(
                f'<a class="chart-download" href="{base}{file_id}.{ext}" {download} '
                f'aria-label="{esc(description)} ({ext.upper()})" '
                f'title="{esc(description)} ({ext.upper()})">'
                f'{icon(ext)}<span class="chart-download-format">{ext.upper()}</span></a>'
            )
        result.append(
            '<div class="chart-actions-row">'
            f'<span class="chart-actions-label">{esc(label)} :</span>'
            '<div class="chart-actions-formats">' + "".join(links) + '</div></div>'
        )
    return '<div class="chart-actions">' + "".join(result) + '</div>'


def pie_legend(labels, values, lang, sort_by_count=True):
    """HTML legend, sorted visually without altering sector positions or colors."""
    total = sum(values)
    items = list(enumerate(zip(labels, values)))
    if sort_by_count:
        items.sort(key=lambda item: -item[1][1])  # stable on ties
    entries = []
    for i, (label, value) in items:
        entries.append(
            f'<span class="chart-legend-item"><span class="chart-legend-swatch" '
            f'style="background:{BLUES[i % len(BLUES)]}" aria-hidden="true"></span>'
            f'<span>{esc(label)} — {value} ({fmt_pct(value, total, lang)})</span></span>'
        )
    return '<div class="chart-legend" role="group" aria-label="' + ('Légende' if lang == 'fr' else 'Legend') + '">' + ''.join(entries) + '</div>'


def stacked_legend(series, lang):
    entries = [
        f'<span class="chart-legend-item"><span class="chart-legend-swatch" '
        f'style="background:{color}" aria-hidden="true"></span><span>{esc(label)}</span></span>'
        for label, key, color in series
    ]
    return '<div class="chart-legend" role="group" aria-label="' + ('Légende' if lang == 'fr' else 'Legend') + '">' + ''.join(entries) + '</div>'


def pie_svg(labels, values, lang):
    total = sum(values)
    cx, cy, radius = 180, 180, 140
    angle = 0
    parts = []
    for i, (label, value) in enumerate(zip(labels, values)):
        sweep = value * 360 / total
        a1 = math.radians(angle - 90)
        a2 = math.radians(angle + sweep - 90)
        x1, y1 = cx + radius * math.cos(a1), cy + radius * math.sin(a1)
        x2, y2 = cx + radius * math.cos(a2), cy + radius * math.sin(a2)
        large = 1 if sweep > 180 else 0
        color = BLUES[i % len(BLUES)]
        detail = f"{label} : {value} revues ({fmt_pct(value, total, lang)})" if lang == "fr" else f"{label}: {value} journals ({fmt_pct(value, total, lang)})"
        parts.append(f'<g class="chart-tooltip-target" tabindex="0" role="button" aria-label="{esc(detail)}" data-tooltip-label="{esc(label)}" data-tooltip-count="{value}" data-tooltip-percent="{rpct(value, total)}"><path d="M {cx},{cy} L {x1:.2f},{y1:.2f} A {radius},{radius} 0 {large},1 {x2:.2f},{y2:.2f} Z" fill="{color}" stroke="#fff" stroke-width="2"/></g>')
        mid = math.radians(angle + sweep / 2 - 90)
        tx, ty = cx + radius * .62 * math.cos(mid), cy + radius * .62 * math.sin(mid)
        if sweep >= 18:
            parts.append(f'<text x="{tx:.1f}" y="{ty:.1f}" text-anchor="middle" pointer-events="none" style="font:700 14px Arial;fill:#08264a"><tspan x="{tx:.1f}">{value}</tspan><tspan x="{tx:.1f}" dy="18">{fmt_pct(value,total,lang)}</tspan></text>')
        angle += sweep

    return f'<svg style="display:block;width:100%;max-width:540px;height:auto" viewBox="0 0 360 360">' + "".join(parts) + "</svg>"


def absolute_stack_ticks(maximum):
    """Integer ticks, approximately six intervals, including zero."""
    import math
    target = max(1, maximum / 6)
    magnitude = 10 ** math.floor(math.log10(target))
    step = int(next(magnitude * n for n in (1, 2, 2.5, 5, 10) if magnitude * n >= target))
    step = max(1, step)
    ceiling = max(step, math.ceil(maximum / step) * step)
    return list(range(0, ceiling + 1, step))


def stacked_svg(categories, series, values, lang, percent=False, average=None):
    width, height, left, right, top, bottom = 900, 420, 70, 30, 30, 55
    plot_width = width - left - right
    plot_height = height - top - bottom
    gap = plot_width / max(len(categories), 1)
    bar_width = min(115, gap * .62)
    max_total = max(sum(values[c].values()) for c in categories) if categories else 1
    parts = []
    if not percent:
        ticks = absolute_stack_ticks(max_total)
        max_total = ticks[-1]
        axis_label = 'Nombre de revues' if lang == 'fr' else 'Number of journals'
        parts.append(f'<text x="{left}" y="18" style="font:13px Arial;fill:#08264a">{axis_label}</text>')
        for tick in ticks:
            y = top + plot_height * (1 - tick / max_total)
            parts.append(f'<line x1="{left}" y1="{y:.1f}" x2="{width-right}" y2="{y:.1f}" stroke="#dce7f2"/>')
            parts.append(f'<text x="{left-9}" y="{y+4:.1f}" text-anchor="end" style="font:12px Arial;fill:#08264a">{tick}</text>')

    for i, category in enumerate(categories):
        x = left + i * gap + (gap - bar_width) / 2
        base = top + plot_height
        total = sum(values[category].values())
        for label, key, color in series:
            value = values[category].get(key, 0)
            height_value = plot_height * (value / total if percent and total else value / max_total)
            y = base - height_value
            detail = f"{category} — {label} : {value} revues ({fmt_pct(value, total, lang)})" if lang == "fr" else f"{category} — {label}: {value} journals ({fmt_pct(value, total, lang)})"
            parts.append(f'<g class="chart-tooltip-target" tabindex="0" role="button" aria-label="{esc(detail)}" data-tooltip-label="{esc(category + " — " + label)}" data-tooltip-count="{value}" data-tooltip-percent="{rpct(value, total)}"><rect x="{x:.1f}" y="{y:.1f}" width="{bar_width:.1f}" height="{height_value:.1f}" fill="{color}"/></g>')
            text = fmt_pct(value, total, lang) if percent else str(value)
            if height_value > 25:
                text_color = "#fff" if key == "open" else "#08264a"
                parts.append(f'<text x="{x+bar_width/2:.1f}" y="{y+height_value/2+5:.1f}" text-anchor="middle" style="font:700 14px Arial;fill:{text_color}">{text}</text>')
            base = y
        tx = x + bar_width / 2
        parts.append(f'<text x="{tx:.1f}" y="{top+plot_height+22}" text-anchor="middle" style="font:13px Arial;fill:#08264a">{esc(category)}</text>')

    parts.append(f'<line x1="{left}" y1="{top+plot_height}" x2="{width-right}" y2="{top+plot_height}" stroke="#dce7f2"/>')
    if average is not None and percent:
        ay = top + plot_height * (1 - average)
        opened = round(average * 100)
        # Keep the rate outside the plot, immediately before the reference line.
        parts.append(
            f'<line x1="{left}" y1="{ay:.1f}" x2="{width-right}" y2="{ay:.1f}" '
            f'stroke="#b74f17" stroke-width="2" stroke-dasharray="7 5"/>'
            f'<text x="{left-9}" y="{ay+4:.1f}" text-anchor="end" '
            f'style="font:700 13px Arial;fill:#b74f17">{opened} %</text>'
        )

    return f'<svg style="display:block;width:100%;max-width:900px;height:auto" viewBox="0 0 {width} {height}">' + "".join(parts) + "</svg>"





SECTOR_COLORS = ("#07558c", "#a7d5f5", "#4d91c7")


def sector_horizontal_svg(labels, values, lang):
    """One proportional bar, with a third exclusive mixed-sector category."""
    total = sum(values)
    width, height, left, right = 960, 90, 10, 10
    plot_width = width - left - right
    x = left
    parts = []
    for index, (label, value) in enumerate(zip(labels, values)):
        segment_width = plot_width * value / total if total else 0
        percentage = rpct(value, total)
        detail = (f"{label} : {value} revues ({percentage} %)" if lang == "fr"
                  else f"{label}: {value} journals ({percentage}%)")
        parts.append(
            f'<g class="chart-tooltip-target" tabindex="0" role="button" '
            f'aria-label="{esc(detail)}" data-tooltip-label="{esc(label)}" '
            f'data-tooltip-count="{value}" data-tooltip-percent="{percentage}">'
            f'<rect x="{x:.2f}" y="15" width="{segment_width:.2f}" height="52" '
            f'fill="{SECTOR_COLORS[index]}"/>'
        )
        if segment_width >= 52:
            ink = "#08264a" if index == 1 else "#fff"
            parts.append(
                f'<text x="{x + segment_width / 2:.2f}" y="46" '
                f'text-anchor="middle" pointer-events="none" '
                f'style="font:700 16px Arial;fill:{ink}">{percentage} %</text>'
            )
        parts.append("</g>")
        x += segment_width
    title = ("Répartition par secteur scientifique" if lang == "fr"
             else "Distribution by scientific sector")
    return (f'<svg role="img" aria-label="{esc(title)}" '
            f'style="display:block;width:100%;max-width:960px;height:auto" '
            f'viewBox="0 0 {width} {height}">' + "".join(parts) + "</svg>")


def export_jpg_sector_horizontal(chart_id, labels, values, lang="fr"):
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    total = sum(values)
    fig, ax = plt.subplots(figsize=(11, 2.1), dpi=150)
    left = 0
    for index, (label, value) in enumerate(zip(labels, values)):
        percentage = 100 * value / total if total else 0
        ax.barh([""], [percentage], left=left, color=SECTOR_COLORS[index], height=.55, label=label)
        if percentage >= 6:
            ax.text(left + percentage / 2, 0, f"{rpct(value, total)} %",
                    ha="center", va="center", fontweight="bold",
                    color="#08264a" if index == 1 else "white")
        left += percentage
    ax.set_xlim(0, 100)
    ax.set_yticks([])
    ax.legend(loc="upper center", bbox_to_anchor=(.5, 1.4), ncol=3)
    fig.tight_layout()
    fig.savefig(destination / f"{chart_id}.jpg", facecolor="white", bbox_inches="tight")
    plt.close(fig)


def periodicity_display_labels(lang):
    """Ordered presentation labels, independent of source category keys."""
    if lang == "fr":
        return (
            "Plus de 4 nᵒˢ/an", "Trimestriel (4 nᵒˢ/an)",
            "Quadrimestriel (3 nᵒˢ/an)", "Semestriel (2 nᵒˢ/an)",
            "Annuel (1 nᵒ/an)", "Autre (un numéro tous les deux ans ou un à deux nᵒˢ/an)",
            "Parution continue", "Parution irrégulière",
        )
    return (
        "More than 4 issues/year", "Quarterly (4 issues/year)",
        "Three issues/year", "Semiannual (2 issues/year)",
        "Annual (1 issue/year)", "Other (one issue every two years or one to two issues/year)",
        "Continuous publication", "Irregular publication",
    )


def periodicity_legend(lang):
    """Frequency-ordered legend without numerical counts."""
    labels = periodicity_display_labels(lang)
    entries = []
    for i, label in enumerate(labels):
        if lang == "fr":
            label = (esc(label).replace("nᵒˢ", "n<sup>os</sup>")
                     .replace("nᵒ", "n<sup>o</sup>"))
        else:
            label = esc(label)
        entries.append(
            f'<span class="chart-legend-item"><span class="chart-legend-swatch" '
            f'style="background:{BLUES[i]}" aria-hidden="true"></span><span>{label}</span></span>'
        )
    return '<div class="chart-legend" role="group" aria-label="' + ('Légende' if lang == 'fr' else 'Legend') + '">' + ''.join(entries) + '</div>'


def periodicity_treemap_rectangles(values, width=920, height=450):
    """Binary treemap: exact area shares, stable order by size for layout only."""
    items = sorted(enumerate(values), key=lambda pair: (-pair[1], pair[0]))
    result = {}
    def partition(group, x, y, w, h):
        if not group:
            return
        if len(group) == 1:
            result[group[0][0]] = (x, y, w, h)
            return
        total = sum(value for _, value in group)
        if not total:
            return
        half = total / 2
        cut = 1
        running = group[0][1]
        while cut < len(group) - 1 and abs(running + group[cut][1] - half) < abs(running - half):
            running += group[cut][1]
            cut += 1
        share = running / total
        if w >= h:
            partition(group[:cut], x, y, w * share, h)
            partition(group[cut:], x + w * share, y, w * (1 - share), h)
        else:
            partition(group[:cut], x, y, w, h * share)
            partition(group[cut:], x, y + h * share, w, h * (1 - share))
    partition(items, 0, 0, width, height)
    return result



def _treemap_percentages(values):
    total = sum(values)
    exact = [100 * value / total if total else 0 for value in values]
    rounded = [math.floor(value) for value in exact]
    for i in sorted(range(len(values)), key=lambda i: (-(exact[i] - rounded[i]), i))[:100 - sum(rounded) if total else 0]:
        rounded[i] += 1
    return rounded


def _treemap_layout(values, width=920, height=450):
    """Keep tiny positive values visible; all rectangles remain interactive."""
    # Reserve at least 0.35% of the canvas for each positive category.
    # This is a visual minimum, not a modification of statistical values.
    total = sum(values)
    floor = total * .0035
    display = [max(value, floor) if value else 0 for value in values]
    return periodicity_treemap_rectangles(display, width, height)


def category_treemap_svg(labels, values, lang, description, periodicity=False):
    width, height = 960, 490
    rects = _treemap_layout(values)
    rounded = _treemap_percentages(values)
    parts = []
    for i, (label, count) in enumerate(zip(labels, values)):
        if not count or i not in rects:
            continue
        rx, ry, rw, rh = rects[i]
        x, y = rx + 20, ry + 20
        color = BLUES[i % len(BLUES)]
        detail = f"{label} : {count} revues ({rounded[i]} %)" if lang == "fr" else f"{label}: {count} journals ({rounded[i]}%)"
        parts.append(
            f'<g class="chart-tooltip-target" tabindex="0" role="button" '
            f'aria-label="{esc(detail)}" data-tooltip-label="{esc(label)}" '
            f'data-tooltip-count="{count}" data-tooltip-percent="{rounded[i]}">'
            f'<rect x="{x:.2f}" y="{y:.2f}" width="{rw:.2f}" height="{rh:.2f}" '
            f'fill="{color}" stroke="#fff" stroke-width="2"/>'
        )
        # Only show text when it fits, otherwise the tooltip is authoritative.
        if (rw >= 115 and rh >= 70) or (rw >= 42 and rh >= 130):
            text_color = "#fff" if i % len(BLUES) in (0, 1, 7) else "#08264a"
            cx, cy = x + rw / 2, y + rh / 2
            import textwrap
            fragments = label.split(" (", 1) if periodicity and " (" in label else [label]
            if len(fragments) == 2:
                fragments[1] = "(" + fragments[1]
            lines = []
            for fragment in fragments:
                lines.extend(textwrap.wrap(fragment, width=max(9, int(rw / 9)), break_long_words=False) or [fragment])
            vertical = False
            if (len(lines) * 18 + 28 > rh or any(len(line) * 8 > rw - 12 for line in lines)) and rw >= 42 and rh >= 130:
                lines = []
                for fragment in fragments:
                    lines.extend(textwrap.wrap(fragment, width=max(9, int(rh / 9)), break_long_words=False) or [fragment])
                vertical = len(lines) * 18 + 28 <= rw - 8 and all(len(line) * 8 <= rh - 14 for line in lines)
            if vertical or (len(lines) * 18 + 28 <= rh - 8 and all(len(line) * 8 <= rw - 12 for line in lines)):
                transform = f' transform="rotate(-90 {cx:.2f} {cy:.2f})"' if vertical else ""
                parts.append(f'<g{transform} pointer-events="none">')
                first_y = cy - (len(lines) * 18 + 22) / 2 + 14
                for j, line in enumerate(lines):
                    parts.append(f'<text x="{cx:.2f}" y="{first_y+j*18:.2f}" text-anchor="middle" style="font:700 14px Arial;fill:{text_color}">{esc(line)}</text>')
                parts.append(f'<text x="{cx:.2f}" y="{first_y+len(lines)*18+7:.2f}" text-anchor="middle" style="font:700 16px Arial;fill:{text_color}">{rounded[i]} %</text>')
                parts.append('</g>')
        parts.append('</g>')
    return f'<svg aria-label="{esc(description)}" style="display:block;width:100%;max-width:960px;height:auto" viewBox="0 0 {width} {height}">' + "".join(parts) + '</svg>'


def periodicity_treemap_svg(values, lang):
    description = "Périodicité de publication" if lang == "fr" else "Publication frequency"
    return category_treemap_svg(periodicity_display_labels(lang), values, lang, description, periodicity=True)


def export_jpg_category_treemap(chart_id, labels, values, lang="fr"):
    from matplotlib.patches import Rectangle
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    rects = _treemap_layout(values)
    rounded = _treemap_percentages(values)
    fig, ax = plt.subplots(figsize=(12, 6), dpi=150)
    for i, (label, count) in enumerate(zip(labels, values)):
        if not count or i not in rects:
            continue
        x, y, w, h = rects[i]
        ax.add_patch(Rectangle((x, y), w, h, facecolor=BLUES[i % len(BLUES)], edgecolor="white", linewidth=2))
        if (w >= 115 and h >= 70) or (w >= 42 and h >= 130):
            import textwrap
            color = "white" if i % len(BLUES) in (0, 1, 7) else "#08264a"
            periodicity = chart_id == "periodicite-revues"
            fragments = label.split(" (", 1) if periodicity and " (" in label else [label]
            if len(fragments) == 2:
                fragments[1] = "(" + fragments[1]
            lines = []
            for fragment in fragments:
                lines.extend(textwrap.wrap(fragment, width=max(9, int(w / 9)), break_long_words=False) or [fragment])
            vertical = False
            if (len(lines)*18+28 > h or any(len(line)*8 > w-12 for line in lines)) and w >= 42 and h >= 130:
                lines = []
                for fragment in fragments:
                    lines.extend(textwrap.wrap(fragment, width=max(9, int(h / 9)), break_long_words=False) or [fragment])
                vertical = len(lines)*18+28 <= w-8 and all(len(line)*8 <= h-14 for line in lines)
            if vertical or (len(lines)*18+28 <= h-8 and all(len(line)*8 <= w-12 for line in lines)):
                rotation = 90 if vertical else 0
                ax.text(x+w/2, y+h/2-12, chr(10).join(lines), ha="center", va="center", fontsize=10, color=color, fontweight="bold", rotation=rotation)
                ax.text(x+w/2, y+h/2+max(18, len(lines)*9), f"{rounded[i]} %", ha="center", va="center", fontsize=12, color=color, fontweight="bold", rotation=rotation)
    ax.set_xlim(0, 920)
    ax.set_ylim(450, 0)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout(pad=.2)
    fig.savefig(destination / f"{chart_id}.jpg", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def export_jpg_periodicity_treemap(chart_id, values, lang="fr"):
    export_jpg_category_treemap(chart_id, periodicity_display_labels(lang), values, lang)


def format_horizontal_svg(labels, values, lang):
    total = sum(values)
    rounded = _treemap_percentages(values)
    width, height, left, top, bar_width, bar_height = 960, 110, 25, 25, 910, 56
    x = left
    parts = []
    for i, (label, value) in enumerate(zip(labels, values)):
        w = bar_width * value / total if total else 0
        detail = f"{label} : {value} revues ({rounded[i]} %)" if lang == "fr" else f"{label}: {value} journals ({rounded[i]}%)"
        parts.append(f'<g class="chart-tooltip-target" tabindex="0" role="button" aria-label="{esc(detail)}" data-tooltip-label="{esc(label)}" data-tooltip-count="{value}" data-tooltip-percent="{rounded[i]}"><rect x="{x:.2f}" y="{top}" width="{w:.2f}" height="{bar_height}" fill="{BLUES[i]}"/>')
        if w >= 34:
            color = "#fff" if i in (0, 1) else "#08264a"
            parts.append(f'<text x="{x+w/2:.2f}" y="{top+bar_height/2+5}" text-anchor="middle" pointer-events="none" style="font:700 14px Arial;fill:{color}">{rounded[i]} %</text>')
        parts.append('</g>')
        x += w
    return f'<svg aria-label="{esc("Formats de publication" if lang == "fr" else "Publication formats")}" style="display:block;width:100%;max-width:960px;height:auto" viewBox="0 0 {width} {height}">' + "".join(parts) + '</svg>'


def export_jpg_format_horizontal(chart_id, labels, values, lang="fr"):
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    total = sum(values)
    rounded = _treemap_percentages(values)
    fig, ax = plt.subplots(figsize=(10, 2.2), dpi=150)
    x = 0
    for i, (label, value) in enumerate(zip(labels, values)):
        pct = 100 * value / total if total else 0
        ax.barh([0], [pct], left=x, height=.55, color=BLUES[i], label=label)
        if pct >= 3.7:
            ax.text(x+pct/2, 0, f"{rounded[i]} %", ha="center", va="center", color="white" if i in (0, 1) else "#08264a", fontweight="bold", fontsize=10)
        x += pct
    ax.set_xlim(0, 100)
    ax.set_yticks([])
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.05), fontsize=8, ncol=1)
    fig.tight_layout()
    fig.savefig(destination / f"{chart_id}.jpg", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def simple_category_legend(labels, lang):
    return '<div class="chart-legend" role="group" aria-label="' + ("Légende" if lang == "fr" else "Legend") + '">' + "".join(
        f'<span class="chart-legend-item"><span class="chart-legend-swatch" style="background:{BLUES[i]}" aria-hidden="true"></span><span>{esc(label)}</span></span>'
        for i, label in enumerate(labels)
    ) + '</div>'



def structure_type_horizontal_svg(labels, values, lang):
    """One horizontal 100% bar per editorial structure, like format access."""
    total = sum(values)
    percentages = _treemap_percentages(values)
    width, left, right, top, row_height, bottom = 960, 205, 25, 20, 70, 20
    height = top + len(labels) * row_height + bottom
    plot_width = width - left - right
    parts = []
    for i, (label, count) in enumerate(zip(labels, values)):
        y = top + i * row_height
        lines = structure_access_display_lines(label, lang)
        if len(lines) == 1 and len(label) > 24:
            import textwrap
            lines = textwrap.wrap(label, width=24, break_long_words=False)
        first_y = y + 30 - (len(lines) - 1) * 17 / 2
        for j, line in enumerate(lines):
            parts.append(f'<text x="12" y="{first_y+j*17:.1f}" style="font:14px Arial;fill:#08264a">{esc(line)}</text>')
        w = plot_width * count / total if total else 0
        detail = f"{label} : {count} revues ({percentages[i]} %)" if lang == "fr" else f"{label}: {count} journals ({percentages[i]}%)"
        parts.append(f'<g class="chart-tooltip-target" tabindex="0" role="button" aria-label="{esc(detail)}" data-tooltip-label="{esc(label)}" data-tooltip-count="{count}" data-tooltip-percent="{percentages[i]}"><rect x="{left}" y="{y+5}" width="{w:.2f}" height="40" fill="{BLUES[i % len(BLUES)]}"/>')
        if w >= 42:
            color = "#fff" if i % len(BLUES) in (0, 1, 7) else "#08264a"
            parts.append(f'<text x="{left+w/2:.2f}" y="{y+30}" text-anchor="middle" pointer-events="none" style="font:700 14px Arial;fill:{color}">{percentages[i]} %</text>')
        parts.append('</g>')
    return f'<svg aria-label="{esc("Structures éditoriales" if lang == "fr" else "Editorial structures")}" style="display:block;width:100%;max-width:960px;height:auto" viewBox="0 0 {width} {height}">' + "".join(parts) + '</svg>'


def export_jpg_structure_types(chart_id, labels, values, lang="fr"):
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    total = sum(values)
    percentages = _treemap_percentages(values)
    fig, ax = plt.subplots(figsize=(11, max(3.5, len(labels)*.8)), dpi=150)
    widths = [100 * v / total if total else 0 for v in values]
    bars = ax.barh(labels, widths, color=[BLUES[i % len(BLUES)] for i in range(len(labels))], height=.62)
    for i, bar in enumerate(bars):
        if widths[i] >= 6:
            ax.text(widths[i]/2, bar.get_y()+bar.get_height()/2, f"{percentages[i]} %", ha="center", va="center", fontsize=10, color="white" if i % len(BLUES) in (0, 1, 7) else "#08264a", fontweight="bold")
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    fig.tight_layout()
    fig.savefig(destination / f"{chart_id}.jpg", facecolor="white", bbox_inches="tight")
    plt.close(fig)


def rights_legend(labels, lang):
    """Legend for the three distinct rights categories, without counts."""
    names = (
        ("Licence Creative Commons (CC)", "Tous droits réservés (DR)",
         "Licence variable (CC ou DR)")
        if lang == "fr" else
        ("Creative Commons licence (CC)", "All rights reserved (DR)",
         "Variable licence (CC or all rights reserved)")
    )
    return '<div class="chart-legend" role="group" aria-label="' + ("Légende" if lang == "fr" else "Legend") + '">' + "".join(
        f'<span class="chart-legend-item"><span class="chart-legend-swatch" style="background:{BLUES[i % len(BLUES)]}" aria-hidden="true"></span><span>{esc(name)}</span></span>'
        for i, name in enumerate(names)
    ) + '</div>'


def rights_horizontal_svg(labels, values, lang):
    """Single 100% stacked bar, with native SVG tooltips and keyboard focus."""
    total = sum(values)
    width, height, left, top, bar_width, bar_height = 960, 110, 25, 25, 910, 56
    x = left
    parts = []
    # Largest-remainder rounding: displayed integers sum to exactly 100.
    exact = [100 * v / total if total else 0 for v in values]
    rounded = [math.floor(v) for v in exact]
    remainder = 100 - sum(rounded) if total else 0
    for i in sorted(range(len(values)), key=lambda i: (-(exact[i] - rounded[i]), i))[:remainder]:
        rounded[i] += 1
    for i, (label, value) in enumerate(zip(labels, values)):
        w = bar_width * value / total if total else 0
        color = BLUES[i % len(BLUES)]
        display_label = ("Licence variable (CC ou DR)" if lang == "fr" else "Variable licence (CC or all rights reserved)") if i == 2 else label
        detail = f"{display_label} : {value} revues ({rounded[i]} %)" if lang == "fr" else f"{display_label}: {value} journals ({rounded[i]}%)"
        parts.append(f'<g class="chart-tooltip-target" tabindex="0" role="button" aria-label="{esc(detail)}" data-tooltip-label="{esc(display_label)}" data-tooltip-count="{value}" data-tooltip-percent="{rounded[i]}"><rect x="{x:.2f}" y="{top}" width="{w:.2f}" height="{bar_height}" fill="{color}"/>')
        if w >= 34:
            text_color = "#fff" if i in (0, 2) else "#08264a"
            parts.append(f'<text x="{x+w/2:.2f}" y="{top+bar_height/2+5}" text-anchor="middle" pointer-events="none" style="font:700 14px Arial;fill:{text_color}">{rounded[i]} %</text>')
        parts.append('</g>')
        x += w
    return f'<svg aria-label="{esc("Répartition des droits de réutilisation" if lang == "fr" else "Reuse rights distribution")}" style="display:block;width:100%;max-width:960px;height:auto" viewBox="0 0 {width} {height}">' + "".join(parts) + "</svg>"


def export_jpg_rights_horizontal(chart_id, labels, values, lang="fr"):
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    total = sum(values)
    exact = [100 * v / total if total else 0 for v in values]
    rounded = [math.floor(v) for v in exact]
    remainder = 100 - sum(rounded) if total else 0
    for i in sorted(range(len(values)), key=lambda i: (-(exact[i] - rounded[i]), i))[:remainder]:
        rounded[i] += 1
    fig, ax = plt.subplots(figsize=(10, 2.2), dpi=150)
    x = 0
    for i, (label, value) in enumerate(zip(labels, values)):
        pct = 100 * value / total if total else 0
        ax.barh([0], [pct], left=x, height=.55, color=BLUES[i % len(BLUES)], label=label)
        if pct >= 3.7:
            ax.text(x + pct/2, 0, f"{rounded[i]} %", ha="center", va="center",
                    color="white" if i in (0, 2) else "#08264a", fontweight="bold", fontsize=10)
        x += pct
    ax.set_xlim(0, 100)
    ax.set_yticks([])
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.05), fontsize=8, ncol=1)
    fig.tight_layout()
    fig.savefig(destination / f"{chart_id}.jpg", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def structure_access_display_lines(category, lang):
    """Presentation-only labels; preserve original category keys and exports."""
    if lang == "fr":
        if category == "Organisme public de recherche":
            return ("Organisme public", "de recherche")
        if category == "Coédition éditeur privé & structure publique ou associative":
            return ("Éditeur privé/", "structure publique", "ou associative")
    return (category,)


def structure_access_horizontal_svg(categories, series, values, lang, description=None, wide_labels=False):
    """100% horizontal stacked bars, ordered by exact open-access rate."""
    width, left, right, top, row_height, bottom = 960, 205, 25, 20, 70, 20
    if wide_labels:
        left = 300
    height = top + row_height * len(categories) + bottom
    plot_width = width - left - right
    parts = []
    for i, category in enumerate(categories):
        y = top + i * row_height
        total = sum(values[category].values())
        open_count = values[category].get("open", 0)
        open_pct = round(100 * open_count / total) if total else 0
        percentages = {"open": open_pct, "restricted": 100 - open_pct if total else 0}
        lines = structure_access_display_lines(category, lang)
        if wide_labels:
            import textwrap
            lines = textwrap.wrap(category, width=34)
        line_height = 17
        first_y = y + 30 - (len(lines) - 1) * line_height / 2
        tspans = "".join(f'<tspan x="20" y="{first_y+j*line_height:.1f}">{esc(line)}</tspan>' for j, line in enumerate(lines))
        parts.append(f'<text text-anchor="start" style="font:14px Arial;fill:#08264a">{tspans}</text>')
        x = left
        for label, key, color in series:
            count = values[category].get(key, 0)
            segment_width = plot_width * count / total if total else 0
            parts.append(f'<g class="chart-tooltip-target" tabindex="0" role="button" aria-label="{esc(category)} — {esc(label)} : {count} ({percentages[key]} %)" data-tooltip-label="{esc(category)} — {esc(label)}" data-tooltip-count="{count}" data-tooltip-percent="{percentages[key]}"><rect x="{x:.2f}" y="{y+5}" width="{segment_width:.2f}" height="40" fill="{color}"/>')
            if segment_width >= 38:
                color_text = "#fff" if key == "open" else "#08264a"
                parts.append(f'<text x="{x+segment_width/2:.2f}" y="{y+30}" text-anchor="middle" pointer-events="none" style="font:700 14px Arial;fill:{color_text}">{percentages[key]} %</text>')
            parts.append('</g>')
            x += segment_width
    return f'<svg aria-label="{esc(description or ("Accès ouvert et restreint par structure éditoriale" if lang == "fr" else "Open and restricted access by editorial structure"))}" style="display:block;width:100%;max-width:960px;height:auto" viewBox="0 0 {width} {height}">' + "".join(parts) + "</svg>"


def export_jpg_structure_horizontal(chart_id, categories, series, values, lang="fr", consistent_percent=False, wide_labels=False):
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(11, max(3.5, len(categories) * .8)), dpi=150)
    display_labels = ["\\n".join(structure_access_display_lines(category, lang)) for category in categories]
    if wide_labels:
        import textwrap
        display_labels = ["\n".join(textwrap.wrap(category, width=34)) for category in categories]
    lefts = [0.0] * len(categories)
    for label, key, color in series:
        widths = []
        for category in categories:
            total = sum(values[category].values())
            widths.append(100 * values[category].get(key, 0) / total if total else 0)
        bars = ax.barh(display_labels, widths, left=lefts, label=label, color=color, height=.62)
        for i, bar in enumerate(bars):
            if widths[i] >= 6:
                total = sum(values[categories[i]].values())
                open_pct = round(100 * values[categories[i]].get("open", 0) / total) if total else 0
                pct = (open_pct if key == "open" else 100 - open_pct) if consistent_percent else round(100 * values[categories[i]].get(key, 0) / total) if total else 0
                ax.text(lefts[i] + widths[i] / 2, bar.get_y() + bar.get_height() / 2,
                        f"{pct} %", ha="center", va="center", fontsize=10,
                        color="white" if key == "open" else "#08264a", fontweight="bold")
        lefts = [a+b for a, b in zip(lefts, widths)]
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.legend()
    fig.tight_layout()
    fig.savefig(destination / f"{chart_id}.jpg", facecolor="white", bbox_inches="tight")
    plt.close(fig)



def creation_decades(year_counts, first=1860, last=2026):
    """Decade totals and yearly means, clipped to the observed display window."""
    decades = []
    for start in range((first // 10) * 10, last + 1, 10):
        lo, hi = max(start, first), min(start + 9, last)
        if lo > hi:
            continue
        total = sum(year_counts.get(y, 0) for y in range(lo, hi + 1))
        decades.append((lo, hi, total, total / (hi - lo + 1)))
    return decades


def creation_axis_years(first, last):
    return sorted({first, last, *range((first + 9) // 10 * 10, last + 1, 10)})


def creation_years_svg(year_counts, lang, first=1860, last=2026):
    width, height, left, right, top, bottom = 960, 350, 50, 25, 30, 45
    plot_width, plot_height = width - left - right, height - top - bottom
    decades = creation_decades(year_counts, first, last)
    maximum = max([year_counts.get(y, 0) for y in range(first, last + 1)] +
                  [mean for _, _, _, mean in decades] + [1])
    ticks = absolute_stack_ticks(maximum)
    maximum = ticks[-1]
    step = plot_width / (last - first + 1)
    baseline = top + plot_height
    parts = [f'<line x1="{left}" y1="{baseline}" x2="{width-right}" y2="{baseline}" stroke="#dce7f2"/>']
    axis_label = "Nombre de revues" if lang == "fr" else "Number of journals"
    parts.append(f'<text x="{left}" y="15" style="font:13px Arial;fill:#08264a">{axis_label}</text>')
    for tick in ticks:
        y = baseline - plot_height * tick / maximum
        parts.append(f'<line x1="{left}" y1="{y:.2f}" x2="{width-right}" y2="{y:.2f}" stroke="#dce7f2"/>')
        parts.append(f'<text x="{left-8}" y="{y+4:.2f}" text-anchor="end" style="font:12px Arial;fill:#08264a">{tick}</text>')
    for lo, hi, count, mean in decades:
        x = left + (lo - first) * step
        h = plot_height * mean / maximum
        label = f"{lo}–{hi} : {count} revues, moyenne {mean:.2f}/an" if lang == "fr" else f"{lo}–{hi}: {count} journals, mean {mean:.2f}/year"
        parts.append(f'<g class="chart-tooltip-target" tabindex="0" role="button" aria-label="{esc(label)}" data-tooltip-label="{lo}–{hi}" data-tooltip-count="{count}" data-tooltip-extra="{esc(("Moyenne annuelle : " if lang == "fr" else "Yearly mean: ") + format(mean, ".2f"))}"><rect x="{x:.2f}" y="{baseline-h:.2f}" width="{(hi-lo+1)*step:.2f}" height="{h:.2f}" fill="#a9d4f1"/></g>')
    for year in range(first, last + 1):
        count = year_counts.get(year, 0)
        if not count:
            continue
        x = left + (year - first) * step
        h = plot_height * count / maximum
        label = f"{year} : {count} revues" if lang == "fr" else f"{year}: {count} journals"
        parts.append(f'<g class="chart-tooltip-target" tabindex="0" role="button" aria-label="{esc(label)}" data-tooltip-label="{year}" data-tooltip-count="{count}"><rect x="{x:.2f}" y="{baseline-h:.2f}" width="{step:.2f}" height="{h:.2f}" fill="#0c598f"/></g>')
    for year in creation_axis_years(first, last):
        x = left + (year - first + .5) * step
        parts.append(f'<text x="{x:.2f}" y="{baseline+25}" text-anchor="middle" style="font:11px Arial;fill:#08264a">{year}</text>')
    description = "Année/décennie de création des revues" if lang == "fr" else "Journal founding year/decade"
    return f'<svg aria-label="{esc(description)}" style="display:block;width:100%;max-width:960px;height:auto" viewBox="0 0 {width} {height}">' + "".join(parts) + '</svg>'


def export_jpg_creation_years(chart_id, year_counts, lang="fr", first=1860, last=2026):
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    years = list(range(first, last + 1))
    counts = [year_counts.get(year, 0) for year in years]
    fig, ax = plt.subplots(figsize=(12, 4.4), dpi=150)
    for lo, hi, total, mean in creation_decades(year_counts, first, last):
        ax.bar((lo + hi) / 2, mean, width=hi-lo+1, color="#a9d4f1", linewidth=0)
    ax.bar(years, counts, width=1.0, color="#0c598f", linewidth=0)
    ax.set_xlim(first - .5, last + .5)
    ax.set_xticks(creation_axis_years(first, last))
    ax.tick_params(axis="x", labelsize=8)
    maximum = max(counts + [mean for _, _, _, mean in creation_decades(year_counts, first, last)] + [1])
    ticks = absolute_stack_ticks(maximum)
    ax.set_ylim(0, ticks[-1])
    ax.set_yticks(ticks)
    ax.set_ylabel("Nombre de revues" if lang == "fr" else "Number of journals")
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#dce7f2", linewidth=0.7)
    fig.tight_layout()
    fig.savefig(destination / f"{chart_id}.jpg", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def quantile_access_svg(labels, grouped, series, lang):
    """One horizontal 100%-stacked bar per quantile class."""
    width, left, right, top, row_height, bottom = 960, 190, 25, 20, 70, 20
    height = top + len(labels) * row_height + bottom
    plot_width = width - left - right
    parts = []
    for i, label in enumerate(labels):
        y = top + i * row_height
        total = sum(grouped[label].values())
        parts.append(f'<text x="12" y="{y+30}" style="font:14px Arial;fill:#08264a">{esc(label)}</text>')
        x = left
        for series_label, key, color in series:
            count = grouped[label].get(key, 0)
            w = plot_width * count / total if total else 0
            open_pct = round(100 * grouped[label].get("open", 0) / total) if total else 0
            percent = open_pct if key == "open" else 100 - open_pct
            detail = f"{label} — {series_label} : {count} revues ({percent} %)" if lang == "fr" else f"{label} — {series_label}: {count} journals ({percent}%)"
            parts.append(f'<g class="chart-tooltip-target" tabindex="0" role="button" aria-label="{esc(detail)}" data-tooltip-label="{esc(label + " — " + series_label)}" data-tooltip-count="{count}" data-tooltip-percent="{percent}"><rect x="{x:.2f}" y="{y+5}" width="{w:.2f}" height="40" fill="{color}"/>')
            if w >= 45:
                text_color = "#fff" if key == "open" else "#08264a"
                parts.append(f'<text x="{x+w/2:.2f}" y="{y+30}" text-anchor="middle" pointer-events="none" style="font:700 14px Arial;fill:{text_color}">{percent} %</text>')
            parts.append('</g>')
            x += w
    return f'<svg aria-label="{esc("Ouverture selon l’ancienneté" if lang == "fr" else "Open access by journal age")}" style="display:block;width:100%;max-width:960px;height:auto" viewBox="0 0 {width} {height}">' + "".join(parts) + '</svg>'



def bar_svg(labels, values):
    width, height, left, right, top, bottom = 960, 430, 55, 25, 25, 95
    plot_width = width - left - right
    plot_height = height - top - bottom
    max_value = max(values) if values else 1
    gap = plot_width / max(len(labels), 1)
    bar_width = max(5, gap * .68)
    parts = []
    for i, (label, value) in enumerate(zip(labels, values)):
        x = left + i * gap + (gap - bar_width) / 2
        bar_height = plot_height * value / max_value
        y = top + plot_height - bar_height
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_width:.1f}" height="{bar_height:.1f}" fill="{BLUES[i % 4]}"/><text x="{x+bar_width/2:.1f}" y="{max(y-5,12):.1f}" text-anchor="middle" style="font:700 12px Arial;fill:#08264a">{value}</text>')
        if len(labels) <= 15 or i % max(1, math.ceil(len(labels) / 12)) == 0:
            parts.append(f'<text x="{x+bar_width/2:.1f}" y="{top+plot_height+18}" text-anchor="end" transform="rotate(-45 {x+bar_width/2:.1f},{top+plot_height+18})" style="font:12px Arial;fill:#08264a">{esc(label)}</text>')
    return f'<svg style="display:block;width:100%;max-width:960px;height:auto" viewBox="0 0 {width} {height}">' + "".join(parts) + "</svg>"


def export_csv(chart_id, headers, rows, lang="fr"):
    """Export the same tabular data as CSV and as a typed Excel workbook."""
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    rows = list(rows)

    with (destination / f"{chart_id}.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(headers)
        writer.writerows(rows)

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Données" if lang == "fr" else "Data"
    sheet.append(list(headers))
    for row in rows:
        sheet.append([_excel_value(value) for value in row])

    header_fill = PatternFill(fill_type="solid", fgColor="08264A")
    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = Font(bold=True, color="FFFFFF")
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        letter = get_column_letter(column[0].column)
        width = min(60, max(12, max(len(str(cell.value or "")) for cell in column) + 2))
        sheet.column_dimensions[letter].width = width
    workbook.save(destination / f"{chart_id}.xlsx")


def _excel_value(value):
    """Keep genuine numbers numeric; leave textual labels unchanged."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    return value


def export_svg(chart_id, svg, lang="fr"):
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    (destination / f"{chart_id}.svg").write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + svg.replace("<svg ", '<svg xmlns="http://www.w3.org/2000/svg" ', 1), encoding="utf-8")


def export_jpg_pie(chart_id, labels, values, lang="fr"):
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(8, 5), dpi=150)
    ax.pie(values, labels=labels, autopct=lambda p: f"{round(p)}%", colors=[BLUES[i % len(BLUES)] for i in range(len(values))], startangle=90)
    ax.axis("equal")
    fig.savefig(destination / f"{chart_id}.jpg", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def export_jpg_bar(chart_id, labels, values, lang="fr"):
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(10, 5), dpi=150)
    ax.bar(range(len(values)), values)
    ax.set_xticks(range(len(labels)), labels, rotation=45, ha="right")
    fig.tight_layout()
    fig.savefig(destination / f"{chart_id}.jpg", facecolor="white")
    plt.close(fig)


def export_jpg_stacked(chart_id, categories, series, values, percent=False, average=None, lang="fr"):
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9, 5), dpi=150)
    bottom = [0] * len(categories)
    for label, key, color in series:
        ys = []
        for category in categories:
            total = sum(values[category].values())
            ys.append(values[category].get(key, 0) * 100 / total if percent and total else values[category].get(key, 0))
        ax.bar(categories, ys, bottom=bottom, label=label, color=color)
        bottom = [a + b for a, b in zip(bottom, ys)]
    if average is not None and percent:
        ax.axhline(average * 100, linestyle="--")
    if not percent:
        ticks = absolute_stack_ticks(max(bottom, default=0))
        ax.set_ylim(0, ticks[-1])
        ax.set_yticks(ticks)
        ax.set_ylabel('Nombre de revues' if lang == 'fr' else 'Number of journals')
        ax.set_axisbelow(True)
        ax.grid(axis='y', color='#dce7f2', linewidth=0.7)
    ax.legend()
    ax.tick_params(axis="x", rotation=30)
    fig.tight_layout()
    fig.savefig(destination / f"{chart_id}.jpg", facecolor="white")
    plt.close(fig)


def distributor_horizontal_svg(labels, values, percentages, lang):
    """Horizontal counts, with the same integer shares as the tabular exports."""
    import textwrap
    width, left, right, top, row_height, bottom = 960, 340, 112, 16, 86, 20
    height = top + row_height * len(labels) + bottom
    plot_width = width - left - right
    maximum = max(values, default=0) or 1
    parts = []
    for i, (label, count, pct) in enumerate(zip(labels, values, percentages)):
        y = top + i * row_height
        lines = textwrap.wrap(label, width=38, break_long_words=False)
        first_y = y + 34 - (len(lines) - 1) * 17 / 2
        for j, line in enumerate(lines):
            parts.append(f'<text x="12" y="{first_y+j*17:.1f}" style="font:14px Arial;fill:#08264a">{esc(line)}</text>')
        w = plot_width * count / maximum
        detail = f"{label} : {count} ({pct} %)"
        parts.append(f'<g class="chart-tooltip-target" tabindex="0" role="button" aria-label="{esc(detail)}" data-tooltip-label="{esc(label)}" data-tooltip-count="{count}" data-tooltip-percent="{pct}"><rect x="{left}" y="{y+9}" width="{w:.2f}" height="40" fill="#0c598f"/><text x="{left+w+8:.2f}" y="{y+34}" style="font:700 14px Arial;fill:#08264a">{count} ({pct} %)</text></g>')
    title = "Diffuseur numérique" if lang == "fr" else "Digital distributor"
    return f'<svg aria-label="{esc(title)}" style="display:block;width:100%;max-width:960px;height:auto" viewBox="0 0 {width} {height}">' + "".join(parts) + "</svg>"


def export_jpg_distributor_horizontal(chart_id, labels, values, percentages, lang="fr"):
    import textwrap
    destination = downloads_for(lang)
    destination.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(11, max(4, len(labels) * 1.0)), dpi=150)
    bars = ax.barh(range(len(labels)), values, color="#0c598f", height=.55)
    ax.set_yticks(range(len(labels)), ["\n".join(textwrap.wrap(label, width=38, break_long_words=False)) for label in labels])
    maximum = max(values, default=0) or 1
    ax.set_xlim(0, maximum * 1.23)
    ax.invert_yaxis()
    ax.set_xticks([])
    for bar, count, pct in zip(bars, values, percentages):
        ax.text(count + maximum * .015, bar.get_y() + bar.get_height()/2, f"{count} ({pct} %)", va="center", fontsize=10, color="#08264a", fontweight="bold")
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(axis="y", length=0)
    fig.tight_layout()
    fig.savefig(destination / f"{chart_id}.jpg", facecolor="white", bbox_inches="tight")
    plt.close(fig)
