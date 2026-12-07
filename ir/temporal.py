"""Extract dates and resolve them relative to the publication date."""
import calendar
import re
from datetime import date, datetime, timedelta

# Full and short English month names for the regular expressions.
MONTHS = '|'.join(list(calendar.month_name)[1:] + list(calendar.month_abbr)[1:])
MONTH = rf'(?:{MONTHS})'

# Patterns for dates and relative time expressions in the news articles.
PATTERNS = [
    rf'\b(?:the\s+)?week\s+ended\s+{MONTH}\s+\d{{1,2}}(?:,?\s+\d{{4}})?\b',
    rf'\b(?:first|last)\s+week\s+of\s+{MONTH}(?:\s+\d{{4}})?\b',
    rf'\b(?:early|mid|late)\s+{MONTH}(?:\s+\d{{4}})?\b',
    r'\b(?:last|next|this)\s+(?:year|month|week|Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b',
    r'\b(?:yesterday|today|tomorrow)\b',
    r'\b\d{4}-\d{2}-\d{2}\b',
    rf'\b{MONTH}\s+\d{{1,2}}(?:,?\s+\d{{4}})?\b',
    rf'\b\d{{1,2}}\s+{MONTH}(?:\s+\d{{4}})?\b',
    rf'\b{MONTH}\s+\d{{4}}\b',
    r'\b(?:19|20)\d{2}\b',
]


# Convert a month name to its number.
def month_num(name):
    for number in range(1, 13):
        if name.lower() in (calendar.month_name[number].lower(),
                            calendar.month_abbr[number].lower()):
            return number
    raise StopIteration


# Return the first and last day of a month.
def month_bounds(year, month):
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, 1), date(year, month, last_day)


# Move to another month, including across year boundaries.
def shift_month(reference, offset):
    month_index = reference.year * 12 + reference.month - 1 + offset
    year, month = divmod(month_index, 12)
    return month_bounds(year, month + 1)


# Resolve an expression to a start and end date (both inclusive).
def resolve(text, reference):
    if isinstance(reference, datetime):
        reference = reference.date()
    if isinstance(reference, str):
        reference = date.fromisoformat(reference[:10])

    text = ' '.join(text.lower().strip(' ,.;').split())

    try:
        # Exact dates and years.
        if re.fullmatch(r'\d{4}-\d{2}-\d{2}', text):
            day = date.fromisoformat(text)
            return day, day
        if re.fullmatch(r'\d{4}', text):
            year = int(text)
            return date(year, 1, 1), date(year, 12, 31)

        # Dates relative to the publication day.
        day_offsets = {'yesterday': -1, 'today': 0, 'tomorrow': 1}
        if text in day_offsets:
            day = reference + timedelta(days=day_offsets[text])
            return day, day

        pattern = r'(last|this|next) (year|month|week|monday|tuesday|wednesday|thursday|friday|saturday|sunday)'
        match = re.fullmatch(pattern, text)
        if match:
            relation, unit = match.groups()
            offsets = {'last': -1, 'this': 0, 'next': 1}
            offset = offsets[relation]

            if unit == 'year':
                year = reference.year + offset
                return date(year, 1, 1), date(year, 12, 31)
            if unit == 'month':
                return shift_month(reference, offset)
            if unit == 'week':
                monday = reference - timedelta(days=reference.weekday())
                start = monday + timedelta(weeks=offset)
                return start, start + timedelta(days=6)

            # Find the previous, current or next named weekday.
            target = list(calendar.day_name).index(unit.capitalize())
            if offset == -1:
                delta = (reference.weekday() - target) % 7
                if delta == 0:
                    delta = 7
                delta = -delta
            elif offset == 1:
                delta = (target - reference.weekday()) % 7
                if delta == 0:
                    delta = 7
            else:
                delta = target - reference.weekday()
            day = reference + timedelta(days=delta)
            return day, day

        # Expressions containing a month name.
        match = re.search(rf'\b({MONTH})\b', text, re.I)
        if match:
            month = month_num(match.group(1))
            year_match = re.search(r'\b\d{4}\b', text)
            year = reference.year
            if year_match:
                year = int(year_match.group())
            start, end = month_bounds(year, month)

            if text.startswith('last week of'):
                return end - timedelta(days=6), end
            if text.startswith('first week of'):
                return start, start + timedelta(days=6)

            # Approximate early, mid and late month with representative days.
            for prefix, number in [('early ', 5), ('mid ', 15), ('late ', 25)]:
                if text.startswith(prefix):
                    day = date(year, month, number)
                    return day, day

            day_match = re.search(r'\b\d{1,2}\b', text)
            if day_match:
                day = date(year, month, int(day_match.group()))
                if 'week ended' in text:
                    return day - timedelta(days=6), day
                return day, day
            return start, end

        # Do not treat bare numbers or durations as calendar dates.
        if re.fullmatch(r'\d+|.*\b(?:days|weeks|months|years)\b', text):
            return None

        # Try dateparser for other date expressions found by spaCy.
        import dateparser
        settings = {
            'RELATIVE_BASE': datetime.combine(reference, datetime.min.time()),
            'PREFER_DATES_FROM': 'current_period',
            'RETURN_AS_TIMEZONE_AWARE': False,
        }
        parsed = dateparser.parse(text, settings=settings)
        if parsed:
            return parsed.date(), parsed.date()

    except (ValueError, OverflowError):
        return None
    return None


# Sort longer expressions first to avoid matching parts of the same date.
def candidate_order(candidate):
    start, end, text = candidate
    return -(end - start), start


def position(item):
    return item[0]


# Extract dates using both regular expressions and spaCy DATE entities.
def extract(text, entities, reference):
    candidates = []
    for pattern in PATTERNS:
        for match in re.finditer(pattern, text, re.I):
            candidates.append((match.start(), match.end(), match.group()))

    for entity in entities:
        if entity.label_ == 'DATE':
            candidates.append((entity.start_char, entity.end_char, entity.text))

    candidates.sort(key=candidate_order)
    occupied = []
    results = []
    seen = set()

    for start, end, raw in candidates:
        # Skip an expression if it overlaps an already accepted one.
        overlaps = False
        for old_start, old_end in occupied:
            if start < old_end and end > old_start:
                overlaps = True
                break
        if overlaps:
            continue

        value = resolve(raw, reference)
        if value is None:
            continue
        occupied.append((start, end))

        # Avoid duplicate expressions and store the dates as ISO strings.
        key = (raw.lower(), value)
        if key not in seen:
            seen.add(key)
            result = {
                'text': raw,
                'value': value[0].isoformat(),
                'end': value[1].isoformat(),
            }
            results.append((start, result))

    # Return the expressions in their original text order.
    results.sort(key=position)
    output = []
    for start, result in results:
        output.append(result)
    return output
