# Security & Data-Hygiene Policy

## Supported Repositories

This policy applies organization-wide across all public repositories under **ArchLife-AI** (`medevolv-mentor`, `hospital-simulator`, `archlife-website`, `careshield-showcase`, and `.github`).

## Reporting a Vulnerability

If you discover a security vulnerability, exposed credential, or safety-boundary bypass in any ArchLife-AI repository:

1. **Do not** open a public GitHub issue or pull request containing exploit details or sensitive payloads.
2. Email **drishaanwadhwa@gmail.com** with the subject line `[Security] ArchLife-AI/<repo-name>: <short summary>`, or use GitHub's private vulnerability reporting feature if enabled on the repository.
3. Include reproduction steps, affected files/commits, and potential impact. You will receive an acknowledgement within 72 hours.

## Strict Data & Clinical Safety Rules

- **No Real PHI / PII:** Public ArchLife-AI repositories use only standard medical reference texts, public policy documents, and synthetic or de-identified test fixtures. Never attach real patient records, clinic call logs, or personal identifiable information to issues, PRs, or discussions.
- **Non-Clinical Boundary:** Governance simulators (`hospital-simulator` / Institutional Mirror) and educational tools (`medevolv-mentor`) are explicitly non-clinical and must not be deployed as clinical decision support (CDS) or diagnostic systems.
- **Secret Hygiene:** All repositories enforce GitHub Secret Scanning and Push Protection. Rotate and revoke any API key immediately if exposed in a local branch or commit history.
