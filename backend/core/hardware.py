"""Hardware detection (Linux). Reports only what is detected.
Detecting a GPU is NOT evidence that Ollama uses it: acceleration is reported verified only when Ollama
itself reports model data in GPU memory (/api/ps size_vram > 0)."""
import platform, re, shutil, subprocess
from pathlib import Path
from typing import Callable, Optional
import psutil

Runner = Callable[[list], Optional[str]]
VENDOR_IDS = {"0x10de": "nvidia", "0x1002": "amd", "0x8086": "intel"}
VENDOR_LABEL = {"nvidia": "NVIDIA", "amd": "AMD", "intel": "Intel"}

def default_runner(cmd: list) -> Optional[str]:
    if not shutil.which(cmd[0]):
        return None
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
        return r.stdout if r.returncode == 0 else None
    except Exception:
        return None

def parse_nvidia_smi(text: str) -> list:
    """Rows of `name, memory.total, driver_version, pci.bus_id` (csv, noheader, nounits)."""
    out = []
    for line in text.strip().splitlines():
        parts = [p.strip() for p in line.rsplit(",", 3)]
        if len(parts) != 4:
            continue
        name, mem, driver, bus = parts
        out.append({"name": name, "vendor": "nvidia", "kind": "discrete", "kind_basis": "NVIDIA GPU",
                    "memory_mb": int(mem) if mem.isdigit() else None, "driver": driver or None,
                    "source": "nvidia-smi", "pci_slot": bus.lower()})
    return out

def parse_lspci_mm(text: str) -> Optional[str]:
    """`lspci -mm` line -> 'Vendor Device' (e.g. 'Intel Iris Xe Graphics')."""
    f = re.findall(r'"([^"]*)"', text.strip().splitlines()[0]) if text and text.strip() else []
    if len(f) < 3:
        return None
    vendor, device = f[1], f[2]
    vendor = "AMD" if re.search(r"AMD|ATI|Advanced Micro", vendor) else "NVIDIA" if "NVIDIA" in vendor \
        else "Intel" if "Intel" in vendor else vendor
    m = re.search(r"\[(.+)\]\s*$", device)  # prefer marketing name in brackets
    return f"{vendor} {m.group(1) if m else device}"

def _read(p: Path) -> Optional[str]:
    try:
        return p.read_text().strip()
    except OSError:
        return None

def classify(vendor: str, name: str, slot: Optional[str], vram_mb: Optional[int]):
    n = name.lower()
    if vendor == "nvidia":
        return "discrete", "NVIDIA GPU"
    if vendor == "intel":
        if re.search(r"\barc\b|data center|\bmax\b", n):
            return "discrete", "name"
        if slot and len(slot.split(":")) >= 2 and slot.split(":")[-2] == "00":
            return "integrated", "PCI bus 0 (on-die/chipset graphics)"
        if re.search(r"uhd|iris|hd graphics", n):
            return "integrated", "name"
    if vendor == "amd":
        if re.search(r"instinct|radeon rx|radeon pro|radeon vii|firepro", n):
            return "discrete", "name"
        if re.search(r"radeon graphics|vega|ryzen|radeon \d{3}m|\bapu\b", n):
            return "integrated", "name"
    return "unknown", "could not be determined"

def sysfs_gpus(sys_root: str, run: Runner) -> list:
    out = []
    drm = Path(sys_root) / "class" / "drm"
    if not drm.is_dir():
        return out
    for card in sorted(drm.iterdir()):
        if not re.fullmatch(r"card\d+", card.name):  # skips connectors such as card0-HDMI-A-1
            continue
        dev = card / "device"
        vid = (_read(dev / "vendor") or "").lower()
        vendor = VENDOR_IDS.get(vid)
        if not vendor:
            continue
        did = (_read(dev / "device") or "").lower()
        m = re.search(r"PCI_SLOT_NAME=(\S+)", _read(dev / "uevent") or "")
        slot = m.group(1).lower() if m else None
        name = None
        if slot:
            name = parse_lspci_mm(run(["lspci", "-s", slot, "-mm"]) or "")
        if not name:
            name = f"{VENDOR_LABEL[vendor]} graphics (PCI {vid[2:]}:{did[2:]})"
        vram = _read(dev / "mem_info_vram_total")  # amdgpu exposes dedicated VRAM here
        vram_mb = int(vram) // 2**20 if vram and vram.isdigit() and int(vram) > 0 else None
        kind, basis = classify(vendor, name, slot, vram_mb)
        gpu = {"name": name, "vendor": vendor, "kind": kind, "kind_basis": basis, "memory_mb": vram_mb,
               "driver": None, "source": "sysfs+lspci" if slot and name and "PCI " not in name else "sysfs", "pci_slot": slot}
        if kind == "integrated" and vram_mb is None:
            gpu["memory_note"] = "Integrated graphics use shared system memory."
        out.append(gpu)
    return out

def detect_gpus(sys_root: str = "/sys", run: Runner = default_runner) -> list:
    smi = run(["nvidia-smi", "--query-gpu=name,memory.total,driver_version,pci.bus_id",
               "--format=csv,noheader,nounits"])
    gpus = parse_nvidia_smi(smi) if smi else []
    seen = {g["pci_slot"][-7:] for g in gpus}  # '01:00.0' (ignore PCI domain formatting differences)
    for g in sysfs_gpus(sys_root, run):
        if g["pci_slot"] and g["pci_slot"][-7:] in seen:
            continue  # already reported with richer data by nvidia-smi
        if g["vendor"] == "nvidia":
            g["memory_note"] = "nvidia-smi not available, so memory and driver are unknown."
        gpus.append(g)
    return gpus

def primary_gpu(gpus: list) -> Optional[dict]:
    disc = [g for g in gpus if g["kind"] == "discrete"]
    if disc:
        return max(disc, key=lambda g: g["memory_mb"] or 0)
    return gpus[0] if gpus else None

def _cpu_name() -> str:
    try:
        for line in open("/proc/cpuinfo"):
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or "unknown"

def detect(data_dir, sys_root: str = "/sys", run: Runner = default_runner) -> dict:
    vm = psutil.virtual_memory()
    gpus = detect_gpus(sys_root, run)
    return {
        "cpu_name": _cpu_name(),
        "cpu_cores_physical": psutil.cpu_count(logical=False),
        "cpu_cores_logical": psutil.cpu_count(logical=True),
        "ram_total_gb": round(vm.total / 2**30, 1),
        "ram_available_gb": round(vm.available / 2**30, 1),
        "disk_free_gb": round(shutil.disk_usage(data_dir).free / 2**30, 1),
        "gpus": gpus, "gpu": primary_gpu(gpus),
    }

def acceleration_status(loaded: list) -> dict:
    """GPU acceleration is verified only by Ollama reporting model memory on the GPU."""
    on_gpu = [m for m in loaded if m.get("size_vram", 0) > 0]
    if on_gpu:
        return {"verified": True, "evidence": "Ollama reports GPU memory in use for: " + ", ".join(m["name"] for m in on_gpu)}
    if loaded:
        return {"verified": False, "evidence": "Loaded model(s) report no GPU memory; running on CPU."}
    return {"verified": False, "evidence": "No model is loaded, so GPU use cannot be verified yet."}

def recommend_profile(hw: dict) -> str:
    g = hw.get("gpu")
    if g and g["kind"] == "discrete" and (g.get("memory_mb") or 0) >= 8000 and hw["ram_total_gb"] >= 16:
        return "performance"
    if hw["ram_total_gb"] >= 16 and (hw["cpu_cores_logical"] or 0) >= 8:
        return "balanced"
    return "low_resource"
