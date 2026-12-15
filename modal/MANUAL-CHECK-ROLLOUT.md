# Manual status/balance confirmation rollout

Prepared on 2026-12-15 JST. This checkout changes only the web function's resource request and management-page refresh behavior. GPU function definitions, image tags, LoRA configuration, idle GPU shutdown, and data are unchanged.

## Changes

- H3 iPhone app: status and balance require 確認 / 全部確認 / pull-to-refresh. No account requests on view appearance or foreground activation. Status-only automatic checks remain for starting GPUs; paused when inactive.
- Both h3-modal and h3-modal-b3 management pages: manual refresh button, no automatic balance refresh or initial status request. Automatically check status only while starting and visible.
- Both web functions: cpu=0.125, memory=256 MiB, scaledown_window=10 seconds (formerly 1 CPU / 1024 MiB / 300 seconds).
- Model/GPU generation requests still run through the proxy and consume web resources. A frequently used page can keep it running. This does not make confirmation free.

## Validation without paid compute

Python AST parsing passed for both scripts. Embedded management JavaScript was run with a mocked DOM, fetch, and timers: page opening causes no requests; manual confirmation requests status+usage; starting schedules status-only checks; ready and hidden state stop them. No Modal endpoint called and no GPU started.

## Deployment still required

This Mac has neither Modal CLI authentication profiles nor Modal tokens in the repository's Actions secrets. No server has been deployed by this task. Do not describe this branch as live until all workspace deployments are verified.

From an environment already authenticated to the existing Modal workspaces:

1. Fetch branch `codex/modal-manual-check` from shuichisaitofd/runpod-h3-mobile and review the diff against h3-modal.
2. Preserve the currently deployed GPU/image/LoRA changes if the deployed code differs from origin/h3-modal; apply this branch's web/PAGE changes to that version. Do not overwrite newer deployed settings with an older source snapshot.
3. Confirm there are no active generation jobs before redeploying the existing apps. Do not stop a running GPU or discard data to publish this change.
4. Deploy `modal/h3_modal_b3.py` to every workspace used by the H3 app (shu-saito25, saitopod25, shuichisaitofd). Deploy `modal/h3_modal.py` too where the old app/RunPod relay is used. Select only the known corresponding authenticated profile for each workspace; do not create new apps or credentials.
5. Do not invoke gpu_server or /h3modal/start. Deploying the whole script can run image-build steps and consume CPU/build credits; inspect the build plan first and report any actual charge separately from GPU use.
6. Verify CPU/memory/scaledown settings in the deployment UI. Avoid repeated endpoint requests. A single management-page read itself wakes a billable CPU web container.

The user must install the companion new H3 IPA in LiveContainer by replacing the existing com.shu.h3app app, preserving its container/data. Server deployment alone does not change the installed app.
