#!/usr/bin/env python3
"""Validate full RSS articles and optionally deployed public resources."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse
import hashlib
import json
import sys
import xml.etree.ElementTree as ET
from lxml import html
from PIL import Image
from factory_storage import SOURCE_NAMES, read_rss, scheduled_articles

ROOT = Path(__file__).resolve().parent
BASE = 'https://sfusioncorporate-eng.github.io'
NS = {'content':'http://purl.org/rss/1.0/modules/content/'}
ALLOWED = {'p','a','b','i','u','s','h1','h2','h3','h4','blockquote','ul','ol','li','figure','figcaption','img','video','source'}

def check():
    # Owner rule: social CTA points only to the confirmed YouTube channel.
    content = ROOT/'content'
    scheduled = scheduled_articles(content)
    articles = [a for source in SOURCE_NAMES for a in json.loads((content/source).read_text())]
    for article in articles + scheduled:
        cta = article.get('cta')
        if cta:
            assert cta['url'] == 'https://www.youtube.com/@geonevazhno', 'CTA must point to the confirmed YouTube channel'
    rss = read_rss(ROOT)
    documents = [(ROOT/'rss.xml', rss)]
    documents.extend((path, path.read_text()) for path in [ROOT/'index.html', ROOT/'catalog/index.html', *ROOT.glob('articles/*/index.html')])
    for path, text in documents:
        assert not any(term in text.lower() for term in ['instagram', 'facebook', 'инстаграм', 'фейсбук']), f'Forbidden social promotion: {path}'
    slots = [a['slot_id'] for a in scheduled]
    assert len(slots) == len(set(slots)), 'Duplicate publication slot'
    assert all(len(a['blocks']) == 4 for a in scheduled)
    feed = ET.fromstring(rss)
    items = feed.findall('./channel/item')
    assert 10 <= len(items) <= 500, f'Unexpected item count: {len(items)}'
    guids = [i.findtext('guid') for i in items]
    assert len(set(guids)) == len(items)
    urls = {BASE+'/rss.xml',BASE+'/',BASE+'/assets/style.css',BASE+'/robots.txt',BASE+'/sitemap.xml',BASE+'/catalog/'}
    image_hashes = set()
    total_images = 0
    now = datetime.now(timezone.utc)
    recent = 0
    summaries = []
    for item in items:
        link = item.findtext('link')
        assert link == item.findtext('guid') and link.startswith(BASE+'/articles/')
        assert '?' not in link
        published = parsedate_to_datetime(item.findtext('pubDate'))
        assert published <= now
        recent += int(published >= now-timedelta(days=30))
        assert item.findtext('category') == 'format-article'
        body = item.findtext('content:encoded',namespaces=NS)
        fragment = html.fragment_fromstring(body,create_parent='div')
        assert all(e.tag in ALLOWED for e in fragment.iterdescendants())
        local_path = ROOT/(urlparse(link).path.lstrip('/')+'index.html')
        page = html.fromstring(local_path.read_text())
        assert page.xpath('//h1/text()') == [item.findtext('title')]
        article = page.xpath('//article')[0]
        norm = lambda x:' '.join(x.split())
        assert norm(fragment.text_content()) == norm(article.text_content()), f'Full text mismatch: {link}'
        imgs = fragment.xpath('.//img')
        expected = 5 if 'raion-u-okeana-arenda' in link else 4
        assert len(imgs) == expected
        assert [e.get('src') for e in article.xpath('.//img')] == [e.get('src') for e in imgs]
        if expected == 4:
            for h in fragment.xpath('./h2'):
                assert h.getnext().tag == 'figure',f'Image missing after heading: {link}'
        for img in imgs:
            src = img.get('src')
            assert src.startswith(BASE+'/assets/') and img.get('alt')
            path = ROOT/urlparse(src).path.lstrip('/')
            with Image.open(path) as im:
                assert im.format == 'JPEG' and min(im.size)>=700
                assert im.size == (int(img.get('width')),int(img.get('height')))
                im.verify()
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            assert digest not in image_hashes,'Duplicate image'
            image_hashes.add(digest)
            urls.add(src)
        enclosure = item.find('enclosure')
        assert enclosure.get('url') == imgs[0].get('src')
        assert enclosure.get('type') == 'image/jpeg'
        assert int(enclosure.get('length')) == (ROOT/urlparse(enclosure.get('url')).path.lstrip('/')).stat().st_size
        urls.add(link)
        total_images += len(imgs)
        summaries.append({'url':link,'characters':len(fragment.text_content()),'images':len(imgs)})
    assert recent >= 3
    homepage = html.fromstring((ROOT/'index.html').read_text())
    # The verified homepage is an immutable snapshot, not the live archive.
    assert hashlib.sha256((ROOT/'index.html').read_bytes()).hexdigest() == "c7db9224d007b29503f2085d1acb14550f82e52aefdd138a5b4d2537e4d7c63d", 'Verified homepage changed'
    historic_links = [BASE + a for a in homepage.xpath('//a[@class="story"]/@href')]
    assert len(historic_links) == len(set(historic_links)) == 89
    assert set(historic_links).issubset(set(guids)), 'Historic home links lost'
    catalog = html.fromstring((ROOT/'catalog/index.html').read_text())
    assert not catalog.xpath('//script'), 'Catalog must render without JavaScript'
    assert catalog.xpath('//link[@rel="alternate"]/@href') == ['/rss.xml']
    catalog_cards = catalog.xpath('//a[@class="story"]')
    assert len(catalog_cards) == len(items), 'Incomplete catalog'
    assert [a.get('href') for a in catalog_cards] == guids, 'Catalog links must match RSS order'
    assert [a.xpath('.//h3/text()')[0] for a in catalog_cards] == [i.findtext('title') for i in items]
    assert [a.xpath('.//img/@src')[0] for a in catalog_cards] == [i.find('enclosure').get('url') for i in items]
    sitemap = ET.parse(ROOT/'sitemap.xml')
    locations = {e.text for e in sitemap.getroot().iter('{http://www.sitemaps.org/schemas/sitemap/0.9}loc')}
    assert set(guids).issubset(locations) and BASE+'/catalog/' in locations

    token = homepage.xpath('//meta[@name="zen-verification"]/@content')[0]
    assert len(token) == 64
    verification_path = ROOT/f'zen_{token}.html'
    assert verification_path.exists() and token in verification_path.read_text()
    # Verify the public file in memory only; never include its URL or contents in published reports.
    if '--live' in sys.argv:
        with urlopen(Request(BASE+'/'+verification_path.name,headers={'User-Agent':'Mozilla/5.0 JournalValidation/1.0'}),timeout=45) as resp:
            assert resp.status == 200 and resp.read() == verification_path.read_bytes(), 'Live domain verification file differs'
    assert 'Disallow: /' not in (ROOT/'robots.txt').read_text()
    ET.parse(ROOT/'sitemap.xml')
    live_results = []
    if '--live' in sys.argv:
        def fetch(url):
            req = Request(url,headers={'User-Agent':'Mozilla/5.0 JournalValidation/1.0'})
            with urlopen(req,timeout=45) as response:
                data = response.read()
                assert response.status == 200
                assert response.geturl() == url, f'Unexpected redirect: {url}'
                path = urlparse(url).path.lstrip('/')
                if not path or path.endswith('/'):
                    path += 'index.html'
                expected = rss.encode('utf-8') if path == 'rss.xml' else (ROOT/path).read_bytes()
                assert data == expected, f'Deployed content differs: {url}'
                return {'url':url,'status':response.status,'bytes':len(data)}
        with ThreadPoolExecutor(max_workers=4) as pool:
            live_results = list(pool.map(fetch,sorted(urls)))
    result = {'checked_at':now.isoformat(),'items':len(items),'images':total_images,'recent_items':recent,'unique_guids':len(set(guids)),'live_resources_checked':len(live_results),'articles':summaries,'resources':live_results}
    (ROOT/'content/validation-report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['articles','resources']},ensure_ascii=False))

if __name__ == '__main__':
    check()

