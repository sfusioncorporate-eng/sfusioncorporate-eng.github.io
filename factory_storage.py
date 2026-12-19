"""Versioned article sources and the XML feed assembled by GitHub Pages."""
import json
import re
import hashlib
import xml.etree.ElementTree as ET

SOURCE_NAMES = ('new-articles.json', 'more-articles.json', 'final-articles.json')
RSS_FRONT_MATTER = '---\nlayout: null\npermalink: /rss.xml\n---\n'
RSS_INCLUDE = re.compile(r'{% include (factory-rss-(?:[0-9]+|item-[0-9a-f]{64})\.xml) %}')
MAX_FRAGMENT_BYTES = 110_000


def scheduled_articles(content):
    paths = sorted(content.glob('scheduled-archive-*.json'))
    paths.append(content / 'scheduled-articles.json')
    return [
        article
        for path in paths
        for article in json.loads(path.read_text(encoding='utf-8'))
    ]


def _write_initial_rss(root, xml):
    """Split the complete feed at item boundaries, keeping older fragments stable."""
    parts = re.split(r'(?=<item>)', xml)
    header, items = parts[0], parts[1:]
    if not items:
        raise ValueError('RSS must contain at least one item')

    groups, group, size = [], [], 0
    for item in reversed(items):
        item_size = len(item.encode('utf-8'))
        if item_size > MAX_FRAGMENT_BYTES:
            raise ValueError('RSS item exceeds fragment size limit')
        if group and size + item_size > MAX_FRAGMENT_BYTES:
            groups.append(''.join(reversed(group)))
            group, size = [], 0
        group.append(item)
        size += item_size
    groups.append(''.join(reversed(group)))

    directory = root / '_includes'
    directory.mkdir(exist_ok=True)
    includes, used = [], set()
    for number, data in enumerate(groups, 1):
        name = f'factory-rss-{number:03d}.xml'
        if re.search(r'{%-?\s*endraw\b', data):
            raise ValueError('Unexpected Liquid delimiter in article text')
        (directory / name).write_text('{% raw %}' + data + '{% endraw %}', encoding='utf-8')
        used.add(name)
        includes.append('{% include ' + name + ' %}')
    for path in directory.glob('factory-rss-*.xml'):
        if path.name not in used:
            path.unlink()

    template = RSS_FRONT_MATTER + header + ''.join(reversed(includes))
    (root / 'rss.xml').write_text(template, encoding='utf-8')


def read_rss(root):
    """Render the restricted feed template for local validation."""
    template = (root / 'rss.xml').read_text(encoding='utf-8')
    if not template.startswith(RSS_FRONT_MATTER):
        return template
    def resolve(match):
        content = (root / '_includes' / match[1]).read_text(encoding='utf-8')
        if not content.startswith('{% raw %}') or not content.endswith('{% endraw %}'):
            raise ValueError(f'RSS fragment is missing Liquid raw tags: {match[1]}')
        return content.removeprefix('{% raw %}').removesuffix('{% endraw %}')
    return RSS_INCLUDE.sub(resolve, template.removeprefix(RSS_FRONT_MATTER))

def _items(xml):
    """Return ordered (guid, exact item XML) pairs, rejecting ambiguous feeds."""
    parsed = ET.fromstring(xml)
    elements = parsed.findall('./channel/item')
    fragments = re.findall(r'<item>.*?</item>', xml, re.S)
    guids = [e.findtext('guid') for e in elements]
    if len(elements) != len(fragments) or not all(guids) or len(guids) != len(set(guids)):
        raise ValueError('Invalid or duplicate RSS GUIDs')
    return list(zip(guids, fragments))


def write_rss(root, xml):
    """Append fresh items only; never rewrite previously published fragments."""
    template_path = root / 'rss.xml'
    if not template_path.exists():
        return _write_initial_rss(root, xml)
    template = template_path.read_text(encoding='utf-8')
    if not template.startswith(RSS_FRONT_MATTER):
        raise ValueError('Existing RSS must use the versioned include format')
    matches = list(RSS_INCLUDE.finditer(template))
    if not matches:
        raise ValueError('Existing RSS has no recognized fragments')
    existing = _items(read_rss(root))
    proposed = _items(xml)
    old_ids = {guid for guid, _ in existing}
    unchanged = [(guid, item) for guid, item in proposed if guid in old_ids]
    if unchanged != existing:
        raise ValueError('Existing RSS content, GUIDs, or ordering changed; refuse append')
    fresh = [(guid, item) for guid, item in proposed if guid not in old_ids]
    if proposed != fresh + existing:
        raise ValueError('New items must precede published history')
    if not fresh:
        return
    if len(fresh) != 1:
        raise ValueError('Expected exactly one new RSS item per scheduled slot')
    header = xml.split('<item>', 1)[0]
    directory = root / '_includes'
    pending = []
    for guid, item in fresh:
        name = 'factory-rss-item-' + hashlib.sha256(guid.encode('utf-8')).hexdigest() + '.xml'
        path = directory / name
        if path.exists():
            raise ValueError('New RSS item already has a fragment')
        if re.search(r'{%-?\s*endraw\b', item):
            raise ValueError('Unexpected Liquid delimiter in RSS item')
        data = '{% raw %}' + item + '\n{% endraw %}'
        if len(data.encode('utf-8')) > MAX_FRAGMENT_BYTES:
            raise ValueError('RSS item exceeds fragment limit')
        pending.append((path, data, '{% include ' + name + ' %}'))
    suffix = template[matches[0].start():]
    if RSS_INCLUDE.sub('', suffix).strip():
        raise ValueError('Unexpected extra content in RSS template')
    new_template = RSS_FRONT_MATTER + header + ''.join(x[2] for x in pending) + suffix
    # Validate exact resulting XML and sequence before writing any new fragment.
    rendered = header + ''.join(x[1].removeprefix('{% raw %}').removesuffix('{% endraw %}') for x in pending) + RSS_INCLUDE.sub(lambda m: (directory / m[1]).read_text(encoding='utf-8').removeprefix('{% raw %}').removesuffix('{% endraw %}'), suffix)
    if _items(rendered) != proposed:
        raise ValueError('Append validation failed')
    for path, data, _ in pending:
        path.write_text(data, encoding='utf-8')
    template_path.write_text(new_template, encoding='utf-8')
