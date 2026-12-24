from pathlib import Path
import asyncio
import hashlib
import os
import secrets

import aiohttp
from aiohttp import web
import folder_paths
from server import PromptServer


WEB_DIR = Path(__file__).resolve().parent / "web"
_LORA_PATHS = [Path(path) for path in folder_paths.get_folder_paths("loras")]
LORA_DIR = _LORA_PATHS[0] if _LORA_PATHS else Path(folder_paths.models_dir) / "loras"
LORA_DIR.mkdir(parents=True, exist_ok=True)
routes = PromptServer.instance.routes

GITHUB_RELEASE_API = (
    "https://api.github.com/repos/shuichisaitofd/h3-lora-assets/"
    "releases/tags/h3-loras-v1"
)
MANAGED_LORA_SPECS = {
    "BJ_v3.safetensors": "fbb93a67b429c79145c95598e9ac38388ad49d6df1c09c96cf989cce99277d53",
    "deepthroat_v02.safetensors": "1fd239662f6290255b0bb3a220764fb53aab2859378f7fd3024030c1e1991cb2",
    "Finger_BEAN_v1.safetensors": "914e3ecb0b515ad1a40c0185a8d23a34f87a1ced370db8bfb0ed3b5845dbf0a2",
    "HMCumshot_V2.safetensors": "d2fa3bc9a5303db16099179d1e1f3897caadb93e7168f3402f440a18746ee788",
    "Motion_FL2VA_v2.safetensors": "f6a6897162b921d2b74abe1fdebcd80c8189147e70e0e0738200756c250336c3",
    "Mystic_FL2VA_v4.safetensors": "fc3e856d14c6c19557c888f48662d591e4794e281233ec0d987be5003068afba",
    "Nipple_v2.safetensors": "7c30c92178e01e33cfbc4684a7b3fb1b71368293443b2941a5b889db3fbd3b18",
    "Orgasm_Masturbate_v1.4.safetensors": "3216dedb116e8da8f343bde4551001dd39b2e84d2392af9766d6380ea24007c7",
    "Panties_v1.safetensors": "f2bf0b4fc7d0ab6f3f91300b0a810dcd76e61f6e8fe39f7dbbd480245987447f",
    "Passionate_Kiss.safetensors": "71b3435525ef8907d35f12cfb9cb81ee9931761ecb27039fc6919b55dd8cda75",
    "Penis_HM_v2.safetensors": "017dd1adddc1be3ec0605dd2e7de97138eb2c6c6ba24be402cf47f103ac1f1b3",
    "Pussy_HM_v1.safetensors": "373c3cad3bf27047fdd754fe111443d97e70e3108a8829f2ec63c48832466eb3",
    "Squirt_HM_v2.safetensors.safetensors": "f0e4bfbe5baebe972880d2250a227e2f475aa8c18d6d01ed897288d9741659d2",
    "MM-H3.-.Fingering.v4.safetensors": "02b1fe9e5df8588cce1424c7bffb8a3fbb2c89e719a9af7fbbfd939b3d6caf87",
    "Deepthroat_Ultimate_v1.safetensors": "c94e43ba18cb1e7d6dc5b376821bf593a997f60b09b662a2c5fc5b6a4bfb6105",
    "Finger_Insert_3323149.safetensors": "2f69376ce473d8a9a9ba4e3b306fabfc65c8d9252decff06f413d73741533540",
    "JerkOff_H3.safetensors": "d9145b17a8eca7fe252cb1c2a51e64745484df819db9bce0f90699263800e8aa",
    "M3_Unlocked_v2.safetensors": "8138e5ec1c6cc79706f1129311e90dcd04cc0ef708336c494161b09057f34c07",
    "breastplayjiggle_h3_v2.safetensors": "18832302cd509749b5c6925f5593c2265bf3d9ee1e4f2a8599b576b835aa61c3",
    "minimax-timefreeze_000003020.safetensors": "838bd5aa8428047ff5055a6ee82991ec92b2e2bc3575ea20d7cbb4f415606ae3",
    "MysticXXX_MMH3-V5.safetensors": "4168917daeb6e570a004bc6994f73d091b9f3e887f7e946bd00c0f2f7573e5f3",
    "h3-nipplesuck-step00007000-k3nk.safetensors": "a8561078f72c9ffdee3fd2b758374a2cc9e4f210a648cf71ed04acc6dfe11cf4",
    "minimax-jav-voice-v2.safetensors": "b0c7379b141ba8e6eb92df5b220cf5ecb106c916e9490221478fcd7ce47ef51b",
    "MM-H3.-.Dildo.Masturbation.v2.safetensors": "9b70278c42cebfb741148fd43c1131e898aa5d196318c3e9e79c8ea507aa2669",
    "HMPussyV2.safetensors": "7b9559077d8ac623d52b64b438d8ad60cb85b31b6fecf011aab238b70962a2ed",
    "Rough.Sex.safetensors": "7c212b6f904db4f3841f74b08a1be334cbf9c68512d74c51138496ac15b095fd",
    "H3_speed_slider_1.1.safetensors": "593b074e8eb17bf9f858c3586fc12f53038dbfdd9634e146fe34a17e2661ca40",
    "HMNSFW-Extreme-Realism.safetensors": "55aa39239ea4b408dee601cb0fa49157ec13fe2a54eccbb2fb725b124e43c1b5",
    "HMNSFW_V4_minimax-h3.safetensors": "30c1195b6a7206a62da0cdd64e3ac683f58c99b6e3cff6bec0573b01dc03d9f8",
    "h3-cunnilingus-step16000-k3nk-r16-k3nk.safetensors": "e9882c54a15fdc62ffe72af763527aee457758894c88cac6ed3ffd700402ffe7",
    "cxy_kiss_v03_000002000.safetensors": "0cea499704d8532bceda8d80ff6afd99923beedad1ef648efcb09e37326ed868",
    "analMinimax_v1.safetensors": "b644eac3bc5b1ae49214d0fb8b45a471af8d22f0a41adddc13cb4277aced40d0",
    "H3_VBVR_Pro-V2.safetensors": "cb3e9f2e395f63e0325213c0b802f26e6d4b6b1caf3f714a969b9aa56242bccb",
    "Cinema-MH3-V02_000010000.safetensors": "cf7d8e1aeec12c757e0b557591fe493b2f50590a1e0e7b017e29e7268a39496b",
    "PornMaster_MMH3_Fast_motion_slider_V1_000000060.safetensors": "bcc0f764971a4c790d156d303547e3827b44eb8f6c74bc55062d051f827319a4",
    "h3_base_dildo_v1.0_9250.safetensors": "7225366303616fb9cd432c3e3d2fcca7878cc4768c6fb1f6d0131e2f47939051",
    "MM-H3.2520-.2520Dildo.2520Ride.safetensors": "99e00ccfe03e0e1da34def7509c88a998d68b1bec033e3d80dc24457b98eee8a",
    "Eros_AnimeNSFW.safetensors": "6c350388b28792ad90b7c9467a073bd23485093ebe37591747c99e7ff3095b17",
    "Eros_AssJiggle.safetensors": "6335eaba65449038c4cb68c1e4968f5386c94a1e316abe613bb9a073fe87c447",
    "Eros_CumMerge.safetensors": "6ea6a4386581b0e162962f45e7484b2916ff65f749ca092bac4dc2e959551922",
    "Eros_FinalCut.safetensors": "5b67f40589bae364373638130de0d91dd4659ec42e3db46126b0bab7cf98267e",
    "Eros_MotionBooster_V2.safetensors": "838b736c8273f277301beed517534fb4fd274ab6b1c3563825904dff1bd61d38",
    "Eros_PLoRA.safetensors": "9917c25de4ec178260272c33569eac51b60220f47b876a903685dfb559d306a4",
    "Eros_SilverAnel_Warmup.safetensors": "667c2807c3a3628917f1a4013a27dbf086c5bbd8b9d925e6a830f5117b899391",
    "Eros_SlopBounce.safetensors": "97b83c7aea9e3cd644ce82e8a3dc1b99c743a66649f73222eccf0ba09f07f62f",
    "minmax-timefreeze_8448.safetensors": "0adbae8c98e757db6072947023d2251e6d8079a1a11cfff0c760c3cd92b21996",
}

MANAGED_LORA_SPECS['NSFWunlocked3_e995_r12.safetensors'] = '18c15cf680f4ffce20d505627a95c0fcfbedf3bb2b74e5091362be160fb6cef7'
MANAGED_LORA_SPECS['VBVR_e995_r48.safetensors'] = 'ebb19f8832984c885c58de2488bed228b14545da273c9f22a562f01fd5fb2721'
MANAGED_LORA_SPECS['breastplay_e995_r8.safetensors'] = 'f94ff73bff541d5674dbf653d5c3c6d4d104075a059696453c9a8626b168d5c8'
MANAGED_LORA_SPECS['female_masturbation_e995_r8.safetensors'] = 'f7e846033aec8007b6e402d8419ace2ceda92249dec86439f456f44ba3dded56'
MANAGED_LORA_SPECS['lactation-minimax_h3-v1.e02850_rank6.safetensors'] = 'a67ba4258e652c0c72b600e578be7b2042bd36b87760e18709f8c3e68f60f4b4'
MANAGED_LORA_SPECS['missionary_e995_r8.safetensors'] = 'c1af81ded7fca58893b61c0155ffe1bd8b07233b3059b40626a77787bb071f7f'
MANAGED_LORA_SPECS['skinny-fat_slider_e995_r10.safetensors'] = '8aec4fc052a460380f3434139a269cd3a0f46b86a2dbb0a8e2bd04be63bb78e7'
MANAGED_LORA_SPECS['slop_twerk_e995_r8.safetensors'] = '200d9da3306c8853ce49d5703c6f70b71f2c7c8fdecb8afe9bfbde7557353dbd'
MANAGED_LORA_SPECS['smooth_slowmotion_e995_r8.safetensors'] = 'bf05d2659fcc16d8c2a9809711838784fd9800dcd636de9af8647772a47d45c5'
MANAGED_LORA_SPECS['synth_pussy_e995_r8.safetensors'] = 'd0bead16f10ca3f421da0d6c6819320a8e8d90524543237e492bb3fd9b12cd56'
MANAGED_LORA_SPECS['throatfuck_e995_r11.safetensors'] = '203bf7994aeaa31c68ff738d8346c89a1202d81ac5a6736b5a14a68d5bcc91f7'
MANAGED_LORA_SPECS['titfuck101_e995_r8.safetensors'] = 'b5ba8c2948e7938cd353bf62e38682d90928744d822a7d4b77d5516051e01d6e'
MANAGED_LORA_SPECS['tongue_kiss_merge_e995_r8.safetensors'] = 'ffb1f72791861522b8f361d21c3a6ba9dff27d6f792478abed8a1033de7676db'
MANAGED_LORA_SPECS['tear_off_clothes_e995_r8.safetensors'] = 'c48fa7b2decd7acd04e3744425a18759d05f038fe145e30b898cb469a1622fe6'
MANAGED_LORA_SPECS['breast_size_sliderv2_e995_r4.safetensors'] = 'a6f06f9e592e46e7fa598205147b1c96e1e7be713dd2cbcb1747f0d5ff68f16a'
MANAGED_LORA_SPECS['minimax_h3_DMAD_4step_full_lora_avg_rank_39_bf16.safetensors'] = 'ddfdd94f4c9a0f32bf3649bb8e98ca20db572e4db6bcd9cca546a5b33ea32d11'
MANAGED_LORA_SPECS['minimax_h3_pdmd_4step_lora_avg_rank_57_bf16.safetensors'] = 'b5c62eb228a4f604890566ad698713703ed221302e0df1c067725c39f11efc37'

