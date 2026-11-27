# Indian Legal Knowledge Base – Acquisition Starter

## Scope
Included logical KBs: KB-01, KB-03, KB-04, KB-05, KB-06, KB-07, KB-09, KB-10, KB-11, KB-12, KB-13.
Explicitly excluded: **KB-02 Case Law** and **KB-08 Drafting & Templates**.

## What is in this package
- Detailed directory structure for each included KB.
- `00_governance/source_registry/resource_manifest.json` and `.csv` with source, authority, URL, acquisition mode and status.
- `download_resources.py` to fetch the direct-PDF starter files when run on a machine with internet access.
- `download_report.json` will be generated after running the downloader.

## Download the direct-PDF starter documents
1. Install Python 3.10+.
2. Open a terminal in this folder.
3. Run `python -m pip install requests`.
4. Run `python download_resources.py`.
5. Review `00_governance/source_registry/download_report.json`.
6. Verify each downloaded file and its currentness before indexing.

The current ChatGPT execution environment could not resolve external download hosts, so binary PDFs have **not** been embedded in this package. The script will attempt the direct official PDF URLs from your own machine. Portal-only sources in the manifest require deliberate acquisition from their official websites; the package does not scrape them indiscriminately.

## Critical legal-data controls
- Preserve the original downloaded file unchanged.
- Record URL, retrieval time, SHA-256, publisher, publication date, effective date, language and licence.
- Keep original source PDF separate from extracted text/OCR.
- Never mark a file `verified` merely because it downloaded successfully.
- Do not infer commercial reuse rights from public accessibility.
- Keep historical and current versions distinct; add `effective_from` and `effective_to` only when verified.
- Gazette notifications must be linked to the Act/rule/provision they amend or commence.
- Do not ingest case judgments into this package; precedent KB-03 is a deferred schema/dependency layer until the separate case-law corpus is connected.
- Matter-specific documents must be tenant/matter isolated, access-controlled and encrypted; do not mix them with the public legal corpus.

## Folder conventions
- `originals/` (represented by the source-specific folders): immutable downloaded source files.
- `extracted_text/`: parsed text, never overwrite originals.
- `metadata/`: structured JSON metadata.
- `chunks/`: legal-aware chunks with page/section/paragraph anchors.
- `embeddings/`: generated later, not source-of-truth.
- `99_quarantine/`: duplicates, uncertain provenance, OCR failures and licence review.

## Next acquisition gate
Start with legislation + amendments + Gazette notices for a bounded list of Acts. Do not call the corpus complete until each target Act has its principal text, amendment chain, commencement/savings/repeal instruments, source provenance and legal review.
