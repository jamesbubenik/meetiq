# Sample Output

This document shows example output from the pipeline when run against the included sample transcripts.

## CLI Output: analyze-all

```
$ python -m src.cli analyze-all sample_transcripts/
Using Mock LLM (offline mode)
╭─────────────────────────────────────────────────────────╮
│ Analyzing 4 transcript(s) from: sample_transcripts/     │
╰─────────────────────────────────────────────────────────╯
⠋ Analyzing release_readiness_meeting.txt...
⠋ Analyzing cutover_status_meeting.txt...
⠋ Analyzing qa_defect_triage_meeting.txt...
⠋ Analyzing automation_planning_meeting.txt...

                       Analysis Results
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━┳━━━━━━━┳━━━━━━━━┓
┃ File                                       ┃ Health ┃ Actions ┃ Risks ┃ Issues ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━╇━━━━━━━╇━━━━━━━━┩
│ release_readiness_meeting.txt              │ YELLOW │       5 │     2 │      2 │
│ cutover_status_meeting.txt                 │ YELLOW │       5 │     2 │      2 │
│ qa_defect_triage_meeting.txt               │ YELLOW │       7 │     1 │      3 │
│ automation_planning_meeting.txt            │ GREEN  │       6 │     1 │      0 │
└────────────────────────────────────────────┴────────┴─────────┴───────┴────────┘

Done! Reports saved to outputs/
```

## CLI Output: search

```
$ python -m src.cli search "release risk" --top-k 3
╭──────────────────────────╮
│ Searching: 'release risk' │
╰──────────────────────────╯

           Top 3 Results for: 'release risk'
┏━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Score  ┃ Meeting                   ┃ Excerpt                              ┃
┡━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ 0.3241 │ Release Readiness Review  │ Priya [QA Lead]: Risk: The P2 defect │
│ 0.2187 │ Release Readiness Review  │ Sarah [PM]: Good. Let's capture the  │
│ 0.1543 │ Cutover Status Meeting    │ Jordan [Migration Lead]: Overall stat │
└────────┴───────────────────────────┴──────────────────────────────────────┘
```

## Sample Markdown Report

The following is a truncated example of `outputs/release_readiness_meeting.md`:

```markdown
# Release Readiness Review - v4.2.0

**Date:** 2026-04-28
**Source:** `sample_transcripts/release_readiness_meeting.txt`
**Health:** 🟡 YELLOW

---

## Executive Summary

This meeting covered topics related to release readiness review - v4.2.0. Key
decisions included: the team decided to proceed with the v4.2.0 release on
Friday. The team assigned 5 action item(s) with owners identified.

## Operational Health

**Status:** 🟡 **YELLOW**

Some risks and issues exist (2 issues, 2 risks) that need monitoring and
resolution to maintain project health.

## Key Decisions

- The team decided to proceed with the v4.2.0 release on Friday
- The team agreed to add CSV export to the v4.2.1 backlog
- Confirmed — the team decided to defer CSV export to v4.2.1

## Action Items

| Owner | Action | Due Date | Status |
|-------|--------|----------|--------|
| Devon | resolve the staging environment load balancer issue | end of day | Open |
| Priya | rerun the blocked regression suites once staging is restored | EOD | Open |
| Lisa | send release communication to enterprise accounts | Thursday | Open |
| Marcus | reach out to the enterprise accounts team to confirm SSO | Wednesday | Open |
| Devon | run the migration dry run and report timing results | Thursday noon | Open |

## Risks

| Severity | Risk | Mitigation |
|----------|------|------------|
| 🔴 HIGH | The P2 defect in the authentication module could impact users | disable legacy SSO fallback in the config |
| 🟡 MEDIUM | potential risk with the database migration script | None identified |

## Issues & Blockers

| Issue | Impact | Owner |
|-------|--------|-------|
| staging environment was unreachable | Blocks testing or quality validation | Unknown |
| login service is not working correctly | Impacts team velocity | Unknown |

## Follow-ups

- Follow up with Devon on the environment status
- revisit the migration risk at that Thursday check-in

---
_Report generated: 2026-05-03 14:22 UTC_
```

## Sample JSON Report

Excerpt from `outputs/release_readiness_meeting.json`:

```json
{
  "meeting_title": "Release Readiness Review - v4.2.0",
  "meeting_date": "2026-04-28",
  "source_file": "sample_transcripts/release_readiness_meeting.txt",
  "executive_summary": "This meeting covered release readiness...",
  "key_decisions": [
    "The team decided to proceed with the v4.2.0 release on Friday",
    "The team agreed to defer CSV export to v4.2.1"
  ],
  "action_items": [
    {
      "owner": "Devon",
      "action": "resolve the staging environment load balancer issue",
      "due_date": "end of day",
      "status": "Open"
    }
  ],
  "risks": [
    {
      "risk": "SSO authentication edge case",
      "severity": "HIGH",
      "mitigation": "Disable legacy SSO fallback in the config"
    }
  ],
  "issues": [
    {
      "issue": "staging environment was unreachable",
      "impact": "Blocks testing or quality validation",
      "owner": "Unknown"
    }
  ],
  "follow_ups": ["Follow up with the enterprise team on SSO findings"],
  "operational_health": {
    "status": "YELLOW",
    "rationale": "Some risks and issues exist that need monitoring..."
  },
  "report_generated_at": "2026-05-03T14:22:00Z"
}
```

## Consolidated Report Summary

```
                     Portfolio Summary
┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━┓
┃ Metric                      ┃ Value ┃
┡━━━━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━┩
│ Total Meetings              │     4 │
│ GREEN                       │     1 │
│ YELLOW                      │     3 │
│ RED                         │     0 │
│ Total Action Items          │    23 │
│ Total Risks                 │     6 │
│ Total Issues                │     7 │
└─────────────────────────────┴───────┘
```
