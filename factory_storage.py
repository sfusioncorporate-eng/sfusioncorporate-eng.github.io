"""Versioned article sources and the XML feed assembled by GitHub Pages."""
import json
import re

SOURCE_NAMES = ('new-articles.json', 'more-articles.json', 'final-articles.json')
RSS_FRONT_MATTER = '---\nlayout: null\npermalink: /rss.xml\n---\n'
RSS_INCLUDE = re.compile(r'{% include (factory-rss-[0-9]+\.xml) %}')
MAX_FRAGMENT_BYTES = 110_000


def scheduled_articles(content):
    paths = sorted(content.glob('scheduled-archive-*.json'))
    paths.append(content / 'scheduled-articles.json')
    return [
        article
        for path in paths
        for article in json.loads(path.read_text(encoding='utf-8'))
    ]


def write_rss(root, xml):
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
