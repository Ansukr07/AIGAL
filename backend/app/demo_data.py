"""Sample workspace records for the local demo. Inserted once, and never into the test database."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

NOW = datetime.now(timezone.utc)


def ago(days: int) -> str:
    return (NOW - timedelta(days=days)).isoformat()


MATTERS = [
    ('11111111-1111-4111-8111-111111111101', 'Delayed possession claim', 'Greenfield Homes', 'Property', 'In review', 2),
    ('11111111-1111-4111-8111-111111111102', 'Employment notice period', 'Kabir Menon', 'Employment', 'Active', 6),
    ('11111111-1111-4111-8111-111111111103', 'Cheque dishonour notice', 'Northwind Traders', 'Commercial', 'Closed', 14),
    ('11111111-1111-4111-8111-111111111104', 'Maintenance application', 'Ananya Rao', 'Family', 'Active', 1),
]

REFUND_MATTER = ('11111111-1111-4111-8111-111111111105', 'Consumer refund dispute', 'Riya Shah', 'Consumer protection', 'Active', 4)

PUBLIC_MATTERS = [
    ('33333333-3333-4333-8333-333333333301', 'A seller refused a refund after a phone stopped charging in the first week.', 'Consumer', 3),
    ('33333333-3333-4333-8333-333333333302', 'The builder has not handed over the flat on the date in the agreement.', 'Property', 8),
]

ADVOCATES = [
    ('44444444-4444-4444-8444-444444444401', 'Rhea Kapoor', 'Kapoor and Associates', 'Consumer protection', 'Delhi', 'D/441/2012', 'Demo directory card. Enrollment was not checked against a live bar roll.'),
    ('44444444-4444-4444-8444-444444444402', 'Aditya Menon', 'Menon Chambers', 'Property', 'Mumbai', 'MAH/902/2014', 'Demo directory card. Enrollment was not checked against a live bar roll.'),
    ('44444444-4444-4444-8444-444444444403', 'Nandita Sen', 'Sen and Co', 'Employment', 'Bengaluru', 'KAR/218/2009', 'Demo directory card. Enrollment was not checked against a live bar roll.'),
    ('44444444-4444-4444-8444-444444444404', 'Vikram Shah', 'Shah Legal', 'Family', 'Chennai', 'TN/773/2016', 'Demo directory card. Enrollment was not checked against a live bar roll.'),
]

LEADS = [
    ('55555555-5555-4555-8555-555555555501', 'Consumer', 'Demo inquiry. A buyer says a phone seller refused a refund after the handset failed in the first week.', 'Rhea Kapoor', 'New', 1),
    ('55555555-5555-4555-8555-555555555502', 'Property', 'Demo inquiry. A buyer wants to discuss a delayed possession date in a builder agreement.', 'Aditya Menon', 'Contacted', 5),
    ('55555555-5555-4555-8555-555555555503', 'Employment', 'Demo inquiry. An employee received a short notice and wants to know which documents to gather.', 'Nandita Sen', 'Closed', 12),
]

DOCUMENTS = [
    ('22222222-2222-4222-8222-222222222201', 'refund-demand-note.txt', '11111111-1111-4111-8111-111111111105', None,
     'Sample workspace file.\n\nRiya Shah asked the seller for a refund after the phone stopped charging. This note is demo material for the document library. It is not a court filing.\n'),
    ('22222222-2222-4222-8222-222222222202', 'possession-letter.txt', '11111111-1111-4111-8111-111111111101', None,
     'Sample workspace file.\n\nGreenfield Homes agreed a possession date that has passed. This note is demo material. Check the agreement before treating any date as agreed.\n'),
    ('22222222-2222-4222-8222-222222222203', 'appointment-letter.txt', '11111111-1111-4111-8111-111111111102', None,
     'Sample workspace file.\n\nKabir Menon kept an appointment letter and a notice about the end of employment. This note is demo material.\n'),
    ('22222222-2222-4222-8222-222222222204', 'unlinked-invoice.txt', None, None,
     'Sample workspace file.\n\nAn invoice that has not been linked to a matter yet. This note is demo material.\n'),
    ('22222222-2222-4222-8222-222222222205', 'phone-complaint.txt', None, '33333333-3333-4333-8333-333333333301',
     'Sample workspace file.\n\nArun Das wrote down what happened with the phone and the refund request. This note is demo material for the public workspace.\n'),
]

SOURCES = [
    {
        'id': '66666666-6666-4666-8666-666666666601',
        'kind': 'statute',
        'title': 'Consumer Protection Act, 2019',
        'court': 'Parliament of India',
        'citation': 'Act 35 of 2019',
        'date': '2019-08-09',
        'url': 'https://www.indiacode.nic.in/',
        'summary': 'Demo library card. Look up the official text for consumer, defect, and unfair trade practice before relying on it.',
        'provenance': 'lawyer',
    },
    {
        'id': '66666666-6666-4666-8666-666666666602',
        'kind': 'statute',
        'title': 'Limitation Act, 1963',
        'court': 'Parliament of India',
        'citation': 'Act 36 of 1963',
        'date': '1963-10-05',
        'url': 'https://www.indiacode.nic.in/',
        'summary': 'Demo library card. Confirm the limitation entry that applies to the complaint before treating any period as running.',
        'provenance': 'lawyer',
    },
    {
        'id': '66666666-6666-4666-8666-666666666603',
        'kind': 'case',
        'title': 'Demo index card: defective goods complaint',
        'court': 'National Consumer Disputes Redressal Commission',
        'citation': 'Demo card, not a judgment',
        'date': '2024-03-12',
        'url': 'https://ncdrc.nic.in/',
        'summary': 'Demo library card for comparing how a defective-goods complaint is organised. It is not a reported holding.',
        'provenance': 'lawyer',
    },
    {
        'id': '66666666-6666-4666-8666-666666666604',
        'kind': 'case',
        'title': 'Demo index card: delayed possession',
        'court': 'Supreme Court of India',
        'citation': 'Demo card, not a judgment',
        'date': '2023-11-02',
        'url': 'https://www.sci.gov.in/',
        'summary': 'Demo library card pointing at the kind of possession dispute a lawyer would compare. It is not a reported holding.',
        'provenance': 'lawyer',
    },
]

CORPUS = [
    {
        'id': 'demo-cpa-2019',
        'kind': 'statute',
        'title': 'Consumer Protection Act, 2019 (demo index)',
        'court': 'Parliament of India',
        'citation': 'Act 35 of 2019',
        'url': 'https://www.indiacode.nic.in/',
        'date': '2019-08-09',
        'body': 'Demo index passage. A consumer complaint about a defective product, a refused refund, or an unfair trade practice is organised under the Consumer Protection Act, 2019. Check the official text for who is a consumer, what counts as a defect, and which commission can hear the complaint.',
    },
    {
        'id': 'demo-limitation-1963',
        'kind': 'statute',
        'title': 'Limitation Act, 1963 (demo index)',
        'court': 'Parliament of India',
        'citation': 'Act 36 of 1963',
        'url': 'https://www.indiacode.nic.in/',
        'date': '1963-10-05',
        'body': 'Demo index passage. Limitation for a consumer complaint depends on the entry that applies and on the dates of the defect, the notice, and the refusal. Confirm the period in the official schedule before treating a claim as in time.',
    },
    {
        'id': 'demo-ncdrc-refund',
        'kind': 'case',
        'title': 'Defective goods and refund complaints (demo index)',
        'court': 'National Consumer Disputes Redressal Commission',
        'citation': 'Demo index card',
        'url': 'https://ncdrc.nic.in/',
        'date': '2024-03-12',
        'body': 'Demo index passage. Comparable decisions on a refused refund for a defective phone usually turn on the purchase date, the defect, the seller response, and the forum. This card is not a judgment and does not state a holding.',
    },
    {
        'id': 'demo-possession',
        'kind': 'case',
        'title': 'Delayed possession claims (demo index)',
        'court': 'Supreme Court of India',
        'citation': 'Demo index card',
        'url': 'https://www.sci.gov.in/',
        'date': '2023-11-02',
        'body': 'Demo index passage. A delayed possession claim is compared against the agreement date, the promised possession date, and any grace period. This card is not a judgment and does not decide compensation.',
    },
]


def plan(query: str, plan_id: str, created: str, role: str, public_matter_id: str | None = None) -> dict:
    lawyer = role == 'lawyer'
    return {
        'id': plan_id,
        'query': query,
        'demo': True,
        'retrievalMode': 'keyword',
        'summary': 'Demo research plan. Passages in the local index are sample cards. Check each one against the official text and current law before you rely on it.' if lawyer else 'Demo starting point. This organises the question. It does not explain legal rights or give an answer.',
        'steps': [
            'Confirm the facts, relevant dates, and jurisdiction.',
            'Retrieve the statute provisions that may apply.',
            'Find decisions to compare and verify the citations.',
            'Prepare a source-grounded memo for lawyer review.',
        ] if lawyer else [
            'Write down what happened and when.',
            'Keep agreements, notices, receipts, and messages together.',
            'Check whether a notice, hearing, or deadline needs prompt attention.',
            'Prepare specific questions for a qualified lawyer.',
        ],
        'sources': [
            {
                'id': item['id'] + ':p1',
                'kind': item['kind'],
                'title': item['title'],
                'court': item['court'],
                'citation': item['citation'],
                'date': item['date'],
                'url': item['url'],
                'summary': item['body'],
                'provenance': 'corpus',
                'matchType': 'corpus_excerpt',
                'verification': 'unchecked',
            }
            for item in CORPUS[:2 if lawyer else 1]
        ],
        'status': 'Primary-source excerpts need review',
        'created_at': created,
        'public_matter_id': public_matter_id,
    }


PLANS = [
    plan('What limitation considerations apply to a consumer complaint?', '77777777-7777-4777-8777-777777777701', ago(2), 'lawyer'),
    plan('Build a research plan for a delayed possession claim', '77777777-7777-4777-8777-777777777702', ago(5), 'lawyer'),
    plan('Explore a consumer refund dispute', '77777777-7777-4777-8777-777777777703', ago(1), 'lawyer'),
    plan('The seller refused a refund for a phone that stopped charging.', '77777777-7777-4777-8777-777777777704', ago(3), 'user', PUBLIC_MATTERS[0][0]),
    plan('The builder missed the possession date in the agreement.', '77777777-7777-4777-8777-777777777705', ago(8), 'user', PUBLIC_MATTERS[1][0]),
]


def seed_demo_workspace(connection, owner: str, root: Path) -> None:
    connection.execute('CREATE TABLE IF NOT EXISTS owner_profiles (owner_id TEXT PRIMARY KEY, name TEXT NOT NULL, firm TEXT NOT NULL, practice_area TEXT NOT NULL, jurisdiction TEXT NOT NULL)')
    connection.execute('CREATE TABLE IF NOT EXISTS leads (id TEXT PRIMARY KEY, topic TEXT, summary TEXT, lawyer TEXT, status TEXT, created_at TEXT)')
    if 'owner_id' not in {row[1] for row in connection.execute('PRAGMA table_info(leads)')}:
        connection.execute('ALTER TABLE leads ADD COLUMN owner_id TEXT')

    refund = connection.execute('SELECT id FROM matters WHERE owner_id=? AND title=?', (owner, REFUND_MATTER[1])).fetchone()
    matters = list(MATTERS)
    if refund is None:
        matters.append(REFUND_MATTER)
    refund_id = refund['id'] if refund else REFUND_MATTER[0]
    for matter_id, title, client, domain, status, days in matters:
        created = ago(days)
        connection.execute(
            'INSERT OR IGNORE INTO matters (id,title,client,domain,status,owner_id,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)',
            (matter_id, title, client, domain, status, owner, created, created),
        )

    for doc_id, name, matter_id, public_id, text in DOCUMENTS:
        linked_matter = refund_id if matter_id == REFUND_MATTER[0] else matter_id
        payload = text.encode()
        path = root / doc_id
        if not path.exists():
            path.write_bytes(payload)
        connection.execute(
            'INSERT OR IGNORE INTO documents (id,name,size,owner_id,matter_id,public_matter_id) VALUES (?,?,?,?,?,?)',
            (doc_id, name, len(payload), owner, linked_matter, public_id),
        )

    for matter_id, description, topic, days in PUBLIC_MATTERS:
        created = ago(days)
        connection.execute(
            'INSERT OR IGNORE INTO public_matters (id,owner_id,description,topic,created_at,updated_at) VALUES (?,?,?,?,?,?)',
            (matter_id, owner, description, topic, created, created),
        )

    verified = NOW.isoformat()
    for advocate in ADVOCATES:
        connection.execute(
            'INSERT OR IGNORE INTO advocates (id,name,firm,practice_area,jurisdiction,enrollment_number,verification_source,verified_at,active) VALUES (?,?,?,?,?,?,?,?,1)',
            (*advocate, verified),
        )
        connection.execute('UPDATE advocates SET verified_at=?, active=1 WHERE id=?', (verified, advocate[0]))

    for lead_id, topic, summary, lawyer, status, days in LEADS:
        connection.execute(
            'INSERT OR IGNORE INTO leads (id,topic,summary,lawyer,status,created_at,owner_id) VALUES (?,?,?,?,?,?,?)',
            (lead_id, topic, summary, lawyer, status, ago(days), owner),
        )

    for source in SOURCES:
        connection.execute(
            'INSERT OR IGNORE INTO saved_sources (id,result,owner_id) VALUES (?,?,?)',
            (source['id'], json.dumps(source), owner),
        )

    for item in PLANS:
        encoded = json.dumps(item)
        connection.execute(
            'INSERT OR IGNORE INTO research_history (id,owner_id,role,result,created_at) VALUES (?,?,?,?,?)',
            (item['id'], owner, 'lawyer' if item['id'].endswith(('01', '02', '03')) else 'user', encoded, item['created_at']),
        )
        if item['id'].endswith(('01', '02', '03')):
            connection.execute(
                'INSERT OR IGNORE INTO research (id,query,result,owner_id) VALUES (?,?,?,?)',
                (item['id'], item['query'], encoded, owner),
            )

    profile = connection.execute('SELECT name, firm, practice_area FROM owner_profiles WHERE owner_id=?', (owner,)).fetchone()
    if profile is None or not (profile['name'] or '').strip():
        connection.execute(
            'INSERT INTO owner_profiles (owner_id,name,firm,practice_area,jurisdiction) VALUES (?,?,?,?,?) ON CONFLICT(owner_id) DO UPDATE SET name=excluded.name, firm=excluded.firm, practice_area=excluded.practice_area, jurisdiction=excluded.jurisdiction',
            (owner, 'Meera Iyer', 'Iyer Chambers', 'Consumer protection', 'Delhi'),
        )

    for item in CORPUS:
        if connection.execute('SELECT 1 FROM corpus_documents WHERE id=?', (item['id'],)).fetchone():
            continue
        digest = 'demo-' + item['id']
        connection.execute(
            '''INSERT INTO corpus_documents
               (id,kind,title,court,citation,url,date,sha256,page_count,indexed_pages,imported_at,jurisdiction,review_status,reviewed_at)
               VALUES (?,?,?,?,?,?,?,?,1,1,?,'IN','approved',?)''',
            (item['id'], item['kind'], item['title'], item['court'], item['citation'], item['url'], item['date'], digest, verified, verified),
        )
        connection.execute(
            'INSERT INTO corpus_fts (document_id,title,citation,body,page_no) VALUES (?,?,?,?,1)',
            (item['id'], item['title'], item['citation'], item['body']),
        )
