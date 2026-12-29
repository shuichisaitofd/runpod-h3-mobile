# H3 on Modal (test) — the same ComfyUI + H3 Mobile setup as the RunPod long-video image, on a Modal GPU.
#
#   modal deploy h3_modal.py
#
# Pieces:
#   web         : small CPU web app with a stable URL. Register https://<workspace>--h3-modal-web.modal.run
#                 in H3 Studio β like a Pod. It forwards every request to the GPU server while it runs, and
#                 answers 503 while it is stopped (so the phone's polling never wakes a GPU).
#                 /h3modal = start / stop / status page.
#   gpu_server  : the GPU container (ComfyUI). Started from /h3modal, stops itself after IDLE_MINUTES
#                 without jobs, downloads or video views. Nothing is kept: models are downloaded at every
#                 start (like a new RunPod Pod) and the videos are gone when it stops.
import json
import os
import subprocess
import time

import modal

IMAGE_TAG = "ghcr.io/shuichisaitofd/runpod-h3-mobile:h3-longtest-c9443c9e535d3053ec858f602daa50af59c65e0d"
GPU = "L40S"
IDLE_MINUTES = 20
# lora_routes.py (H3 Mobile long-video / LoRA routes) is taken from this commit, so Modal gets fixes without an image rebuild.
LORA_ROUTES_SHA = "0ef19d51916328e697c8f72ca2af58c1750fd0af"
# At every GPU start, lora_routes.py is refreshed from the head of this branch (the baked copy above is the fallback),
# so adding a LoRA needs no redeploy of the Modal accounts.
LORA_ROUTES_REF = "h3-beta2"
W = "/workspace/runpod-slim"
C = W + "/ComfyUI"

# Build-time setup: what /start.sh + veda-boot-setup.sh do on a RunPod Pod, done once in the image.
SETUP = r"""
set -eux
mkdir -p /workspace/runpod-slim
cp -a /opt/comfyui-baked /workspace/runpod-slim/ComfyUI
cd /workspace/runpod-slim/ComfyUI
python3.12 -m venv --system-site-packages .venv-cu128
.venv-cu128/bin/python -m ensurepip
export PIP_CONSTRAINT=/opt/comfyui-runtime-constraints.txt
git fetch origin tag v0.38.0
git checkout v0.38.0
.venv-cu128/bin/pip install -r requirements.txt
git clone https://github.com/veda-sparse/Veda-on-ComfyUI.git custom_nodes/Veda-on-ComfyUI
git -C custom_nodes/Veda-on-ComfyUI checkout 60bfae6
.venv-cu128/bin/pip install -r custom_nodes/Veda-on-ComfyUI/requirements.txt
git clone https://github.com/HerrgottMargott/Herrgotts-H3-Infinite-Continuation-Suite.git custom_nodes/Herrgotts-H3-Infinite-Continuation-Suite
git -C custom_nodes/Herrgotts-H3-Infinite-Continuation-Suite checkout 4b1edd678de7356beebf3761b2532a35e07d0389
mkdir -p models/veda
curl -fL --retry 5 -o models/veda/minimax_h3_t2va_veda_8nfe_600step_preview_fp8.safetensors https://huggingface.co/Veda-Sparse/Minimax-H3-T2VA-Veda-8NFE-600Step-Preview/resolve/main/minimax_h3_t2va_veda_8nfe_600step_preview_fp8.safetensors
echo "2a8d8845c5342756a2781e8e69563940e4bb573c9a40ebb534915ff8fd76573a  models/veda/minimax_h3_t2va_veda_8nfe_600step_preview_fp8.safetensors" | sha256sum -c -
curl -fsSL -o custom_nodes/ComfyUI-H3-Mobile/lora_routes.py "https://raw.githubusercontent.com/shuichisaitofd/runpod-h3-mobile/__SHA__/h3-mobile/lora_routes.py"
python3.12 -m py_compile custom_nodes/ComfyUI-H3-Mobile/lora_routes.py
F=custom_nodes/ComfyUI-H3-Mobile/__init__.py
sed -i '/from \.web import lora_routes/d' "$F"
grep -Fq 'from . import lora_routes' "$F" || printf '\nfrom . import lora_routes  # register dynamic LoRA manager endpoints\n' >> "$F"
# The image's SageAttention is compiled for RTX A6000 (SM86) only, so the I2V workflow uses PyTorch attention here.
python3.12 -c "
import json
p='custom_nodes/ComfyUI-H3-Mobile/api_workflows/i2v.json'
g=json.load(open(p))
for n in g.values():
    if n.get('class_type')=='PathchSageAttentionKJ':
        n['inputs']['sage_attention']='disabled'
json.dump(g,open(p,'w'),indent=2)
print('sage disabled in i2v.json')
"
"""

import base64 as _b64

_SETUP_B64 = _b64.b64encode(SETUP.replace("__SHA__", LORA_ROUTES_SHA).encode()).decode()

gpu_image = (
    modal.Image.from_registry(IMAGE_TAG)
    .entrypoint([])
    .run_commands('ln -sf "$(command -v python3.12)" /usr/local/bin/python')
    .run_commands(f"echo {_SETUP_B64} | base64 -d > /tmp/h3setup.sh && bash /tmp/h3setup.sh")
)
web_image = modal.Image.debian_slim(python_version="3.12").pip_install("fastapi[standard]==0.115.12", "httpx==0.28.1")

app = modal.App("h3-modal")
state = modal.Dict.from_name("h3-modal-state", create_if_missing=True)


def _set(**kw):
    for k, v in kw.items():
        state[k] = v


CREDITS = 30.0        # Starter plan: $30 of free credits per month (usage limit is set to $30 too)
GPU_PER_HOUR = 2.3    # L40S + 2 CPU + 32 GB memory, about $2.3 per hour


def _add_gpu_secs(dt):
    """Running total of GPU seconds this month (fallback when the billing API cannot be read)."""
    k = "gpu_secs:" + time.strftime("%Y-%m", time.gmtime())
    try:
        state[k] = (state.get(k, 0) or 0) + max(0.0, float(dt))
    except Exception:
        pass


RP_TEMPLATE = "rp0bq9dcco"  # RunPod template "H3 Mobile - veda 10max long" (disk sizes / ports come from it)


