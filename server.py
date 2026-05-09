import http.server
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

try:
    from scheme_ingestion import ensure_scheme_columns, ingest_myscheme
except ImportError:
    ensure_scheme_columns = None
    ingest_myscheme = None

try:
    from job_ingestion import ingest_jobs
except ImportError:
    ingest_jobs = None


def load_env_file(path='.env'):
    if not os.path.exists(path):
        return

    with open(path, 'r', encoding='utf-8') as env_file:
        for line in env_file:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, value = line.split('=', 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_env_file()

DB_PATH = os.environ.get('COMMUNITY_AI_DB', 'community_ai_demo.db')
PORT = int(os.environ.get('PORT', '8001'))
AI_PROVIDER = os.environ.get('AI_PROVIDER', 'mock').lower()
OPENAI_API_KEY = os.environ.get('OPENAI_API_KEY', '')
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY', '')
OPENROUTER_API_KEY = os.environ.get('OPENROUTER_API_KEY', '')
AI_API_KEY = os.environ.get('AI_API_KEY', '')
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_FILES = {
    '/': 'index.html',
    '/index.html': 'index.html',
    '/login.html': 'login.html',
    '/dashboard.html': 'dashboard.html',
    '/style.css': 'style.css',
    '/styles.css': 'style.css',
    '/app.js': 'app.js',
    '/data.js': 'data.js'
}


def get_ai_model():
    if AI_PROVIDER == 'gemini':
        return os.environ.get('GEMINI_MODEL') or os.environ.get('AI_MODEL') or 'gemini-2.5-flash'
    if AI_PROVIDER == 'openrouter':
        return os.environ.get('OPENROUTER_MODEL') or os.environ.get('AI_MODEL') or 'google/gemini-flash-2.5'
    if AI_PROVIDER == 'openai':
        return os.environ.get('OPENAI_MODEL') or os.environ.get('AI_MODEL') or 'gpt-4.1-mini'
    return os.environ.get('AI_MODEL') or 'mock'


AI_MODEL = get_ai_model()

KNOWN_SCHEME_APPLY_URLS = [
    {
        "keywords": ("pradhan mantri kaushal vikas yojana", "pmkvy"),
        "url": "https://www.skillindiadigital.gov.in/home"
    },
    {
        "keywords": ("stand-up india", "stand up india"),
        "url": "https://www.standupmitra.in/"
    }
]


def active_ai_key_present():
    if AI_PROVIDER == 'openai':
        return bool(OPENAI_API_KEY or AI_API_KEY)
    if AI_PROVIDER == 'gemini':
        return bool(GEMINI_API_KEY or AI_API_KEY)
    if AI_PROVIDER == 'openrouter':
        return bool(OPENROUTER_API_KEY or AI_API_KEY)
    return bool(AI_API_KEY or OPENAI_API_KEY or GEMINI_API_KEY or OPENROUTER_API_KEY)


def is_myscheme_url(url):
    try:
        parsed = urllib.parse.urlparse(url or '')
    except (TypeError, ValueError):
        return False
    return parsed.scheme in {'http', 'https'} and parsed.netloc.endswith('myscheme.gov.in')


def normalize_external_url(url):
    return str(url or '').strip()


def is_document_url(url):
    try:
        path = urllib.parse.urlparse(url or '').path.lower()
    except (TypeError, ValueError):
        return False
    return path.endswith(('.pdf', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx'))


def known_scheme_apply_url(scheme):
    text = f"{scheme.get('name') or ''} {scheme.get('slug') or ''}".lower()
    for item in KNOWN_SCHEME_APPLY_URLS:
        if any(keyword in text for keyword in item["keywords"]):
            return item["url"]
    return ""


def scheme_apply_url(scheme):
    source_url = normalize_external_url(scheme.get("sourceUrl") or scheme.get("source_url"))
    apply_url = normalize_external_url(scheme.get("applyUrl") or scheme.get("apply_url"))
    known_url = known_scheme_apply_url(scheme)
    if known_url:
        return known_url
    if is_myscheme_url(source_url):
        return source_url
    if apply_url and not is_document_url(apply_url):
        return apply_url
    return apply_url or source_url


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def hash_password(password):
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), 120000)
    return f'pbkdf2_sha256${salt}${digest.hex()}'


def verify_password(password, stored_hash):
    try:
        algorithm, salt, expected = stored_hash.split('$', 2)
    except ValueError:
        return False
    if algorithm != 'pbkdf2_sha256':
        return False
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt.encode('utf-8'), 120000).hex()
    return hmac.compare_digest(digest, expected)


def db_execute(query, params=()):
    conn = sqlite3.connect(DB_PATH)
    ensure_database(conn)
    cursor = conn.cursor()
    cursor.execute(query, params)
    conn.commit()
    lastrowid = cursor.lastrowid
    conn.close()
    return lastrowid


def row_from_db(query, params=()):
    rows = rows_from_db(query, params)
    return rows[0] if rows else None


