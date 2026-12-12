"""Local bridge to the optional lawyer agent pipeline."""
import logging
import os
import sys
import importlib.util
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix='/api/agentic', tags=['agentic'])
logger = logging.getLogger(__name__)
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
    # Give the Drafting crew its own model (GPT-OSS 120B) so it does not share
    # Qwen's 8k-tokens/minute free-tier budget with research and verification.
    return build_lawyer_graph(
        provider=provider,
        llm=lawyer_llm(),
        drafting_llm=lawyer_llm("drafting"),
    )


@router.get('/status')
def status():
    required = ('langgraph', 'crewai', 'chromadb')
    missing = [module for module in required if importlib.util.find_spec(module) is None]
    configured = bool(os.getenv('GROQ_API_KEY'))
    return {
        'available': configured and not missing and AGENTIC.is_dir(),
        'installed': AGENTIC.is_dir() and not missing,
        'missing_dependencies': missing,
        'provider_configured': configured,
    }


@router.post('/run')
def run(request: RunRequest):
    if not os.getenv('GROQ_API_KEY'):
        raise HTTPException(503, 'Set GROQ_API_KEY on the backend to run lawyer agents.')
    missing = [module for module in ('langgraph', 'crewai', 'chromadb') if importlib.util.find_spec(module) is None]
    if missing:
        raise HTTPException(503, f"Lawyer agent dependencies are missing: {', '.join(missing)}. Install backend requirements.")
    if request.intent not in {'research', 'drafting', 'strategy', 'similar_cases'}:
        raise HTTPException(422, 'Unsupported agent intent.')
    try:
        thread_id = uuid4().hex
        state = graph().invoke({'query': request.query, 'facts': request.query, 'intent': request.intent,
                                'jurisdiction': request.jurisdiction, 'domain': request.domain},
                               {'configurable': {'thread_id': thread_id}})
        return {'thread_id': thread_id, 'state': state}
    except Exception as error:
        logger.exception('Lawyer agent execution failed (intent=%s)', request.intent)
        label = request.intent.replace('_', ' ').title()
        raise HTTPException(
            503, f'{label} could not complete. Please try again.'
        ) from error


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

