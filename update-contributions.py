"""Refresh the CoffeeCamp chart from the public GitHub contribution calendar."""
import argparse
from datetime import date, timedelta
from html import escape
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.request import Request, urlopen

ACCOUNT = 'KamoliddinRaximjonov'
COLORS = ('#eee5d9', '#e3c9af', '#c99873', '#a36e4e', '#784b36')


class CalendarParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells = {}
        self.tooltips = {}
        self.tooltip = None

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        if tag == 'td' and 'data-date' in attrs and 'data-level' in attrs:
            self.cells[attrs['id']] = (date.fromisoformat(attrs['data-date']), int(attrs['data-level']))
        elif tag == 'tool-tip' and attrs.get('for', '').startswith('contribution-day-component'):
            self.tooltip = attrs['for']
            self.tooltips[self.tooltip] = ''

    def handle_data(self, text):
        if self.tooltip is not None:
            self.tooltips[self.tooltip] += text

    def handle_endtag(self, tag):
        if tag == 'tool-tip':
            self.tooltip = None


def read_calendar(html):
    parser = CalendarParser()
    parser.feed(html)
    reported = re.search(r'([\d,]+)\s+contributions?\s+in the last year', html)
    if reported is None or not 364 <= len(parser.cells) <= 367:
        raise ValueError('GitHub did not return a complete public contribution calendar.')

    days = []
    for key, (day, level) in sorted(parser.cells.items(), key=lambda row: row[1][0]):
        tooltip = parser.tooltips.get(key, '')
        match = re.match(r'(No|[\d,]+) contributions? on ', tooltip.strip())
        if not match or not 0 <= level < len(COLORS):
            raise ValueError(f'Incomplete contribution data for {day}.')
        count = 0 if match[1] == 'No' else int(match[1].replace(',', ''))
        days.append((day, count, level))

    since, through = days[0][0], days[-1][0]
    total = sum(count for _, count, _ in days)
    if any(day != since + timedelta(days=index) for index, (day, _, _) in enumerate(days)):
        raise ValueError('Contribution calendar is missing or repeats dates.')
    if total != int(reported[1].replace(',', '')):
        raise ValueError('Daily contributions do not match the GitHub total.')
    return days, since, through, total


def svg_for(days, since, through, total):
    sunday = since - timedelta(days=(since.weekday() + 1) % 7)
    pitch = 17
    width = 1010
    left = 67
    top = 80
    body = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} 259" role="img" aria-labelledby="title">',
        f'<title id="title">{total} GitHub contributions in the last year through {through.isoformat()}</title>',
        '<rect x="1" y="1" width="1008" height="257" rx="17" fill="#fffaf3" stroke="#eee4d7"/>',
        '<g font-family="system-ui,sans-serif" fill="#2f2c26">',
        f'<text x="21" y="33" font-size="20" font-weight="700">{total} contributions in the last year</text>',
        '<g font-size="12" fill="#645b50">',
    ]
    prev_month = None
    for col in range((through - sunday).days // 7 + 1):
        week = sunday + timedelta(weeks=col)
        if week.month != prev_month:
            body.append(f'<text x="{left + col * pitch}" y="{top - 13}">{week:%b}</text>')
            prev_month = week.month
    for row, label in ((1, 'Mon'), (3, 'Wed'), (5, 'Fri')):
        body.append(f'<text x="22" y="{top + row * pitch + 11}">{label}</text>')
    body.append(f'<text x="21" y="231">GitHub snapshot · {through.day} {through:%B %Y}</text>')
    body.append('<text x="849" y="231">Less</text>')
    body.append('<text x="957" y="231">More</text>')
    body.append('</g></g>')
    for offset, color in enumerate(COLORS):
        body.append(f'<rect x="{879 + offset * 14}" y="221" width="11" height="11" rx="2" fill="{color}"/>')
    for day, count, level in days:
        col, row = divmod((day - sunday).days, 7)
        tooltip = escape(f'{day:%d %B %Y}: {count} contribution' + ('s' if count != 1 else ''))
        body.append(f'<rect x="{left + col * pitch}" y="{top + row * pitch}" width="13" height="13" rx="3" fill="{COLORS[level]}"><title>{tooltip}</title></rect>')
    return '\n'.join(body + ['</svg>', ''])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, help='Use saved public HTML for local verification.')
    args = parser.parse_args()
    if args.source:
        html = args.source.read_text()
    else:
        url = f'https://github.com/users/{ACCOUNT}/contributions'
        request = Request(url, headers={'User-Agent': 'CoffeeCamp contribution calendar'})
        with urlopen(request, timeout=20) as response:
            html = response.read().decode('utf-8')

    days, since, through, total = read_calendar(html)
    data = {'total': total, 'through': through.isoformat(),
            'days': [[day.isoformat(), count, level] for day, count, level in days]}
    root = Path(__file__).resolve().parent
    (root / 'coffee-contributions.json').write_text(json.dumps(data, separators=(',', ':')) + '\n')
    (root / 'coffee-contributions.svg').write_text(svg_for(days, since, through, total))
    print(f'{total} contributions across {len(days)} days ending {through}.')


if __name__ == '__main__':
    main()
