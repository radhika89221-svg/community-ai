import argparse
import html
import json
import re
import sqlite3
import urllib.parse
import urllib.request
from datetime import datetime, timezone

DB_PATH = 'community_ai.db'
ARBEITNOW_API_URL = 'https://www.arbeitnow.com/api/job-board-api'
USER_AGENT = 'CommunityAI/0.1 real-jobs-ingestion local-demo'


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def clean_text(value):
    value = html.unescape(re.sub(r'<[^>]+>', ' ', str(value or '')))
    return re.sub(r'\s+', ' ', value).strip()


def ensure_jobs_table(conn):
    cursor = conn.cursor()
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        company TEXT,
        location TEXT,
        skills TEXT,
        match_percent INTEGER,
        job_type TEXT,
        apply_url TEXT,
        source TEXT,
        source_url TEXT,
        description TEXT,
        posted_at TEXT
    )
    ''')
    cursor.execute('PRAGMA table_info(jobs)')
    existing = {row[1] for row in cursor.fetchall()}
    columns = {
        'apply_url': 'TEXT',
        'source': 'TEXT',
        'source_url': 'TEXT',
        'description': 'TEXT',
        'posted_at': 'TEXT'
    }
    for column, column_type in columns.items():
        if column not in existing:
            cursor.execute(f'ALTER TABLE jobs ADD COLUMN {column} {column_type}')
    conn.commit()


def fetch_jobs(keyword='', location='', limit=50):
    params = {}
    if keyword:
        params['search'] = keyword
    url = ARBEITNOW_API_URL
    if params:
        url = f'{url}?{urllib.parse.urlencode(params)}'
    request = urllib.request.Request(
        url,
        headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'}
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.loads(response.read().decode('utf-8'))
    items = payload.get('data') or []
    if location:
        lowered = location.lower()
        items = [item for item in items if lowered in ' '.join(item.get('location') or []).lower()]
    return items[:limit]


def infer_skills(text):
    skill_keywords = [
        'python', 'javascript', 'react', 'node', 'sql', 'excel', 'java',
        'communication', 'sales', 'marketing', 'customer support', 'data',
        'analytics', 'html', 'css', 'aws', 'devops', 'design', 'finance',
        'operations', 'project management'
    ]
    lowered = text.lower()
    skills = [skill.title() for skill in skill_keywords if skill in lowered]
    return ', '.join(skills[:8]) or 'Communication, Computer Basics'


def match_percent_for_profile(job_text, profile_skills=''):
    profile_terms = {
        term.strip().lower()
        for term in re.split(r'[,/ ]+', profile_skills or '')
        if len(term.strip()) > 2
    }
    if not profile_terms:
        return 60
    hits = sum(1 for term in profile_terms if term in job_text.lower())
    return max(45, min(95, 55 + hits * 15))


def upsert_job(conn, job, profile_skills=''):
    title = clean_text(job.get('title'))
    company = clean_text(job.get('company_name'))
    raw_location = job.get('location') or []
    if isinstance(raw_location, list):
        location = ', '.join(str(item) for item in raw_location if item)
    else:
        location = str(raw_location)
    location = clean_text(location) or 'Remote / Not specified'
    description = clean_text(job.get('description'))
    apply_url = job.get('url') or ''
    source_url = apply_url
    job_type = ', '.join(job.get('job_types') or []) or 'Full-time'
    skills = infer_skills(f'{title} {description}')
    match_percent = match_percent_for_profile(f'{title} {description} {skills}', profile_skills)
    posted_at = str(job.get('created_at') or '')

    cursor = conn.cursor()
    cursor.execute('SELECT id FROM jobs WHERE apply_url = ? OR (title = ? AND company = ?)', (apply_url, title, company))
    existing = cursor.fetchone()
    values = (
        title, company, location, skills, match_percent, job_type,
        apply_url, 'Arbeitnow', source_url, description[:1200], posted_at
    )
    if existing:
        cursor.execute('''
        UPDATE jobs
        SET title = ?, company = ?, location = ?, skills = ?, match_percent = ?,
            job_type = ?, apply_url = ?, source = ?, source_url = ?, description = ?, posted_at = ?
        WHERE id = ?
        ''', (*values, existing[0]))
    else:
        cursor.execute('''
        INSERT INTO jobs (
            title, company, location, skills, match_percent, job_type,
            apply_url, source, source_url, description, posted_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''', values)


def ingest_jobs(db_path=DB_PATH, keyword='', location='', limit=50, profile_skills=''):
    conn = sqlite3.connect(db_path)
    ensure_jobs_table(conn)
    jobs = fetch_jobs(keyword=keyword, location=location, limit=limit)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM jobs WHERE source IS NULL OR source IN ('local', 'demo')")
    ingested = 0
    for job in jobs:
        upsert_job(conn, job, profile_skills=profile_skills)
        ingested += 1
    conn.commit()
    conn.close()
    return {'source': 'Arbeitnow', 'discoveredCount': len(jobs), 'ingestedCount': ingested}


def main():
    parser = argparse.ArgumentParser(description='Ingest real job listings into CommunityAI')
    parser.add_argument('--db', default=DB_PATH)
    parser.add_argument('--keyword', default='')
    parser.add_argument('--location', default='')
    parser.add_argument('--limit', type=int, default=50)
    parser.add_argument('--profile-skills', default='')
    args = parser.parse_args()
    print(ingest_jobs(
        db_path=args.db,
        keyword=args.keyword,
        location=args.location,
        limit=args.limit,
        profile_skills=args.profile_skills
    ))


if __name__ == '__main__':
    main()
