# Staged Rollout Guard

Replay timestamped health observations through a staged deployment decision process. Advance from 10% to 50% to 100% only after each stage achieves two consecutive healthy 1-minute windows. Significant error-rate or p95-latency breaches roll the simulation back to a previously stable release; data gaps reset the streak and low traffic holds rather than approving a rollout.

## Run

Python 3.10+, standard library only. From the repository root:

```sh
python3 main.py healthy.json
python3 main.py regression.json
python3 -m unittest discover -v
```

The healthy example returns **0**, promotes twice, and completes. The regression example returns **1** and models a return to 100% stable traffic. **2** is malformed or inconsistent evidence; **3** is insufficient evidence. Rates compare using integer basis-point arithmetic and no floating units. For a different rollout, set the policy and observations in a copied fixture.

## Limits

Inputs are synthetic aggregated health windows. This does not call cloud or Kubernetes APIs, validate upstream metric accuracy, compare control and canary populations, detect distributed telemetry delays, or deploy or roll back a real service.

AI-assisted defensive portfolio project with local integration tests and synthetic inputs. No production deployment is claimed.
