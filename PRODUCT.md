# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Indian advocates researching a matter, and people looking for a clearer starting point on a legal question. This research page is for the advocate at the desk, turning a question into a source-led plan.

## Product Purpose

AIGAL is a local legal workspace for India. It keeps matters, documents, and research together. Success on the research page is a question that comes back as a reviewable plan with sources to check, not a legal conclusion.

## Positioning

Research stays attached to a matter and an agent, and every answer points at sources the advocate still has to verify.

## Operating Context

The advocate works in a browser against the local API. Matters, documents, and research plans are stored in that workspace. The lawyer dashboard remains a separate section from this research page.

## Capabilities and Constraints

Confirmed: create and list local matters, upload documents, run keyword or consented semantic research, and run the lawyer agent pipeline for research, drafting, strategy, and similar cases when that service is configured. Answers and agent output are drafts. The product does not establish that a source is authentic, current, or decisive. Account sign-in on this build is stored in the browser.

The research page the user asked for is its own route, `/app/lawyer/research`, with new chat, old matters, and agents. Its interface follows Perplexity; its sections follow a chat sidebar. That constraint is binding for this page only.

## Brand Commitments

The product name is AIGAL. Voice stays plain and careful: no claim that a generated plan is legal advice. For `/app/lawyer/research` only, the user made Perplexity’s interface and a ChatGPT-style sidebar (new chat, old matters, agents) binding.

## Evidence on Hand

Live UI and copy in `frontend/src`. Research responses come from `POST /research`. Matters come from `GET /matters`. Agent runs come from `POST /agentic/run` and `POST /agentic/decision`. No customer testimonials or performance claims are available, and none should be invented.

## Product Principles

- Show the source before the conclusion.
- Keep research in its own place, apart from the practice dashboard.
- A matter, a new question, and an agent are the three ways into the work.
- Say what the system did not verify.