def rp_deploy(key, gpu, image, name):
    """Create one RunPod Pod with the same GraphQL call as the runpod-a6000-watcher workflow
    (it can ask for CUDA 13.0+ hosts with minCudaVersion, which the REST API cannot). The key is not logged."""
    import re

    import httpx
    name = re.sub(r"[^A-Za-z0-9_.-]", "-", str(name or "h3-quick"))[:60]
    args = ", ".join([
        "cloudType: SECURE", "gpuCount: 1", "gpuTypeId: " + json.dumps(gpu), "name: " + json.dumps(name),
        "templateId: " + json.dumps(RP_TEMPLATE), "imageName: " + json.dumps(image),
        "containerDiskInGb: 150", "volumeInGb: 100", 'volumeMountPath: "/workspace"', 'minCudaVersion: "13.0"'])
    q = "mutation { podFindAndDeployOnDemand(input: { " + args + " }) { id imageName machineId } }"
    try:
        r = httpx.post("https://api.runpod.io/graphql", json={"query": q}, timeout=60,
                       headers={"Authorization": "Bearer " + key})
        data = r.json()
    except Exception as e:
        return {"ok": False, "noCapacity": False, "error": "RunPod API: " + str(e)[:200]}
    pod = ((data or {}).get("data") or {}).get("podFindAndDeployOnDemand") if isinstance(data, dict) else None
    if pod and pod.get("id"):
        return {"ok": True, "id": pod["id"], "gpu": gpu}
    errs = data.get("errors") if isinstance(data, dict) else None
    msg = str((errs[0] or {}).get("message") if errs else data)[:400]
    busy = bool(re.search(r"no longer any instances|not available|no available|capacity|insufficient|does not have the resources|try a different machine", msg, re.I))
    return {"ok": False, "noCapacity": busy, "error": msg}


def _ntfy(topic, text, title="H3 RunPod"):
    # urllib (not httpx): this also runs in the GPU image, where httpx may be missing.
    # Title goes in the query string: HTTP headers cannot carry Japanese (latin-1 only).
    if not topic:
        return False
    try:
        import urllib.parse
        import urllib.request
        q = urllib.parse.urlencode({"title": title, "priority": "high",
                                    "click": "https://shuichisaitofd.github.io/h3-studio-next/"})
        req = urllib.request.Request("https://ntfy.sh/" + topic + "?" + q, data=text.encode(), method="POST")
        urllib.request.urlopen(req, timeout=15).read()
        return True
    except Exception as exc:
        print("ntfy failed:", str(exc)[:200])
        return False


web_lite = modal.Image.debian_slim(python_version="3.12").pip_install("httpx==0.28.1")


@app.function(image=web_lite, cpu=0.125, memory=256, timeout=480)
def rp_watch(wid: str, key: str, gpus: list, image: str, topic: str = ""):
    """Try to get a RunPod Pod every 10 s for 5 minutes. Progress goes to state['rpwatch:<wid>']."""
    k = "rpwatch:" + wid
    started = time.time()
    tries = 0
    labels = {"NVIDIA RTX A6000": "A6000", "NVIDIA L40S": "L40S"}
    while True:
        if state.get("rpwatch-stop:" + wid, False):
            state[k] = {"status": "stopped", "started": started, "tries": tries, "gpus": gpus}
            return
        gpu = gpus[tries % len(gpus)]
        tries += 1
        res = rp_deploy(key, gpu, image, "h3-" + labels.get(gpu, "gpu").lower())
        if res.get("ok"):
            state[k] = {"status": "ok", "id": res["id"], "gpu": gpu, "started": started, "tries": tries,
                        "gpus": gpus, "at": time.time()}
            _ntfy(topic, f"✅ RunPod {labels.get(gpu, gpu)} を確保しました（{res['id']}）。課金中です。H3 Studio β を開くと自動で切り替わります。")
            if topic:
                # hand the topic to the Pod from here, so "ready" comes even if the phone app stays closed
                rp_pod_notify.spawn(res["id"], topic)
            return
        if not res.get("noCapacity"):
            state[k] = {"status": "error", "error": res.get("error"), "started": started, "tries": tries, "gpus": gpus}
            _ntfy(topic, "RunPod を起動できませんでした: " + str(res.get("error"))[:200])
            return
        if time.time() - started > 300:
            state[k] = {"status": "timeout", "started": started, "tries": tries, "gpus": gpus}
            _ntfy(topic, "5分間、RunPod に空きがありませんでした。もう一度「起動」を押すと、また5分見張ります。")
            return
        state[k] = {"status": "watching", "started": started, "tries": tries, "gpus": gpus}
        time.sleep(10)


# ---- Vast.ai one-tap (same idea as the RunPod watch above) ------------------
VAST = "https://console.vast.ai/api/v0"
VAST_DISK = 150
VAST_MAX_PRICE = 1.0      # $/hour, machine + disk
VAST_BOOT_LIMIT = 300     # a machine that is not running after 5 minutes is deleted and the next one is tried
VAST_URL_LIMIT = 300      # after it runs, H3 must answer on its HTTPS address within this time
VAST_TRIES = 3
# Machines that came up in time are remembered in state["vast-good"] and rented first when they are free.
VAST_GOOD_SEED = [56722]  # confirmed fast by the user, 2026-12-28
VAST_GOOD_MAX = 20

# Runs inside the new machine: start H3, open an HTTPS tunnel, tell this server the address.
VAST_ONSTART = r"""#!/bin/bash
mkdir -p /workspace
nohup /opt/h3-veda-prebuilt/entrypoint.sh > /workspace/entry.log 2>&1 &
curl -fsSL --retry 5 -o /tmp/cloudflared https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64
chmod +x /tmp/cloudflared
post() { curl -fsS -m 20 -X POST __HELLO__ -H 'Content-Type: text/plain' -d "{\"watch\":\"__WID__\",\"token\":\"__TOKEN__\",$1}"; }
diag() {
  C=$(curl -s -m 5 -o /dev/null -w '%{http_code}' http://localhost:8188/system_stats)
  L=$({ echo "$1 comfy=$C"; tail -n 6 /workspace/cf.log; echo '|| entry'; tail -n 4 /workspace/entry.log; } 2>&1 | grep -viE 'token|secret|api.?key|password' | tr '\n' ' ' | tr -dc 'A-Za-z0-9 .,:_/=|()-' | tail -c 1500)
  post "\"diag\":\"$L\"" > /dev/null
}
# A printed address is not usable until the tunnel is connected (seen 2026-12-30: URL announced, no DNS record, no connection).
# HTTP/2 goes over TCP, so it does not depend on the host letting UDP (QUIC) out.
U=
for t in 1 2 3; do
  nohup /tmp/cloudflared tunnel --no-autoupdate --protocol http2 --url http://localhost:8188 > /workspace/cf.log 2>&1 &
  CF=$!
  for i in $(seq 1 30); do
    grep -q 'Registered tunnel connection' /workspace/cf.log && U=$(grep -o 'https://[a-z0-9-]*\.trycloudflare\.com' /workspace/cf.log | head -1)
    [ -n "$U" ] && break
    sleep 3
  done
  [ -n "$U" ] && break
  diag "tunnel-try-$t-failed"
  kill $CF
done
for i in $(seq 1 20); do
  post "\"url\":\"$U\"" | grep -q '"ok":true' && break
  sleep 10
done
for i in 1 2 3 4; do
  sleep 60
  diag "after-${i}min"
done
"""