# Extra managed files fetched directly from Hugging Face (commit-pinned URL, SHA-pinned above).
MANAGED_HF_SOURCES = {
    'minimax_h3_DMAD_4step_full_lora_avg_rank_39_bf16.safetensors': ('https://huggingface.co/Kijai/MiniMax-H3-experimental/resolve/43680538b2fc75274b1852b41b1e9cc7956b5dfb/loras/minimax_h3_DMAD_4step_full_lora_avg_rank_39_bf16.safetensors', 366647000),
    'minimax_h3_pdmd_4step_lora_avg_rank_57_bf16.safetensors': ('https://huggingface.co/Kijai/MiniMax-H3-experimental/resolve/43680538b2fc75274b1852b41b1e9cc7956b5dfb/loras/minimax_h3_pdmd_4step_lora_avg_rank_57_bf16.safetensors', 558735392),
    'NSFWunlocked3_e995_r12.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/NSFWunlocked3_e995_r12.safetensors', 50808792),
    'VBVR_e995_r48.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/VBVR_e995_r48.safetensors', 268404464),
    'breastplay_e995_r8.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/breastplay_e995_r8.safetensors', 34450696),
    'female_masturbation_e995_r8.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/female_masturbation_e995_r8.safetensors', 40941936),
    'lactation-minimax_h3-v1.e02850_rank6.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/lactation-minimax_h3-v1.e02850_rank6.safetensors', 23153728),
    'missionary_e995_r8.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/missionary_e995_r8.safetensors', 39869176),
    'skinny-fat_slider_e995_r10.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/skinny-fat_slider_e995_r10.safetensors', 53061936),
    'slop_twerk_e995_r8.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/slop_twerk_e995_r8.safetensors', 37956384),
    'smooth_slowmotion_e995_r8.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/smooth_slowmotion_e995_r8.safetensors', 40940208),
    'synth_pussy_e995_r8.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/synth_pussy_e995_r8.safetensors', 36238448),
    'throatfuck_e995_r11.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/throatfuck_e995_r11.safetensors', 61551656),
    'titfuck101_e995_r8.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/titfuck101_e995_r8.safetensors', 39013720),
    'tongue_kiss_merge_e995_r8.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/f45ce1f73412e09275279d38504b517e3f6ff029/tongue_kiss_merge_e995_r8.safetensors', 44764616),
    'tear_off_clothes_e995_r8.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/4c52a4f3f6929b112b697101d1b994e3620c9307/tear_off_clothes_e995_r8.safetensors', 40008624),
    'breast_size_sliderv2_e995_r4.safetensors': ('https://huggingface.co/TenStrip/MMH3_Sulphur3Eros_Loras-MLP-energy-patches/resolve/4c52a4f3f6929b112b697101d1b994e3620c9307/breast_size_sliderv2_e995_r4.safetensors', 20597600),
}

# Files downloaded automatically at every start. Everything else is on-demand (button).
MANAGED_AUTO = {
    'minimax_h3_DMAD_4step_full_lora_avg_rank_39_bf16.safetensors',
    'minimax_h3_pdmd_4step_lora_avg_rank_57_bf16.safetensors',
    'VBVR_e995_r48.safetensors',
    'NSFWunlocked3_e995_r12.safetensors',
    'breastplay_e995_r8.safetensors',
    'female_masturbation_e995_r8.safetensors',
    'lactation-minimax_h3-v1.e02850_rank6.safetensors',
    'missionary_e995_r8.safetensors',
    'skinny-fat_slider_e995_r10.safetensors',
    'slop_twerk_e995_r8.safetensors',
    'smooth_slowmotion_e995_r8.safetensors',
    'synth_pussy_e995_r8.safetensors',
    'throatfuck_e995_r11.safetensors',
    'titfuck101_e995_r8.safetensors',
    'tongue_kiss_merge_e995_r8.safetensors',
    'tear_off_clothes_e995_r8.safetensors',
    'breast_size_sliderv2_e995_r4.safetensors',
    'Eros_AnimeNSFW.safetensors',
    'Eros_AssJiggle.safetensors',
    'Eros_CumMerge.safetensors',
    'Eros_FinalCut.safetensors',
    'Eros_MotionBooster_V2.safetensors',
    'Eros_PLoRA.safetensors',
    'Eros_SilverAnel_Warmup.safetensors',
    'Eros_SlopBounce.safetensors',
    'MM-H3.2520-.2520Dildo.2520Ride.safetensors',
    'PornMaster_MMH3_Fast_motion_slider_V1_000000060.safetensors',
    'HMNSFW_V4_minimax-h3.safetensors',
    'minimax-jav-voice-v2.safetensors',
    'h3-nipplesuck-step00007000-k3nk.safetensors',
    'Finger_Insert_3323149.safetensors',
    'MM-H3.-.Fingering.v4.safetensors',
    'Panties_v1.safetensors',
    'Orgasm_Masturbate_v1.4.safetensors',
    'Nipple_v2.safetensors',
    'BJ_v3.safetensors',
    'Squirt_HM_v2.safetensors.safetensors',
}

# User-supplied LoRAs remain file-upload only; there is no user URL/Civitai
# path. Separately, the fixed server-owned manifest above may fetch only the
# named, SHA-pinned assets from the public GitHub Release.
_UPLOAD_LOCKS = {}
_ACTIVE_UPLOADS = set()

_TEMP_SUFFIX = ".upload.part"
_GITHUB_TEMP_SUFFIX = ".github.part"
_MANAGED_DOWNLOAD_TASK = None
_MANAGED_DOWNLOAD_STATE = {
    filename: {
        "filename": filename,
        "status": (
            ("pending" if filename in MANAGED_AUTO else "installed")
            if (LORA_DIR / filename).is_file()
            else ("missing" if filename in MANAGED_AUTO else "ondemand")
        ),
        "downloaded": 0,
        "total": None,
        "error": None,
    }
    for filename in MANAGED_LORA_SPECS
}


def _safe_filename(value: str) -> str:
    name = (value or "").strip()
    if not name or Path(name).name != name or "/" in name or "\\" in name:
        raise web.HTTPBadRequest(text="invalid filename")
    if not name.lower().endswith(".safetensors"):
        raise web.HTTPBadRequest(text="filename must end with .safetensors")
    if len(name) > 240:
        raise web.HTTPBadRequest(text="filename too long")
    return name


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_sha(value: str) -> str:
    value = (value or "").strip().lower()
    if not value:
        return ""
    if len(value) != 64 or any(char not in "0123456789abcdef" for char in value):
        raise web.HTTPBadRequest(text="sha256 must be 64 hex chars")
    return value


def _is_temp_name(name: str) -> bool:
    return name.endswith(_TEMP_SUFFIX) or name.endswith(_GITHUB_TEMP_SUFFIX)


def _is_upload_temp_name(name: str) -> bool:
    return name.endswith(_TEMP_SUFFIX)


def _sweep_temp_files():
    if not LORA_DIR.is_dir():
        return
    for path in LORA_DIR.iterdir():
        if path.is_file() and _is_upload_temp_name(path.name):
            try:
                path.unlink()
            except OSError:
                pass


_sweep_temp_files()


def _lock_for(filename: str) -> asyncio.Lock:
    lock = _UPLOAD_LOCKS.get(filename)
    if lock is None:
        lock = asyncio.Lock()
        _UPLOAD_LOCKS[filename] = lock
    return lock


def _files_payload():
    items = []
    seen = set()
    if LORA_DIR.is_dir():
        for path in sorted(LORA_DIR.glob("*.safetensors")):
            if not path.is_file() or _is_temp_name(path.name):
                continue
            size = path.stat().st_size
            seen.add(path.name)
            items.append(
                {
                    "filename": path.name,
                    "status": "installed" if size > 0 else "incomplete",
                    "size": size,
                    "uploading": path.name in _ACTIVE_UPLOADS,
                }
            )
    for name in sorted(_ACTIVE_UPLOADS):
        if name not in seen:
            items.append(
                {"filename": name, "status": "uploading", "size": 0, "uploading": True}
            )
    return sorted(items, key=lambda item: item["filename"].lower())


def _managed_state_payload():
    return [dict(_MANAGED_DOWNLOAD_STATE[name]) for name in MANAGED_LORA_SPECS]


def _github_headers(accept: str) -> dict:
    return {
        "Accept": accept,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "h3-mobile-runpod",
    }


async def _verify_managed_file(filename: str, path: Path) -> None:
    expected = MANAGED_LORA_SPECS[filename]
    actual = await asyncio.to_thread(_sha256, path)
    if actual.lower() != expected:
        raise RuntimeError(
            f"SHA256 mismatch for {filename}: expected {expected}, got {actual}"
        )


