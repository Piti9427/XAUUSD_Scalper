# Deviations and verification

The initial development execution used M1 stop priority even when the open itself already met the active target. A synthetic regression demonstrated the issue. Before opening 2018–19, execution priority was corrected to respect the known opening quote and to use stop priority only when the intrabar order is ambiguous. The development rerun reproduced the scores and champion choice. The preregistration, arm definitions, thresholds and inputs were unchanged. The original development output is retained, and the canonical output is in `runs/s2-ict-entry-replay-20261206-verified/`.

Entry and stop costs follow the registered quote model. Historical commission and broker queue/latency were outside the available evidence. The replay is not a complete account simulation and there is no acceptance claim against 5751.
