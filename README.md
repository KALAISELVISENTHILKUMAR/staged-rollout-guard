# Staged Rollout Guard

Replay timestamped health observations through a staged deployment decision process. Advance from 10% to 50% to 100% only after each stage achieves two consecutive healthy 1-minute windows. Significant error-rate or p95-latency breaches roll the simulation back to a previously stable release; data gaps reset the streak and low traffic holds rather than approving a rollout.

## Try the browser workbench

[Open the live workbench](https://kalaiselvisenthilkumar.github.io/staged-rollout-guard/). **Healthy example** promotes from 10% to 50% to 100%; **Regression example** recommends rollback at minute four and shows why. You can paste up to 2,000 authorized aggregate health windows in the same JSON format as the CLI. The page evaluates on demand without uploading your input or changing traffic. Run `python3 -m unittest browser_parity -v` with Node.js installed to check 204 cases against the Python model.

## Run on GitHub-hosted CI

The [verified GitHub Actions run](https://github.com/KALAISELVISENTHILKUMAR/staged-rollout-guard/actions/runs/49069752605) exercised the streaming CLI with synthetic windows: a healthy rollout advanced 10% → 50% → 100%, a regression recommended returning all traffic to the stable release, and incomplete or malformed input did not approve a deployment.

The check runs on pushes to trusted `main`, or from the Actions tab with `main` selected. Open the job summary to see the expected outcomes. Run `python3 ci_verify.py` locally for the same controls. It tests recommendations on fixtures, not a live service, and does not deploy or modify traffic.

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

AI-assisted defensive portfolio project with local integration tests and verified GitHub-hosted CI and synthetic inputs. No production deployment is claimed.

## Live local rollout advice

Keep the recommendation process open by piping an authorized local aggregate exporter into `python3 rollout_stream.py healthy.json`. Only the policy from the named file is used. The exporter must flush a JSON object per completed window: `{"minute":1,"stage":10,"requests":200,"errors":1,"p95_ms":160}`. Minutes must strictly increase and stage must follow the most recent recommendation. Reports flush before EOF and include any hold, gap reset, promotion, or terminal recommendation. The process exits 0 on a completed healthy recommendation, 1 on a modeled rollback, 2 on malformed input, and 3 if EOF arrives before a terminal decision.

Try locally with documentation fixtures:

```sh
python3 -c 'import json; [print(json.dumps(row),flush=True) for row in json.load(open("regression.json"))["observations"]]' |
  python3 rollout_stream.py healthy.json
```

The result recommends 50% after minute two and models rollback at minute four due to both error rate and latency. Policy is capped at 64 KiB and rows at 4096 characters. It holds only sufficient state for recommendations, not long-term history. Neither exporting a recommendation nor returning an exit code changes traffic. This stream needs an external producer with sound event-time and correctly reported stage; gaps reset only when the next sample arrives, not on a wall-clock timer.