def ensure_database(conn):
    if ensure_scheme_columns:
        ensure_scheme_columns(conn)
    cursor = conn.cursor()
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        full_name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS user_profiles (
        user_id INTEGER PRIMARY KEY,
        name TEXT,
        age TEXT,
        state TEXT,
        occupation TEXT,
        education TEXT,
        qualification TEXT,
        expected_salary TEXT,
        field_type TEXT,
        skills TEXT,
        income TEXT,
        profile_completed TEXT,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    ''')
    cursor.execute('PRAGMA table_info(user_profiles)')
    profile_columns = {row[1] for row in cursor.fetchall()}
    extra_profile_columns = {
        'qualification': 'TEXT',
        'expected_salary': 'TEXT',
        'field_type': 'TEXT',
        'profile_completed': 'TEXT'
    }
    for column, column_type in extra_profile_columns.items():
        if column not in profile_columns:
            cursor.execute(f'ALTER TABLE user_profiles ADD COLUMN {column} {column_type}')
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
    job_columns = {row[1] for row in cursor.fetchall()}
    extra_job_columns = {
        'apply_url': 'TEXT',
        'source': 'TEXT',
        'source_url': 'TEXT',
        'description': 'TEXT',
        'posted_at': 'TEXT'
    }
    for column, column_type in extra_job_columns.items():
        if column not in job_columns:
            cursor.execute(f'ALTER TABLE jobs ADD COLUMN {column} {column_type}')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS sessions (
        token TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    ''')
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS chat_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        sender TEXT NOT NULL,
        message TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    ''')
    conn.commit()


def compact_scheme_for_prompt(scheme):
    return {
        "name": scheme.get("name"),
        "category": scheme.get("category"),
        "benefits": scheme.get("benefits") or scheme.get("description"),
        "eligibility": scheme.get("eligibility"),
        "documents": scheme.get("documents"),
        "matchScore": scheme.get("matchScore"),
        "matchReasons": scheme.get("matchReasons"),
        "sourceUrl": scheme.get("sourceUrl") or scheme.get("source_url"),
        "applyUrl": scheme_apply_url(scheme)
    }


def compact_job_for_prompt(job):
    return {
        "title": job.get("title"),
        "company": job.get("company"),
        "location": job.get("location"),
        "skills": job.get("skills"),
        "match": job.get("match"),
        "applyUrl": job.get("apply_url") or job.get("source_url")
    }


def extract_gemini_text(payload):
    candidates = payload.get("candidates") or []
    if not candidates:
        return ""
    parts = candidates[0].get("content", {}).get("parts", [])
    return "\n".join(part.get("text", "") for part in parts if part.get("text")).strip()


def extract_openai_text(payload):
    choices = payload.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content") or ""
    if isinstance(content, list):
        return "\n".join(part.get("text", "") for part in content if isinstance(part, dict)).strip()
    return str(content).strip()


def call_gemini(prompt):
    api_key = GEMINI_API_KEY or AI_API_KEY
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    model = urllib.parse.quote(AI_MODEL, safe="")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {
        "contents": [
            {
                "role": "user",
                "parts": [{"text": prompt}]
            }
        ],
        "generationConfig": {
            "temperature": 0.3,
            "maxOutputTokens": 700
        }
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": api_key
        },
        method="POST"
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return extract_gemini_text(json.loads(response.read().decode("utf-8")))


def call_openai_compatible(prompt, provider):
    if provider == "openrouter":
        api_key = OPENROUTER_API_KEY or AI_API_KEY
        url = "https://openrouter.ai/api/v1/chat/completions"
        if not api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured")
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8001",
            "X-Title": "CommunityAI"
        }
    else:
        api_key = OPENAI_API_KEY or AI_API_KEY
        url = "https://api.openai.com/v1/chat/completions"
        if not api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured")
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

    body = {
        "model": AI_MODEL,
        "messages": [
            {"role": "system", "content": "You are CommunityAI, a concise citizen assistance assistant."},
            {"role": "user", "content": prompt}
        ],
        "temperature": 0.3,
        "max_tokens": 700
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST"
    )

    with urllib.request.urlopen(request, timeout=45) as response:
        return extract_openai_text(json.loads(response.read().decode("utf-8")))


def build_ai_prompt(message, profile, schemes, jobs):
    context = {
        "userMessage": message,
        "profile": profile,
        "officialSchemes": [compact_scheme_for_prompt(scheme) for scheme in schemes[:5]],
        "jobs": [compact_job_for_prompt(job) for job in jobs[:5]]
    }
    return (
        "You are CommunityAI, an assistant for Indian citizens. "
        "Use only the provided scheme/job context. Do not invent government schemes. "
        "If information is missing, say that the official source should be checked. "
        "Answer the user's exact question first. If they ask about pension, senior citizens, "
        "education, household support, housing, or a named scheme, do not recommend unrelated "
        "categories above the relevant records. Give concise eligibility notes, documents, "
        "next steps, and source/apply links when available.\n\n"
        f"Context JSON:\n{json.dumps(context, ensure_ascii=False)}"
    )


def generate_ai_response(message, profile, schemes, jobs, fallback_response):
    if AI_PROVIDER not in ("gemini", "openai", "openrouter") or not active_ai_key_present():
        return fallback_response, "mock"

    try:
        prompt = build_ai_prompt(message, profile, schemes, jobs)
        if AI_PROVIDER == "gemini":
            response = call_gemini(prompt)
        else:
            response = call_openai_compatible(prompt, AI_PROVIDER)
        return response or fallback_response, AI_PROVIDER
    except Exception as exc:
        print(f"{AI_PROVIDER} call failed: {exc}")
        return fallback_response, "mock-fallback"



def rows_from_db(query, params=()):
    conn = sqlite3.connect(DB_PATH)
    ensure_database(conn)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    return rows


def split_csv(value):
    if not value:
        return []
    if isinstance(value, list):
        return value
    return [item.strip() for item in value.split(',') if item.strip()]


def normalize_scheme(row):
    scheme = dict(row)
    scheme['documents'] = split_csv(scheme.get('documents'))
    scheme['source_url'] = normalize_external_url(scheme.get('source_url'))
    scheme['apply_url'] = scheme_apply_url(scheme)
    if not scheme.get('category'):
        scheme['category'] = infer_scheme_category(scheme)
    return scheme


def normalize_job(row):
    job = dict(row)
    if 'match_percent' in job:
        job['match'] = job.pop('match_percent')
    job['skills'] = split_csv(job.get('skills'))
    return job


def get_profile_defaults():
    return {
        "name": "Demo Citizen",
        "age": "24",
        "state": "Karnataka",
        "occupation": "Student",
        "education": "Graduate",
        "qualification": "Graduate",
        "expected_salary": "400000",
        "field_type": "Technology",
        "skills": "React, JavaScript, CSS",
        "income": "450000",
        "profile_completed": ""
    }


def parse_number(value, default=0):
    try:
        return int(''.join(ch for ch in str(value or '') if ch.isdigit()) or default)
    except (TypeError, ValueError):
        return default


def infer_scheme_category(scheme):
    text = " ".join([
        scheme.get('name', ''),
        scheme.get('benefits', ''),
        scheme.get('eligibility', ''),
        scheme.get('description', ''),
        scheme.get('raw_text', '')
    ]).lower()
    category_keywords = [
        ('Education', ['education', 'student', 'scholarship', 'school', 'college', 'learning']),
        ('Skills & Employment', ['skill', 'employment', 'job', 'training', 'apprentice', 'livelihood']),
        ('Business', ['startup', 'entrepreneur', 'business', 'msme', 'enterprise', 'loan']),
        ('Housing', ['housing', 'house', 'awas', 'shelter', 'home']),
        ('Agriculture', ['farmer', 'agriculture', 'crop', 'kisan', 'irrigation']),
        ('Health', ['health', 'medical', 'hospital', 'insurance', 'ayushman']),
        ('Women & Child', ['women', 'girl', 'child', 'mother', 'pregnant']),
        ('Social Welfare', ['pension', 'welfare', 'disability', 'senior citizen', 'widow'])
    ]
    for category, keywords in category_keywords:
        if any(keyword in text for keyword in keywords):
            return category
    return 'General Welfare'


def classify_message_intent(message):
    lowered = (message or '').strip().lower()
    compact = re.sub(r'[^a-z0-9 ]+', ' ', lowered)
    words = set(compact.split())

    greetings = {'hi', 'hello', 'hey', 'namaste', 'hii', 'hola'}
    thanks = {'thanks', 'thank', 'thankyou'}
    if words and words.issubset(greetings | {'there', 'bro', 'buddy'}):
        return 'greeting'
    if any(word in words for word in thanks):
        return 'thanks'

    if any(word in compact for word in ['profile', 'my details', 'my information', 'edit profile']):
        return 'profile'
    if any(word in compact for word in [
        'scheme', 'yojana', 'benefit', 'grant', 'subsidy', 'scholarship',
        'pension', 'housing', 'house', 'home', 'property', 'flat', 'apartment',
        'plot', 'real estate', 'senior citizen', 'elderly', 'old people',
        'old peoples', 'old age', 'continue with'
    ]):
        return 'schemes'
    if any(word in compact for word in ['job', 'career', 'work', 'employment', 'hire', 'salary', 'internship']):
        return 'jobs'
    if any(word in compact for word in ['recommend', 'eligible', 'eligibility', 'best for me', 'match', 'personalized']):
        return 'recommendations'
    return 'general'


def scheme_focus_from_message(message):
    compact = re.sub(r'[^a-z0-9 ]+', ' ', (message or '').lower())
    focus_groups = [
        {
            "label": "pension and senior citizen support",
            "category": "Pension",
            "keywords": [
                "pension", "senior", "senior citizen", "elderly", "old",
                "old people", "old peoples", "old age", "aged", "retirement",
                "retired", "trader", "self employed", "continue"
            ],
            "strongKeywords": [
                "pension", "senior citizen", "elderly", "old age",
                "retirement", "retired"
            ],
            "minStrongHits": 1
        },
        {
            "label": "household support",
            "category": "",
            "keywords": [
                "household", "family", "ration", "food", "lpg", "gas",
                "electricity", "water", "domestic", "home support"
            ],
            "strongKeywords": [
                "household", "ration", "food", "lpg", "gas", "electricity",
                "water"
            ],
            "minStrongHits": 1
        },
        {
            "label": "property and housing",
            "category": "Housing",
            "keywords": [
                "property", "properties", "housing", "house", "home", "flat",
                "apartment", "plot", "real estate", "awas", "shelter", "pucca",
                "construction", "ghar"
            ],
            "strongKeywords": [
                "housing", "house", "flat", "apartment", "real estate", "awas",
                "shelter", "pucca", "construction", "ghar"
            ],
            "minStrongHits": 2
        },
        {
            "label": "education and scholarships",
            "category": "Education",
            "keywords": [
                "education", "student", "scholarship", "school", "college",
                "degree", "study", "tuition", "learning"
            ]
        },
        {
            "label": "jobs and skill development",
            "category": "Skills & Employment",
            "keywords": [
                "skill", "training", "employment", "job", "career",
                "apprentice", "placement", "livelihood"
            ]
        },
        {
            "label": "business and startups",
            "category": "Business",
            "keywords": [
                "business", "startup", "entrepreneur", "msme", "enterprise",
                "seed fund", "working capital"
            ]
        },
        {
            "label": "health support",
            "category": "Health",
            "keywords": [
                "health", "medical", "hospital", "insurance", "treatment",
                "ayushman"
            ]
        }
    ]

    for group in focus_groups:
        if any(keyword in compact for keyword in group["keywords"]):
            return group
    return None


def tokenize_for_search(value):
    stopwords = {
        'a', 'an', 'am', 'and', 'any', 'are', 'as', 'about', 'for', 'from',
        'continue', 'future', 'give', 'going', 'govt', 'government', 'had',
        'i', 'in', 'is', 'it', 'launched', 'me', 'my', 'of', 'old', 'peoples',
        'on', 'or', 'our', 'please', 'related', 'scheme', 'schemes', 'show',
        'since', 'tell', 'the', 'them', 'to', 'updated', 'visit', 'want',
        'which', 'with', 'you'
    }
    words = re.findall(r'[a-z0-9]+', (value or '').lower())
    return [word for word in words if len(word) > 2 and word not in stopwords]


def text_has_keyword(text, keyword):
    escaped = re.escape(keyword)
    if ' ' in keyword:
        return re.search(rf'(?<![a-z0-9]){escaped}(?![a-z0-9])', text) is not None
    return re.search(rf'\b{escaped}\b', text) is not None


def scheme_search_text(scheme):
    return " ".join([
        str(scheme.get('name') or ''),
        str(scheme.get('category') or ''),
        str(scheme.get('benefits') or ''),
        str(scheme.get('eligibility') or ''),
        str(scheme.get('description') or ''),
        str(scheme.get('application_process') or ''),
        str(scheme.get('raw_text') or ''),
        str(scheme.get('ministry') or ''),
        str(scheme.get('state') or '')
    ]).lower()


def retrieve_relevant_schemes(message, profile, schemes, limit=12):
    query_focus = scheme_focus_from_message(message)
    query_terms = tokenize_for_search(message)
    profile_terms = tokenize_for_search(" ".join([
        profile.get('state', ''),
        profile.get('occupation', ''),
        profile.get('education', ''),
        profile.get('qualification', ''),
        profile.get('field_type', ''),
        profile.get('skills', '')
    ]))

    scored = []
    for scheme in schemes:
        text = scheme_search_text(scheme)
        category = (scheme.get('category') or '').lower()
        score = 0

        for term in query_terms:
            if text_has_keyword(text, term):
                score += 12
            if text_has_keyword((scheme.get('name') or '').lower(), term):
                score += 18
            if text_has_keyword(category, term):
                score += 10
        name_text = (scheme.get('name') or '').lower()
        if query_terms and all(text_has_keyword(name_text, term) for term in query_terms[:4]):
            score += 60

        for term in profile_terms:
            if text_has_keyword(text, term):
                score += 2

        if query_focus:
            focus_category = (query_focus.get("category") or "").lower()
            strong_keywords = query_focus.get("strongKeywords") or query_focus["keywords"]
            strong_hits = [keyword for keyword in strong_keywords if text_has_keyword(text, keyword)]
            if focus_category and focus_category in category:
                score += 55
            min_hits = query_focus.get("minStrongHits", 2)
            if len(strong_hits) >= min_hits:
                score += 35
            elif strong_hits:
                score += 15

        if str(scheme.get('source') or '').lower().startswith('myscheme'):
            score += 8
        if scheme.get('source_url') or scheme.get('apply_url'):
            score += 5

        if score > 0:
            candidate = dict(scheme)
            candidate['retrievalScore'] = score
            scored.append(candidate)

    if not scored:
        return schemes[:limit]

    return sorted(scored, key=lambda item: item.get('retrievalScore', 0), reverse=True)[:limit]


def ranked_schemes_for_profile(profile, schemes, message=''):
    age = parse_number(profile.get('age'))
    income = parse_number(profile.get('income'))
    expected_salary = parse_number(profile.get('expected_salary'))
    query_focus = scheme_focus_from_message(message)
    message_text = re.sub(r'[^a-z0-9 ]+', ' ', (message or '').lower())
    senior_query = any(term in message_text for term in ['old', 'elderly', 'senior', 'vridh', 'aged'])
    profile_state = (profile.get('state') or '').lower()
    profile_text = " ".join([
        profile.get('occupation', ''),
        profile.get('education', ''),
        profile.get('qualification', ''),
        profile.get('field_type', ''),
        profile.get('skills', '')
    ]).lower()

    ranked = []
    for scheme in schemes:
        score = 45
        reasons = []
        category = (scheme.get('category') or '').lower()
        focus_priority = 0
        focus_hit_count = 0
        senior_priority = 0
        direct_focus_match = False
        text = " ".join([
            str(scheme.get('name') or ''),
            str(scheme.get('category') or ''),
            str(scheme.get('benefits') or ''),
            str(scheme.get('eligibility') or ''),
            str(scheme.get('description') or '')
        ]).lower()

        if query_focus:
            focus_category = (query_focus.get("category") or "").lower()
            focus_keywords = query_focus["keywords"]
            strong_keywords = query_focus.get("strongKeywords") or focus_keywords
            keyword_hits = [keyword for keyword in focus_keywords if text_has_keyword(text, keyword)]
            strong_hits = [keyword for keyword in strong_keywords if text_has_keyword(text, keyword)]
            category_focus_match = bool(focus_category) and focus_category in category
            min_hits = query_focus.get("minStrongHits", 2)
            direct_focus_match = category_focus_match or len(strong_hits) >= min_hits
            focus_priority = 2 if category_focus_match else 1 if direct_focus_match else 0
            focus_hit_count = len(strong_hits)

            if direct_focus_match:
                score += 60 if category_focus_match else 25
                reasons.append(f"matches your request for {query_focus['label']} schemes")
                score += min(len(strong_hits) * 3, 12)
            else:
                score -= 90

        use_profile_boosts = not query_focus or direct_focus_match

        if senior_query and any(word in text for word in ['old age', 'senior citizen', 'vridh', 'vridhjan', 'elderly']):
            score += 35
            senior_priority = 1
            reasons.append("specifically mentions old-age or senior-citizen pension support")

        if profile_state and profile_state in text:
            score += 14
            reasons.append(f"matches your saved state: {profile.get('state')}")

        if use_profile_boosts and income and income <= 600000:
            score += 18
            reasons.append("income fits low or middle income eligibility patterns")
        elif use_profile_boosts and income:
            score += 6
            reasons.append("income is available for eligibility screening")

        if use_profile_boosts and 18 <= age <= 35 and any(word in text for word in ['skill', 'startup', 'education', 'youth']):
            score += 18
            reasons.append("age range is strong for youth, skill, education, or startup support")

        if use_profile_boosts and any(word in profile_text for word in ['student', 'graduate', 'diploma', '12th', 'education']) and any(word in category for word in ['education', 'skill']):
            score += 20
            reasons.append("qualification and occupation align with education or skilling support")

        if use_profile_boosts and any(word in profile_text for word in ['business', 'startup', 'entrepreneur']) and any(word in category for word in ['business', 'entrepreneur']):
            score += 22
            reasons.append("field interest aligns with business/startup support")

        if use_profile_boosts and any(word in profile_text for word in ['technology', 'tech', 'software', 'react', 'javascript', 'data']) and any(word in text for word in ['skill', 'startup', 'digital']):
            score += 12
            reasons.append("skills and field type align with digital/skilling opportunities")

        if use_profile_boosts and expected_salary and expected_salary <= 500000 and any(word in text for word in ['skill', 'employment', 'training']):
            score += 8
            reasons.append("salary expectation suggests training and placement support may help")

        if use_profile_boosts and 'housing' in category and income and income <= 600000:
            score += 16
            reasons.append("income profile is relevant for affordable housing schemes")

        if not reasons:
            reasons.append("basic profile information is sufficient for initial screening")

        official_priority = 1 if str(scheme.get('source') or '').lower().startswith('myscheme') else 0
        if official_priority:
            score += 6
            reasons.append("official myScheme source record")

        personalized = dict(scheme)
        personalized['matchScore'] = max(1, min(score, 99))
        personalized['matchReasons'] = reasons[:3]
        personalized['rankLabel'] = 'Best Match' if score >= 80 else 'Good Match' if score >= 65 else 'Possible Match'
        personalized['officialPriority'] = official_priority
        personalized['focusPriority'] = focus_priority
        personalized['focusHitCount'] = focus_hit_count
        personalized['seniorPriority'] = senior_priority
        personalized['rawScore'] = score
        ranked.append(personalized)

    return sorted(
        ranked,
        key=lambda item: (
            item.get('focusPriority', 0),
            item.get('seniorPriority', 0),
            item.get('rawScore', 0),
            item.get('matchScore', 0),
            item.get('focusHitCount', 0),
            item.get('officialPriority', 0)
        ),
        reverse=True
    )


def build_agent_trace(message, profile, schemes, jobs):
    intent = classify_message_intent(message)
    scheme_focus = scheme_focus_from_message(message)
    profile_state = profile.get('state') or 'your state'
    profile_skills = profile.get('skills') or 'your listed skills'

    if intent == 'greeting':
        return {
            "response": "Hi! I can help you find government schemes and local jobs. Complete or edit your profile, then ask me things like 'rank schemes for me' or 'find jobs for my skills'.",
            "mode": "intent",
            "provider": AI_PROVIDER,
            "model": AI_MODEL,
            "profile": profile,
            "intent": intent,
            "agents": [
                {
                    "agent": "Master AI Agent",
                    "status": "ready",
                    "message": "Greeted the user and waited for a specific scheme, job, or profile request."
                }
            ],
            "schemes": [],
            "rankedSchemes": [],
            "jobs": [],
            "documentChecklist": [],
            "reminders": []
        }

    if intent == 'thanks':
        return {
            "response": "You're welcome. When you want, I can re-rank schemes after a profile change or help you compare jobs and documents.",
            "mode": "intent",
            "provider": AI_PROVIDER,
            "model": AI_MODEL,
            "profile": profile,
            "intent": intent,
            "agents": [],
            "schemes": [],
            "rankedSchemes": [],
            "jobs": [],
            "documentChecklist": [],
            "reminders": []
        }

    wants_schemes = intent in {'schemes', 'recommendations', 'profile'}
    wants_jobs = intent in {'jobs', 'recommendations'}

    retrieved_schemes = retrieve_relevant_schemes(message, profile, schemes)
    ranked_schemes = ranked_schemes_for_profile(profile, retrieved_schemes, message)
    selected_schemes = ranked_schemes[:3] if wants_schemes else []
    selected_jobs = jobs[:3] if wants_jobs else []

    steps = [
        {
            "agent": "Master AI Agent",
            "status": "complete",
            "message": "Understood the request and routed it to the right specialist agents."
        }
    ]

    if wants_schemes:
        ranking_scope = (
            f"{scheme_focus['label']} schemes"
            if scheme_focus else "government schemes"
        )
        steps.append({
            "agent": "Scheme Agent",
            "status": "complete",
            "message": f"Ranked {len(ranked_schemes)} {ranking_scope} for {profile_state} using your request plus age, income, qualification, salary expectation, field type, and skills."
        })

    if wants_jobs:
        steps.append({
            "agent": "Job Agent",
            "status": "complete",
            "message": f"Matched job opportunities against skills: {profile_skills}."
        })

    steps.extend([
        {
            "agent": "Eligibility Agent",
            "status": "complete",
            "message": "Checked age, income, education, documents, and skill match using demo rules."
        },
        {
            "agent": "Notification Agent",
            "status": "ready",
            "message": "Prepared reminders for missing documents and application deadlines."
        }
    ])

    scheme_line = ""
    if selected_schemes:
        top_scheme = selected_schemes[0]
        top_scheme_names = ", ".join(
            f"{scheme['name']} ({scheme.get('matchScore', 0)}%)"
            for scheme in selected_schemes[:3]
        )
        top_reasons = "; ".join(top_scheme.get('matchReasons', [])[:2])
        scheme_intro = (
            f"For {scheme_focus['label']}, your best ranked schemes are"
            if scheme_focus else "Your best ranked schemes are"
        )
        if scheme_focus and not top_scheme.get('focusPriority'):
            scheme_line = (
                f" I do not have an exact {scheme_focus['label']} match in the current local scheme dataset yet."
                f" Closest available options are: {top_scheme_names}."
                " Use the scheme cards below to open details, and ingest official myScheme data for stronger coverage."
            )
        else:
            source_hint = top_scheme.get('source_url') or top_scheme.get('apply_url') or 'the official scheme card'
            scheme_line = (
                f" {scheme_intro}: {top_scheme_names}."
                f" The top match is strongest because {top_reasons}."
                f" Open {source_hint} from the card below for official details and application steps."
            )

    job_line = ""
    if selected_jobs:
        top_job = selected_jobs[0]
        job_line = f" Your strongest job match is {top_job['title']} at {top_job['company']} with {top_job['match']}% skill match."

    if scheme_focus and selected_schemes:
        response = (
            f"I checked your saved profile and the current scheme database.{scheme_line}"
            " I also prepared a document checklist from the matched schemes."
        )
    else:
        response = (
            "I checked your saved profile and matched it with the current database."
            f"{scheme_line}{job_line} I also prepared a document checklist and reminder plan for the next steps."
        )
    if intent == 'general':
        response = (
            "I can help with scheme ranking, eligibility, documents, profile-based recommendations, and jobs. "
            "Ask me a specific question like 'Which schemes am I eligible for?' or 'Find jobs for my skills'."
        )

    checklist = []
    for scheme in selected_schemes:
        for document in scheme.get('documents', []):
            if document not in checklist:
                checklist.append(document)

    return {
        "response": response,
        "mode": "mock",
        "provider": AI_PROVIDER,
        "model": AI_MODEL,
        "profile": profile,
        "intent": intent,
        "retrievalMode": "sqlite-rag",
        "agents": steps,
        "schemes": selected_schemes,
        "rankedSchemes": ranked_schemes if wants_schemes else [],
        "jobs": selected_jobs,
        "documentChecklist": checklist,
        "reminders": [
            {
                "title": "Verify required documents",
                "channel": "WhatsApp",
                "suggestedTime": "Tomorrow 10:00 AM"
            },
            {
                "title": "Review top application",
                "channel": "Dashboard",
                "suggestedTime": "This week"
            }
        ]
    }

class CommunityAIHandler(http.server.BaseHTTPRequestHandler):
    def _set_headers(self, status=200, content_type='application/json'):
        self.send_response(status)
        self.send_header('Content-type', content_type)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()

    def write_json(self, payload, status=200):
        self._set_headers(status)
        self.wfile.write(json.dumps(payload).encode('utf-8'))

    def serve_static(self, path):
        filename = STATIC_FILES.get(path)
        if not filename:
            self.write_json({"error": "Not Found"}, 404)
            return

        file_path = os.path.join(BASE_DIR, filename)
        if not os.path.exists(file_path):
            self.write_json({"error": "File not found"}, 404)
            return

        content_type = mimetypes.guess_type(file_path)[0] or 'application/octet-stream'
        self._set_headers(200, content_type)
        with open(file_path, 'rb') as static_file:
            self.wfile.write(static_file.read())

    def read_json(self):
        content_length = int(self.headers.get('Content-Length', 0))
        if content_length == 0:
            return {}
        post_data = self.rfile.read(content_length)
        try:
            return json.loads(post_data.decode('utf-8'))
        except json.JSONDecodeError:
            return {}

    def get_bearer_token(self):
        auth_header = self.headers.get('Authorization', '')
        if not auth_header.startswith('Bearer '):
            return ''
        return auth_header.replace('Bearer ', '', 1).strip()

    def get_current_user(self):
        token = self.get_bearer_token()
        if not token:
            return None
        row = row_from_db('''
            SELECT users.id, users.full_name, users.email
            FROM sessions
            JOIN users ON users.id = sessions.user_id
            WHERE sessions.token = ? AND sessions.expires_at > ?
        ''', (token, now_iso()))
        return dict(row) if row else None

    def require_user(self):
        user = self.get_current_user()
        if not user:
            self.write_json({"error": "Authentication required"}, 401)
            return None
        return user

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_GET(self):
        parsed_path = urllib.parse.urlparse(self.path)
        
        if parsed_path.path == '/api/schemes':
            self.get_schemes(parsed_path.query)
        elif parsed_path.path == '/api/jobs':
            self.get_jobs(parsed_path.query)
        elif parsed_path.path == '/api/health':
            self.get_health()
        elif parsed_path.path == '/api/config':
            self.get_config()
        elif parsed_path.path == '/api/me':
            self.get_me()
        elif parsed_path.path == '/api/ingestion-runs':
            self.get_ingestion_runs()
        else:
            self.serve_static(parsed_path.path)

    def do_POST(self):
        parsed_path = urllib.parse.urlparse(self.path)
        path = parsed_path.path.rstrip('/') or '/'
        data = self.read_json()

        if path == '/api/chat':
            self.handle_chat(data)
        elif path == '/api/profile':
            self.handle_profile(data)
        elif path == '/api/recommendations':
            self.handle_recommendations(data)
        elif path == '/api/auth/register':
            self.handle_register(data)
        elif path == '/api/auth/login':
            self.handle_login(data)
        elif path == '/api/auth/logout':
            self.handle_logout()
        elif path == '/api/ingest/schemes':
            self.handle_scheme_ingestion(data)
        elif path == '/api/ingest/jobs':
            self.handle_job_ingestion(data)
        else:
            self.write_json({"error": "Not Found"}, 404)

    def get_health(self):
        self.write_json({
            "status": "ok",
            "service": "CommunityAI Backend",
            "aiProvider": AI_PROVIDER,
            "aiModel": AI_MODEL,
            "aiMode": AI_PROVIDER if active_ai_key_present() else "mock",
            "aiKeyConfigured": active_ai_key_present(),
            "keysDetected": {
                "openai": bool(OPENAI_API_KEY),
                "gemini": bool(GEMINI_API_KEY),
                "openrouter": bool(OPENROUTER_API_KEY),
                "generic": bool(AI_API_KEY)
            }
        })

    def get_config(self):
        self.write_json({
            "aiProvider": AI_PROVIDER,
            "aiModel": AI_MODEL,
            "aiKeyConfigured": active_ai_key_present(),
            "requiredKeysForCurrentPhase": [
                "GEMINI_API_KEY if AI_PROVIDER=gemini",
                "OPENROUTER_API_KEY if AI_PROVIDER=openrouter",
                "OPENAI_API_KEY if AI_PROVIDER=openai"
            ],
            "optionalKeysForLater": [
                "WHATSAPP_ACCESS_TOKEN",
                "WHATSAPP_PHONE_NUMBER_ID",
                "SMTP_HOST",
                "SMTP_USER",
                "SMTP_PASSWORD"
            ]
        })

    def serialize_user(self, user):
        profile_row = row_from_db('SELECT * FROM user_profiles WHERE user_id = ?', (user['id'],))
        profile = get_profile_defaults()
        profile['name'] = user['full_name']
        if profile_row:
            saved_profile = dict(profile_row)
            saved_profile.pop('user_id', None)
            saved_profile.pop('updated_at', None)
            profile.update({key: value for key, value in saved_profile.items() if value is not None})
        return {
            "id": user['id'],
            "fullName": user['full_name'],
            "email": user['email'],
            "profile": profile
        }

    def create_session(self, user_id):
        token = secrets.token_urlsafe(32)
        created_at = now_iso()
        expires_at = (datetime.now(timezone.utc) + timedelta(days=14)).isoformat(timespec='seconds')
        db_execute(
            'INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)',
            (token, user_id, created_at, expires_at)
        )
        return token

    def get_me(self):
        user = self.require_user()
        if not user:
            return
        self.write_json({"user": self.serialize_user(user)})

    def handle_register(self, data):
        full_name = (data.get('fullName') or data.get('name') or '').strip()
        email = (data.get('email') or '').strip().lower()
        password = data.get('password') or ''

        if not full_name or not email or len(password) < 6:
            self.write_json({"error": "Name, valid email, and password with 6+ characters are required"}, 400)
            return

        existing = row_from_db('SELECT id FROM users WHERE email = ?', (email,))
        if existing:
            self.write_json({"error": "An account with this email already exists"}, 409)
            return

        user_id = db_execute(
            'INSERT INTO users (full_name, email, password_hash, created_at) VALUES (?, ?, ?, ?)',
            (full_name, email, hash_password(password), now_iso())
        )
        db_execute('''
            INSERT INTO user_profiles (user_id, name, updated_at)
            VALUES (?, ?, ?)
        ''', (user_id, full_name, now_iso()))

        user = {"id": user_id, "full_name": full_name, "email": email}
        token = self.create_session(user_id)
        self.write_json({"token": token, "user": self.serialize_user(user)}, 201)

    def handle_login(self, data):
        email = (data.get('email') or '').strip().lower()
        password = data.get('password') or ''
        user_row = row_from_db('SELECT * FROM users WHERE email = ?', (email,))

        if not user_row or not verify_password(password, user_row['password_hash']):
            self.write_json({"error": "Invalid email or password"}, 401)
            return

        user = dict(user_row)
        token = self.create_session(user['id'])
        self.write_json({"token": token, "user": self.serialize_user(user)})

    def handle_logout(self):
        token = self.get_bearer_token()
        if token:
            db_execute('DELETE FROM sessions WHERE token = ?', (token,))
        self.write_json({"status": "success"})

    def get_ingestion_runs(self):
        rows = rows_from_db('''
            SELECT id, source, started_at, finished_at, status,
                   discovered_count, ingested_count, error
            FROM ingestion_runs
            ORDER BY started_at DESC
            LIMIT 20
        ''')
        runs = []
        for row in rows:
            run = dict(row)
            run['discoveredCount'] = run.pop('discovered_count')
            run['ingestedCount'] = run.pop('ingested_count')
            run['startedAt'] = run.pop('started_at')
            run['finishedAt'] = run.pop('finished_at')
            runs.append(run)
        self.write_json(runs)

    def handle_scheme_ingestion(self, data):
        if ingest_myscheme is None:
            self.write_json({"error": "Scheme ingestion module is not available"}, 503)
            return

        try:
            limit = int(data.get('limit', 25))
            delay = float(data.get('delay', 0.5))
            keyword = (data.get('keyword') or '').strip()
        except (TypeError, ValueError):
            self.write_json({"error": "limit must be an integer and delay must be a number"}, 400)
            return

        if limit < 0:
            self.write_json({"error": "limit must be 0 or greater"}, 400)
            return
        if delay < 0:
            self.write_json({"error": "delay must be 0 or greater"}, 400)
            return

        try:
            result = ingest_myscheme(db_path=DB_PATH, limit=limit, delay=delay, keyword=keyword)
            self.write_json({"status": "success", **result})
        except Exception as exc:
            self.write_json({"status": "failed", "error": str(exc)}, 502)

    def handle_job_ingestion(self, data):
        if ingest_jobs is None:
            self.write_json({"error": "Job ingestion module is not available"}, 503)
            return

        try:
            limit = int(data.get('limit', 50))
            keyword = (data.get('keyword') or '').strip()
            location = (data.get('location') or '').strip()
            profile_skills = (data.get('profileSkills') or '').strip()
        except (TypeError, ValueError):
            self.write_json({"error": "limit must be an integer"}, 400)
            return

        try:
            result = ingest_jobs(
                db_path=DB_PATH,
                keyword=keyword,
                location=location,
                limit=limit,
                profile_skills=profile_skills
            )
            self.write_json({"status": "success", **result})
        except Exception as exc:
            self.write_json({"status": "failed", "error": str(exc)}, 502)

    def get_schemes(self, query_string=''):
        params = urllib.parse.parse_qs(query_string)
        category = params.get('category', [''])[0].lower()
        rows = rows_from_db('SELECT * FROM schemes')
        schemes = [normalize_scheme(row) for row in rows]

        if category:
            schemes = [scheme for scheme in schemes if category in scheme.get('category', '').lower()]

        self.write_json(schemes)

    def get_jobs(self, query_string=''):
        params = urllib.parse.parse_qs(query_string)
        location = params.get('location', [''])[0].lower()
        rows = rows_from_db('SELECT * FROM jobs')
        jobs = [normalize_job(row) for row in rows]

        if location:
            jobs = [job for job in jobs if location in job.get('location', '').lower()]

        self.write_json(jobs)

    def handle_chat(self, data):
        user = self.get_current_user()
        message = data.get('message', '').strip()
        profile = data.get('profile') or (self.serialize_user(user)['profile'] if user else get_profile_defaults())

        if not message:
            self.write_json({"error": "Message is required"}, 400)
            return

        schemes = [normalize_scheme(row) for row in rows_from_db('SELECT * FROM schemes')]
        jobs = [normalize_job(row) for row in rows_from_db('SELECT * FROM jobs')]

        time.sleep(0.35)
        payload = build_agent_trace(message, profile, schemes, jobs)
        intent = payload.get("intent", "general")
        if intent in {"greeting", "thanks", "general"}:
            ai_response, ai_mode = payload["response"], payload.get("mode", "intent")
        else:
            prompt_schemes = payload.get("rankedSchemes") or schemes
            prompt_jobs = payload.get("jobs") or jobs
            ai_response, ai_mode = generate_ai_response(message, profile, prompt_schemes, prompt_jobs, payload["response"])
        payload["response"] = ai_response
        payload["mode"] = ai_mode
        payload["provider"] = AI_PROVIDER
        payload["model"] = AI_MODEL
        if user:
            db_execute(
                'INSERT INTO chat_messages (user_id, sender, message, created_at) VALUES (?, ?, ?, ?)',
                (user['id'], 'user', message, now_iso())
            )
            db_execute(
                'INSERT INTO chat_messages (user_id, sender, message, created_at) VALUES (?, ?, ?, ?)',
                (user['id'], 'ai', payload["response"], now_iso())
            )
        self.write_json(payload)

    def handle_profile(self, data):
        user = self.require_user()
        if not user:
            return

        profile = {**get_profile_defaults(), **data}
        profile['name'] = profile.get('name') or user['full_name']
        profile['qualification'] = profile.get('qualification') or profile.get('education')
        profile['profile_completed'] = 'true' if all([
            profile.get('name'),
            profile.get('age'),
            profile.get('state'),
            profile.get('qualification') or profile.get('education'),
            profile.get('expected_salary'),
            profile.get('field_type')
        ]) else ''
        db_execute('''
            INSERT INTO user_profiles (
                user_id, name, age, state, occupation, education, qualification,
                expected_salary, field_type, skills, income, profile_completed, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                name = excluded.name,
                age = excluded.age,
                state = excluded.state,
                occupation = excluded.occupation,
                education = excluded.education,
                qualification = excluded.qualification,
                expected_salary = excluded.expected_salary,
                field_type = excluded.field_type,
                skills = excluded.skills,
                income = excluded.income,
                profile_completed = excluded.profile_completed,
                updated_at = excluded.updated_at
        ''', (
            user['id'],
            profile.get('name'),
            profile.get('age'),
            profile.get('state'),
            profile.get('occupation'),
            profile.get('education'),
            profile.get('qualification'),
            profile.get('expected_salary'),
            profile.get('field_type'),
            profile.get('skills'),
            profile.get('income'),
            profile.get('profile_completed'),
            now_iso()
        ))
        self.write_json({
            "status": "success",
            "message": "Profile updated in database!",
            "profile": profile
        })

    def handle_recommendations(self, data):
        profile = {**get_profile_defaults(), **(data.get('profile') or data)}
        schemes = [normalize_scheme(row) for row in rows_from_db('SELECT * FROM schemes')]
        jobs = [normalize_job(row) for row in rows_from_db('SELECT * FROM jobs')]
        payload = build_agent_trace("recommend schemes and jobs", profile, schemes, jobs)
        ai_response, ai_mode = generate_ai_response(
            "recommend schemes and jobs",
            profile,
            payload.get("rankedSchemes") or schemes,
            payload.get("jobs") or jobs,
            payload["response"]
        )
        payload["response"] = ai_response
        payload["mode"] = ai_mode
        payload["provider"] = AI_PROVIDER
        payload["model"] = AI_MODEL
        self.write_json(payload)

class ReusableHTTPServer(http.server.ThreadingHTTPServer):
    allow_reuse_address = True


def run(server_class=ReusableHTTPServer, handler_class=CommunityAIHandler, port=8001):
    server_address = ('', port)
    try:
        httpd = server_class(server_address, handler_class)
    except OSError as exc:
        print(f'Could not start CommunityAI on port {port}: {exc}')
        print('Close the process using that port or set a different PORT in .env.')
        raise

    print(f'Starting CommunityAI Backend on port {port}...')
    print(f'Open http://localhost:{port}/login.html')
    httpd.serve_forever()

if __name__ == "__main__":
    run(port=PORT)
