#!/usr/bin/env python3
"""Build full articles and Dzen RSS from versioned sources."""
from datetime import datetime, timezone
from email.utils import format_datetime
from html import escape
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from PIL import Image
from factory_storage import SOURCE_NAMES, read_rss, scheduled_articles, write_rss

ROOT = Path(__file__).resolve().parent
BASE = 'https://sfusioncorporate-eng.github.io'
DZEN = 'https://dzen.ru/id/68a7478389764b0a8542426d'
CONTENT = ROOT / 'content'

def esc(value):
    return escape(str(value), quote=True)

def write_catalog():
    """Build a static catalog from public RSS metadata, without touching the verification homepage."""
    feed = ET.fromstring(read_rss(ROOT))
    cards = []
    for item in feed.findall('./channel/item'):
        title = item.findtext('title')
        link = item.findtext('link')
        cover = item.find('enclosure').get('url')
        dt = parsedate_to_datetime(item.findtext('pubDate'))
        cards.append(f'<a class="story" href="{esc(link)}"><div class="story-image"><img src="{esc(cover)}" alt="{esc(title)}" loading="lazy"></div><div class="story-text"><h3>{esc(title)}</h3><div class="story-bottom"><time datetime="{dt.isoformat()}">{dt.strftime("%d.%m.%Y")}</time><span>Читать статью ↗</span></div></div></a>')
    catalog = ROOT/'catalog'
    catalog.mkdir(exist_ok=True)
    page = (f'<!doctype html><html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Все статьи — Гео Неважно</title><meta name="description" content="Архив статей журнала Гео Неважно о жизни в Бразилии.">'
            f'<link rel="canonical" href="{BASE}/catalog/"><link rel="alternate" type="application/rss+xml" title="Гео Неважно — полные статьи" href="/rss.xml">'
            f'<link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="/assets/style.css"></head>'
            f'<body><main><section class="latest" aria-labelledby="latest-title"><a class="back" href="/">← Главная</a>'
            f'<div class="section-line"><h1 id="latest-title">Истории журнала</h1><a href="/rss.xml">RSS</a></div>'
            f'<p>Материалов: {len(cards)}</p>' + '\n'.join(cards) + '</section></main></body></html>')
    (catalog/'index.html').write_text(page,encoding='utf-8')

