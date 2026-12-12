# Manual Daily observations

Each `.txt` line is one independent request; blank lines and `#` comments are skipped.
`chat.txt` uses text-only chat; other files use the frozen tool prompt and current
schemas. Thirty requests are seeded. Repeated mistakes belong here; only critical
regressions belong in the scored fixture. No CI integration and no pass/fail.

Run **inside Daily**, against its already-running provider. The provider listens
only inside its isolated network namespace; do not expose it or change its unit.
From a root terminal in the VM, use the provider's PID from
`systemctl show -p MainPID --value blossom-model-llama-cpp.service`, then:

```sh
nsenter --target PROVIDER_PID --net python3 scripts/try_scenarios.py --output /path/to/new-report.md
```

Use the matching source checkout. This observes the **live model**, not the desktop
agent loop: calls are recorded but never executed, read results are not fed back,
and Undo is just another inference request. Actual read/summarise and click/Undo
flows still need manual desktop use. Every line starts fresh. Reports contain
request/answer text, so keep sensitive reports local/private. No report is committed
automatically. The runner accepts only loopback HTTP and ignores proxy settings.

## Scored evaluation

Normal manual entry point (disposable VM, not Daily):

```sh
python3 scripts/run_scored_eval.py --model-dir /verified/models --output /new/evidence --state /private/evidence/eval-state.json
```

The key is SHA-256 of canonical JSON containing the tool prompt, tool schemas and
selected model registry record. Unchanged inputs with an intact prior receipt skip
clearly, including the previous gate result. An interrupted/unmeasured run is not
cached. A completed failing gate remains failing (nonzero exit on skip); skipping never qualifies it.
The underlying `qualify_model_tools.py` remains the execution driver; use the
wrapper to avoid duplicate runs. Scenario results are never scored or cached here.
As requested, scenario/chat/fixture wording changes alone do not trigger this key;
that is a cost-control trigger, not a claim that changed fixtures were measured.

## First-boot snapshot

`blossom-system-profile.service` checks hardware and OS identity each boot. It
writes root-owned, 0644 `/var/lib/blossom/system-profile.json` atomically on first
boot or hardware/OS-version change. Existing OS, memory and storage readers are
reused; CPU topology and GPU identifiers come from kernel sysfs/proc. Unknown
physical topology stays unknown, recommending one thread conservatively. In a VM
these are guest-reported facts, not measurements of the host's physical hardware.
Free disk is a dated snapshot; changing it, timezone or locale alone does not
rewrite the file. Live questions continue using live read tools.

`recommended_threads` and `recommended_profile` are **inert recommendations**:
less than 8 GiB recommends 1.7B/4096; otherwise the current packaged profile.
Runtime argv, model selection, context, attestation and the frozen tool prompt
stay unchanged. Applying tuning waits on physical-hardware qualification.
A three-line snapshot summary is appended only to text-only chat; old chat
measurements do not qualify this new dynamic-summary mode. No new model eval
was run for this addendum.
