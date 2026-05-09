import argparse
import html
import json
import os
import re
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from html.parser import HTMLParser

DB_PATH = 'community_ai.db'
MYSHEME_BASE_URL = 'https://www.myscheme.gov.in'
MYSHEME_SITEMAP_URL = f'{MYSHEME_BASE_URL}/sitemap.xml'
MYSHEME_API_BASE_URL = 'https://api.myscheme.gov.in'
USER_AGENT = 'CommunityAI/0.1 scheme-ingestion contact: local-demo'


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def connect(db_path=DB_PATH):
    return sqlite3.connect(db_path)


def ensure_scheme_columns(conn):
    cursor = conn.cursor()
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS schemes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT,
        benefits TEXT,
        eligibility TEXT,
        documents TEXT,
        status TEXT
    )
    ''')

    cursor.execute('PRAGMA table_info(schemes)')
    existing = {row[1] for row in cursor.fetchall()}
    columns = {
        'slug': 'TEXT',
        'source': 'TEXT',
        'source_url': 'TEXT',
        'ministry': 'TEXT',
        'state': 'TEXT',
        'description': 'TEXT',
        'application_process': 'TEXT',
        'apply_url': 'TEXT',
        'raw_text': 'TEXT',
        'last_seen_at': 'TEXT',
        'last_ingested_at': 'TEXT'
    }

    for column, column_type in columns.items():
        if column not in existing:
            cursor.execute(f'ALTER TABLE schemes ADD COLUMN {column} {column_type}')

    cursor.execute('''
    CREATE TABLE IF NOT EXISTS ingestion_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source TEXT NOT NULL,
        started_at TEXT NOT NULL,
        finished_at TEXT,
        status TEXT NOT NULL,
        discovered_count INTEGER DEFAULT 0,
        ingested_count INTEGER DEFAULT 0,
        error TEXT
    )
    ''')
    conn.commit()


class SchemeHTMLParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip_depth = 0
        self.current_tag = ''
        self.current_href = ''
        self.title = ''
        self.meta_description = ''
        self.text_blocks = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in {'script', 'style', 'noscript', 'svg'}:
            self.skip_depth += 1
            return
        self.current_tag = tag
        if tag == 'meta':
            name = attrs.get('name') or attrs.get('property')
            if name in {'description', 'og:description'}:
                self.meta_description = attrs.get('content', '').strip()
        if tag == 'a':
            self.current_href = attrs.get('href', '')

    def handle_endtag(self, tag):
        if tag in {'script', 'style', 'noscript', 'svg'} and self.skip_depth:
            self.skip_depth -= 1
        if tag == 'a':
            self.current_href = ''
        self.current_tag = ''

    def handle_data(self, data):
        if self.skip_depth:
            return
        text = clean_text(data)
        if not text:
            return
        if self.current_tag == 'title':
            self.title = text
        if self.current_tag in {'h1', 'h2', 'h3', 'h4', 'p', 'li', 'span', 'td'}:
            self.text_blocks.append(text)
        if self.current_tag == 'a' and self.current_href:
            self.links.append((text, self.current_href))


def clean_text(value):
    value = html.unescape(value or '')
    value = re.sub(r'\s+', ' ', value)
    return value.strip()


def clean_url(value):
    return str(value or '').strip()


def is_document_url(url):
    path = urllib.parse.urlparse(clean_url(url)).path.lower()
    return path.endswith(('.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx'))


def fetch_url(url, timeout=20):
    request = urllib.request.Request(
        url,
        headers={
            'User-Agent': USER_AGENT,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8'
        }
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        content_type = response.headers.get('content-type', '')
        body = response.read()
    return body, content_type


def fetch_json(url, timeout=20):
    headers = {
        'User-Agent': USER_AGENT,
        'Accept': 'application/json,text/plain,*/*',
        'Origin': MYSHEME_BASE_URL,
        'Referer': f'{MYSHEME_BASE_URL}/'
    }
    api_key = os.environ.get('MYSHEME_API_KEY', '').strip()
    if api_key:
        headers['x-api-key'] = api_key

    request = urllib.request.Request(
        url,
        headers=headers
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode('utf-8'))


def parse_sitemap_locations(xml_bytes):
    root = ET.fromstring(xml_bytes)
    locations = []
    for loc in root.findall('.//{*}loc'):
        url = (loc.text or '').strip()
        if url:
            locations.append(url)
    return sorted(set(locations))


def is_scheme_url(url):
    parsed = urllib.parse.urlparse(url)
    return '/schemes/' in parsed.path and '/hi/' not in parsed.path


def is_sitemap_url(url):
    parsed = urllib.parse.urlparse(url)
    return parsed.path.endswith('.xml') or 'sitemap' in parsed.path.lower()


def parse_sitemap_urls(xml_bytes):
    return [url for url in parse_sitemap_locations(xml_bytes) if is_scheme_url(url)]


def discover_scheme_urls_from_sitemap(sitemap_url=MYSHEME_SITEMAP_URL, max_sitemaps=25):
    pending = [sitemap_url]
    visited = set()
    scheme_urls = set()

    while pending and len(visited) < max_sitemaps:
        current = pending.pop(0)
        if current in visited:
            continue
        visited.add(current)

        sitemap_body, _ = fetch_url(current)
        for url in parse_sitemap_locations(sitemap_body):
            if is_scheme_url(url):
                scheme_urls.add(url)
            elif is_sitemap_url(url) and url not in visited:
                pending.append(url)

    return sorted(scheme_urls)


def discover_scheme_slugs_from_api(limit=25, keyword=''):
    size = limit or 100
    url = (
        f'{MYSHEME_API_BASE_URL}/search/v6/schemes?lang=en&q=[]'
        f'&keyword={urllib.parse.quote(keyword)}&sort=&from=0&size={size}'
    )
    payload = fetch_json(url)
    items = payload.get('data', {}).get('hits', {}).get('items', [])
    slugs = []
    for item in items:
        fields = item.get('fields') or {}
        slug = fields.get('slug')
        if slug:
            slugs.append(slug)
    return slugs


def flatten_content(value):
    texts = []
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, list):
        for item in value:
            flattened = flatten_content(item)
            if flattened:
                texts.append(flattened)
    elif isinstance(value, dict):
        if 'text' in value:
            texts.append(str(value.get('text') or ''))
        for child_key in ('children', 'content', 'items'):
            flattened = flatten_content(value.get(child_key))
            if flattened:
                texts.append(flattened)
    return clean_text(' '.join(texts))


def label_list(values):
    if not values:
        return ''
    labels = []
    for value in values:
        if isinstance(value, dict):
            labels.append(str(value.get('label') or value.get('value') or '').strip())
        else:
            labels.append(str(value).strip())
    return ', '.join(label for label in labels if label)


def parse_scheme_api_payload(slug, payload):
    data = payload.get('data') or {}
    english = data.get('en') or data
    basic = english.get('basicDetails') or {}
    content = english.get('schemeContent') or {}
    application = english.get('applicationProcess') or {}
    criteria = english.get('eligibilityCriteria') or {}

    name = basic.get('schemeName') or basic.get('schemeShortTitle') or title_from_slug(slug)
    category = label_list(basic.get('schemeCategory')) or infer_category_from_text(name)
    benefits = flatten_content(content.get('benefits')) or flatten_content(content.get('benefitTypes'))
    description = content.get('briefDescription') or flatten_content(content.get('detailedDescription'))
    eligibility = flatten_content(criteria) or flatten_content(content.get('exclusions'))
    if isinstance(application, dict):
        documents = flatten_content(application.get('documentsRequired') or application.get('documents') or '')
    else:
        documents = ''
    application_process = flatten_content(application)
    references = content.get('references') or []
    apply_url = ''
    source_url = f'{MYSHEME_BASE_URL}/schemes/{slug}'

    for reference in references:
        title = str(reference.get('title') or '').lower()
        url = clean_url(reference.get('url'))
        if url and not is_document_url(url) and any(word in title for word in ['apply', 'portal', 'website', 'registration']):
            apply_url = url
            break
    if not apply_url and references:
        apply_url = next((clean_url(reference.get('url')) for reference in references if clean_url(reference.get('url')) and not is_document_url(reference.get('url'))), '')

    raw_text = clean_text(' '.join([
        name,
        description,
        benefits,
        eligibility,
        documents,
        application_process,
        label_list(basic.get('tags')),
        label_list(basic.get('schemeSubCategory'))
    ]))

    state = ''
    if basic.get('state'):
        state = basic.get('state', {}).get('label') if isinstance(basic.get('state'), dict) else str(basic.get('state'))

    return {
        'name': clean_text(name),
        'slug': slug,
        'category': category,
        'benefits': benefits or description,
        'eligibility': eligibility,
        'documents': documents,
        'status': 'Official Source',
        'source': 'myScheme API',
        'source_url': source_url,
        'ministry': label_list([basic.get('nodalMinistryName')]),
        'state': clean_text(state),
        'description': description,
        'application_process': application_process,
        'apply_url': apply_url,
        'raw_text': raw_text,
        'last_seen_at': now_iso(),
        'last_ingested_at': now_iso()
    }


def infer_category_from_text(text):
    lowered = (text or '').lower()
    if any(word in lowered for word in ['scholarship', 'student', 'education']):
        return 'Education'
    if any(word in lowered for word in ['skill', 'employment', 'livelihood']):
        return 'Skills & Employment'
    if any(word in lowered for word in ['startup', 'business', 'enterprise']):
        return 'Business'
    if any(word in lowered for word in ['pension', 'insurance', 'financial']):
        return 'Financial Services'
    return 'General Welfare'


def fetch_scheme_from_api(slug):
    url = f'{MYSHEME_API_BASE_URL}/schemes/v6/public/schemes?slug={urllib.parse.quote(slug)}&lang=en'
    payload = fetch_json(url)
    if payload.get('statusCode') != 200 or not payload.get('data'):
        raise RuntimeError(f'No scheme data returned for slug {slug}')
    return parse_scheme_api_payload(slug, payload)


def slug_from_url(url):
    path = urllib.parse.urlparse(url).path.rstrip('/')
    return path.split('/')[-1]


def title_from_slug(slug):
    return slug.replace('-', ' ').replace('_', ' ').upper()


def text_after_heading(blocks, keywords):
    for index, block in enumerate(blocks):
        lowered = block.lower()
        if any(keyword in lowered for keyword in keywords):
            values = []
            for candidate in blocks[index + 1:index + 8]:
                if looks_like_heading(candidate):
                    break
                values.append(candidate)
            return clean_text(' '.join(values))
    return ''


def looks_like_heading(text):
    lowered = text.lower()
    headings = [
        'details', 'benefits', 'eligibility', 'application process',
        'documents required', 'required documents', 'how to apply',
        'frequently asked questions'
    ]
    return any(heading == lowered or heading in lowered for heading in headings)


def first_matching_link(links):
    for label, href in links:
        lowered = label.lower()
        if 'apply' in lowered or 'registration' in lowered:
            return href
    return ''


def absolutize_url(href, source_url):
    if not href:
        return ''
    return urllib.parse.urljoin(source_url, href)


def parse_scheme_page(source_url, body):
    parser = SchemeHTMLParser()
    parser.feed(body.decode('utf-8', errors='replace'))

    blocks = []
    seen = set()
    for block in parser.text_blocks:
        if block not in seen:
            blocks.append(block)
            seen.add(block)

    slug = slug_from_url(source_url)
    name = clean_text(parser.title.replace('| myScheme', '').replace('myScheme', '')) or title_from_slug(slug)
    description = parser.meta_description or text_after_heading(blocks, ['details', 'description', 'about'])
    benefits = text_after_heading(blocks, ['benefit'])
    eligibility = text_after_heading(blocks, ['eligibility'])
    documents = text_after_heading(blocks, ['documents required', 'required documents', 'documents'])
    application_process = text_after_heading(blocks, ['application process', 'how to apply', 'process'])
    apply_url = absolutize_url(first_matching_link(parser.links), source_url)
    if is_document_url(apply_url):
        apply_url = ''

    raw_text = clean_text(' '.join(blocks))
    if not description and raw_text:
        description = raw_text[:500]

    return {
        'name': name,
        'slug': slug,
        'category': '',
        'benefits': benefits,
        'eligibility': eligibility,
        'documents': documents,
        'status': 'Official Source',
        'source': 'myScheme',
        'source_url': source_url,
        'ministry': '',
        'state': '',
        'description': description,
        'application_process': application_process,
        'apply_url': apply_url,
        'raw_text': raw_text,
        'last_seen_at': now_iso(),
        'last_ingested_at': now_iso()
    }


def upsert_scheme(conn, scheme):
    cursor = conn.cursor()
    cursor.execute('SELECT id FROM schemes WHERE source_url = ? OR slug = ?', (scheme['source_url'], scheme['slug']))
    existing = cursor.fetchone()
    if existing:
        cursor.execute('''
        UPDATE schemes
        SET name = ?, category = ?, benefits = ?, eligibility = ?, documents = ?, status = ?,
            source = ?, source_url = ?, ministry = ?, state = ?, description = ?,
            application_process = ?, apply_url = ?, raw_text = ?, last_seen_at = ?,
            last_ingested_at = ?
        WHERE id = ?
        ''', (
            scheme['name'], scheme['category'], scheme['benefits'], scheme['eligibility'],
            scheme['documents'], scheme['status'], scheme['source'], scheme['source_url'],
            scheme['ministry'], scheme['state'], scheme['description'],
            scheme['application_process'], scheme['apply_url'], scheme['raw_text'],
            scheme['last_seen_at'], scheme['last_ingested_at'], existing[0]
        ))
    else:
        cursor.execute('''
        INSERT INTO schemes (
            name, category, benefits, eligibility, documents, status, slug, source,
            source_url, ministry, state, description, application_process, apply_url,
            raw_text, last_seen_at, last_ingested_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            scheme['name'], scheme['category'], scheme['benefits'], scheme['eligibility'],
            scheme['documents'], scheme['status'], scheme['slug'], scheme['source'],
            scheme['source_url'], scheme['ministry'], scheme['state'], scheme['description'],
            scheme['application_process'], scheme['apply_url'], scheme['raw_text'],
            scheme['last_seen_at'], scheme['last_ingested_at']
        ))


