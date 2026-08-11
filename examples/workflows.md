# Example workflows

Reference date used by the assistant: **2026-08-10**.

The UI groups these under switchable categories. You can also run them via curl against the API.

## Shift staffing

| UI label | Query |
|---|---|
| Bayview ICU night | Fill Bayview ICU night shift on Aug 14 — who is eligible and draft outreach |
| Harborview Med-Surg day | Compare candidates for Harborview Med-Surg day shift Aug 13 |
| Pacific ED evening | Who can cover Pacific Emergency Center ED evening shift on Aug 15? Draft outreach for the top fit |
| Bayview rank only | Match candidates against Bayview ICU facility requirements for the Aug 14 night shift |

```bash
curl -s http://127.0.0.1:8001/api/assist \
  -H 'Content-Type: application/json' \
  -d '{"query":"Fill Bayview ICU night shift on Aug 14 — who is eligible and draft outreach"}' | python3 -m json.tool
```

**Expected tools:** `get_facility_shift` → `retrieve_policies` → `evaluate_candidates` → `draft_outreach`  
**Expected:** eligible + blocked candidates, citations, outreach drafts

## Credential risk

| UI label | Query |
|---|---|
| Expiring in 14 days | Which clinicians have credentials expiring within 14 days? |
| High risk · 7 days | Show clinicians with credentials expiring within 7 days |
| Expired ACLS sweep | Find clinicians with expired or high-risk ACLS credentials |
| CA license renewals | Which CA-licensed clinicians need license renewal confirmation soon? |

```bash
curl -s http://127.0.0.1:8001/api/assist \
  -H 'Content-Type: application/json' \
  -d '{"query":"Which clinicians have credentials expiring within 14 days?"}' | python3 -m json.tool
```

**Expected tools:** `search_clinicians`  
**Expected:** Jordan Blake, Maya Chen, Elena Vasquez (for 14-day window)

## Conflicts & escalations

| UI label | Query |
|---|---|
| Bayview conflicts | Summarize scheduling conflicts and escalations for Bayview ICU |
| Harborview conflicts | Summarize scheduling conflicts and escalations for Harborview Med-Surg |
| Pacific escalations | Summarize credential blockers and incident escalations for Pacific ED |
| Incident review | Summarize scheduling conflicts and escalations for Bayview ICU and flag anyone needing manager review |

```bash
curl -s http://127.0.0.1:8001/api/assist \
  -H 'Content-Type: application/json' \
  -d '{"query":"Summarize scheduling conflicts and escalations for Bayview ICU"}' | python3 -m json.tool
```

**Expected tools:** `summarize_ops_risks`  
**Expected:** conflict list + escalation items (e.g. incident manager review)

## Policy / RAG

| UI label | Query |
|---|---|
| Pacific ED requirements | What are Pacific ED credential requirements for agency staff? |
| Bayview ICU policy | What credentialing policy applies to Bayview ICU agency staffing, including ACLS and license expiry rules? |
| Harborview Med-Surg policy | What are Harborview Med-Surg staffing requirements for RN shifts and is ACLS mandatory? |
| Network expiry rules | What are the network-wide credential expiry rules for high and medium risk? |

```bash
curl -s http://127.0.0.1:8001/api/assist \
  -H 'Content-Type: application/json' \
  -d '{"query":"What are Pacific ED credential requirements for agency staff?"}' | python3 -m json.tool
```

**Expected:** policy citations from embedding retrieval (PALS/ACLS/BLS/COVID etc.)

## Outreach drafting

| UI label | Query |
|---|---|
| Bayview outreach | Draft outreach messages for eligible Bayview ICU night shift candidates on Aug 14 |
| Pacific ED outreach | Draft an outreach SMS for the best Pacific ED evening shift candidate and ask about PALS currency |
| Harborview outreach | Draft outreach for Harborview Med-Surg day shift Aug 13 top eligible candidates |

```bash
curl -s http://127.0.0.1:8001/api/assist \
  -H 'Content-Type: application/json' \
  -d '{"query":"Draft outreach messages for eligible Bayview ICU night shift candidates on Aug 14"}' | python3 -m json.tool
```

**Expected:** grounded SMS bodies with facility/unit/date/shift facts only

## Session memory follow-up

```bash
curl -s http://127.0.0.1:8001/api/assist \
  -H 'Content-Type: application/json' \
  -d '{"query":"Fill Bayview ICU night shift on Aug 14","session_id":"session-1"}' >/dev/null

curl -s http://127.0.0.1:8001/api/assist \
  -H 'Content-Type: application/json' \
  -d '{"query":"Summarize scheduling conflicts and escalations","session_id":"session-1"}' | python3 -m json.tool
```

**Expected:** second turn reuses Bayview facility context from session memory.

Sample full response: [`sample_bayview_icu_response.json`](./sample_bayview_icu_response.json)
