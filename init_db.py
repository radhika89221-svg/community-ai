import sqlite3
import os
from datetime import datetime, timezone


def now_iso():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def init_db():
    db_path = os.environ.get('COMMUNITY_AI_DB', 'community_ai_demo.db')
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Create Schemes table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS schemes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        category TEXT,
        benefits TEXT,
        eligibility TEXT,
        documents TEXT,
        status TEXT,
        slug TEXT,
        source TEXT,
        source_url TEXT,
        ministry TEXT,
        state TEXT,
        description TEXT,
        application_process TEXT,
        apply_url TEXT,
        raw_text TEXT,
        last_seen_at TEXT,
        last_ingested_at TEXT
    )
    ''')

    cursor.execute('PRAGMA table_info(schemes)')
    existing = {row[1] for row in cursor.fetchall()}
    extra_columns = {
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
    for column, column_type in extra_columns.items():
        if column not in existing:
            cursor.execute(f'ALTER TABLE schemes ADD COLUMN {column} {column_type}')

    # Create Jobs table
    cursor.execute('''
    CREATE TABLE IF NOT EXISTS jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        company TEXT,
        location TEXT,
        skills TEXT,
        match_percent INTEGER,
        job_type TEXT
    )
    ''')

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

    # Clear local seed data only. Preserve official ingested schemes.
    cursor.execute("DELETE FROM schemes WHERE source IS NULL OR source = 'local'")
    cursor.execute('DELETE FROM jobs')

    # Seed Schemes
    schemes_data = [
        ("Pradhan Mantri Awas Yojana", "Housing", "Financial assistance for building a house with low-interest rates.", "Annual income below Rs. 6 Lakhs, family must not own a pucca house.", "Aadhar Card, Income Certificate, Address Proof", "High Match", "https://pmaymis.gov.in/"),
        ("Skill India Mission", "Education", "Free vocational training and certification for youth.", "Aged 18-35, basic education completed.", "Aadhar Card, Educational Certificates", "Eligible", "https://www.skillindiadigital.gov.in/"),
        ("Startup India Seed Fund", "Business", "Seed funding up to Rs. 20 Lakhs for early-stage startups.", "DPIIT recognized startup, less than 2 years old.", "Startup Registration, Pitch Deck, PAN Card", "Match Found", "https://www.startupindia.gov.in/")
    ]
    cursor.executemany('''
        INSERT INTO schemes (
            name, category, benefits, eligibility, documents, status,
            source, source_url, description, apply_url
        )
        VALUES (?, ?, ?, ?, ?, ?, 'local', '', ?, ?)
    ''', [(name, category, benefits, eligibility, documents, status, benefits, apply_url) for name, category, benefits, eligibility, documents, status, apply_url in schemes_data])

    # Seed Jobs
    jobs_data = [
        ("Frontend Developer", "TechNova Solutions", "Bangalore (Remote)", "React, TailwindCSS, JavaScript", 95, "Full-time"),
        ("Community Outreach Lead", "CivicSync NGO", "Mumbai", "Communication, Planning, Local Language", 88, "Contract"),
        ("Junior Data Analyst", "DataMinds Inc.", "Hyderabad", "Excel, SQL, Python", 72, "Full-time")
    ]
    cursor.executemany('INSERT INTO jobs (title, company, location, skills, match_percent, job_type) VALUES (?, ?, ?, ?, ?, ?)', jobs_data)

    conn.commit()
    conn.close()
    print("Database initialized successfully!")

if __name__ == "__main__":
    init_db()