def start_run(conn):
    cursor = conn.cursor()
    cursor.execute(
        'INSERT INTO ingestion_runs (source, started_at, status) VALUES (?, ?, ?)',
        ('myScheme', now_iso(), 'running')
    )
    conn.commit()
    return cursor.lastrowid


def finish_run(conn, run_id, status, discovered_count, ingested_count, error=''):
    cursor = conn.cursor()
    cursor.execute('''
    UPDATE ingestion_runs
    SET finished_at = ?, status = ?, discovered_count = ?, ingested_count = ?, error = ?
    WHERE id = ?
    ''', (now_iso(), status, discovered_count, ingested_count, error, run_id))
    conn.commit()


def ingest_myscheme(db_path=DB_PATH, limit=25, delay=0.5, keyword=''):
    conn = connect(db_path)
    ensure_scheme_columns(conn)
    run_id = start_run(conn)
    discovered_count = 0
    ingested_count = 0

    try:
        slugs = discover_scheme_slugs_from_api(limit=limit or 25, keyword=keyword)
        discovered_count = len(slugs)

        if slugs:
            for slug in slugs:
                try:
                    scheme = fetch_scheme_from_api(slug)
                    upsert_scheme(conn, scheme)
                    conn.commit()
                    ingested_count += 1
                    print(f'[{ingested_count}] {scheme["name"]} <- {scheme["source_url"]}')
                    time.sleep(delay)
                except (urllib.error.URLError, TimeoutError, UnicodeError, RuntimeError, json.JSONDecodeError) as exc:
                    print(f'Skipped {slug}: {exc}')
        else:
            urls = discover_scheme_urls_from_sitemap(MYSHEME_SITEMAP_URL)
            discovered_count = len(urls)

            if limit:
                urls = urls[:limit]

            for url in urls:
                try:
                    page_body, _ = fetch_url(url)
                    scheme = parse_scheme_page(url, page_body)
                    upsert_scheme(conn, scheme)
                    conn.commit()
                    ingested_count += 1
                    print(f'[{ingested_count}] {scheme["name"]} <- {url}')
                    time.sleep(delay)
                except (urllib.error.URLError, TimeoutError, UnicodeError) as exc:
                    print(f'Skipped {url}: {exc}')

        finish_run(conn, run_id, 'success', discovered_count, ingested_count)
    except Exception as exc:
        finish_run(conn, run_id, 'failed', discovered_count, ingested_count, str(exc))
        raise
    finally:
        conn.close()

    return {
        'source': 'myScheme',
        'discoveredCount': discovered_count,
        'ingestedCount': ingested_count
    }


def main():
    parser = argparse.ArgumentParser(description='Ingest official scheme data from myScheme.gov.in')
    parser.add_argument('--db', default=DB_PATH, help='SQLite database path')
    parser.add_argument('--limit', type=int, default=25, help='Maximum scheme pages to ingest. Use 0 for all.')
    parser.add_argument('--delay', type=float, default=0.5, help='Delay between page requests in seconds')
    parser.add_argument('--keyword', default='', help='Optional myScheme search keyword, such as housing or scholarship')
    args = parser.parse_args()

    result = ingest_myscheme(
        db_path=args.db,
        limit=args.limit,
        delay=args.delay,
        keyword=args.keyword
    )
    print(result)


if __name__ == '__main__':
    main()
