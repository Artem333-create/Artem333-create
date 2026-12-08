import base64
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

SVG = 'http://www.w3.org/2000/svg'
XLINK = 'http://www.w3.org/1999/xlink'
ET.register_namespace('', SVG)
ET.register_namespace('xlink', XLINK)

def tag(name):
    return f'{{{SVG}}}{name}'

SPRITE = Path('assets/ufo.png')
DIST = Path('dist')
# Width in calendar cells; 3.6 matches the approved compact mockup.
UFO_CELLS = 3.6

KEYFRAMES = re.compile(r'@(?:-webkit-)?keyframes\s+([\w-]+)\s*\{((?:[^{}]|\{[^{}]*\})*)\}')


def get_pulses(css):
    """Read actual active-to-empty fill transitions, not invented timings."""
    variables = dict(re.findall(r'(--[\w-]+)\s*:\s*([^;{}]+)', css))

    def normalize(value):
        value = re.sub(r'\s+', '', value).lower()
        match = re.fullmatch(r'var\((--[\w-]+)\)', value)
        if match and match[1] in variables:
            return re.sub(r'\s+', '', variables[match[1]]).lower()
        return value

    empty = {normalize('var(--ce)'), normalize('var(--c0)')}
    # The base .c style identifies the empty-cell fill in snk.
    base = re.search(r'(?<![\w.-])\.c\s*\{([^{}]*)\}', css)
    if base:
        fill = re.search(r'(?:^|;)\s*fill\s*:\s*([^;]+)', base[1])
        if fill:
            empty.add(normalize(fill[1]))

    events = set()
    for name, body in KEYFRAMES.findall(css):
        states = {}
        for selector, rules in re.findall(r'([^{}]+)\{([^{}]*)\}', body):
            fill = re.search(r'(?:^|;)\s*fill\s*:\s*([^;]+)', rules)
            if not fill:
                continue
            for point in selector.split(','):
                point = point.strip()
                if point == 'from':
                    time = 0.0
                elif point == 'to':
                    time = 100.0
                elif re.fullmatch(r'\d*\.?\d+%', point):
                    time = float(point[:-1])
                else:
                    continue
                states[time] = normalize(fill[1])
        previous = None
        for time, color in sorted(states.items()):
            if previous is not None and previous not in empty and color in empty:
                if 0 < time < 100:
                    events.add(time)
            previous = color
    return sorted(events)


def pulse_style(events, duration):
    normal = 'drop-shadow(0 0 1px rgba(0,210,255,.32))'
    peak = 'drop-shadow(0 0 4px rgba(95,255,155,.92))'
    base = '.ufo-sprite{filter:' + normal + ';}'
    if not events:
        return base
    # 60 ms rise, 240 ms decay. Merge adjacent pulses without duplicate times.
    rise = 100 * 60 / duration
    decay = 100 * 240 / duration
    times = {0.0, 100.0}
    for event in events:
        for t in (event-rise, event, event+decay):
            times.add(max(0, min(100, t)))
    frames = []
    for t in sorted(times):
        power = max(max(0, 1 - abs(t-e)/(rise if t <= e else decay)) for e in events)
        blur = 1 + 3 * power
        r = round(95 * power)
        g = round(210 + 45 * power)
        b = round(255 - 100 * power)
        alpha = .32 + .60 * power
        frames.append(f'{t:.6f}%{{filter:drop-shadow(0 0 {blur:.2f}px rgba({r},{g},{b},{alpha:.3f}));}}')
    return (base + '.ufo-sprite{animation:ufo-energy ' + str(duration) +
            'ms linear infinite;}@keyframes ufo-energy{' + ''.join(frames) + '}')


def convert(source, destination, data_url, ratio):
    root = ET.parse(source).getroot()
    css = '\n'.join(node.text or '' for node in root.iter(tag('style')))
    snake_rule = re.search(r'(?<![\w.-])\.s\s*\{([^{}]*)\}', css)
    if not snake_rule:
        raise RuntimeError('Original snake CSS not found')
    dur = re.search(r'([\d.]+)\s*(ms|s)\b', snake_rule[1])
    if not dur:
        raise RuntimeError('Original animation duration not found')
    duration = float(dur[1]) * (1000 if dur[2] == 's' else 1)
    if duration <= 0:
        raise RuntimeError('Invalid animation duration')
    duration = round(duration, 3)
    events = get_pulses(css)
    parts = []
    for parent in root.iter():
        for node in list(parent):
            classes = node.get('class', '').split()
            if 's' in classes and any(re.fullmatch(r's\d+', c) for c in classes):
                parts.append((parent, node))
    heads = [(parent, node) for parent, node in parts if 's0' in node.get('class', '').split()]
    if len(heads) != 1:
        raise RuntimeError(f'Expected one snake head, found {len(heads)}')
    parent, head = heads[0]
    x, y = float(head.get('x', 0)), float(head.get('y', 0))
    w, h = float(head.get('width', 14.4)), float(head.get('height', 14.4))
    cx, cy = x+w/2, y+h/2
    # snk head width is 90% of one calendar-cell pitch.
    sprite_w = w / .9 * UFO_CELLS
    sprite_h = sprite_w / ratio
    group = ET.Element(tag('g'), {'class': head.get('class', 's s0')})
    for attr in ('style', 'transform'):
        if attr in head.attrib:
            group.set(attr, head.get(attr))
    # Centre the saucer's lower body on the original head position.
    ET.SubElement(group, tag('image'), {
        'class': 'ufo-sprite', 'x': str(cx-sprite_w/2),
        'y': str(cy-sprite_h*.73), 'width': str(sprite_w),
        'height': str(sprite_h), 'href': data_url,
        f'{{{XLINK}}}href': data_url, 'preserveAspectRatio': 'xMidYMid meet',
    })
    index = list(parent).index(head)
    parent.remove(head)
    parent.insert(index, group)
    for p, node in parts:
        if node is not head:
            p.remove(node)
    style = ET.SubElement(root, tag('style'))
    style.text = pulse_style(events, duration)
    # Add room around the calendar while keeping the original coordinate system.
    view = root.get('viewBox')
    if view:
        vx, vy, vw, vh = map(float, re.split(r'[\s,]+', view.strip()))
        pad = 28
        root.set('viewBox', f'{vx-pad} {vy-pad} {vw+2*pad} {vh+2*pad}')
        root.set('width', str(vw+2*pad))
        root.set('height', str(vh+2*pad))
    ET.ElementTree(root).write(destination, encoding='utf-8', xml_declaration=True)
    print(f'{destination}: {len(events)} consumption pulses, {duration} ms cycle')
    if not events:
        print('NOTICE: No matching active-to-empty cell keyframes; static glow only.')


def main():
    raw = SPRITE.read_bytes()
    if raw[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('assets/ufo.png must be a PNG')
    w, h = struct.unpack('>II', raw[16:24])
    url = 'data:image/png;base64,' + base64.b64encode(raw).decode('ascii')
    DIST.mkdir(exist_ok=True)
    for name in ('snake', 'snake-dark'):
        convert(Path('temp') / f'{name}.svg', DIST / f'github-ufo{name[5:]}.svg', url, w/h)


if __name__ == '__main__':
    main()