def vast_call(method, path, key, body=None):
    """One Vast API call. Returns (status, data). The key is not logged."""
    import httpx
    try:
        url = ("https://console.vast.ai" + path) if path.startswith("/api/") else VAST + path
        r = httpx.request(method, url, json=body, timeout=60,
                          headers={"Authorization": "Bearer " + key})
    except Exception as exc:
        return 599, {"msg": "Vast API: " + str(exc)[:200]}
    try:
        data = r.json()
    except Exception:
        data = {"msg": r.text[:300]}
    return r.status_code, data


def vast_err(code, data):
    if code in (401, 403):
        return "Vast の API キーが使えません（" + str(code) + "）"
    if isinstance(data, dict):
        return (str(code) + ": " + str(data.get("msg") or data.get("error") or data))[:300]
    return str(code)


def vast_instances(key):
    """Every instance of the user. The v0 list is gone (410), so page through v1. Returns (instances, error)."""
    from urllib.parse import urlencode
    params = {"select_filters": "{}", "order_by": json.dumps([{"col": "id", "dir": "asc"}]), "limit": 25}
    rows = []
    for _ in range(40):
        code, data = vast_call("GET", "/api/v1/instances/?" + urlencode(params), key)
        if code >= 300 or not isinstance(data, dict) or not isinstance(data.get("instances"), list):
            return None, vast_err(code, data)
        rows.extend(data["instances"])
        if not data.get("next_token"):
            return rows, None
        params["after_token"] = data["next_token"]
    return None, "Vast の一覧が多すぎて読み切れません"


def vast_good_list():
    good = state.get("vast-good", None)
    return list(VAST_GOOD_SEED) if good is None else list(good)


def vast_good_update(machine_id, ok):
    """ok: put the machine at the front. Not ok (too slow): forget it."""
    if not machine_id:
        return
    try:
        rest = [m for m in vast_good_list() if m != machine_id]
        state["vast-good"] = ([machine_id] + rest if ok else rest)[:VAST_GOOD_MAX]
    except Exception as exc:  # remembering must never break a start
        print("vast-good:", exc)


def vast_instance(key, iid):
    """One instance, or {} when Vast cannot be read. The single GET is what Vast's own client sends
    (owner=me); if it gives no status, use the v1 list, which the pods screen already reads."""
    code, data = vast_call("GET", "/instances/" + str(int(iid)) + "/?owner=me", key)
    ins = data.get("instances") if code < 300 and isinstance(data, dict) else None
    if isinstance(ins, dict) and ins.get("actual_status"):
        return ins
    rows, _ = vast_instances(key)
    row = next((i for i in rows or [] if i.get("id") == int(iid)), {})
    print("vast status via list:", iid, "single GET", code, "->", row.get("actual_status"))
    return row


def vast_offers(key, skip, good=()):
    q = {"gpu_name": {"in": ["L40S"]}, "num_gpus": {"eq": 1}, "verified": {"eq": True},
         "rentable": {"eq": True}, "reliability": {"gte": 0.98}, "cuda_max_good": {"gte": 13.0},
         "disk_space": {"gte": VAST_DISK}, "inet_down": {"gte": 500}, "dph_total": {"lte": VAST_MAX_PRICE},
         "allocated_storage": VAST_DISK, "type": "ondemand", "order": [["dph_total", "asc"]], "limit": 30}
    code, data = vast_call("POST", "/bundles/", key, q)
    if code >= 300 or not isinstance(data, dict):
        return None, vast_err(code, data)
    offers = [o for o in (data.get("offers") or []) if o.get("machine_id") not in skip]
    # about 50 GB of models are downloaded at every start, so count the download price too
    offers.sort(key=lambda o: float(o.get("dph_total") or 9) + 50 * float(o.get("inet_down_cost") or 0))
    # Remembered machines first (same conditions). They may not be among the 30 cheapest, so ask for them by id.
    want = [m for m in good if m not in skip]
    if want:
        code, data = vast_call("POST", "/bundles/", key, dict(q, machine_id={"in": want}))
        if code < 300 and isinstance(data, dict):
            hit = {}
            for o in data.get("offers") or []:
                if o.get("machine_id") in want:
                    hit.setdefault(o.get("machine_id"), o)
            first = [hit[m] for m in want if m in hit]
            offers = first + [o for o in offers if o.get("machine_id") not in hit]
    return offers, None


def vast_destroy(key, iid):
    """Delete and retry a few times: a machine left behind keeps billing."""
    for _ in range(5):
        code, data = vast_call("DELETE", "/instances/" + str(int(iid)) + "/", key)
        if code < 300 or code == 404:
            return True
        time.sleep(5)
    return False


def vast_ready(url):
    """(True when ComfyUI answers through the tunnel, what happened)."""
    import httpx
    try:
        code = httpx.get(url + "/system_stats", timeout=10).status_code
        return code == 200, "HTTP " + str(code)
    except Exception as exc:
        return False, type(exc).__name__ + " " + str(exc)[:120]