async def _download_managed_lora(session, filename: str, asset: dict) -> None:
    state = _MANAGED_DOWNLOAD_STATE[filename]
    dest = LORA_DIR / filename
    part = LORA_DIR / f"{filename}{_GITHUB_TEMP_SUFFIX}"
    expected_sha = MANAGED_LORA_SPECS[filename]
    try:
        if dest.is_file() and dest.stat().st_size > 0:
            state.update(
                status="verifying",
                downloaded=dest.stat().st_size,
                total=dest.stat().st_size,
                error=None,
            )
            await _verify_managed_file(filename, dest)
            state["status"] = "installed"
            return

        published_digest = str(asset.get("digest") or "")
        if published_digest and published_digest.lower() != f"sha256:{expected_sha}":
            raise RuntimeError(
                f"GitHub digest mismatch for {filename}: {published_digest}"
            )

        existing = part.stat().st_size if part.is_file() else 0
        headers = _github_headers("application/octet-stream")
        if existing:
            headers["Range"] = f"bytes={existing}-"
        state.update(
            status="downloading",
            downloaded=existing,
            total=asset.get("size"),
            error=None,
        )
        async with session.get(
            asset["url"], headers=headers, allow_redirects=True
        ) as response:
            if response.status == 416 and existing:
                pass
            elif response.status not in (200, 206):
                raise RuntimeError(f"GitHub asset HTTP {response.status}")
            else:
                if existing and response.status == 200:
                    existing = 0
                    state["downloaded"] = 0
                mode = "ab" if existing and response.status == 206 else "wb"
                with part.open(mode) as handle:
                    async for chunk in response.content.iter_chunked(8 * 1024 * 1024):
                        handle.write(chunk)
                        state["downloaded"] += len(chunk)

        if not part.is_file() or part.stat().st_size <= 0:
            raise RuntimeError(f"GitHub returned an empty asset for {filename}")
        state["status"] = "verifying"
        await _verify_managed_file(filename, part)
        os.replace(part, dest)
        size = dest.stat().st_size
        state.update(status="installed", downloaded=size, total=size, error=None)
    except asyncio.CancelledError:
        state["status"] = "paused"
        raise
    except Exception as exc:
        state.update(status="error", error=str(exc))


_H3_STARTUP_MODELS_SCHEDULED = asyncio.Event()


async def _wait_for_startup_models():
    """Give the required models the bandwidth before automatic optional LoRAs.

    The startup callback sets the barrier after scheduling the default model.
    Shielding prevents a cancelled LoRA task from cancelling model downloads.
    Explicit on-demand LoRA requests bypass this wait.
    """
    await _H3_STARTUP_MODELS_SCHEDULED.wait()
    core = list(getattr(_pkg, "_download_tasks", {}).values())
    core.extend(_EROS_TASKS.values())
    pending = [task for task in core if not task.done()]
    if pending:
        print("[H3 downloads] Automatic LoRAs queued behind required startup models")
        await asyncio.gather(*(asyncio.shield(task) for task in pending), return_exceptions=True)
    print("[H3 downloads] Required startup downloads settled; starting automatic LoRAs")


async def _sync_managed_loras(names=None, on_demand=False) -> None:
    global _MANAGED_DOWNLOAD_TASK
    targets = list(names) if names else [n for n in MANAGED_LORA_SPECS if n in MANAGED_AUTO]
    timeout = aiohttp.ClientTimeout(total=None, connect=60, sock_read=180)
    try:
        if not on_demand:
            await _wait_for_startup_models()
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(
                GITHUB_RELEASE_API,
                headers=_github_headers("application/vnd.github+json"),
            ) as response:
                if response.status != 200:
                    raise RuntimeError(f"GitHub Release API HTTP {response.status}")
                release = await response.json()
            assets = {
                asset.get("name"): asset for asset in release.get("assets", [])
            }
            for name in targets:
                if name in MANAGED_HF_SOURCES:
                    url, size = MANAGED_HF_SOURCES[name]
                    assets[name] = {"url": url, "size": size}
            missing = [name for name in targets if name not in assets]
            if missing:
                print("[H3] GitHub Release assets missing: " + ", ".join(missing))
                for name in missing:
                    _MANAGED_DOWNLOAD_STATE[name].update(
                        status="error",
                        error="GitHub Release にファイルがありません",
                    )
            present = [name for name in targets if name in assets]
            semaphore = asyncio.Semaphore(2)

            async def download(filename):
                async with semaphore:
                    await _download_managed_lora(session, filename, assets[filename])

            await asyncio.gather(*(download(name) for name in present))
        folder_paths.get_filename_list("loras")
        installed = sum(
            state["status"] == "installed"
            for state in _MANAGED_DOWNLOAD_STATE.values()
        )
        print(
            "[H3] Managed LoRA auto-download complete: "
            f"{installed}/{len(MANAGED_LORA_SPECS)} installed"
        )
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        message = str(exc)
        for name in targets:
            state = _MANAGED_DOWNLOAD_STATE[name]
            if state["status"] not in {"installed", "downloading", "verifying"}:
                state.update(status="error", error=message)
        print(f"[H3] Managed LoRA auto-download error: {message}")
    finally:
        if not on_demand:
            _MANAGED_DOWNLOAD_TASK = None


_ONDEMAND_TASKS = {}


def _schedule_managed_on_demand(names) -> list:
    started = []
    for name in names:
        if name not in MANAGED_LORA_SPECS:
            continue
        task = _ONDEMAND_TASKS.get(name)
        if task and not task.done():
            continue
        if (LORA_DIR / name).is_file():
            continue
        _MANAGED_DOWNLOAD_STATE[name].update(status="queued", error=None)
        _ONDEMAND_TASKS[name] = asyncio.create_task(
            _sync_managed_loras([name], on_demand=True)
        )
        started.append(name)
    return started


def _schedule_managed_lora_sync() -> bool:
    global _MANAGED_DOWNLOAD_TASK
    if _MANAGED_DOWNLOAD_TASK and not _MANAGED_DOWNLOAD_TASK.done():
        return False
    for name, state in _MANAGED_DOWNLOAD_STATE.items():
        if name in MANAGED_AUTO and state["status"] != "installed":
            state.update(status="queued", error=None)
    _MANAGED_DOWNLOAD_TASK = asyncio.create_task(_sync_managed_loras())
    return True


async def _auto_sync_managed_loras_on_startup(_app):
    _schedule_managed_lora_sync()


if _auto_sync_managed_loras_on_startup not in PromptServer.instance.app.on_startup:
    PromptServer.instance.app.on_startup.append(_auto_sync_managed_loras_on_startup)


@routes.get("/h3-mobile/lora-library.js")
async def h3_mobile_lora_library_js(request):
    return web.FileResponse(WEB_DIR / "lora-library.js")


@routes.get("/h3-mobile/api/loras/files")
async def h3_mobile_lora_files(request):
    return web.json_response(
        {"files": _files_payload(), "managed": _managed_state_payload()}
    )


