# Security Policy

## Supported Versions

| Version | Supported          |
|---------|--------------------|
| 0.6.x   | :white_check_mark: |
| 0.5.x   | :white_check_mark: |
| < 0.5   | :x:                |

## Reporting a Vulnerability

**DO NOT CREATE A PUBLIC ISSUE** for security vulnerabilities.

Send vulnerability reports to: **security@gleanchwah.dev**

You can also use the `/.well-known/security.txt` endpoint on any running instance.

### What to include

1. Description of the vulnerability
2. Steps to reproduce (minimal reproducible example)
3. Affected versions
4. Suggested fix (optional)

### Response timeline

- **Acknowledgement**: within 48 hours
- **Assessment**: within 5 business days
- **Fix release**: within 14 days (critical: 72 hours)

### Disclosure policy

We follow coordinated disclosure:
1. Reporter submits vulnerability
2. We acknowledge and assess
3. Fix is developed and tested
4. Release is published with a security advisory
5. CVE is requested (if applicable)
6. Credit is given to the reporter

## Security Architecture

GleanChwah implements a multi-layer defense-in-depth strategy:

| Layer | Mechanism | Standard |
|-------|-----------|----------|
| Transport | HSTS, CSP, X-Frame-Options | OWASP ASVS L2 |
| Authentication | JWT (HS256/HKDF) + OAuth2 (WeCom/Feishu/Google/Entra) | RFC 7519 |
| Authorization | RBAC (deny-by-default) + Row-Level Security | OWASP |
| Audit | Structured JSON-lines audit log with integrity checks | SOC 2 |
| Secrets | AES-256-GCM vault with key derivation | NIST SP 800 |
| Plugins | 4-layer security: namespace → scan → HMAC → venv isolation | — |
| Prompt | PromptGuard injection detection + risk scoring | OWASP LLM Top 10 |
| Rate Limit | Sliding-window per-IP + per-user throttling | OWASP API |
| Supply Chain | SBOM (CycloneDX) + dependency locking + bandit scanning | NTIA |

## Secure Development

```bash
# Code quality
ruff check gleanchwah/
mypy gleanchwah/

# Security scanning
bandit -r gleanchwah/ -x tests/
safety check

# Supply chain
pip-audit
cyclonedx-py -r -i gleanchwah -o sbom.json
```

## Responsible Disclosure Hall of Fame

We appreciate the security community's contributions. Thank you to all reporters who follow our disclosure policy.
