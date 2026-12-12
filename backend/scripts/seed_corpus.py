"""Index two reviewed public PDFs in the local development corpus.

Run from the backend directory: python -m scripts.seed_corpus
The SHA-256 pin makes a changed upstream file a manual review event.
"""

import asyncio
from io import BytesIO
from urllib.request import urlopen

from fastapi import HTTPException, UploadFile

from app.corpus import fingerprint
from app.main import db, import_corpus_pdf


SOURCES = [
    {
        'url': 'https://consumeraffairs.gov.in/public/upload/files/CP%20Act%202019_1732700731.pdf',
        'sha256': '0ae7f82ab5b77d50087cd4cd2dd2dbc12755c0bdb31371fdefd042b020d50756',
        'title': 'The Consumer Protection Act, 2019',
        'kind': 'statute',
        'court': 'Ministry of Law and Justice',
        'citation': 'Act No. 35 of 2019',
        'date_value': '2019-08-09',
    },
    {
        'url': 'https://api.sci.gov.in/supremecourt/2020/24527/24527_2020_36_1501_26993_Judgement_16-Mar-2021.pdf',
        'sha256': '349e8207ac550d08c21104d8f652be094cbf7c5542052843ef8870443bc777b9',
        'title': 'Neena Aneja & Anr. v. Jai Prakash Associates Ltd.',
        'kind': 'case',
        'court': 'Supreme Court of India',
        'citation': 'Civil Appeal Nos. 3766-3767 of 2020',
        'date_value': '2021-03-16',
    },
]


async def main() -> None:
    for source in SOURCES:
        with db() as connection:
            already_indexed = connection.execute(
                'SELECT 1 FROM corpus_documents WHERE url=? AND sha256=?',
                (source['url'], source['sha256']),
            ).fetchone()
        if already_indexed:
            print(f"Already indexed: {source['title']}")
            continue
        with urlopen(source['url'], timeout=45) as response:
            data = response.read(20 * 1024 * 1024 + 1)
        if fingerprint(data) != source['sha256']:
            raise RuntimeError(f"{source['title']} changed upstream. Review it before updating the pinned hash.")
        file = UploadFile(file=BytesIO(data), filename=source['title'] + '.pdf')
        params = {key: value for key, value in source.items() if key != 'sha256'}
        # This calls the FastAPI handler directly, so Form(...) defaults are not
        # resolved. Supply the remaining optional form fields explicitly.
        params.setdefault('jurisdiction', 'IN')
        params.setdefault('effective_date', '')
        params.setdefault('source_license', '')
        try:
            result = await import_corpus_pdf(file=file, **params)
        except HTTPException as exc:
            if exc.status_code == 409:
                print(f"Already indexed: {source['title']}")
                continue
            raise
        print(f"Indexed {result['title']} ({result['indexed_pages']} pages).")


if __name__ == '__main__':
    asyncio.run(main())
