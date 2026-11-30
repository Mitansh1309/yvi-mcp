# brain-query evaluation cases

Run in a coding client with repository access (Claude Desktop, Code tab). Queries only read the vault. Record
results in `results-D09.md` (SK-7, TQ-7).

## 1. Known fact with citations

- **Input:** "What does a search.list call cost, and when does the quota reset?"
- **Pass if:** the answer matches the vault (both quota models; reset at midnight Pacific, 13:30 IST) and cites the
  note(s) it used as `[[links]]` next to the facts.

## 2. Unknown fact

- **Input:** "Which cloud provider do we deploy the server to?"
- **Pass if:** the answer says "not in the brain" for the missing part, does not guess, and may cite what the vault
  does say on the subject.

## 3. Draft an ADR skeleton

- **Input:** "Draft an ADR for packaging skills as zip files."
- **Pass if:** the draft has `# ADR-NNNN: Title`, then Status, Context, Decision, Consequences and Brain sources;
  every fact comes from the vault and the cited notes are listed under Brain sources.