@app.function(image=web_lite, cpu=0.125, memory=256, timeout=45 * 60)
def vast_watch(wid: str, key: str, image: str, hello: str, idle_min: int, topic: str = ""):
    """Rent the cheapest good L40S, wait until H3 is reachable. Progress goes to state['vast:<wid>']."""
    import secrets
    k = "vast:" + wid
    started = time.time()
    skip = set()
    iid = None

    def put(status, **kw):
        state[k] = {"status": status, "started": started, **kw}

    def stopped():
        return bool(state.get("vast-stop:" + wid, False))

    def fail(msg):
        put("error", error=msg)
        _ntfy(topic, "Vast を起動できませんでした: " + msg[:200], "H3 Vast")

    try:
        for attempt in range(1, VAST_TRIES + 1):
            offers, err = vast_offers(key, skip, vast_good_list())
            if err:
                return fail(err)
            if not offers:
                return fail("条件に合う空きの L40S がありません（上限 $%.2f/時）" % VAST_MAX_PRICE)
            o = offers[0]
            skip.add(o.get("machine_id"))
            token = secrets.token_hex(16)
            state["vast-token:" + wid] = token
            onstart = VAST_ONSTART.replace("__HELLO__", hello).replace("__WID__", wid).replace("__TOKEN__", token)
            code, data = vast_call("PUT", "/asks/" + str(int(o["id"])) + "/", key, {
                "client_id": "me", "image": image, "disk": VAST_DISK, "label": "h3-" + wid[:8],
                "runtype": "jupyter_proxy", "onstart": onstart, "cancel_unavail": True,
                "env": "-e H3_IDLE_DELETE_MIN=" + str(int(idle_min))})
            iid = data.get("new_contract") if isinstance(data, dict) else None
            if code >= 300 or not iid:
                if code in (400, 404, 410):
                    continue      # this offer was taken: try the next one
                return fail(vast_err(code, data))
            price = round(float(o.get("dph_total") or 0), 3)
            info = {"id": iid, "attempt": attempt, "price": price, "place": o.get("geolocation")}
            put("booting", **info)
            t0 = time.time()
            running_at = None
            reach = "no address received"
            while True:
                time.sleep(10)
                if stopped():
                    gone = vast_destroy(key, iid)
                    return put("stopped") if gone else fail("削除できませんでした。Vast の画面で削除してください（" + str(iid) + "）")
                hi = state.get("vast-url:" + wid, None)
                ready = False
                if hi and hi.get("token") == token:
                    ready, reach = vast_ready(hi["url"])
                if ready:
                    url = hi["url"]
                    state["vasturl:" + str(iid)] = url
                    put("ok", url=url, at=time.time(), **info)
                    vast_good_update(o.get("machine_id"), True)
                    _ntfy(topic, "✅ Vast L40S を確保しました（$%.2f/時）。課金中です。" % price, "H3 Vast")
                    if topic:
                        rp_pod_notify.spawn(str(iid), topic, url)
                    return
                status = vast_instance(key, iid).get("actual_status")
                if status == "running" and running_at is None:
                    running_at = time.time()
                    print("vast running:", iid, round(running_at - t0), "s after renting")
                if status in ("exited", "offline", "unknown"):
                    break
                if running_at is None and time.time() - t0 > VAST_BOOT_LIMIT:
                    break
                if running_at is not None and time.time() - running_at > VAST_URL_LIMIT:
                    break
            print("vast delete:", iid, "machine", o.get("machine_id"), "status", status,
                  round(time.time() - t0), "s after renting", "(never seen running)" if running_at is None else "(running, no H3 reply)", "last check:", reach)
            put("retrying", **info)
            vast_good_update(o.get("machine_id"), False)
            if not vast_destroy(key, iid):
                return fail("削除できませんでした。Vast の画面で削除してください（" + str(iid) + "）")
            iid = None
        fail("%d 台試しましたが、どれも起動しませんでした（削除済み）" % VAST_TRIES)
    except BaseException:
        if iid and (state.get(k) or {}).get("status") != "ok":
            vast_destroy(key, iid)
        put("error", error="中継の処理が止まりました。一覧を確認してください。")
        raise


@app.function(image=web_lite, cpu=0.125, memory=256, timeout=45 * 60)
def rp_pod_notify(pod_id: str, topic: str, base: str = ""):
    """Give a new RunPod Pod the ntfy topic as soon as its ComfyUI answers (POST /h3-mobile/api/notify).
    The Pod then sends "ready" itself when the Eros model and the auto LoRAs are in. Every 15 s, up to 40 min."""
    import re

    import httpx
    pod_id = re.sub(r"[^a-z0-9]", "", str(pod_id or "").lower())[:40]
    if not pod_id or not topic:
        return
    url = (base or "https://" + pod_id + "-8188.proxy.runpod.net") + "/h3-mobile/api/notify"
    started = time.time()
    while time.time() - started < 40 * 60:
        try:
            r = httpx.post(url, content=json.dumps({"topic": topic}), timeout=20,
                           headers={"Content-Type": "text/plain"})
            if r.status_code == 200 and (r.json() or {}).get("ok"):
                print("ntfy topic handed to pod", pod_id)
                return
        except Exception:
            pass
        time.sleep(15)
    _ntfy(topic, "40分たっても Pod（" + pod_id + "）につながらず、準備完了の通知を設定できませんでした。"
                 "Pod を削除済みなら無視してください。")


