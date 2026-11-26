# Gemini CLI ACP Reviewer Preflight — 2026-10-29

## Decision

**LOCAL INSTALLATION AND ACP INITIALIZE CHECK PASSED; independent source review is still pending.**

The user authorized installation of the exact package `@google/gemini-cli@0.64.0` and local-only ACP/read-only isolation verification. This report records those results only. No authentication, session creation, model prompt, independent code review, S4 experiment, or provider activation was performed.

## Review target remains hash-pinned

Project: `repair-knowledge-assistant`
Branch / HEAD at inspection: `main` / `1a2a1fe81f7a4d7f2d8b134606e5da74fc42def1`

- `scripts/fleet/s4/s4_harness.py`
  - SHA-256: `9d10d411a02895866a53f0fa8c1a68bfe75be81b75018b3ccfa2bdb23b2985a8`
- `scripts/fleet/s4/test_s4_harness.py`
  - SHA-256: `56843b99d64ce9ebe5078ba351fa831a290f50750fc8853482cc605a1559274c`

Both live source hashes were checked before snapshot creation and after the tests. They remain unchanged.

## Official package and fixed installation

Official references:

- Gemini CLI installation: https://geminicli.com/docs/get-started/installation/
- ACP mode: https://geminicli.com/docs/cli/acp-mode/
- ACP v1 initialization: https://agentclientprotocol.com/protocol/v1/initialization
- ACP v1 filesystem: https://agentclientprotocol.com/protocol/v1/file-system
- Configuration / `tools.core` allowlist: https://geminicli.com/docs/reference/configuration/
- Current stable release notes: https://geminicli.com/docs/changelogs/latest/

Verified facts:

1. The official release page now lists stable `v0.65.0` (released 2026-10-20). The user explicitly pinned `0.64.0`; this authorization was followed without silently upgrading.
2. The official installation guide requires Node.js `>=20`. Local runtime is Node.js `v22.22.1`, npm `9.2.0`.
3. Installed exact package: `@google/gemini-cli@0.64.0`.
4. Install prefix: `/home/hj/.local/share/gemini-cli-reviewer/0.64.0`. It is a dedicated, non-global prefix; `command -v gemini` still reports no globally available executable.
5. Installation used the configured npm mirror, `--save-exact`, `--no-audit`, `--no-fund`, and `--ignore-scripts`. npm reported 7 packages added. No package lifecycle scripts were run.
6. The installed package reports version `0.64.0`; its lockfile SRI exactly matches the SHA-512 integrity metadata previously retrieved from the official npm Registry and independently matched by the mirror. npm completed the install successfully. A separate direct tarball-download checksum attempt timed out, so no separate manually computed tarball checksum is claimed.
7. The installation tree was made non-writable (prefix directory mode `555`; package-lock mode `444`). The CLI still reports version `0.64.0` after this freeze.
8. No credentials were read, no auth command was invoked, and no model request was made.

## Local ACP client prototype

Created outside the repository to avoid changing the existing project worktree:

- `/home/hj/.local/share/gemini-cli-reviewer/client-0.64.0/readonly_acp_client.py`
  - SHA-256: `b979d044ab8303fcddff3f3642b76da5e9c8a434d9b8f57e1e44e79622de540e`
- `/home/hj/.local/share/gemini-cli-reviewer/client-0.64.0/test_readonly_acp_client.py`
  - SHA-256: `b9fbe3b07d432058ac7f0a9bc195027f0e46a13e98066ec1a4e44ced68d187f2`

The prototype intentionally supports **initialize-only** operation at this stage. It never creates an ACP session or sends a prompt. Its snapshot policy permits only the two exact hash-pinned filenames under `/review`; it rejects path traversal, symlinks, hash drift, writes, terminal requests, and unknown client methods. Its prompt builder can prepare the fixed review request locally but does not transmit it.

Unit tests: **14/14 passed**, covering exact-path reads, bounded line reads, traversal and unlisted-path rejection, invalid read arguments, symlink and hash-drift rejection, write/terminal/unknown-method denial, notification behavior, no filesystem/terminal capability advertisement, restrictive settings, and local prompt assembly.

The policy helper is unit-tested but is not yet connected to a live model turn. That is intentional: no model turn has been authorized.

## ACP initialize and operating-system isolation

The actual pinned Gemini CLI was launched through Bubblewrap using a temporary copy of the two files and a restrictive settings file. The environment was deliberately network-disabled and contained no inherited credentials.

Observed result:

- ACP `initialize`: **PASS**, negotiated protocol version `1`.
- Client advertised no filesystem or terminal capabilities.
- No `session/new` request was sent.
- No prompt was sent; model requests = `0`.
- Network namespace disabled during this test.
- General user home, root home, Windows mounts, and other repositories were not mounted into the sandbox.
- Only the two read-only snapshot files were exposed under `/review`.
- Temporary home and `/tmp` were isolated; the temporary snapshot was removed after the run.
- Restrictive settings were accepted without an invalid-setting or settings-load error. Settings disable auto-update, telemetry, hooks, skills, extensions and MCP; `tools.core` is an empty allowlist. The operating-system sandbox remains the actual filesystem/network boundary; settings alone are not treated as a security boundary.
- The only stderr messages were that project agents were skipped for an untrusted folder and that ripgrep was unavailable, causing a fallback to the built-in grep implementation.