def build():
    articles = [a for source in SOURCE_NAMES for a in json.loads((CONTENT/source).read_text())]
    articles.extend(scheduled_articles(CONTENT))
    state_path = CONTENT/'publication-dates.json'
    dates = json.loads(state_path.read_text()) if state_path.exists() else {}
    now = datetime.now(timezone.utc).replace(microsecond=0)
    for a in articles:
        dates.setdefault(a['slug'], now.isoformat())
    state_path.write_text(json.dumps(dates, ensure_ascii=False, indent=2)+'\n')
    legacy_path = CONTENT/'original-item.xml'
    if not legacy_path.exists():
        legacy_path.write_text(re.search(r'<item>.*?</item>', read_rss(ROOT), re.S).group())
    legacy_item = legacy_path.read_text()
    home = (ROOT/'index.html').read_text()
    lower_archive = "/catalog/"
    header = home.split('<body>')[1].split('<main')[0]
    footer = home[home.index('<footer>'):]
    items, stats = [], []
    articles.sort(key=lambda a: dates[a['slug']], reverse=True)
    for a in articles:
        slug = a['slug']
        url = f'{BASE}/articles/{slug}/'
        dt = datetime.fromisoformat(dates[slug])
        human_date = f'{dt.day} октября {dt.year}' if dt.month == 10 else dt.strftime('%d.%m.%Y')
        body_parts = []
        for i, block in enumerate(a['blocks']):
            image_path = f"assets/articles/{block['image']}.jpg"
            with Image.open(ROOT/image_path) as im:
                width, height = im.size
            body_parts += [f'<h2>{esc(block["heading"])}</h2>',
                f'<figure><img src="{BASE}/{image_path}" alt="{esc(block["alt"])}" width="{width}" height="{height}"/></figure>']
            body_parts += [f'<p>{esc(p)}</p>' for p in block['paragraphs']]
            if slug == 'dozhdlivyi-den-doma' and i == 0:
                body_parts.append('<p>Проверить актуальные предупреждения можно на <a href="https://www.defesacivil.sc.gov.br/alerta/">официальной странице Defesa Civil Santa Catarina</a>.</p>')
        source_labels = a.get('source_labels', [])
        if a.get('sources') and source_labels:
            links = [f'<a href="{esc(url)}">{esc(label)}</a>' for url, label in zip(a['sources'], source_labels)]
            body_parts.append('<p>Источники: ' + '; '.join(links) + '.</p>')
        cta = a.get('cta')
        if cta:
            body_parts.append(f'<p>{esc(cta["text"])} <a href="{esc(cta["url"])}">{esc(cta["label"])}</a>.</p>')
        body = '\n'.join(body_parts)
        cover = f"{BASE}/assets/articles/{a['blocks'][0]['image']}.jpg"
        cover_path = ROOT/'assets/articles'/f"{a['blocks'][0]['image']}.jpg"
        word_count = sum(len(p.split()) for b in a['blocks'] for p in b['paragraphs'])
        read_minutes = max(1, round(word_count/180))
        head = f'''<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(a['title'])} — Гео Неважно</title><meta name="description" content="{esc(a['description'])}">
<link rel="canonical" href="{url}"><link rel="alternate" type="application/rss+xml" title="Гео Неважно — полные статьи" href="{BASE}/rss.xml">
<link rel="icon" href="/favicon.svg" type="image/svg+xml"><link rel="stylesheet" href="/assets/style.css">
<meta property="og:type" content="article"><meta property="og:title" content="{esc(a['title'])}"><meta property="og:description" content="{esc(a['description'])}"><meta property="og:url" content="{url}"><meta property="og:image" content="{cover}">
<meta property="article:published_time" content="{dt.isoformat()}"></head><body>'''
        endnote = '' if a.get('youtube_only_cta') else f'''<div class="endnote"><span class="eyebrow">Продолжаем знакомство</span><h2>Жизнь у океана — в деталях.</h2><p>Больше наблюдений и историй — в нашем канале.</p><a class="button" href="{DZEN}">Читать в Дзене ↗</a></div>'''
        archive_url = lower_archive if a.get("slot_id", "") >= "2026-12-19-morning" else "/"
        page = head + header + f'''<main id="main"><div class="article-top"><a class="back" href="{archive_url}">← Все статьи</a><div class="eyebrow">{esc(a['section'])} · Жизнь в Бразилии</div><h1>{esc(a['title'])}</h1><p class="deck">{esc(a['description'])}</p><div class="meta"><span>Гео Неважно</span><time datetime="{dt.isoformat()}">{human_date}</time><span>{read_minutes} мин. чтения</span></div></div>
<article class="prose" aria-label="Текст статьи">{body}</article>
{endnote}</main>''' + footer
        path = ROOT/'articles'/slug/'index.html'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(page)
        items.append(f'''<item><title>{esc(a['title'])}</title><link>{url}</link><guid isPermaLink="true">{url}</guid><pubDate>{format_datetime(dt, usegmt=True)}</pubDate><dc:creator>Гео Неважно</dc:creator><category>format-article</category><description>{esc(a['description'])}</description><content:encoded><![CDATA[{body}]]></content:encoded><enclosure url="{cover}" type="image/jpeg" length="{cover_path.stat().st_size}"/><media:thumbnail url="{cover}"/></item>''')
        stats.append({'slug':slug,'title':a['title'],'characters_with_spaces':len(a['title']+'\n'+'\n'.join(b['heading']+'\n'+'\n'.join(b['paragraphs']) for b in a['blocks'])),'images':len(a['blocks']),'published_at':dt.isoformat()})
    rss_header = f'''<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:media="http://search.yahoo.com/mrss/">
<channel><title>Гео Неважно — журнал</title><link>{BASE}/</link><description>Истории о повседневной жизни во Флорианополисе, Бразилия.</description><language>ru</language><lastBuildDate>{format_datetime(max(datetime.fromisoformat(d) for d in dates.values()),usegmt=True)}</lastBuildDate><atom:link href="{BASE}/rss.xml" rel="self" type="application/rss+xml"/>
'''
    write_rss(ROOT, rss_header + '\n'.join(items+[legacy_item]) + '\n</channel></rss>')
    write_catalog()
    locations = [(BASE+'/',max(dates.values())), (BASE+'/catalog/',max(dates.values()))] + [(BASE+'/articles/'+a['slug']+'/',dates[a['slug']]) for a in articles] + [(BASE+'/articles/raion-u-okeana-arenda/','2026-10-04T15:55:34+00:00')]
    (ROOT/'sitemap.xml').write_text('<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'+''.join(f'<url><loc>{url}</loc><lastmod>{date}</lastmod></url>' for url,date in locations)+'</urlset>')
    (CONTENT/'article-stats.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2)+'\n')
    print(f'Built {len(articles)} new articles; RSS has {len(items)+1} items.')

if __name__ == '__main__':
    build()