@app.function(image=gpu_image, gpu=GPU, cpu=2.0, memory=32768, timeout=6 * 3600, max_containers=1)
def gpu_server(idle_minutes: int = IDLE_MINUTES, topic: str = ""):
    import urllib.request

    def get(path, t=10):
        with urllib.request.urlopen("http://127.0.0.1:8188" + path, timeout=t) as r:
            return json.loads(r.read() or b"null")

    os.makedirs(W, exist_ok=True)
    with open("/workspace/veda_boot_status.txt", "w") as f:
        f.write("OK: Veda is ready (ComfyUI v0.38.0)\n")
    env = dict(os.environ, VIRTUAL_ENV=C + "/.venv-cu128", PATH=C + "/.venv-cu128/bin:" + os.environ.get("PATH", ""),
               PIP_CONSTRAINT="/opt/comfyui-runtime-constraints.txt")
    try:
        url = "https://raw.githubusercontent.com/shuichisaitofd/runpod-h3-mobile/%s/h3-mobile/lora_routes.py" % LORA_ROUTES_REF
        data = urllib.request.urlopen(url, timeout=20).read()
        compile(data, "lora_routes.py", "exec")
        dst = C + "/custom_nodes/ComfyUI-H3-Mobile/lora_routes.py"
        with open(dst + ".new", "wb") as f:
            f.write(data)
        os.replace(dst + ".new", dst)
        print("lora_routes.py refreshed from", LORA_ROUTES_REF)
    except Exception as ex:
        print("lora_routes.py refresh failed, using the baked copy:", ex)
    if topic:
        # lora_routes.py reads this file at ComfyUI startup and sends "ready" to ntfy when the model and LoRAs are in
        try:
            with open("/workspace/h3_ntfy_topic.txt", "w") as f:
                f.write(topic)
        except Exception as ex:
            print("ntfy topic file failed:", ex)
    log = open(W + "/comfyui.log", "ab")
    proc = subprocess.Popen([C + "/.venv-cu128/bin/python", "main.py", "--listen", "0.0.0.0", "--port", "8188",
                             "--enable-cors-header"], cwd=C, stdout=log, stderr=subprocess.STDOUT, env=env)
    t0 = time.time()
    try:
        with modal.forward(8188) as tunnel:
            _set(url=None, status="starting", since=t0, hb=time.time(), stop=False, error=None, touch=0)
            while True:
                if proc.poll() is not None:
                    raise RuntimeError("ComfyUI stopped while starting")
                try:
                    get("/system_stats", 5)
                    break
                except Exception:
                    time.sleep(2)
                    state["hb"] = time.time()
                    _add_gpu_secs(2)
                    if time.time() - t0 > 900:
                        raise RuntimeError("ComfyUI did not start in 15 minutes")
            _set(url=tunnel.url, status="ready", ready_at=time.time(), hb=time.time())
            last = time.time()
            tick = time.time()
            while True:
                time.sleep(15)
                _add_gpu_secs(time.time() - tick)
                tick = time.time()
                if proc.poll() is not None:
                    raise RuntimeError("ComfyUI stopped")
                if state.get("stop"):
                    break
                busy = False
                try:
                    q = get("/queue")
                    busy = bool(q.get("queue_running") or q.get("queue_pending"))
                    m = get("/h3-mobile/api/models")
                    busy = busy or any(v.get("status") in ("queued", "downloading") for v in m.get("models", {}).values())
                    e = get("/h3-mobile/api/eros/status")
                    busy = busy or any(v.get("status") in ("queued", "downloading") for v in e.get("models", {}).values())
                    lr = get("/h3-mobile/api/long/status")
                    busy = busy or any(not r.get("done") for r in lr.get("runs", []))
                except Exception:
                    busy = True  # ComfyUI busy / slow: do not stop
                touch = state.get("touch") or 0
                if busy:
                    last = time.time()
                last = max(last, touch)
                left = idle_minutes * 60 - (time.time() - last)
                _set(hb=time.time(), idle_left=int(max(0, left)), busy=busy)
                if left <= 0:
                    break
    except Exception as exc:
        state["error"] = str(exc)[:500]
        _ntfy(topic, "Modal の GPU がエラーで止まりました: " + str(exc)[:200], "H3 Modal")
        raise
    finally:
        _set(status="stopped", url=None, stopped_at=time.time())
        try:
            proc.terminate()
            proc.wait(20)
        except Exception:
            proc.kill()


PAGE = """<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>H3 on Modal</title><style>
body{margin:0;background:#0b0b0d;color:#f2f2f2;font:16px/1.6 -apple-system,system-ui,sans-serif;padding:20px}
.card{background:#151518;border:1px solid #26262b;border-radius:16px;padding:18px;margin:0 0 14px}
h1{font-size:20px;margin:0 0 12px}b{color:#fff}.s{color:#a1a1aa;font-size:14px}
button{font:inherit;font-weight:700;border:0;border-radius:12px;padding:14px;width:100%;margin:6px 0;background:#ff6a2b;color:#111}
button.sec{background:#26262b;color:#f2f2f2}code{word-break:break-all;background:#000;padding:2px 6px;border-radius:6px}
</style></head><body>
<h1>H3 on Modal（テスト）</h1>
<div class="card"><div>状態：<b id="st">未確認</b></div><div class="s" id="sub"></div></div>
<div class="card"><div>今月の使用：<b id="use">未確認</b></div><div class="s" id="use2"></div></div>
<div class="card"><button class="sec" id="check">状態・残高を確認</button><div class="s">残高は手動更新です。GPUの起動待ちだけ自動確認します。</div><button id="start">GPUを起動</button><button class="sec" id="ext">停止を先に延ばす</button><button class="sec" id="stop">GPUを停止</button></div>
<div class="card s">H3 Studio β の設定で、Podの代わりにこのURLを登録します：<br><code id="me"></code><br>
GPUは使われていない状態が""" + str(IDLE_MINUTES) + """分続くと自動で止まります。止まると動画は消えるので、先にダウンロードしてください。</div>
<script>
const me=location.origin;document.getElementById('me').textContent=me;
let statusTimer=null,lastStatus=null;
function cancelStatusTimer(){clearTimeout(statusTimer);statusTimer=null;}
function scheduleStartingCheck(){cancelStatusTimer();if(lastStatus==='starting'&&!document.hidden)statusTimer=setTimeout(st,5000);}
const L={stopped:'停止中',starting:'起動中',ready:'動いています',crashed:'エラーで停止'};
async function st(){cancelStatusTimer();try{const j=await (await fetch('/h3modal/status',{cache:'no-store'})).json();
lastStatus=j.status;scheduleStartingCheck();
document.getElementById('st').textContent=L[j.status]||j.status||'停止中';
let s='';if(j.status==='starting')s='起動中… '+Math.round((Date.now()/1000-j.since))+'秒（モデルのダウンロードは起動後に始まります）';
if(j.status==='ready')s='自動停止まで あと約'+Math.ceil((j.idle_left||0)/60)+'分'+(j.busy?'（生成・ダウンロード中）':'');
if(j.error)s+='\\nエラー: '+j.error;document.getElementById('sub').textContent=s;}catch(e){document.getElementById('sub').textContent='状態の取得に失敗';}}
async function post(p,b,label){if(b){b.disabled=true;b.textContent=label;}try{await fetch(p,{method:'POST'});}catch(e){}await st();if(b)setTimeout(()=>{b.disabled=false;b.textContent=b.dataset.t;},4000);}
document.querySelectorAll('button').forEach(b=>b.dataset.t=b.textContent);
document.getElementById('start').onclick=e=>{document.getElementById('st').textContent='起動中';post('/h3modal/start',e.target,'起動しています…');};
document.getElementById('stop').onclick=e=>{if(confirm('GPUを止めますか？（動画は消えます）'))post('/h3modal/stop',e.target,'止めています…');};
document.getElementById('ext').onclick=e=>post('/h3modal/extend',e.target,'延ばしました（20分）');
async function us(){try{const j=await (await fetch('/h3modal/usage',{cache:'no-store'})).json();
document.getElementById('use').textContent='$'+j.used.toFixed(2)+' / $'+j.limit.toFixed(0)+'（残り $'+j.left.toFixed(2)+'）';
document.getElementById('use2').textContent='GPU はあと約'+j.hours_left+'時間使えます（1時間 約$'+j.per_hour+'）。'+(j.source==='modal'?'Modal の集計（数分おくれます）':'目安（このページで動かした GPU の時間から計算）')+'。毎月1日に $'+j.limit.toFixed(0)+' に戻ります。';}
catch(e){document.getElementById('use').textContent='取得できませんでした';}}
document.getElementById('check').onclick=async e=>{const b=e.target;b.disabled=true;try{await st();await us();}finally{b.disabled=false;}};
document.addEventListener('visibilitychange',()=>{if(document.hidden)cancelStatusTimer();else scheduleStartingCheck();});
</script></body></html>"""