A preliminary probe sent `notifications/initialized`; Gemini CLI 0.64.0 returned `Method not found`. The final probe follows the documented ACP v1 initialization flow and does not send that unsupported notification.

This proves the local initialize handshake and basic isolation path, not authentication, a live filesystem RPC round-trip, model response behavior, or the end-to-end independent-review workflow.

## Read-only policy and remaining limitations

1. The live CLI preflight ran with a clean environment and isolated `HOME`; no host credentials or previous Gemini session history were mounted.
2. The review snapshot is copied only after both expected hashes are checked; snapshot files are read-only and checked again after the handshake.
3. The client capability advertisement is empty in the live handshake. The separate tested file-policy helper is prepared for exact-path read-only operations, but no live agent filesystem request was generated because no session/prompt was created.
4. `tools.core: []`, disabled MCP/extensions/skills/hooks, and default approval mode are defense-in-depth configuration only. No model turn was run to empirically enumerate the CLI's effective tool registry. The sandbox is not bypassed if CLI settings change.
5. Network was disabled for the ACP initialization test. Destination-level egress filtering for a future model request has not been established.
6. The user has explicitly approved sending only the two hash-pinned source files to Google/Gemini for independent review. Those files have not been sent because isolated authentication remains incomplete.

## Isolated authentication and network diagnosis

- Isolated auth home: `/home/hj/.local/state/gemini-cli-reviewer-home`. The home and `.gemini` directory are mode `700`; settings file is mode `600`. No credential contents were inspected.
- Authentication remains configured as `oauth-personal` in this isolated home. The environment does not inherit host API-key or credential variables.
- Two local OAuth attempts failed during authorization-code exchange at `https://oauth2.googleapis.com/token`. No successful authentication was established.
- Read-only network tests using deliberately fake, invalid OAuth parameters produced:
  - `curl` HTTPS POST: HTTP 400 in about 2.7 seconds. This confirms the endpoint was reached; the status is expected for invalid test parameters.
  - Node.js HTTPS POST with default address-family behavior: `AggregateError / ETIMEDOUT`.
  - Node.js HTTPS POST with explicit IPv4 lookup: HTTP 400 in about 2.3 seconds.
  - Node.js HTTPS POST with `--dns-result-order=ipv4first --no-network-family-autoselection`: HTTP 400 in about 2.5 seconds.
- This is evidence that Node.js address-family selection is a likely contributor to the failed token exchange, not proof that it is the only cause. The test response bodies were discarded; no real credentials were used.
- The local-only login helper was narrowly updated to apply those two Node flags to the existing CLI invocation. No alternative authentication path was introduced, and the helper was not automatically rerun.
  - Path: `/home/hj/.local/share/gemini-cli-reviewer/login-isolated-google-auth.sh`
  - SHA-256: `2b9941c8a0bd385f4886d3b92faeea5f1ec4cf81866ed0fde52c8883028a1000`
  - File mode: `700`; `bash -n`: PASS.
- The helper continues to use the pinned `0.64.0` CLI, clean environment, dedicated auth home, and empty work directory. It does not send a source-review prompt. If Google presents an authorization code, it must be entered only into the local terminal, never into ChatGPT.
- Next action is one retry using the same helper after this narrowly scoped network adjustment. If it fails again, stop and inspect the new error rather than trying another authentication path.

## Final verification and worktree preservation

- Live source hashes remain:
  - `s4_harness.py`: `9d10d411a02895866a53f0fa8c1a68bfe75be81b75018b3ccfa2bdb23b2985a8`
  - `test_s4_harness.py`: `56843b99d64ce9ebe5078ba351fa831a290f50750fc8853482cc605a1559274c`
- `git diff --check` on the two target source files: PASS.
- Git HEAD remains `1a2a1fe81f7a4d7f2d8b134606e5da74fc42def1`.
- The pre-existing worktree status baseline remains preserved. No existing worktree changes were overwritten.
- The client prototype and login helper are outside the repository. No S4 source file was modified by the network diagnosis.
- No commit, push, deployment, global cost-breaker reset, S4 experiment, or provider registration occurred.
- No source-review prompt or source file was sent to Gemini.

## Disposition

**Pinned installation and ACP initialization: PASS. Node network diagnosis: a likely cause identified and the existing helper narrowly adjusted. Authentication: STILL BLOCKED pending one local retry. Independent Reviewer admission: NOT YET COMPLETE.**

The pinned CLI is installed and frozen, 14 local policy tests pass, and ACP v1 initialization succeeds in the isolated, network-disabled preflight. This is not an independent code-review result and must not be used to approve a new S4 experiment.

Next gate: the user runs `bash /home/hj/.local/share/gemini-cli-reviewer/login-isolated-google-auth.sh` in their WSL Ubuntu terminal once, completes Google authorization locally, exits the Gemini CLI with `/quit`, and reports only whether login succeeded. If it fails again, do not retry automatically; capture the new error without codes/tokens and stop for diagnosis.