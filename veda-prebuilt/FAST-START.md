# Fresh-Pod download scheduling (2026-12-15 JST)

The user terminates every Pod and does not want paid retained storage. No network volume, new GPU, GPU test, or production Pod mutation is part of this change.

## Corrected baseline

An initial inspection of __init__.py missed the runtime override in lora_routes.py. The old image already installs an eight-range common-model downloader. This change does not claim to add Qwen parallelism or multiply its speed. The current image is approximately 4.94 GB compressed. The observed cold creation spent about 7m36s before container entrypoint; Veda became ready about 21s after entrypoint. This change cannot remove host-side image pull/extraction time.

## What changes

- Keep eight range requests per model file; bound common-model files to two at once. The separate default model retains its existing eight-range downloader. This bounds common/default traffic to at most 24 range requests, instead of up to 40 plus LoRA traffic.
- Schedule all required common/default models first. Automatic optional-LoRA downloads wait for those startup tasks to settle. Completion or failure releases that dependency; no polling or added retries.
- Keep all 33 automatic LoRAs automatic, including AIO v4. Extreme Realism remains on demand. Explicit manual LoRA requests bypass the startup wait.
- Cancelling optional downloads must not cancel required model tasks. Queued common-model cancellation remains pausable/retryable.
- Keep existing model bytes, precision, SHA checks, Veda revision, CPU12, workflows, output paths and generation settings unchanged. Overlay only lora_routes.py on the digest-pinned current image. No pip installation, model bundling or startup update is added.

## Evidence and limits

Offline scheduler tests use the real AST-extracted functions with controlled tasks and fake HTTP. They cover concurrent file limits, startup ordering, default-model inclusion, cancellation isolation, failure release, explicit request bypass, and catalog policy. Existing Veda preparation tests are also run.

No GPU timing has been measured for this revision. Lower simultaneous traffic may reduce contention but is not proven faster on every host. All-LoRA completion may occur later; earlier core readiness helps only when the LoRAs selected for a job are also ready. No fixed startup-time promise is made. The old c88418d image remains available for rollback.

The build uses a standard Ubuntu runner in the public repository; no cache/artifact upload is configured and Docker build-record artifact upload is disabled. No RunPod/Modal resource is created or invoked by the workflow.
