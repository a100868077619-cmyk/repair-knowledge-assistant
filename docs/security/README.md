# Security And AI Code Review

This folder tracks security rules for generated code, dependency changes, and
review boundaries. Keep it practical: short checks, clear failure signals, and
no secrets.

## Default Review Posture

Treat AI-generated code as untrusted until it is read, scoped, and tested.

- Verify that the change only implements the requested behavior.
- Reject unrelated refactors, formatting churn, broad abstractions, and hidden
  fallback logic.
- Check that user-controlled input does not flow into SQL, shell commands, file
  paths, cloud object names, or HTML without validation or escaping.
- Confirm that high-risk repair answers still require source-backed evidence.

## Secrets

- Do not hardcode API keys, passwords, tokens, database URLs, or cloud
  credentials.
- Do not paste real secrets into prompts, tests, fixtures, logs, reports, or
  durable memory files.
- Use environment variables, local ignored config, or sanitized sample values.

## Database And Query Safety

- Use parameterized APIs or structured query builders for database operations.
- Do not concatenate user input into SQL or query strings.
- Add tests around filtering and escaping when query behavior changes.

## Dependencies

Before adding a dependency:

1. check whether the repository already has a suitable helper or dependency
2. verify the exact package name against an official source
3. check maintenance status and basic trust signals
4. watch for lookalike or typo-squatted names
5. explain why the dependency is necessary

Do not install packages with invented names or uncertain provenance.

## Cryptography

- Do not use MD5, SHA1, plain SHA256, or reversible encoding for passwords.
- Use established password hashing or token libraries when security storage is
  required.
- Do not design custom cryptography.

## Fallback Logic

Fallbacks must not hide uncertainty.

- Do not add fallback branches to mask missing context, failed parsing,
  unavailable cloud services, damaged documents, or unresolved design questions.
- If the correct behavior is unclear, stop and ask the user.
- When evidence is missing or mismatched, return a degraded or rejected answer
  instead of inventing a confident result.

## Future Automation

When CI is introduced, add security checks for:

- dependency vulnerability scanning
- static analysis for injection and secret patterns
- secret scanning before commits
- focused tests for upload paths, parser inputs, query filters, and cloud calls
