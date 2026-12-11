"""Local bridge to the optional lawyer agent pipeline."""
import os
import sys
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix='/api/agentic', tags=['agentic'])
AGENTIC = Path(__file__).resolve().parents[2] / 'Agentic'


class RunRequest(BaseModel):
    query: str = Field(min_length=5, max_length=10000)
    intent: str = 'research'
    jurisdiction: str = 'SC'
    domain: str = ''


class DecisionRequest(BaseModel):
    thread_id: str
    status: str


@lru_cache(maxsize=1)
def graph():
    if str(AGENTIC) not in sys.path:
        sys.path.insert(0, str(AGENTIC))
    from legal_ai_agents import SourceProvider, build_lawyer_graph, lawyer_llm, set_default_provider
    kb_path = Path(os.getenv('AIGAL_KB_PATH', str(AGENTIC / 'aigal_demo_kb.sqlite3')))
    provider = SourceProvider(kb_path)
    set_default_provider(provider)
    return build_lawyer_graph(provider=provider, llm=lawyer_llm())


@router.get('/status')
def status():
    return {'available': bool(os.getenv('GROQ_API_KEY')), 'installed': AGENTIC.is_dir()}


@router.post('/run')
def run(request: RunRequest):
    if not os.getenv('GROQ_API_KEY'):
        raise HTTPException(503, 'Set GROQ_API_KEY on the backend to run lawyer agents.')
    if request.intent not in {'research', 'drafting', 'strategy', 'similar_cases'}:
        raise HTTPException(422, 'Unsupported agent intent.')
    try:
        thread_id = uuid4().hex
        state = graph().invoke({'query': request.query, 'facts': request.query, 'intent': request.intent,
                                'jurisdiction': request.jurisdiction, 'domain': request.domain},
                               {'configurable': {'thread_id': thread_id}})
        return {'thread_id': thread_id, 'state': state}
    except Exception as error:
        raise HTTPException(503, f'Agent pipeline unavailable: {type(error).__name__}: {error}') from error


@router.post('/decision')
def decision(request: DecisionRequest):
    if request.status not in {'approved', 'rejected'}:
        raise HTTPException(422, 'Decision must be approved or rejected.')
    try:
        from langgraph.types import Command
        state = graph().invoke(Command(resume={'status': request.status, 'by': 'local-lawyer'}),
                               {'configurable': {'thread_id': request.thread_id}})
        return {'thread_id': request.thread_id, 'state': state}
    except Exception as error:
        raise HTTPException(503, f'Agent decision failed: {type(error).__name__}: {error}') from error

