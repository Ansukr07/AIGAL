"""Render an approved source-backed memo snapshot as plain text."""


def render_memo(draft: dict, approved_at: str) -> str:
    sources = {source['ref']: source for source in draft['sources']}
    def section(title: str, claims: list[dict]) -> str:
        lines = [title]
        for claim in claims:
            source = sources[claim['sourceId']]
            lines.extend((claim['text'], f"Quote: {claim['quote']}",
                          f"Source: {source['title']} · {source['citation']}",
                          f"Original: {source['url']}", f"Indexed SHA-256: {source['sourceHash']}", ''))
        return '\n'.join(lines).strip()
    return '\n\n'.join((draft['status'], f"Draft ID: {draft['draftId']}",
        f"Approved: {approved_at}", f"Issue\n{draft['issue']}",
        section('Law', draft['law']), section('Precedent', draft['precedent']),
        section('Analysis for lawyer review', draft['analysis']),
        'Open questions\n' + '\n'.join(f'{i}. {item}' for i, item in enumerate(draft['openQuestions'], 1)),
        f"Limits\n{draft['limitations']}",
        'Quote matches do not verify interpretation, relevance, or current legal status.')) + '\n'
