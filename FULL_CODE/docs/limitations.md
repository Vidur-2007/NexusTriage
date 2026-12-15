# Limitations

Nexus Triage is a hackathon prototype that **assists** a triage nurse. This page lists what it does not do,
where it can be wrong, and what we would need before anyone relied on it. The numbers are from the
official evaluator on the 23–29 Aug holdout unless stated otherwise. They are rerun whenever the pipeline
changes (`results/ladder.csv`).

## What the scores mean

- **The data is synthetic, and so are the labels.** The organisers made each label by applying the triage
  primer's rules to a hidden "true" patient state. A high score means we agree with that rule set. It does
  not mean we agree with real clinicians on real patients.
- **The holdout is a single week.** Train is 3–22 Aug and holdout is 23–29 Aug, split by arrival time. A
  different season (a dengue peak, a heat wave), another hospital or a new registration desk would change the
  case mix.
- **Recall comes first, by design.** The cost table makes a missed emergency (cost 20) far worse than
  over-triage (at most 4). So the system over-triages on purpose, which uses up emergency-bay capacity.

## Clinical scope

- **It has no clinical validation and is not a medical device.** No clinician has reviewed its outputs on
  real patients.
- **It sees only the registration form.** Respiratory rate, mental-status examination, examination findings
  and history beyond the free text are not recorded, so it cannot use them. The primer has the same gap;
  breathing problems reach it only through SpO2 and the complaint text.
- **Vital-sign cleaning is a heuristic.** Values such as 98.2 are read as °F and 3.63 as a decimal slip,
  and each correction is shown with a note. A truly extreme value inside a "typo" pattern could be
  misread. Implausible readings are never used silently: they are marked "re-measure". When the doubt
  policy is on, a possibly critical implausible reading lifts the case to at least Level 2
  (`policy.yaml: escalate_on_doubt`).
- **Red flags are only as good as the lexicon.** The complaint can be in English, Hinglish, Devanagari, or
  Telugu, Tamil, Bengali or Marathi written in Latin script. Unusual spellings, other languages and indirect
  descriptions can be missed. Negation handling ("no chest pain") is rule-based.
- **Flags are dropped on Level 3–5 results**, because the labels never carry them there
  (`policy.yaml: drop_flags_when_level_ge_3`). A nurse should still read the complaint.
- **Department routing** uses the 13 departments in `departments.csv`. Every Level 1/2 case goes to
  Emergency/Casualty. Age and specialty rules decide the rest, so a case with an unusual presentation may
  be sent to a general department.

## ABSTAIN ("send to nurse now")

- ABSTAIN is a policy, not a failure. The system abstains when a nurse's immediate look is the cheapest
  safe choice, or when the form cannot be assessed (an empty or junk complaint and at most one usable vital).
- **It costs nurse time.** With the current settings, 12.3% of holdout visits (679 of 5,533) go to the
  "nurse now" lane, and only 99 of those were truly unassessable. That rate is a staffing decision. It
  depends on the costs in `config/costs.yaml` and changes live when they are edited and reloaded.

## Models and explanations

- **Confidence is model probability, not certainty.** Calibration is checked on the holdout
  (`reports/calibration.json`). It can drift on data that looks different from August.
- **The explanations describe the model, not the patient.** SHAP values, counterfactuals and similar cases
  explain why the model scored a case the way it did. They are not a clinical rationale.
- **Fairness checks are limited.** Results are broken down by age band, sex, arrival mode and complaint
  language (`reports/fairness*.json`). The synthetic data cannot show bias that real populations would
  have.

## Software and operations

- **There is no authentication.** The nurse/doctor role is a field in the request, so anyone who can reach
  the API can claim to be a doctor. The override policy (only a doctor with a reason can make a case less
  urgent) is enforced in the API, but who the user is, is not checked. This is for demos only.
- **The audit log detects tampering but cannot prevent it.** Each entry carries the SHA-256 hash of the one
  before it, so editing, re-hashing or deleting a stored row is detected. Someone with write access to the
  database file could still rebuild the whole chain from scratch. Publishing the latest hash somewhere else
  would close that gap; we do not do it.
- **It runs on one machine.** SQLite (WAL) and one API process are enough for one OPD desk. They are not
  built for several hospitals or high availability.
- **Times have no time zone.** Timestamps follow the pack: local hospital time.
- **Replay is a demo tool.** `POST /api/queue/replay` fills the live queue with one historical day. Nobody
  is seen or discharged during a replay, so the queue only grows. The waiting-time comparison between FCFS
  and Nexus comes from the separate simulation (`GET /api/simulation`), not from the replay.
- **Batch skips rows it cannot read.** Rows that fail validation are listed in the response (bad age, an
  unknown sex code, a duplicate visit_id) and left out of the output, so a person has to triage them.
- **The optional LLM layer is off by default.** When it is on, it only rewords reasons and answers questions
  about the primer. It is never part of the triage decision.

## Before real use

You would need, at minimum:
- a prospective study against nurse and doctor triage on real, consented data;
- clinical governance of `config/*.yaml`, since those files are the clinical policy;
- real authentication, with roles taken from the hospital's identity system;
- an audit hash anchored outside the system;
- a medical-device regulatory review.
