# App unwanted-video download selection (2026-12-13 JST)

This branch extends h3-b3, not production main. The H3 iPhone app stores reversible unwanted marks locally, then POSTs output file descriptors to `/h3-mobile/api/download-selection`. The returned one-hour selection ID is passed as the `selection` query parameter to the existing ZIP GET endpoint. Redirects already retain query parameters. No source file is removed, renamed, or moved; ZIP structure and names are unchanged.

Supported ZIP routes: history/download-all, long/download kind=main, and kind=parts. Invalid/expired IDs fail closed, including after a server restart. Requests with no selection retain their original behaviour. State is limited to 128 active selections / 10,000 exclusions per request, with traversal rejection and expiration. An empty remaining set produces an error before downloading a ZIP. A selection is a file filter, not an authorization credential.

Marks also capture file size and nanosecond modification time; a same-name replacement is retained, not excluded. Stale marks are returned for the app to clear. No video bytes are fetched to mark a file.

Tests: `python3 -m unittest discover -s tests -p test_download_selection.py -v`. These execute the real ZIP handlers against temporary files without ComfyUI, network, or GPU.

Deployment requires all three Python files: __init__.py, lora_routes.py, download_selection.py. Dockerfile and Dockerfile.veda include them. The existing b3 image workflow builds a new SHA tag only when manually dispatched for this branch; no image was started. Do not point production b3 at it or alter a running Pod without review. Modal's startup refresh of lora_routes.py alone is insufficient; update that deployment's bundle/startup to deliver all three files together. No Modal deployment is included in this PR.

GPU acceptance (approval needed): use an isolated approved Pod, create 3 non-sensitive short test clips, mark one unwanted, download and inspect that only the other two are in the ZIP; clear mark and repeat to include all three. Repeat parts/main and switching/reopening the app; verify source files remain. Existing user's data must be retained. Do not stop or delete any existing Pod/storage as part of this test.
