# Security Policy

TuneFlow stores cloud credentials (GPU marketplace keys, LLM provider keys, Google Drive and Hugging Face tokens) and runs code on rented machines, so we take security reports seriously.

## Supported versions

TuneFlow has not reached 1.0 yet. Security fixes are made on the latest `main` branch and in the most recent release.

| Version | Supported |
|---|---|
| `main` / latest release | ✅ |
| Older releases | ❌ |

## Reporting a vulnerability

**Please do not report security vulnerabilities in public GitHub issues, discussions or pull requests.**

Report them privately through GitHub's **[private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)**: open the repository's **Security** tab and choose **Report a vulnerability**.

Please include:

- a description of the issue and its impact
- the affected component (`apps/api`, `apps/web`, the runner, Docker images, …) and version or commit
- steps to reproduce or a proof of concept
- any suggested fix or mitigation

### What to expect

| Step | Target time |
|---|---|
| Acknowledgement of your report | within 3 business days |
| Initial assessment and severity | within 7 days |
| Fix or mitigation for critical issues | as soon as possible, typically within 30 days |

We will keep you informed of progress, coordinate a disclosure date with you, and credit you in the advisory unless you prefer to stay anonymous.

## Scope

Examples of issues we especially want to hear about:

- exposure of stored secrets (for example, an API response, log or error that reveals a secret value)
- authentication or authorization bypass (for example, a member reaching admin-only endpoints)
- abuse of runner callbacks or job specs to tamper with runs
- ways to make TuneFlow rent GPUs or spend money beyond configured caps
- injection vulnerabilities (SQL, command, path traversal) in file upload or ingestion

Out of scope:

- vulnerabilities in third-party services (Vast.ai, Hugging Face, Google, LLM providers) themselves; please report those to the vendor
- issues that require an already-compromised host or admin account
- denial of service from unrealistic traffic volumes against a self-hosted instance

## Security model notes for operators

- **Instance key.** Secrets are encrypted at rest with a per-install key, generated on first boot at `/data/instance.key`. Back it up (Admin → Settings → *Download backup key*) and protect the data volume. Anyone with that file and the database can decrypt stored credentials.
- **Rented GPU hosts are third-party machines.** A run receives only the short-lived, narrowly scoped credentials it needs (for example, a write token for a single Hugging Face repository). Use scoped tokens wherever providers support them.
- **Public tunnel.** The optional built-in tunnel gives rented GPUs a public address to report progress. Requests that arrive through it can only reach the health check and the runner callback routes; setup, sign-in and admin pages answer only on your own network. Sign-in is rate-limited per email. Keep TuneFlow updated, and use strong admin passwords.

## Safe harbor

We will not pursue legal action against researchers who act in good faith: who follow this policy, avoid privacy violations and service disruption, do not access or modify other users' data, and give us reasonable time to fix an issue before disclosing it.