@routes.post("/h3-mobile/api/loras/managed/prepare")
async def h3_mobile_prepare_managed_loras(request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    names = body.get("filenames") if isinstance(body, dict) else None
    if names:
        started = _schedule_managed_on_demand([str(n) for n in names])
        return web.json_response({"ok": True, "started": bool(started), "files": started})
    return web.json_response(
        {"ok": True, "started": _schedule_managed_lora_sync()}
    )


@routes.post("/h3-mobile/api/loras/upload")
async def h3_mobile_lora_upload(request):
    filename = _safe_filename(request.query.get("filename"))
    expected_sha = _validate_sha(request.query.get("expected_sha256"))

    async with _lock_for(filename):
        dest = LORA_DIR / filename
        part = LORA_DIR / f"{filename}.{os.getpid()}.{secrets.token_hex(8)}{_TEMP_SUFFIX}"
        _ACTIVE_UPLOADS.add(filename)
        try:
            reader = await request.multipart()
            found = False
            with part.open("wb") as out:
                while True:
                    field = await reader.next()
                    if field is None:
                        break
                    if field.name != "file":
                        continue
                    found = True
                    while True:
                        chunk = await field.read_chunk(size=8 * 1024 * 1024)
                        if not chunk:
                            break
                        out.write(chunk)
                    break
            if not found:
                raise web.HTTPBadRequest(text="file field required")
            if not part.is_file() or part.stat().st_size <= 0:
                raise web.HTTPBadRequest(text="uploaded file is empty")
            actual_sha = await asyncio.to_thread(_sha256, part)
            if expected_sha and actual_sha.lower() != expected_sha:
                raise web.HTTPConflict(
                    text=f"uploaded file SHA256 mismatch: expected {expected_sha}, got {actual_sha}"
                )
            os.replace(part, dest)
            size = dest.stat().st_size
            return web.json_response(
                {"ok": True, "filename": filename, "size": size, "sha256": actual_sha}
            )
        finally:
            _ACTIVE_UPLOADS.discard(filename)
            try:
                if part.is_file():
                    part.unlink()
            except OSError:
                pass


@routes.post("/h3-mobile/api/loras/delete")
async def h3_mobile_lora_delete(request):
    try:
        body = await request.json()
    except Exception:
        raise web.HTTPBadRequest(text="invalid json")
    filename = _safe_filename(body.get("filename"))
    removed = False
    if LORA_DIR.is_dir():
        for path in list(LORA_DIR.iterdir()):
            if not path.is_file():
                continue
            is_target = path.name == filename or (
                path.name.startswith(filename + ".") and _is_temp_name(path.name)
            )
            if not is_target:
                continue
            try:
                path.unlink()
                removed = True
            except OSError as exc:
                raise web.HTTPInternalServerError(text=str(exc))
    return web.json_response({"ok": True, "removed": removed, "filename": filename})


# ---------------------------------------------------------------------------
# 10Eros-Max INT8 models (Veda test only). Each entry is one fixed, SHA-pinned
# file fetched from a public Hugging Face repo into the diffusion_models folder.
# ---------------------------------------------------------------------------
EROS_MODELS = {
    "beta7": {
        "label": "10Eros-Max beta7 raw INT8",
        "filename": "10Eros_Max_h3_raw_beta7_int8.safetensors",
        "url": "https://huggingface.co/TenStrip/10Eros-Max/resolve/main/10Eros_Max_h3_raw_beta7_int8.safetensors",
        "sha256": "9a1fc37d490e68bf578de2c395bfea4e4891f0bd0694409d6d79acc977b274a9",
        "size": 20970401624,
        "auto": False,
    },
    "b72s": {
        "label": "Singularity V2 × 10Eros beta7（BETA72・テスト）",
        "filename": "10Eros_Max_h3_8stepTURBO_beta7_SingularityV2_int8HQ.safetensors",
        "url": "https://huggingface.co/brocasong-ui/singularity-v2-beta7-int8-cache/resolve/main/10Eros_Max_h3_8stepTURBO_beta7_SingularityV2_int8HQ.safetensors",
        "sha256": "ef5496dd5e8334dc12b395420ff2cf4ff5a959c6a2bd2965282115fefa3a5915",
        "size": 22893150024,
        "auto": False,
    },
    "v10": {
        "label": "10Eros-Max v1.0 hybrid INT8 HQ（最新）",
        "filename": "10Eros_Max_8stepTurbo_v1.0_hybrid-int8_HQ.safetensors",
        "url": "https://huggingface.co/TenStrip/10Eros-Max/resolve/main/10Eros_Max_8stepTurbo_v1.0_hybrid-int8_HQ.safetensors",
        "sha256": "776194990379ecaf81f8c56925164894f78f3ab27d905c23d85c1164f20ec5bc",
        "size": 22893198448,
        "auto": False,
    },
    "v2": {
        "label": "10Eros-Max 旧版 FL2VA INT8",
        "filename": "10Eros_Max_H3_FL2VA-INT8-ConvRot.safetensors",
        "url": "https://huggingface.co/DmitryDB/MiniMax-H3-10Eros-Max-Quants/resolve/main/FL2VA/10Eros_Max_H3_FL2VA-INT8-ConvRot.safetensors",
        "sha256": "964a1e0ff49a393cf47bdb3c2bc39e57be02fc1b05fbbb2fddc3eae92dca322f",
        "size": 22484074696,
        "auto": False,
    },
    # A model may carry its own sampling settings ("recipe"). The page (b3/model-recipe.js) applies them to the
    # I2V workflow when this model is the one being used; models without a recipe keep the Turbo LoRA / 4-step flow.
    "triprism": {
        "label": "TriPrism TurboFusion INT8（8ステップ・Turbo内蔵）",
        "filename": "Sulphur3_10ErosMax_SingularityV2_TriPRISM_TurboFusion_realism_int8_convrot.safetensors",
        "url": "https://huggingface.co/OliviaRossi/Minimax-H3-Sulphur3-10Erosmax-SingularityV2-TriPrism-TurboFusion/resolve/main/Sulphur3_10ErosMax_SingularityV2_TriPRISM_TurboFusion_realism_int8_convrot.safetensors",
        "sha256": "75e7dbd540aaac8a14545fc01780da3c9940b89aed2c523f2f7786d36558540f",
        "size": 21057666992,
        "auto": True,
        "recipe": {
            "default": "8",
            "presets": [
                {"id": "8", "label": "8", "steps": 8},
                {"id": "6", "label": "6", "steps": 6},
                {"id": "4", "label": "4", "steps": 4},
                {"id": "4lora", "label": "4＋LoRA", "steps": 4, "loras": [
                    {"key": "dmad", "label": "DMAD", "filename": "minimax_h3_DMAD_4step_full_lora_avg_rank_39_bf16.safetensors", "strength": 0.7},
                    {"key": "pdmd", "label": "PDMD", "filename": "minimax_h3_pdmd_4step_lora_avg_rank_57_bf16.safetensors", "strength": 0.3},
                ]},
            ],
            "samplers": ["euler", "lcm"],
            "beta_schedule": {"alpha": 0.5, "beta": 0.7},  # = "beta57", which stock ComfyUI has no name for
            "shift_video": 12,
            "shift_audio": 3,
        },
    },
}
_DM_DIRS = [Path(path) for path in folder_paths.get_folder_paths("diffusion_models")]
_EROS_TASKS = {}


def _eros_installed_path(key):
    spec = EROS_MODELS[key]
    for folder in _DM_DIRS:
        candidate = folder / spec["filename"]
        if candidate.is_file() and candidate.stat().st_size == spec["size"]:
            return candidate
    return None


_EROS_STATE = {
    key: {
        "status": "installed" if _eros_installed_path(key) else "missing",
        "downloaded": spec["size"] if _eros_installed_path(key) else 0,
        "total": spec["size"],
        "error": None,
    }
    for key, spec in EROS_MODELS.items()
}


_EROS_PARALLEL = 8  # parallel HTTP range requests (HF is ~5x faster with 8 than with 1)


async def _eros_fetch_range(session, url, fd, start, end, state) -> None:
    pos = start
    last = None
    for attempt in range(8):
        if pos > end:
            return
        try:
            headers = {"User-Agent": "h3-mobile-runpod", "Range": f"bytes={pos}-{end}", "Accept-Encoding": "identity"}
            async with session.get(url, headers=headers, allow_redirects=True) as response:
                if response.status != 206:
                    raise RuntimeError(f"Hugging Face HTTP {response.status}")
                async for chunk in response.content.iter_chunked(4 * 1024 * 1024):
                    if pos + len(chunk) > end + 1:
                        chunk = chunk[: end + 1 - pos]
                    await asyncio.to_thread(os.pwrite, fd, chunk, pos)
                    pos += len(chunk)
                    state["downloaded"] += len(chunk)
                    if pos > end:
                        break
            if pos > end:
                return
            last = RuntimeError("connection closed early")
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # retry this range from where it stopped
            last = exc
        await asyncio.sleep(min(30, 3 * (attempt + 1)))
    raise RuntimeError(f"ダウンロードが途中で止まりました（{last}）。もう一度ボタンを押してください")


async def _eros_download(key) -> None:
    spec = EROS_MODELS[key]
    state = _EROS_STATE[key]
    size = spec["size"]
    try:
        if _eros_installed_path(key):
            state.update(status="installed", downloaded=size, error=None)
            return
        dest_dir = (
            _DM_DIRS[0] if _DM_DIRS else Path(folder_paths.models_dir) / "diffusion_models"
        )
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest = dest_dir / spec["filename"]
        part = dest_dir / (spec["filename"] + ".part")
        with part.open("wb") as handle:
            handle.truncate(size)
        state.update(status="downloading", downloaded=0, error=None)
        n = _EROS_PARALLEL
        step = -(-size // n)
        ranges = [(i * step, min(size, (i + 1) * step) - 1) for i in range(n) if i * step < size]
        timeout = aiohttp.ClientTimeout(total=None, connect=60, sock_read=180)
        fd = os.open(part, os.O_WRONLY)
        try:
            connector = aiohttp.TCPConnector(limit=n + 2)
            async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
                tasks = [
                    asyncio.create_task(_eros_fetch_range(session, spec["url"], fd, a, b, state))
                    for a, b in ranges
                ]
                try:
                    await asyncio.gather(*tasks)
                except BaseException:
                    for task in tasks:
                        task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
                    raise
        finally:
            os.close(fd)
        print(f"[H3] {spec['label']} downloaded with {len(ranges)} parallel connections")
        state["status"] = "verifying"
        actual = await asyncio.to_thread(_sha256, part)
        if actual.lower() != spec["sha256"]:
            part.unlink()
            raise RuntimeError("ファイルの検証に失敗しました。もう一度ボタンを押してください")
        os.replace(part, dest)
        folder_paths.get_filename_list("diffusion_models")
        state.update(status="installed", downloaded=size, error=None)
        print(f"[H3] {spec['label']} installed")
    except asyncio.CancelledError:
        state["status"] = "paused"
        raise
    except Exception as exc:
        state.update(status="error", error=str(exc))
        print(f"[H3] {spec['label']} download error: {exc}")
    finally:
        _EROS_TASKS.pop(key, None)


def _eros_start(key) -> bool:
    if _eros_installed_path(key):
        _EROS_STATE[key].update(status="installed", downloaded=EROS_MODELS[key]["size"], error=None)
        return False
    task = _EROS_TASKS.get(key)
    if task and not task.done():
        return False
    _EROS_STATE[key].update(status="queued", error=None)
    _EROS_TASKS[key] = asyncio.create_task(_eros_download(key))
    return True


@routes.get("/h3-mobile/api/eros/status")
async def h3_mobile_eros_status(request):
    return web.json_response(
        {
            "models": {
                key: {
                    "label": spec["label"],
                    "filename": spec["filename"],
                    "recipe": spec.get("recipe"),
                    **_EROS_STATE[key],
                }
                for key, spec in EROS_MODELS.items()
            }
        }
    )


@routes.post("/h3-mobile/api/eros/prepare")
async def h3_mobile_eros_prepare(request):
    try:
        body = await request.json()
    except Exception:
        body = {}
    key = body.get("key") or "beta7"
    if key not in EROS_MODELS:
        raise web.HTTPBadRequest(text="unknown model key")
    return web.json_response({"ok": True, "started": _eros_start(key)})


async def _auto_eros_on_startup(_app):
    # Schedule every default model before releasing the optional-LoRA barrier.
    try:
        for key, spec in EROS_MODELS.items():
            if spec.get("auto"):
                _eros_start(key)
    finally:
        _H3_STARTUP_MODELS_SCHEDULED.set()


if _auto_eros_on_startup not in PromptServer.instance.app.on_startup:
    PromptServer.instance.app.on_startup.append(_auto_eros_on_startup)


# Veda test image: progress of the background Veda setup (veda-image/veda-boot-setup.sh),
# read from its status file and the size of the predictor download. Read-only.
VEDA_STATUS_FILE = Path("/workspace/veda_boot_status.txt")
VEDA_PREDICTOR_FILE = Path(
    "/workspace/runpod-slim/ComfyUI/models/veda/minimax_h3_t2va_veda_8nfe_600step_preview_fp8.safetensors"
)
VEDA_PREDICTOR_SIZE = 275415648


@routes.get("/h3-mobile/api/veda/status")
async def h3_mobile_veda_status(request):
    import time as _time

    try:
        raw = VEDA_STATUS_FILE.read_text(encoding="utf-8", errors="replace").strip()
        since = max(0, int(_time.time() - VEDA_STATUS_FILE.stat().st_mtime))
    except FileNotFoundError:
        raw, since = "", None
    except Exception as exc:
        raw, since = f"FAILED: could not read status ({exc})", None
    low = raw.lower()
    downloaded, total = None, None
    if not raw:
        state, pct, step = "unknown", None, "Vedaの準備状況がまだありません（起動直後）"
    elif raw.startswith("OK"):
        state, pct, step = "ok", 100, "準備完了"
    elif raw.startswith("FAILED"):
        state, pct, step = "failed", None, "失敗: " + raw[len("FAILED:"):].strip()
    elif raw.startswith("WAITING"):
        state, pct, step = "working", 3, "ComfyUIの起動を待っています"
    elif "upgrading comfyui" in low:
        state, pct, step = "working", 15, "ComfyUIを新しい版に更新中"
    elif "installing veda node" in low:
        state, pct, step = "working", 40, "Vedaノードを入れています"
    elif "predictor" in low:
        part = VEDA_PREDICTOR_FILE.with_name(VEDA_PREDICTOR_FILE.name + ".part")
        try:
            downloaded = part.stat().st_size if part.exists() else (VEDA_PREDICTOR_FILE.stat().st_size if VEDA_PREDICTOR_FILE.exists() else 0)
        except Exception:
            downloaded = 0
        total = VEDA_PREDICTOR_SIZE
        frac = min(1.0, downloaded / total) if total else 0
        state, pct, step = "working", 50 + int(frac * 40), "Vedaの予測モデルをダウンロード中"
    elif "restarting comfyui" in low:
        state, pct, step = "working", 95, "ComfyUIを再起動中"
    else:
        state, pct, step = "working", None, raw
    return web.json_response(
        {"state": state, "pct": pct, "step": step, "raw": raw, "since": since, "downloaded": downloaded, "total": total}
    )


# Veda test image: the stock FL2VA model is not used, so it is not downloaded
# (the I2V model set and the model list no longer include it).
import sys as _sys

_pkg = _sys.modules.get(__package__) if __package__ else None
if _pkg is not None and hasattr(_pkg, "MODE_SETS") and hasattr(_pkg, "MODEL_SPECS"):
    _pkg.MODE_SETS["i2v"] = [key for key in _pkg.MODE_SETS["i2v"] if key != "fl2va"]
    _pkg.MODEL_SPECS.pop("fl2va", None)
    print("[H3] Veda image: stock FL2VA model excluded (10Eros-Max only)")
else:
    print("[H3] Veda image: could not exclude stock FL2VA model")


# Faster model downloads: the stock H3 models (Qwen 16GB, VAEs, Turbo LoRA) are
# fetched with the same 8 parallel HTTP range requests as 10Eros. If the server
# does not answer a range request, or the parallel download fails, the original
# single-connection downloader of the parent package is used instead.
async def _h3_remote_size(session, url):
    headers = {"User-Agent": "h3-mobile-runpod", "Range": "bytes=0-0", "Accept-Encoding": "identity"}
    async with session.get(url, headers=headers, allow_redirects=True) as response:
        if response.status != 206:
            return None
        try:
            return int(response.headers.get("Content-Range", "").rsplit("/", 1)[1])
        except Exception:
            return None


if _pkg is not None and hasattr(_pkg, "_download_one") and not getattr(_pkg._download_one, "_h3_parallel", False):
    _h3_orig_download_one = _pkg._download_one

    _H3_CORE_DOWNLOAD_SLOTS = asyncio.Semaphore(2)

    async def _h3_parallel_download_unlimited(key):
        spec = _pkg.MODEL_SPECS[key]
        dest = spec["path"]
        tmp = Path(str(dest) + ".part")
        state = _pkg._download_state[key]
        if dest.is_file() and dest.stat().st_size > 0:
            return await _h3_orig_download_one(key)
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            timeout = aiohttp.ClientTimeout(total=None, connect=60, sock_read=180)
            connector = aiohttp.TCPConnector(limit=_EROS_PARALLEL + 2)
            async with aiohttp.ClientSession(timeout=timeout, connector=connector) as session:
                size = await _h3_remote_size(session, spec["url"])
                if size and size < 64 * 1024 * 1024:
                    size = None  # small files: one connection is enough
                if size:
                    state.update(status="downloading", downloaded=0, total=size, error=None)
                    with tmp.open("wb") as handle:
                        handle.truncate(size)
                    step = -(-size // _EROS_PARALLEL)
                    ranges = [
                        (i * step, min(size, (i + 1) * step) - 1)
                        for i in range(_EROS_PARALLEL)
                        if i * step < size
                    ]
                    fd = os.open(tmp, os.O_WRONLY)
                    try:
                        tasks = [
                            asyncio.create_task(_eros_fetch_range(session, spec["url"], fd, a, b, state))
                            for a, b in ranges
                        ]
                        try:
                            await asyncio.gather(*tasks)
                        except BaseException:
                            for task in tasks:
                                task.cancel()
                            await asyncio.gather(*tasks, return_exceptions=True)
                            raise
                    finally:
                        os.close(fd)
            if size:
                await asyncio.to_thread(_pkg._verify_sha256, key, tmp)
                os.replace(tmp, dest)
                if spec.get("sha256"):
                    _pkg._verified_files[key] = _pkg._file_fingerprint(dest)
                state.update(status="installed", downloaded=size, total=size, error=None)
                print(f"[H3] {spec['label']} downloaded with {len(ranges)} parallel connections")
                _pkg._download_tasks.pop(key, None)
                return
        except asyncio.CancelledError:
            state["status"] = "paused"
            _pkg._download_tasks.pop(key, None)
            raise
        except _pkg.SHA256MismatchError as exc:
            state.update(status="sha256_error", error=str(exc))
            _pkg._download_tasks.pop(key, None)
            return
        except Exception as exc:
            print(f"[H3] {spec['label']}: parallel download failed ({exc}); using one connection")
        try:
            tmp.unlink()
        except FileNotFoundError:
            pass
        return await _h3_orig_download_one(key)

    async def _h3_parallel_download_one(key):
        # At most two common-model files compete with the separate eight-range
        # default-model download. Preserve range validation / hashes / fallback.
        try:
            async with _H3_CORE_DOWNLOAD_SLOTS:
                return await _h3_parallel_download_unlimited(key)
        except asyncio.CancelledError:
            _pkg._download_state[key]["status"] = "paused"
            _pkg._download_tasks.pop(key, None)
            raise

    _h3_parallel_download_one._h3_parallel = True
    _pkg._download_one = _h3_parallel_download_one
    print("[H3] model downloads: 8 ranges per file; at most 2 common-model files at once")


# ---------------------------------------------------------------------------
# Long-video TEST image only (branch h3-longtest): chain I2V clips with
# Herrgott's H3 Infinite Continuation v1.4 (Native Masked AV) and join them.
#   POST /h3-mobile/api/long/run    body: {"prompt": <the page's I2V API graph>, "extra_data": {...}, "clips": 2, "prompts": ["<clip 2 prompt>", "<clip 3 prompt>", ...]}
#        (each prompt is optional: empty = same as the clip before; old "prompt2" = clip 2+)
#        -> queues clip 1 now and returns its prompt_id (the page tracks it like a normal job);
#           the remaining clips and the join run in the background on the Pod.
#   GET  /h3-mobile/api/long/status -> recent runs (stage, clip, error, final file)
# Every clip is saved "Stitch Ready" (overlap already removed), so joining is a plain
# ffmpeg concat (seconds) done by the H3LongConcat node, which also puts the result in the history.
import json as _json
import subprocess as _subprocess
import time as _time
import uuid as _uuid

_LONG_RUNS = {}
_LONG_PORT = None


def _long_port():
    global _LONG_PORT
    if _LONG_PORT is None:
        port = getattr(PromptServer.instance, "port", None)
        if not port:
            try:
                import comfy.cli_args as _ca
                port = _ca.args.port
            except Exception:
                port = 8188
        _LONG_PORT = int(port)
    return _LONG_PORT


def _long_cls(name):
    import nodes as _nodes
    cls = _nodes.NODE_CLASS_MAPPINGS.get(name)
    if cls is None:
        raise RuntimeError(f"ComfyUI node {name} is not installed (long-video nodes missing?)")
    return cls


def _long_slot(cls_name, out_name):
    names = list(getattr(_long_cls(cls_name), "RETURN_NAMES", None) or [])
    if out_name not in names:
        raise RuntimeError(f"{cls_name} has no output {out_name} ({names})")
    return names.index(out_name)


def _long_node(cls_name, **given):
    spec = _long_cls(cls_name).INPUT_TYPES()
    inputs = {}
    for name, s in (spec.get("required") or {}).items():
        if name in given:
            continue
        t = s[0]
        opts = s[1] if len(s) > 1 and isinstance(s[1], dict) else {}
        if isinstance(t, (list, tuple)):
            inputs[name] = opts.get("default", t[0] if t else "")
        elif "default" in opts:
            inputs[name] = opts["default"]
    for name, value in given.items():
        if value is not None:
            inputs[name] = value
    return {"class_type": cls_name, "inputs": inputs}


def _long_build(base, run_id, idx, clips, seconds, prompt2=None, part_prefix=None):
    import copy as _copy
    g = _copy.deepcopy(base)
    i2v = g["105:104"]["inputs"]
    prefix = f"h3long/{run_id}/clip"
    head = None
    if idx == 1:
        g["L_cond"] = _long_node("H3ContinuousStartV14", clip=i2v["clip"], vae=i2v["vae"], prompt=i2v.get("prompt", ""),
                                 width=i2v["width"], height=i2v["height"], duration=float(seconds),
                                 first_frame=i2v.get("first_frame"))
    else:
        g["105:15"]["inputs"]["noise_seed"] = int(g["105:15"]["inputs"].get("noise_seed", 0)) + idx
        g["L_load"] = _long_node("H3ContinuousLoadLatent", latent_path=f"h3long/{run_id}", clip_index=idx - 1)
        g["L_cond"] = _long_node("H3ContinuousContinueV14", clip=i2v["clip"], vae=i2v["vae"],
                                 previous_latent=["L_load", _long_slot("H3ContinuousLoadLatent", "latent")],
                                 handover=["L_load", _long_slot("H3ContinuousLoadLatent", "handover")],
                                 prompt=(prompt2 or i2v.get("prompt", "")), width=i2v["width"], height=i2v["height"],
                                 duration=float(seconds), masked_context_frames="39",
                                 duration_mode="Net New Content", audio_tail_carryover="Full Previous Tail")
        head = ["L_cond", _long_slot("H3ContinuousContinueV14", "actual_head_context_frames")]
    del g["105:104"]
    cond_cls = g["L_cond"]["class_type"]
    g["105:16"]["inputs"]["conditioning"] = ["L_cond", _long_slot(cond_cls, "positive")]
    g["105:14"]["inputs"]["latent_image"] = ["L_cond", _long_slot(cond_cls, "latent")]
    h_slot = _long_slot("H3ContinuousAnalyzeHandoverV14", "handover")
    g["L_an"] = _long_node("H3ContinuousAnalyzeHandoverV14", images=["105:10", 0])
    mode = "Final Clip" if idx == clips else "Stitch Ready"
    g["L_out"] = _long_node("H3ContinuousStitchOutputV14", images=["105:10", 0], audio=["105:23", 0],
                            handover=["L_an", h_slot], output_mode=mode, head_context_frames=head)
    g["105:91"]["inputs"]["images"] = ["L_out", _long_slot("H3ContinuousStitchOutputV14", "images")]
    g["105:91"]["inputs"]["audio"] = ["L_out", _long_slot("H3ContinuousStitchOutputV14", "audio")]
    g["92"]["inputs"]["filename_prefix"] = part_prefix or f"video/h3long/{run_id}_part{idx}"
    if idx < clips:
        g["L_save"] = _long_node("H3ContinuousSaveLatent", latent=["105:14", 0], filename_prefix=prefix, clip_index=idx,
                                 handover=["L_an", h_slot], head_context_frames=head)
    for n in g.values():
        n.pop("_meta", None)
    return g


async def _long_http(method, path, body=None):
    url = f"http://127.0.0.1:{_long_port()}{path}"
    async with aiohttp.ClientSession() as session:
        async with session.request(method, url, json=body, timeout=aiohttp.ClientTimeout(total=60)) as resp:
            text = await resp.text()
            if resp.status >= 400:
                raise RuntimeError(f"{path}: HTTP {resp.status}: {text[:2000]}")
            return _json.loads(text or "null")


def _long_extra(extra, run_id, label):
    import copy as _copy
    e = _copy.deepcopy(extra or {})
    h = e.setdefault("h3_mobile", {})
    if isinstance(h, dict):
        h["title"] = f"{h.get('title') or '長尺'}（{label}）"
        h["long_run"] = run_id
    return e


async def _long_queue(graph, extra, front=False, prompt_id=None):
    body = {"prompt": graph, "extra_data": extra, "client_id": "h3-long"}
    if prompt_id:
        body["prompt_id"] = prompt_id  # decided earlier (the page already tracks it)
    if front:
        body["front"] = True  # continuation / join go next, before other queued jobs
    r = await _long_http("POST", "/prompt", body)
    return r["prompt_id"]


async def _long_wait_started(pid):
    """Wait until ComfyUI has started (or finished) this prompt."""
    while True:
        q = await _long_http("GET", "/queue")
        if any(len(x) > 1 and x[1] == pid for x in (q or {}).get("queue_running", [])):
            return
        h = await _long_http("GET", f"/history/{pid}")
        if pid in (h or {}):
            return
        await asyncio.sleep(1.5)


async def _long_unqueue(pid):
    try:
        await _long_http("POST", "/queue", {"delete": [pid]})
    except Exception:
        pass


async def _long_wait(pid):
    while True:
        await asyncio.sleep(3)
        h = await _long_http("GET", f"/history/{pid}")
        if pid in h:
            st = h[pid].get("status", {})
            if st.get("status_str") == "error":
                msgs = [m for m in st.get("messages", []) if m and m[0] in ("execution_error", "execution_interrupted")]
                detail = ""
                if msgs and isinstance(msgs[0][1], dict):
                    detail = msgs[0][1].get("exception_message") or ""
                raise RuntimeError(f"生成に失敗しました: {detail or msgs}"[:800])
            files = []
            for out in h[pid].get("outputs", {}).values():
                for key in ("images", "gifs", "videos", "video"):
                    for f in out.get(key, []) if isinstance(out.get(key), list) else []:
                        if isinstance(f, dict) and str(f.get("filename", "")).lower().endswith((".mp4", ".webm", ".mov")):
                            files.append(f)
            return files


def _long_keep_cache(base):
    import copy as _copy
    import nodes as _nodes
    g = {}
    for nid, n in base.items():
        cls = _nodes.NODE_CLASS_MAPPINGS.get(n.get("class_type"))
        if cls is None or getattr(cls, "OUTPUT_NODE", False):
            continue
        g[nid] = _copy.deepcopy(n)
        g[nid].pop("_meta", None)
    return g


_LONG_LOCK = asyncio.Lock()  # one long run at a time; the next one waits (FIFO).
# No cut-ins: as soon as one clip of a long run starts, the next clip (or the join) is queued at the front,
# so normal jobs pressed meanwhile wait until the whole long run is finished (mixing LoRA sets between the
# clips filled the Pod's RAM and made a clip take 10+ minutes).


def _long_safe(title):
    return _re.sub(r'[\\/:*?"<>|]+', "_", str(title or "H3")).strip()[:80] or "H3"


def _long_part_prefix(safe, idx):
    return f"video/h3long/parts/{safe}_{idx}本目"


async def _long_worker(run_id, base, extra, clips, seconds, first_pid, prompts=None, title="", held=False):
    st = _LONG_RUNS[run_id]
    safe = _long_safe(title)
    parts = []
    try:
        if not held:
            await _LONG_LOCK.acquire()
            held = True
            st.update(stage=f"1/{clips}本目を生成中", clip=1, gen_started=_time.time())
            _long_update_meta(run_id, gen_started=st["gen_started"])
            await _long_queue(_long_build(base, run_id, 1, clips, seconds, part_prefix=_long_part_prefix(safe, 1)),
                              _long_extra(extra, run_id, f"1/{clips}"), prompt_id=first_pid)
        def build_clip(idx):
            return _long_build(base, run_id, idx, clips, seconds, (prompts or [None] * clips)[idx - 2] if idx > 1 else None,
                               part_prefix=_long_part_prefix(safe, idx))

        def build_join():
            # The parts are found when the join runs (it is queued before the last clip has finished).
            lines = "\n".join(f"@latest:{_long_part_prefix(safe, i)}@{int(st.get('gen_started') or st['started']) - 5}"
                              for i in range(1, clips + 1))
            # Keep the I2V loader nodes in this prompt (they are not run): a prompt without them makes ComfyUI
            # drop the cached models, and the next normal job would load them from disk again (+1~2 min).
            g = _long_keep_cache(base)
            g["c"] = _long_node("H3LongConcat", files=lines, filename_prefix=f"video/{safe}_{clips}本つなぎ")
            return g

        pid = first_pid
        st["prompt_ids"].append(pid)
        for idx in range(1, clips + 1):
            # queue the next step at the front as soon as this clip runs -> nothing can cut in between
            await _long_wait_started(pid)
            if idx < clips:
                nxt = await _long_queue(build_clip(idx + 1), _long_extra(extra, run_id, f"{idx + 1}/{clips}"), front=True)
            else:
                nxt = await _long_queue(build_join(), _long_extra(extra, run_id, f"{clips}本つなぎ"), front=True)
            st["prompt_ids"].append(nxt)
            try:
                files = await _long_wait(pid)
                if not files:
                    raise RuntimeError(f"{idx}本目の動画ファイルが見つかりません")
            except Exception:
                await _long_unqueue(nxt)
                raise
            parts.append(files[0])
            _long_update_meta(run_id, parts=[dict(n=i + 1, filename=p["filename"], subfolder=p.get("subfolder", ""))
                                             for i, p in enumerate(parts)])
            pid = nxt
            st.update(stage=(f"{idx + 1}/{clips}本目を生成中" if idx < clips else "つないでいます"), clip=min(idx + 1, clips))
        final = await _long_wait(pid)
        st.update(stage="完成", done=True, final=(final[0] if final else None), finished=_time.time())
        if final:
            _long_update_meta(run_id, joined=dict(filename=final[0]["filename"], subfolder=final[0].get("subfolder", "")))
    except Exception as exc:
        st.update(stage="失敗", error=str(exc)[:800], done=True, finished=_time.time())
    finally:
        if held:
            _LONG_LOCK.release()
        _long_update_meta(run_id, finished=st.get("finished") or _time.time(), stage=st.get("stage"),
                          elapsed=int((st.get("finished") or _time.time()) - (st.get("gen_started") or st["started"])))


@routes.post("/h3-mobile/api/long/run")
async def h3_mobile_long_run(request):
    body = await request.json()
    base = body.get("prompt") or {}
    if not isinstance(base, dict) or base.get("105:104", {}).get("class_type") != "MiniMaxH3ImageToVideo":
        raise web.HTTPBadRequest(text="長尺は「画像から動画」だけで使えます。")
    clips = max(2, min(6, int(body.get("clips") or 2)))
    seconds = float(base.get("105:111", {}).get("inputs", {}).get("value") or 10)
    extra = body.get("extra_data") or {}
    # 2本目以降のプロンプト（それぞれ空欄なら1つ前の本と同じ。1本目は元のプロンプト）
    raw = body.get("prompts")
    if not isinstance(raw, list):
        raw = [body.get("prompt2")] if body.get("prompt2") else []
    prompts, prev = [], None
    for i in range(clips - 1):
        p = str(raw[i] if i < len(raw) and raw[i] else "").strip() or prev
        prompts.append(p)
        prev = p
    run_id = _time.strftime("%Y%m%d-%H%M%S") + "-" + _uuid.uuid4().hex[:4]
    h3m = extra.get("h3_mobile") if isinstance(extra, dict) else None
    title = (h3m or {}).get("title") or ""
    now = _time.time()
    held = False
    if not _LONG_LOCK.locked():
        await _LONG_LOCK.acquire()
        held = True
        try:
            first = await _long_queue(_long_build(base, run_id, 1, clips, seconds,
                                                  part_prefix=_long_part_prefix(_long_safe(title), 1)),
                                      _long_extra(extra, run_id, f"1/{clips}"))
        except Exception as exc:
            _LONG_LOCK.release()
            raise web.HTTPBadRequest(text=f"長尺の1本目を開始できませんでした: {exc}"[:1500])
        stage = f"1/{clips}本目を生成中"
    else:
        first = str(_uuid.uuid4())  # queued later, when the long run before this one has finished
        stage = "順番待ち（前の長尺が終わったら始まります）"
    _LONG_RUNS[run_id] = {"id": run_id, "clips": clips, "seconds": seconds, "clip": 1, "stage": stage, "title": title,
                          "prompt_ids": [], "done": False, "error": None, "final": None, "started": now,
                          "gen_started": now if held else None,
                          "prompt2": any(prompts), "custom_prompts": sum(1 for x in raw[:clips - 1] if str(x or "").strip())}
    _long_write_meta(run_id, {"title": title, "clips": clips, "seconds": seconds, "started": now,
                              "gen_started": now if held else None, "prompts": [bool(p) for p in raw[:clips - 1]]})
    asyncio.create_task(_long_worker(run_id, base, extra, clips, seconds, first, prompts, title=title, held=held))
    return web.json_response({"prompt_id": first, "number": 0, "node_errors": {}, "long_run": run_id})


@routes.get("/h3-mobile/api/long/status")
async def h3_mobile_long_status(request):
    runs = sorted(_LONG_RUNS.values(), key=lambda r: r["started"], reverse=True)[:10]
    now = _time.time()
    return web.json_response({"runs": [dict(r, elapsed=int((r.get("finished") or now) - (r.get("gen_started") or r["started"])))
                                       for r in runs]})


# --- parts page / split downloads (β) -------------------------------------------------
import re as _re
import shutil as _shutil_mod
import tempfile as _tempfile
import zipfile as _zipfile

_LONG_PART_RE = _re.compile(r"^(?P<run>.+)_part(?P<n>\d+)_\d+_\.mp4$")
_LONG_JOIN_RE = _re.compile(r"^(?P<run>.+)_long_\d+_\.mp4$")
_LONG_VIDEO_EXT = {".mp4", ".webm", ".mov", ".mkv", ".gif"}


def _long_out():
    return Path(folder_paths.get_output_directory())


def _long_meta_path(run_id):
    return _long_out() / "h3long" / run_id / "meta.json"


def _long_write_meta(run_id, data):
    try:
        p = _long_meta_path(run_id)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(_json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception as exc:
        print(f"[H3] long-video: could not write meta for {run_id}: {exc}")


def _long_read_meta(run_id):
    try:
        return _json.loads(_long_meta_path(run_id).read_text(encoding="utf-8"))
    except Exception:
        return {}


def _long_update_meta(run_id, **kw):
    m = _long_read_meta(run_id)
    m.update(kw)
    _long_write_meta(run_id, m)


def _long_is_part(path):
    vdir = _long_out() / "video" / "h3long"
    if path.parent == vdir / "parts":
        return True
    return path.parent == vdir and bool(_LONG_PART_RE.match(path.name))


def _long_file(f):
    p = _long_out() / (f.get("subfolder") or "") / f["filename"]
    if not p.is_file():
        return None
    st = p.stat()
    return {"filename": f["filename"], "subfolder": f.get("subfolder") or "", "type": "output", "size": st.st_size,
            "mtime": st.st_mtime, **({"n": f["n"]} if "n" in f else {})}


@routes.get("/h3-mobile/api/long/parts")
async def h3_mobile_long_parts(request):
    vdir = _long_out() / "video" / "h3long"
    runs = {}
    new_runs = []
    mroot = _long_out() / "h3long"
    if mroot.is_dir():
        for mp in mroot.glob("*/meta.json"):
            run_id = mp.parent.name
            m = _long_read_meta(run_id)
            if not isinstance(m.get("parts"), list):
                continue
            parts = [x for x in (_long_file(f) for f in m["parts"]) if x]
            if not parts:
                continue
            joined = _long_file(m["joined"]) if isinstance(m.get("joined"), dict) else None
            live = _LONG_RUNS.get(run_id) or {}
            new_runs.append({"id": run_id, "title": m.get("title") or "", "clips": m.get("clips") or len(parts),
                             "seconds": m.get("seconds"), "parts": parts, "joined": joined, "elapsed": m.get("elapsed"),
                             "stage": live.get("stage") or m.get("stage") or ("完成" if joined else ""),
                             "mtime": max([p["mtime"] for p in parts] + ([joined["mtime"]] if joined else []))})
    if vdir.is_dir():
        for p in vdir.glob("*.mp4"):
            m = _LONG_PART_RE.match(p.name)
            j = None if m else _LONG_JOIN_RE.match(p.name)
            if not m and not j:
                continue
            run_id = (m or j).group("run")
            st = p.stat()
            r = runs.setdefault(run_id, {"id": run_id, "parts": [], "joined": None, "mtime": 0})
            r["mtime"] = max(r["mtime"], st.st_mtime)
            f = {"filename": p.name, "subfolder": "video/h3long", "type": "output", "size": st.st_size, "mtime": st.st_mtime}
            if m:
                f["n"] = int(m.group("n"))
                r["parts"].append(f)
            else:
                r["joined"] = f
    out = []
    for r in runs.values():
        if not r["parts"]:
            continue
        r["parts"].sort(key=lambda f: (f["n"], f["mtime"]))
        meta = {}
        try:
            meta = _json.loads(_long_meta_path(r["id"]).read_text(encoding="utf-8"))
        except Exception:
            pass
        live = _LONG_RUNS.get(r["id"]) or {}
        r["title"] = meta.get("title") or ""
        r["clips"] = meta.get("clips") or live.get("clips") or len(r["parts"])
        r["seconds"] = meta.get("seconds") or live.get("seconds")
        r["stage"] = live.get("stage") or ("完成" if r["joined"] else "")
        out.append(r)
    out.extend(new_runs)
    out.sort(key=lambda r: r["mtime"], reverse=True)
    return web.json_response({"runs": out})


def _long_zip(files, name):
    temp_dir = Path(_tempfile.mkdtemp(prefix="h3-long-zip-"))
    zip_path = temp_dir / name
    try:
        with _zipfile.ZipFile(zip_path, "w", compression=_zipfile.ZIP_STORED, allowZip64=True) as archive:
            for path in files:
                archive.write(path, arcname=str(path.relative_to(_long_out())))
    except Exception:
        _shutil_mod.rmtree(temp_dir, ignore_errors=True)
        raise
    return temp_dir, zip_path


async def _long_rm_later(path, delay=3600):
    await asyncio.sleep(delay)
    _shutil_mod.rmtree(path, ignore_errors=True)


# ---------------------------------------------------------------------------
# Unwanted videos ("不要にする" in the iPhone app). The app marks videos and, at bulk
# download, sends the marks here; the ZIP is then built without them. Source videos
# are never renamed, moved or deleted. Ported from Codex PR #9 (download_selection.py)
# into this file because Modal refreshes only lora_routes.py at GPU start.
# ---------------------------------------------------------------------------
_SEL_TTL = 3600
_SEL_MAX = 128
_SELECTIONS = {}


def _sel_relative(item):
    from pathlib import PurePosixPath

    if not isinstance(item, dict) or item.get("type", "output") != "output":
        raise ValueError("output動画だけ指定できます。")
    name, folder = item.get("filename"), item.get("subfolder", "")
    if not isinstance(name, str) or not name or not isinstance(folder, str):
        raise ValueError("動画の指定が不正です。")
    if "/" in name or "\\" in name or "\\" in folder:
        raise ValueError("動画のパスが不正です。")
    raw = folder + "/" + name if folder else name
    p = PurePosixPath(raw)
    if p.is_absolute() or ".." in p.parts or "\x00" in raw or not p.parts or p.parts[0] != "video":
        raise ValueError("videoフォルダ内の動画だけ指定できます。")
    return str(p)


def _sel_prepare(body):
    if not isinstance(body, dict) or body.get("version") != 1:
        raise ValueError("選別ダウンロードの形式が不正です。")
    kind, items = body.get("kind"), body.get("unwanted")
    if kind not in ("main", "parts") or not isinstance(items, list) or len(items) > 10000:
        raise ValueError("不要動画の指定が不正です。")
    excluded = {}
    for item in items:
        path = _sel_relative(item)
        size, stamp = item.get("size"), item.get("mtime_ns")
        if not isinstance(size, int) or size < 0 or not isinstance(stamp, str) or not stamp.isdigit():
            raise ValueError("動画の更新情報が不正です。")
        excluded[path] = (size, stamp)
    now = _time.monotonic()
    for key in list(_SELECTIONS):
        if _SELECTIONS[key][0] <= now:
            del _SELECTIONS[key]
    if len(_SELECTIONS) >= _SEL_MAX:
        raise ValueError("ダウンロードの準備が混み合っています。")
    token = _uuid.uuid4().hex
    _SELECTIONS[token] = (now + _SEL_TTL, kind, excluded)
    return {"version": 1, "selection": token, "excluded": len(excluded)}


def _sel_filter(files, output_dir, token, kind):
    """No token: unchanged (old clients). A file is dropped only if its size and mtime still match the mark."""
    if token is None:
        return files
    selection = _SELECTIONS.get(token)
    if not selection or selection[0] <= _time.monotonic() or selection[1] != kind:
        raise ValueError("選別ダウンロードの準備が無効か期限切れです。もう一度ダウンロードを押してください。")
    excluded = selection[2]

    def keep(path):
        signature = excluded.get(path.relative_to(output_dir).as_posix())
        if signature is None:
            return True
        stat = path.stat()
        return signature != (stat.st_size, str(stat.st_mtime_ns))

    return [p for p in files if keep(p)]


@routes.post("/h3-mobile/api/download-selection")
async def h3_mobile_download_selection(request):
    output_dir = _long_out()
    try:
        body = await request.json()
        if isinstance(body, dict) and body.get("action") == "mark" and body.get("version") == 1:
            item = body.get("file")
            path = output_dir / _sel_relative(item)
            if not path.resolve().is_relative_to(output_dir.resolve()) or not path.is_file():
                raise ValueError("動画が見つかりません。")
            stat = path.stat()
            return web.json_response({"version": 1, "file": {
                "filename": item["filename"], "subfolder": item.get("subfolder", ""), "type": "output",
                "size": stat.st_size, "mtime_ns": str(stat.st_mtime_ns)}})
        result = _sel_prepare(body)
    except (ValueError, TypeError, KeyError):
        raise web.HTTPBadRequest(text="不要動画の指定を確認してください。")
    except Exception:
        raise web.HTTPBadRequest(text="不要動画の指定を確認してください。")
    kind = _SELECTIONS[result["selection"]][1]
    vdir = output_dir / "video"
    files = [p for p in vdir.rglob("*") if p.is_file() and p.suffix.lower() in _LONG_VIDEO_EXT] if vdir.is_dir() else []
    files = [p for p in files if _long_is_part(p) == (kind == "parts")]
    remaining = _sel_filter(files, output_dir, result["selection"], kind)
    excluded = _SELECTIONS[result["selection"]][2]
    result["stale"] = [p.relative_to(output_dir).as_posix() for p in remaining
                       if p.relative_to(output_dir).as_posix() in excluded]
    if not remaining:
        del _SELECTIONS[result["selection"]]
        raise web.HTTPNotFound(text="ダウンロード対象の動画がありません（不要の印を確認してください）。")
    result["remaining"] = len(remaining)
    return web.json_response(result)


@routes.get("/h3-mobile/api/long/download")
async def h3_mobile_long_download(request):
    """kind=main: every video except the long-video parts (same as 一括ダウンロード without parts). kind=parts: parts only."""
    kind = request.query.get("kind", "main")
    vdir = _long_out() / "video"
    files = []
    if vdir.is_dir():
        files = [p for p in vdir.rglob("*") if p.is_file() and p.suffix.lower() in _LONG_VIDEO_EXT]
    files = [p for p in files if _long_is_part(p) == (kind == "parts")]
    try:
        files = _sel_filter(files, _long_out(), request.query.get("selection"), "parts" if kind == "parts" else "main")
    except ValueError as error:
        raise web.HTTPBadRequest(text=str(error))
    files.sort(key=lambda p: p.stat().st_mtime)
    if not files:
        raise web.HTTPNotFound(text="ダウンロードできる動画がありません。")
    name = "h3-long-parts.zip" if kind == "parts" else "h3-videos.zip"
    temp_dir, zip_path = await asyncio.to_thread(_long_zip, files, name)
    asyncio.create_task(_long_rm_later(temp_dir))
    response = web.FileResponse(zip_path)
    response.headers["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


def _long_ffmpeg():
    import shutil as _shutil
    exe = _shutil.which("ffmpeg")
    if exe:
        return exe
    try:
        import imageio_ffmpeg as _iff
        return _iff.get_ffmpeg_exe()
    except Exception:
        raise RuntimeError("ffmpeg が見つかりません")


class H3LongConcat:
    """Join already-trimmed MP4 parts with ffmpeg (video copied, audio re-encoded) and show the result in the history."""

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"files": ("STRING", {"multiline": True, "default": ""}),
                             "filename_prefix": ("STRING", {"default": "video/h3long/long"})}}

    RETURN_TYPES = ()
    FUNCTION = "join"
    OUTPUT_NODE = True
    CATEGORY = "H3 Mobile/long"

    def join(self, files, filename_prefix):
        out_root = Path(folder_paths.get_output_directory())
        parts = []
        for f in str(files).splitlines():
            f = f.strip()
            if not f:
                continue
            if f.startswith("@latest:"):
                # "@latest:<subfolder/prefix>@<unix time>": the newest "<prefix>_NNNNN_.mp4" written after that time
                spec, _, since = f[len("@latest:"):].rpartition("@")
                d, stem = out_root / str(Path(spec).parent), Path(spec).name + "_"
                found = sorted((x for x in (d.iterdir() if d.is_dir() else [])
                                if x.name.startswith(stem) and x.suffix == ".mp4" and x.stat().st_mtime >= float(since or 0)),
                               key=lambda x: x.stat().st_mtime)
                if not found:
                    raise RuntimeError(f"part not found: {spec}")
                parts.append(found[-1])
            else:
                parts.append(out_root / f)
        for p in parts:
            if not p.is_file():
                raise RuntimeError(f"part not found: {p}")
        sub = str(Path(filename_prefix).parent)
        name = Path(filename_prefix).name
        target_dir = out_root / sub
        target_dir.mkdir(parents=True, exist_ok=True)
        n = 1
        while (target_dir / f"{name}_{n:05d}_.mp4").exists():
            n += 1
        target = target_dir / f"{name}_{n:05d}_.mp4"
        lst = target_dir / f".{name}_{n:05d}_list.txt"
        lst.write_text("".join(f"file '{str(p)}'\n" for p in parts), encoding="utf-8")
        cmd = [_long_ffmpeg(), "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lst),
               "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(target)]
        r = _subprocess.run(cmd, capture_output=True, text=True)
        try:
            lst.unlink()
        except Exception:
            pass
        if r.returncode != 0:
            raise RuntimeError(f"ffmpeg concat failed: {r.stderr[-1500:]}")
        return {"ui": {"images": [{"filename": target.name, "subfolder": sub, "type": "output"}], "animated": (True,)}}


try:
    import nodes as _nodes_mod
    _nodes_mod.NODE_CLASS_MAPPINGS["H3LongConcat"] = H3LongConcat
    _nodes_mod.NODE_DISPLAY_NAME_MAPPINGS["H3LongConcat"] = "H3 Long: Concat parts"
    print("[H3] long-video test routes ready (/h3-mobile/api/long/*, H3LongConcat)")
except Exception as _exc:
    print(f"[H3] long-video test: could not register H3LongConcat: {_exc}")


# ---------------------------------------------------------------------------
# "Ready" notification (ntfy). The phone page sends its ntfy topic once
# (POST /h3-mobile/api/notify); when the Eros model and the auto LoRAs have
# all finished (or failed) this process posts one message to ntfy.sh.
# The topic is kept only in a file on the Pod volume, never in the repo.
# ---------------------------------------------------------------------------
_NOTIFY_FILE = Path(os.environ.get("H3_NTFY_FILE", "/workspace/h3_ntfy_topic.txt"))
_NOTIFY = {"topic": "", "sent": False, "task": None}


def _notify_clean(value) -> str:
    import re as _re

    return _re.sub(r"[^A-Za-z0-9_-]", "", str(value or ""))[:64]


def _notify_summary():
    eros_keys = [k for k, s in EROS_MODELS.items() if s.get("auto")]
    eros_states = [_EROS_STATE[k]["status"] for k in eros_keys]
    auto = [n for n in MANAGED_LORA_SPECS if n in MANAGED_AUTO]
    lora_states = {n: _MANAGED_DOWNLOAD_STATE[n]["status"] for n in auto}
    busy_eros = any(s not in ("installed", "error") for s in eros_states)
    busy_lora = any(s not in ("installed", "error") for s in lora_states.values())
    done = not busy_eros and not busy_lora
    eros_ok = all(s == "installed" for s in eros_states)
    lora_ok = sum(1 for s in lora_states.values() if s == "installed")
    labels = " / ".join(EROS_MODELS[k]["label"] for k in eros_keys)
    if eros_ok and lora_ok == len(auto):
        text = f"準備完了です。モデル: {labels} / LoRA {lora_ok}/{len(auto)}本。生成を始められます。"
        return done, True, text
    parts = []
    if not eros_ok:
        parts.append("モデルの取得に失敗または未完了")
    if lora_ok != len(auto):
        parts.append(f"LoRA {lora_ok}/{len(auto)}本（失敗 {len(auto) - lora_ok}本）")
    return done, False, "一部うまくいきませんでした: " + "、".join(parts) + "。設定画面で確認してください。"


async def _notify_post(topic: str, text: str, ok: bool) -> None:
    try:
        timeout = aiohttp.ClientTimeout(total=20)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.post(
                "https://ntfy.sh/" + topic,
                data=text.encode("utf-8"),
                headers={
                    "Title": "H3 ready" if ok else "H3 problem",
                    "Priority": "high",
                    "Tags": "white_check_mark" if ok else "warning",
                },
            ) as response:
                await response.read()
    except Exception as exc:
        print(f"[H3] ntfy post failed: {exc}")


async def _notify_watch() -> None:
    started = _time.time()
    while not _NOTIFY["sent"] and _NOTIFY["topic"]:
        done, ok, text = _notify_summary()
        if done or _time.time() - started > 90 * 60:
            if not done:
                ok, text = False, "90分たっても準備が終わっていません。設定画面で確認してください。"
            _NOTIFY["sent"] = True
            await _notify_post(_NOTIFY["topic"], text, ok)
            return
        await asyncio.sleep(10)


def _notify_ensure_task() -> None:
    task = _NOTIFY.get("task")
    if _NOTIFY["topic"] and not _NOTIFY["sent"] and not (task and not task.done()):
        _NOTIFY["task"] = asyncio.create_task(_notify_watch())


@routes.post("/h3-mobile/api/notify")
async def h3_mobile_notify(request):
    try:
        body = _json.loads(await request.text() or "{}")
    except Exception:
        body = {}
    topic = _notify_clean(body.get("topic") if isinstance(body, dict) else "")
    if not topic:
        return web.json_response({"ok": False, "error": "topic required"}, status=400)
    if topic != _NOTIFY["topic"]:
        _NOTIFY["topic"] = topic
        _NOTIFY["sent"] = False
        try:
            _NOTIFY_FILE.write_text(topic)
        except Exception:
            pass
    _notify_ensure_task()
    return web.json_response({"ok": True, "sent": _NOTIFY["sent"]})


async def _notify_startup(_app):
    try:
        if _NOTIFY_FILE.is_file():
            _NOTIFY["topic"] = _notify_clean(_NOTIFY_FILE.read_text())
    except Exception:
        pass
    _notify_ensure_task()


if _notify_startup not in PromptServer.instance.app.on_startup:
    PromptServer.instance.app.on_startup.append(_notify_startup)


# ---- Idle auto delete (RunPod / Vast) --------------------------------------
# A forgotten Pod keeps billing. When nothing has been generated for
# H3_IDLE_DELETE_MIN minutes (default 30, 0 = off), the Pod deletes itself with
# the key that the provider puts inside it (it can only manage this one Pod).
# Modal has neither variable and keeps its own idle stop.
import threading as _idle_threading
import time as _idle_time
import urllib.request as _idle_request

_IDLE = {"since": _idle_time.time(), "tries": 0, "error": None}


def _idle_target():
    env = os.environ
    if env.get("CONTAINER_ID") and env.get("CONTAINER_API_KEY"):
        return "vast"
    if env.get("RUNPOD_POD_ID") and env.get("RUNPOD_API_KEY"):
        return "runpod"
    return None


def _idle_minutes():
    try:
        return max(0, min(720, int(os.environ.get("H3_IDLE_DELETE_MIN", "30"))))
    except ValueError:
        return 30


def _idle_http(method, url, key, body=None):
    req = _idle_request.Request(url, data=body, method=method, headers={
        "Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "h3-idle-delete/1"})
    with _idle_request.urlopen(req, timeout=30) as res:
        return res.read().decode("utf-8", "replace")


def _idle_delete(provider):
    env = os.environ
    if provider == "vast":
        cid = "".join(c for c in env["CONTAINER_ID"] if c.isdigit())
        _idle_http("DELETE", "https://console.vast.ai/api/v0/instances/" + cid + "/", env["CONTAINER_API_KEY"])
        return
    pid = "".join(c for c in env["RUNPOD_POD_ID"] if c.isalnum())
    query = '{"query":"mutation { podTerminate(input: { podId: \\"' + pid + '\\" }) }"}'
    out = _idle_http("POST", "https://api.runpod.io/graphql", env["RUNPOD_API_KEY"], query.encode())
    if '"errors"' in out:
        raise RuntimeError(out[:200])


def _idle_step(busy, now):
    """One check. Returns True when the Pod should be deleted now."""
    minutes = _idle_minutes()
    if busy:
        _IDLE["since"] = now
        return False
    return bool(minutes) and now - _IDLE["since"] >= minutes * 60


def _idle_loop(provider):
    while True:
        _idle_time.sleep(30)
        try:
            busy = PromptServer.instance.prompt_queue.get_tasks_remaining() > 0
            if _idle_step(busy, _idle_time.time()):
                _IDLE["tries"] += 1
                print("[h3-idle] no generation for %d minutes: deleting this %s machine" % (_idle_minutes(), provider))
                _idle_delete(provider)
                _IDLE["error"] = None
                _idle_time.sleep(120)
        except Exception as exc:
            # the message never contains the key; try again at the next check
            _IDLE["error"] = str(exc)[:200]
            print("[h3-idle] delete failed:", _IDLE["error"])


@routes.get("/h3-mobile/api/idle")
async def h3_mobile_idle(request):
    provider, minutes = _idle_target(), _idle_minutes()
    idle = int(_idle_time.time() - _IDLE["since"])
    return web.json_response({"enabled": bool(provider and minutes), "provider": provider, "minutes": minutes,
                              "idle_seconds": idle, "left_seconds": max(0, minutes * 60 - idle),
                              "tries": _IDLE["tries"], "error": _IDLE["error"]})


if _idle_target() and _idle_minutes():
    _idle_threading.Thread(target=_idle_loop, args=(_idle_target(),), daemon=True, name="h3-idle").start()
