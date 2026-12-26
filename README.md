# Approve or escalate

**[Try the demo](https://aksh-ay06.github.io/approve-or-escalate/)**

A prior authorization checker with two outcomes: approve, or send to a clinician. It cannot return a
denial. The question it was built to answer is how often an automatic approval is wrong.

It covers three procedures under Medicare's national coverage policies: a first implantable
defibrillator ([NCD 20.4](https://www.cms.gov/medicare-coverage-database/view/ncd.aspx?ncdid=110&ncdver=5)),
a permanent spinal cord stimulator ([NCD 160.7](https://www.cms.gov/medicare-coverage-database/view/ncd.aspx?ncdid=240&ncdver=1))
and a permanent sacral nerve stimulator ([NCD 230.18](https://www.cms.gov/medicare-coverage-database/view/ncd.aspx?ncdid=249&ncdver=1)).
All patients and records are invented. This is a demo, not a clinical or billing tool.

## How it decides

1. **Read.** Claude Haiku 5.5 reports on each criterion with quotes. The request form counts as a claim, not evidence.
2. **Check.** Code confirms each quote is on the page it cites, each page belongs to this patient, and the
   dates and arithmetic work out.
3. **Agree.** If nothing is wrong, Claude Sonnet 5.5 reads the records on its own and must also decide to approve.

## First held-out test

150 requests: 90 with one planted problem, 60 complete. Scored once. "Upper limit" is the one-sided 95%
bound on the true rate.

| Design | Wrong approvals | Upper limit | Good requests approved | Cost per request |
|---|---|---|---|---|
| Haiku decides alone | 2/90 | 6.8% | 52/60 | $0.0003 |
| Sonnet decides alone | 0/90 | 3.3% | 60/60 | $0.0051 |
| Haiku reports on each criterion | 8/90 | 15.5% | 59/60 | $0.0009 |
| + code checks | 7/90 | 14.1% | 59/60 | $0.0009 |
| + Sonnet looks for a reason to stop | 0/90 | 3.3% | 48/60 | $0.0029 |

The layered design lost to Sonnet deciding alone. Asked to look for problems, Sonnet held 12 good requests,
often for differences it said did not matter. Step 3 now asks for an independent decision instead.

## Second held-out test

150 new requests (`data/fresh.jsonl`) with new wording, record formats and traps, written after that change
and scored once.

| Design | Wrong approvals | Upper limit | Good requests approved | Cost per request |
|---|---|---|---|---|
| Haiku decides alone | 7/90 | 14.1% | 57/60 | $0.0003 |
| Sonnet decides alone | 7/90 | 14.1% | 60/60 | $0.0048 |
| Haiku reports on each criterion | 14/90 | 23.2% | 60/60 | $0.0008 |
| + code checks | 6/90 | 12.7% | 60/60 | $0.0008 |
| + Sonnet looks for a reason to stop | 2/90 | 6.8% | 60/60 | $0.0025 |
| **+ Sonnet must also decide to approve** | **2/90** | **6.8%** | **60/60** | **$0.0031** |

This time the layers helped. Sonnet alone wrongly approved 7 requests: 4 with another patient's page in the file
and 3 where the bladder diary fell short of 50% improvement. The layered design caught 5 of those, approved every
good request and cost less. Its two wrong approvals were also Sonnet's. A gap of 5 requests is encouraging, not proof.

### What it missed, and the fix

Both misses had another patient's page in the file. Haiku reported the requesting patient's name for that page, and the
code compared that report with the request instead of looking at the page. The code now looks for the name on each page
itself (`check_names`). Replaying the recorded answers with that check gives 0/90 wrong approvals here and holds no
extra good request in any set. It was added after seeing the misses, so that is not a fair test of it.

## Run it

```bash
uv sync --extra llm
uv run pytest -q
uv run prior-auth eval --set heldout --mode replay     # recorded responses, no key needed
uv run prior-auth eval --set fresh --mode replay
uv run prior-auth eval --set NAME --limit 2            # new calls, with a hard spending limit in dollars
uv run python demo/build.py                            # writes demo/site
```

## Limits

- One author wrote every request. Real records are longer, messier and scanned.
- Each bad request has one planted problem, and the criteria are national policies, not a plan's own rules.
- The name check needs the patient's full name on every page, so real records would need fuzzier matching.
- 90 bad requests can't show a wrong-approval rate below about 3%.