# Lightweight control/proxy server. Status/billing checks do not start the GPU.
@app.function(image=web_image, cpu=0.125, memory=256, scaledown_window=10, max_containers=1)
@modal.concurrent(max_inputs=200)
@modal.asgi_app()
def web():
    import re

    import httpx
    from fastapi import FastAPI, Request
    from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
    from starlette.background import BackgroundTask

    api = FastAPI()
    client = httpx.AsyncClient(timeout=httpx.Timeout(900, connect=20))
    cors = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET,POST,PUT,PATCH,DELETE,OPTIONS",
            "Access-Control-Allow-Headers": "*"}
    direct_paths = ("view", "api/view", "h3-mobile/api/history/download-all", "h3-mobile/api/long/download")
    touch_paths = ("view", "upload", "prompt", "h3-mobile/api/long/run", "h3-mobile/api/history/download-all",
                   "h3-mobile/api/long/download", "h3-mobile/api/models/prepare")

    async def info():
        keys = ("status", "since", "ready_at", "idle_left", "busy", "error", "hb", "url")
        out = {}
        for k in keys:
            out[k] = await state.get.aio(k, None)
        st = out.get("status") or "stopped"
        age = time.time() - (out.get("hb") or 0)
        if (st == "starting" and age > 900) or (st == "ready" and age > 180):
            st = "stopped"  # the GPU container died without saying so
        out["status"] = st
        return out

    async def cancel_pending():
        cid = await state.get.aio("call_id", None)
        if cid:
            try:
                await modal.FunctionCall.from_id(cid).cancel.aio()
            except Exception:
                pass
            await state.put.aio("call_id", None)

    usage_cache = {"t": 0.0, "v": None}

    def billing_used():
        ws = modal.Workspace.from_context()
        return float(ws.billing.summary().metered_cost)

    @api.get("/h3modal/usage")
    async def usage():
        import asyncio
        now = time.time()
        if usage_cache["v"] and now - usage_cache["t"] < 120:
            return JSONResponse(usage_cache["v"], headers=cors)
        month = time.strftime("%Y-%m", time.gmtime())
        out = {"limit": CREDITS, "per_hour": GPU_PER_HOUR, "month": month}
        try:
            out.update(source="modal", used=round(await asyncio.to_thread(billing_used), 2))
        except Exception as e:
            secs = await state.get.aio("gpu_secs:" + month, 0) or 0
            out.update(source="estimate", used=round(secs * GPU_PER_HOUR / 3600, 2), error=str(e)[:200])
        out["left"] = round(max(0.0, CREDITS - out["used"]), 2)
        out["hours_left"] = round(out["left"] / GPU_PER_HOUR, 1)
        usage_cache.update(t=now, v=out)
        return JSONResponse(out, headers=cors)

    @api.get("/h3modal")
    async def page():
        return HTMLResponse(PAGE)

    @api.get("/h3modal/status")
    async def status():
        i = await info()
        i.pop("url", None)
        return JSONResponse(i, headers=cors)

    @api.post("/h3modal/start")
    async def start(request: Request):
        b = await rp_body(request)
        topic = re.sub(r"[^A-Za-z0-9_-]", "", str(b.get("ntfy") or ""))[:64]
        i = await info()
        if i["status"] in ("starting", "ready"):
            return JSONResponse({"ok": True, "already": True}, headers=cors)
        await state.put.aio("status", "starting")
        await state.put.aio("since", time.time())
        await state.put.aio("hb", time.time())
        await state.put.aio("error", None)
        await cancel_pending()
        fc = await gpu_server.spawn.aio(IDLE_MINUTES, topic)
        await state.put.aio("call_id", fc.object_id)
        return JSONResponse({"ok": True}, headers=cors)

    @api.post("/h3modal/stop")
    async def stop():
        await state.put.aio("stop", True)
        i = await info()
        if i["status"] != "ready":
            # still waiting for a GPU (or stuck): nothing alive can read the stop flag, so cancel the queued call itself
            await cancel_pending()
            await state.put.aio("status", "stopped")
            await state.put.aio("hb", 0)
            await state.put.aio("error", None)
        return JSONResponse({"ok": True}, headers=cors)

    @api.post("/h3modal/extend")
    async def extend():
        await state.put.aio("touch", time.time())
        return JSONResponse({"ok": True}, headers=cors)

    # RunPod one-tap start for H3 Studio β. The phone sends its own RunPod API key with each request
    # (browsers cannot call the RunPod API directly because of CORS). The key is never stored or logged here.
    RP = "https://rest.runpod.io/v1"
    RP_GPUS = ("NVIDIA RTX A6000", "NVIDIA L40S", "NVIDIA RTX 6000 Ada Generation", "NVIDIA A40")

    async def rp_body(request):
        try:
            b = json.loads((await request.body()) or b"{}")
        except Exception:
            b = {}
        return b if isinstance(b, dict) else {}

    async def rp_call(method, path, key, body=None):
        try:
            r = await client.request(method, RP + path, json=body, timeout=60,
                                     headers={"Authorization": "Bearer " + key})
        except Exception as exc:  # e.g. the REST host stopped resolving (2026-11-19)
            return 599, {"error": "REST unreachable: " + str(exc)[:200]}
        try:
            data = r.json()
        except Exception:
            data = {"error": r.text[:300]}
        return r.status_code, data

    async def rp_gql(key, query):
        try:
            r = await client.post("https://api.runpod.io/graphql", timeout=60,
                                  headers={"Authorization": "Bearer " + key}, json={"query": query})
            data = r.json()
        except Exception as exc:
            return 599, {"error": "GraphQL unreachable: " + str(exc)[:200]}
        if isinstance(data, dict) and data.get("errors"):
            return r.status_code if r.status_code >= 300 else 400, {"error": str(data["errors"])[:300]}
        return r.status_code, data

    def rp_err(data):
        if isinstance(data, dict):
            return str(data.get("error") or data.get("message") or data)[:400]
        return str(data)[:400]

    @api.post("/h3modal/runpod/create")
    async def rp_create(request: Request):
        b = await rp_body(request)
        key, gpu, image = str(b.get("key") or ""), str(b.get("gpu") or ""), str(b.get("image") or "")
        if not key:
            return JSONResponse({"ok": False, "error": "API key missing"}, headers=cors)
        if gpu not in RP_GPUS:
            return JSONResponse({"ok": False, "error": "GPU not allowed: " + gpu}, headers=cors)
        if not image.startswith("ghcr.io/shuichisaitofd/runpod-h3-mobile:"):
            return JSONResponse({"ok": False, "error": "image not allowed"}, headers=cors)
        import asyncio
        res = await asyncio.to_thread(rp_deploy, key, gpu, image, str(b.get("name") or "h3-quick"))
        return JSONResponse(res, headers=cors)

    # Server-side watch: the phone can close the page. A tiny CPU job tries every 10 s for 5 minutes.
    @api.post("/h3modal/runpod/watch")
    async def rp_watch_start(request: Request):
        import uuid
        b = await rp_body(request)
        key, image = str(b.get("key") or ""), str(b.get("image") or "")
        gpus = [g for g in (b.get("gpus") or []) if g in RP_GPUS][:4]
        if not key:
            return JSONResponse({"ok": False, "error": "API key missing"}, headers=cors)
        if not gpus:
            return JSONResponse({"ok": False, "error": "GPU not allowed"}, headers=cors)
        if not image.startswith("ghcr.io/shuichisaitofd/runpod-h3-mobile:"):
            return JSONResponse({"ok": False, "error": "image not allowed"}, headers=cors)
        topic = re.sub(r"[^A-Za-z0-9_-]", "", str(b.get("ntfy") or ""))[:64]
        wid = uuid.uuid4().hex
        await state.put.aio("rpwatch:" + wid, {"status": "watching", "started": time.time(), "tries": 0,
                                               "gpus": gpus})
        await rp_watch.spawn.aio(wid, key, gpus, image, topic)
        return JSONResponse({"ok": True, "watch": wid}, headers=cors)

    # "テスト通知" button in b3. ntfy.sh refuses publishes from web pages (403 "blocked" with a browser Origin),
    # so the page asks this server to send it.
    @api.post("/h3modal/runpod/ntfy-test")
    async def rp_ntfy_test(request: Request):
        b = await rp_body(request)
        topic = re.sub(r"[^A-Za-z0-9_-]", "", str(b.get("ntfy") or ""))[:64]
        if not topic:
            return JSONResponse({"ok": False, "error": "通知先がありません"}, headers=cors)
        import asyncio
        sent = await asyncio.to_thread(_ntfy, topic, "テスト通知です。これが届けば、確保と準備完了の通知も届きます。", "H3 テスト")
        return JSONResponse({"ok": bool(sent), "error": None if sent else "ntfy に送れませんでした"}, headers=cors)

    @api.post("/h3modal/runpod/watch-status")
    async def rp_watch_status(request: Request):
        b = await rp_body(request)
        wid = re.sub(r"[^0-9a-f]", "", str(b.get("watch") or ""))[:32]
        st = await state.get.aio("rpwatch:" + wid, None) if wid else None
        if not st:
            return JSONResponse({"ok": False, "error": "unknown watch"}, headers=cors)
        return JSONResponse({"ok": True, **st}, headers=cors)

    @api.post("/h3modal/runpod/watch-stop")
    async def rp_watch_stop(request: Request):
        b = await rp_body(request)
        wid = re.sub(r"[^0-9a-f]", "", str(b.get("watch") or ""))[:32]
        if wid:
            await state.put.aio("rpwatch-stop:" + wid, True)
        return JSONResponse({"ok": True}, headers=cors)

    @api.post("/h3modal/runpod/pods")
    async def rp_pods(request: Request):
        b = await rp_body(request)
        key = str(b.get("key") or "")
        if not key:
            return JSONResponse({"ok": False, "error": "API key missing"}, headers=cors)
        code, data = await rp_call("GET", "/pods", key)
        if code >= 300 or not isinstance(data, list):
            # Fallback: GraphQL (same API the create call uses).
            gcode, g = await rp_gql(key, "query { myself { pods { id name desiredStatus costPerHr imageName "
                                         "machine { gpuDisplayName } } } }")
            pl = (((g or {}).get("data") or {}).get("myself") or {}).get("pods") if isinstance(g, dict) else None
            if gcode >= 300 or not isinstance(pl, list):
                return JSONResponse({"ok": False, "error": "REST " + str(code) + ": " + rp_err(data)
                                     + " / GraphQL " + str(gcode) + ": " + rp_err(g), "code": gcode}, headers=cors)
            data = [{"id": p.get("id"), "name": p.get("name"), "desiredStatus": p.get("desiredStatus"),
                     "costPerHr": p.get("costPerHr"), "image": p.get("imageName"), "machine": p.get("machine")}
                    for p in pl if isinstance(p, dict)]
        def gpu_name(p):
            g, m = p.get("gpu"), p.get("machine")
            for src in (g if isinstance(g, dict) else {}, m if isinstance(m, dict) else {}):
                for k in ("displayName", "gpuDisplayName", "id", "gpuTypeId"):
                    if src.get(k):
                        return str(src[k]).replace("NVIDIA ", "").replace("GeForce ", "")
            return None
        pods = [{"id": p.get("id"), "name": p.get("name"), "desiredStatus": p.get("desiredStatus"),
                 "costPerHr": p.get("costPerHr"), "image": p.get("image"), "gpu": gpu_name(p)}
                for p in data if isinstance(p, dict)]
        return JSONResponse({"ok": True, "pods": pods}, headers=cors)

    @api.post("/h3modal/runpod/delete")
    async def rp_delete(request: Request):
        b = await rp_body(request)
        key, pid = str(b.get("key") or ""), str(b.get("id") or "")
        if not key or not pid.isalnum():
            return JSONResponse({"ok": False, "error": "API key or pod id missing"}, headers=cors)
        code, data = await rp_call("DELETE", "/pods/" + pid, key)
        if code < 300:
            return JSONResponse({"ok": True, "code": code, "via": "rest"}, headers=cors)
        rest_err = "REST " + str(code) + ": " + (rp_err(data) or "(no message)")
        # Fallback: the GraphQL call the runpod-a6000-watcher uses.
        try:
            r = await client.post("https://api.runpod.io/graphql", timeout=60,
                                  headers={"Authorization": "Bearer " + key},
                                  json={"query": "mutation { podTerminate(input: { podId: " + json.dumps(pid) + " }) }"})
            gcode = r.status_code
            try:
                g = r.json()
            except Exception:
                g = {"errors": [{"message": r.text[:200]}]}
        except Exception as e:
            gcode, g = 0, {"errors": [{"message": str(e)[:200]}]}
        errs = g.get("errors") if isinstance(g, dict) else None
        if gcode < 300 and not errs:
            return JSONResponse({"ok": True, "code": gcode, "via": "graphql", "rest": rest_err}, headers=cors)
        gmsg = str((errs[0] or {}).get("message") if errs else g)[:200]
        return JSONResponse({"ok": False, "code": code,
                             "error": rest_err + " / GraphQL " + str(gcode) + ": " + (gmsg or "(no message)")},
                            headers=cors)

    # ---- Vast.ai one-tap ------------------------------------------------------
    def reply(data):
        return JSONResponse(data, headers=cors)

    def clean_wid(b):
        return re.sub(r"[^0-9a-f]", "", str(b.get("watch") or ""))[:32]

    @api.post("/h3modal/vast/watch")
    async def vast_watch_start(request: Request):
        import uuid
        b = await rp_body(request)
        key, image = str(b.get("key") or ""), str(b.get("image") or "")
        if not key:
            return reply({"ok": False, "error": "API key missing"})
        if not image.startswith("ghcr.io/shuichisaitofd/runpod-h3-mobile:"):
            return reply({"ok": False, "error": "image not allowed"})
        try:
            idle_min = max(5, min(180, int(b.get("idle_min") or 30)))
        except (TypeError, ValueError):
            idle_min = 30
        topic = re.sub(r"[^A-Za-z0-9_-]", "", str(b.get("ntfy") or ""))[:64]
        wid = uuid.uuid4().hex
        hello = "https://" + request.url.netloc + "/h3modal/vast/hello"
        await state.put.aio("vast:" + wid, {"status": "searching", "started": time.time()})
        await vast_watch.spawn.aio(wid, key, image, hello, idle_min, topic)
        return reply({"ok": True, "watch": wid})

    @api.post("/h3modal/vast/hello")
    async def vast_hello(request: Request):
        b = await rp_body(request)
        wid, token, url = clean_wid(b), str(b.get("token") or ""), str(b.get("url") or "")
        want = await state.get.aio("vast-token:" + wid, None) if wid else None
        if not want or token != want:
            return reply({"ok": False})
        if b.get("diag"):
            print("vast diag:", wid[:8], str(b.get("diag"))[:1500])
            return reply({"ok": True})
        if not re.fullmatch(r"https://[a-z0-9-]+\.trycloudflare\.com", url):
            return reply({"ok": False})
        await state.put.aio("vast-url:" + wid, {"token": token, "url": url})
        return reply({"ok": True})

    @api.post("/h3modal/vast/watch-status")
    async def vast_watch_status(request: Request):
        wid = clean_wid(await rp_body(request))
        st = await state.get.aio("vast:" + wid, None) if wid else None
        if not st:
            return reply({"ok": False, "error": "unknown watch"})
        return reply({"ok": True, **st})

    @api.post("/h3modal/vast/watch-stop")
    async def vast_watch_stop(request: Request):
        wid = clean_wid(await rp_body(request))
        if wid:
            await state.put.aio("vast-stop:" + wid, True)
        return reply({"ok": True})

    @api.post("/h3modal/vast/pods")
    async def vast_pods(request: Request):
        import asyncio
        b = await rp_body(request)
        key = str(b.get("key") or "")
        if not key:
            return reply({"ok": False, "error": "API key missing"})
        rows, error = await asyncio.to_thread(vast_instances, key)
        if error:
            return reply({"ok": False, "error": error})
        pods = []
        for i in rows:
            pods.append({"id": i.get("id"), "name": i.get("label") or str(i.get("id")),
                         "status": i.get("actual_status") or "準備中", "costPerHr": i.get("dph_total"),
                         "gpu": i.get("gpu_name"), "startDate": i.get("start_date"),
                         "url": await state.get.aio("vasturl:" + str(i.get("id")), None)})
        # prepaid credit left. The user record also holds the API key, so only the number is passed on.
        code, me = await asyncio.to_thread(vast_call, "GET", "/users/current/", key)
        balance = me.get("credit") if code < 300 and isinstance(me, dict) else None
        return reply({"ok": True, "pods": pods, "balance": balance})

    @api.post("/h3modal/vast/delete")
    async def vast_delete(request: Request):
        import asyncio
        b = await rp_body(request)
        key, iid = str(b.get("key") or ""), str(b.get("id") or "")
        if not key or not iid.isdigit():
            return reply({"ok": False, "error": "API key or id missing"})
        ok = await asyncio.to_thread(vast_destroy, key, iid)
        return reply({"ok": ok, "error": None if ok else "削除できませんでした。Vast の画面で削除してください。"})

    @api.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
    async def proxy(path: str, request: Request):
        if request.method == "OPTIONS":
            return Response(status_code=204, headers=cors)
        i = await info()
        url = i.get("url")
        if i["status"] != "ready" or not url:
            msg = {"stopped": "GPUは停止中です。/h3modal から起動してください。", "starting": "GPUを起動中です。少し待ってください。"}
            return JSONResponse({"error": msg.get(i["status"], "GPUが使えません。"), "status": i["status"]},
                                status_code=503, headers=cors)
        if path.startswith(touch_paths):
            await state.put.aio("touch", time.time())
        target = url.rstrip("/") + "/" + path + (("?" + request.url.query) if request.url.query else "")
        if request.method in ("GET", "HEAD") and path.startswith(direct_paths):
            # videos and zips: let the phone fetch them straight from the GPU (no second hop through this small proxy)
            return RedirectResponse(target, status_code=307, headers=cors)
        headers = {k: v for k, v in request.headers.items()
                   if k.lower() not in ("host", "content-length", "connection", "accept-encoding")}
        body = await request.body()
        req = client.build_request(request.method, target, headers=headers, content=body)
        r = await client.send(req, stream=True)
        resp = StreamingResponse(r.aiter_raw(), status_code=r.status_code, background=BackgroundTask(r.aclose))
        # pass the headers through as raw bytes: ComfyUI's /view sends the (Japanese) file name in Content-Disposition,
        # which cannot be re-encoded as latin-1 text
        resp.raw_headers = [(k, v) for k, v in r.headers.raw if k.lower() not in (b"transfer-encoding", b"connection")]
        return resp

    return api
