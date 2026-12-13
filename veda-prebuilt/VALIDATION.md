# b3 Veda prebuilt image — 2026-12-12 JST

## Confirmed source state

- Live b3 `b3/runpod.js` specifies `h3-b3-25bbab50b57ccdca2af9dacf8af6c39a0759a42e`.
- Its amd64 manifest is `sha256:0be822205ab8c00060924c899ddf52512ff0d34d3733792c53d121182003fd8c`.
- This image starts `/run-h3-veda.sh`, which starts the background installer and `/run-h3.sh`.
- Installer waits for ComfyUI to serve, updates core to **v0.47.0**, pip-installs core requirements, installs Veda `60bfae6` + requirements and continuation nodes `4b1edd6`, edits workflows, downloads the 275,415,648-byte predictor, then restarts ComfyUI when anything changed.
- I2V common models, default 10Eros model and configured automatic LoRAs download concurrently after ComfyUI starts. Their sizes/downloads are unchanged by this patch.
- `comfy-038-int8-vae` has a useful baked-core/manifest/pinned-runtime approach, but applying it wholesale would downgrade b3's v0.47 and also change the I2V VAE. Neither is part of this patch.

## New image

`Dockerfile.veda-prebuilt` extends that exact existing image digest. It installs core v0.47.0, Veda + dependencies, continuation nodes, and SHA256-verified predictor at build time. Torch/cu130, torchvision, torchaudio and SageAttention versions are checked without a GPU. `pip check` must pass.

The standard bundle sync still preserves models, input/output, user data, venv and unrelated custom nodes. Only pinned Veda/continuation nodes are added to the image-managed node list. The missing predictor is linked from the image for an existing volume; existing predictor files are never replaced. Existing venv overrides can cause validation to stop: use a fresh test Pod/volume for the first comparison, never erase an existing venv to force a pass.

The standard startup hook prepares both baked and workspace workflows **before** the first ComfyUI server. This keeps b3's existing `ModelAttentionBackend / comfy kitchen attention` setting on A6000 and L40S. There is no live workflow-edit/restart race. The old background installer is bypassed. The replacement observer writes readiness only; it does not git-fetch, pip-install, download, or restart.

New workflow tags only `h3-b3-veda-prebuilt-<full commit>`. It does not update main, `h3-cu130-latest`, `h3-b3-*`, or the live b3 IMAGE selector.

## GPU verification — user approval required

1. Record the old Pod ID/image, GPU, region, actual $/h and whether models were cached. Record JST times for create request, container entrypoint, ComfyUI response, Veda ready, all I2V/default-model/automatic-LoRA downloads complete. Do not mix a cold old image with a cached new image.
2. After explicit approval, create **one** isolated L40S Pod with the new full tag, same region/disk/network conditions. Do not replace or terminate the user's existing Pod. Do not start from the ordinary b3 button: its selector still uses the old image.
3. Record create-request JST time externally (image pull happens before entrypoint). Read `/workspace/veda_startup_events.jsonl` for `entrypoint`, `workspace_prepared`, `veda_ready`; these include JST and elapsed seconds. This file contains only fixed stage names and timing, no credentials. Read only this timing file and selected diagnostic lines, not unfiltered environment/startup logs.
4. Confirm `/system_stats`, `/object_info/VedaSparseAttention` and `/h3-mobile/api/veda/status` return successfully; Veda status must be `ok`. Confirm I2V models/default 10Eros/automatic LoRAs have finished in Settings. Missing Ref2VA alone does not block I2V.
5. In b3, add/select the test Pod's `https://<id>-8188.proxy.runpod.net` under Settings > 接続先Pod. Select 画像から動画, Veda ON, use a non-sensitive landscape image and a neutral prompt, 5 seconds, 0.5 MP, same fixed seed for both images. Generate one video and verify it plays/downloads. Check the ComfyUI log for Veda's chosen kernel and successful completion; do not infer Veda usage from node registration alone.
6. Record generation completion and time, model/attention backend, output dimensions/duration. Stop the test Pod promptly after verification under the agreed cost/scope. Do not delete its storage or any production Pod.

## Comparison sheet (not measurements yet)

| Metric | Before | After |
|---|---|---|
| Create request → container entrypoint (image pull) | not measured | not measured |
| Entrypoint → ComfyUI response | not measured | not measured |
| Entrypoint → Veda ready | user reports 765s in a previous run; conditions not controlled | not measured |
| Create request → all generation assets ready | user reports about 12–13 minutes on some days | not measured |
| First I2V video completion | not measured | not measured |

GPU speedup is **unverified** until this test. Baking removes boot-time core/node/predictor network work; it adds image download size and does not remove large generation-model downloads. No number of minutes saved is claimed.

## Adoption preparation — 2026-12-13 JST

The live b3 selector and current h3-l40s Pod use h3-b3-ee678147e70eb2e24169fe64b23655078d6abcd6, which still starts the runtime upgrade installer. The prior prebuilt image built successfully in Actions run 48826402410, but the selector was never changed and the PR remains unmerged.

Compared with the original prebuilt base, current h3-b3 adds exactly three LoRA catalog entries. Those source commits have been retained here and the Dockerfile now copies the current catalog into the prepared image. Existing production tags and the running Pod are unchanged.

User chose on 2026-12-13 JST: do not add a GPU Pod now; prepare the image and selector for next use only. Do not publish the default selector before GPU validation. Selector draft: https://github.com/shuichisaitofd/h3-studio-next/pull/3 . No new billable resources were created.

Prepared image published: `ghcr.io/shuichisaitofd/runpod-h3-mobile:h3-b3-veda-prebuilt-238bbe6d3c0b572bb37c3c693df41b1130727a4f`. Registry index digest: `sha256:e11fdb33f16b7a8af3e1bc010c4286f1c88361a80c904babf6c1b8a3493b130f`; linux/amd64 manifest is present. This is build/registry verification only, not a GPU generation or timing result.

## Permanent CPU limit and adoption — 2026-12-13 JST

The user terminated the old Pod, then authorized saving the successful CPU-12 settings in the image and switching the default b3 launch image, without starting another GPU. Preparation-only scope above is superseded for this default-selector publication; GPU timing/generation verification still waits until the user's next use.

Dockerfile.veda-cpu12 extends the published prepared 238bbe6 image by digest. It retains ComfyUI/Veda/predictor/continuation and the current LoRA catalog. The entrypoint exports OMP/MKL/OpenBLAS/NumExpr limits before the interpreter starts. The H3CPUThreads custom-node hook sets Torch intra-op/inter-op to 12 after ComfyUI has initialized its CUDA allocator. The earlier runpy/early-Torch-import launcher is not used. Standard image-managed node sync includes this hook on every new Pod. No pip/git/model downloads are added at startup.

CPU-safe tests cover workflow preservation, managed-node installation/idempotence, and Torch thread limits. Docker build also imports the actual Torch hook on a CPU runner and validates the pinned runtime and predictor. This does not measure generation speed or boot time on a GPU.

CPU-12 image 2602b8f: Actions run 49123235347 succeeded. The actual Torch hook printed intraop_threads=12 and interop_threads=12; pip check passed. Registry confirms four thread environment variables set to 12 and linux/amd64 support. Index digest: sha256:99d9b60f3cf61ce41b88794b3ad81c0963471dfa10f9291d5e966dfd3fc3c1a9. b3 selector was published to main at c311833604ed74f39c76df2312e1cbdf638f6a72. No GPU was started. Live Pages verification and GPU timing are separate from the CPU/image checks.
