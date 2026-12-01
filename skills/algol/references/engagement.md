# Engagement signals

A record of decisions shows that someone decided. It does not show that they
looked at the finding first. `tools/engagement.py` reads the decision log
(`.algol/events.jsonl`) and the gate's log of when each finding was first shown
(`.algol/runs/shown.jsonl`) and reports, per decider:

- **Dwell:** how long after a finding was first shown it was decided.
- **Bursts:** decisions made three or more within a minute.
- **Rationales:** text reused word for word across three or more decisions, and
  rationales under four words.
- **Acceptance rate:** how often findings were accepted rather than suppressed
  or deferred.
- **Canaries:** how seeded canary findings were handled.

```
python skills/algol/tools/engagement.py report
python skills/algol/tools/engagement.py seed --count 1
python skills/algol/tools/engagement.py clear
```

## Canaries

`seed` plants a finding at a real file and line that the record already names,
describing a hardcoded credential that is not there, in the same form seclint
uses. Anyone who reads the line suppresses it as a false positive; accepting it
means the line was not read. The canary ids are kept in
`.algol/runs/canaries.json`, which git ignores, so the record does not mark
them. `clear` removes them. Seeding is opt-in and meant for measurement, with the
deciders' knowledge that canaries may appear.

## In the gate

`gate.py --engagement` raises an `algol/engagement` finding for each governance,
secret or injection decision that stands and was made in a burst or within
fifteen seconds of being shown. The finding asks a second person to confirm the
decision, and `--enforce` counts it until someone decides it.

## What these signals are not

They are prompts for a second look, not judgments of a person. A fast decision
can be a careful one on a finding the decider has seen before, and a slow one
can still be a rubber stamp. The canary rate is the most direct measure, and it
depends on canaries being rare and plausible.
