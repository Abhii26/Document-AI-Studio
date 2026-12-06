from pathlib import Path
from core import hardware

NVIDIA = "NVIDIA GeForce RTX 3060, 12288, 550.54.14, 00000000:01:00.0\n"
LSPCI = {
    "0000:00:02.0": '00:02.0 "VGA compatible controller" "Intel Corporation" "TigerLake-LP GT2 [Iris Xe Graphics]" -r01 "Dell" "x"',
    "0000:03:00.0": '03:00.0 "VGA compatible controller" "Advanced Micro Devices, Inc. [AMD/ATI]" "Navi 23 [Radeon RX 6600/6600 XT/6600M]" -rc7',
}

def make_card(root: Path, card: str, vendor: str, device: str, slot: str, vram: int | None = None):
    d = root / "class" / "drm" / card / "device"
    d.mkdir(parents=True)
    (d / "vendor").write_text(vendor + "\n"); (d / "device").write_text(device + "\n")
    (d / "uevent").write_text(f"DRIVER=x\nPCI_SLOT_NAME={slot}\n")
    if vram is not None:
        (d / "mem_info_vram_total").write_text(str(vram) + "\n")

def runner(nvidia=None, lspci=True):
    def run(cmd):
        if cmd[0] == "nvidia-smi":
            return nvidia
        if cmd[0] == "lspci":
            return LSPCI.get(cmd[2]) if lspci else None
        return None
    return run

def test_intel_integrated_and_amd_discrete(tmp_path):
    make_card(tmp_path, "card0", "0x8086", "0x9a49", "0000:00:02.0")
    make_card(tmp_path, "card1", "0x1002", "0x73ff", "0000:03:00.0", vram=8 * 2**30)
    (tmp_path / "class" / "drm" / "card0-HDMI-A-1").mkdir()          # connector entry must be ignored
    g = {x["vendor"]: x for x in hardware.detect_gpus(str(tmp_path), runner())}
    assert len(g) == 2
    assert g["intel"]["name"] == "Intel Iris Xe Graphics" and g["intel"]["kind"] == "integrated"
    assert g["intel"]["memory_mb"] is None and "shared" in g["intel"]["memory_note"]
    assert g["amd"]["kind"] == "discrete" and g["amd"]["memory_mb"] == 8192 and "RX 6600" in g["amd"]["name"]

def test_intel_without_lspci_still_recognised_by_pci_bus(tmp_path):
    make_card(tmp_path, "card0", "0x8086", "0x9a49", "0000:00:02.0")
    (g,) = hardware.detect_gpus(str(tmp_path), runner(lspci=False))
    assert g["name"] == "Intel graphics (PCI 8086:9a49)" and g["kind"] == "integrated"

def test_nvidia_smi_preferred_and_deduplicated(tmp_path):
    make_card(tmp_path, "card0", "0x10de", "0x2503", "0000:01:00.0")
    gpus = hardware.detect_gpus(str(tmp_path), runner(nvidia=NVIDIA))
    assert len(gpus) == 1
    assert gpus[0]["memory_mb"] == 12288 and gpus[0]["driver"] == "550.54.14" and gpus[0]["source"] == "nvidia-smi"

def test_nvidia_without_smi_reports_unknown_memory(tmp_path):
    make_card(tmp_path, "card0", "0x10de", "0x2503", "0000:01:00.0")
    (g,) = hardware.detect_gpus(str(tmp_path), runner())
    assert g["memory_mb"] is None and "unknown" in g["memory_note"]

def test_no_gpu(tmp_path):
    assert hardware.detect_gpus(str(tmp_path), runner()) == []
    assert hardware.primary_gpu([]) is None

def test_acceleration_requires_runtime_evidence():
    assert hardware.acceleration_status([])["verified"] is False
    cpu = [{"name": "m", "size": 5, "size_vram": 0}]
    assert hardware.acceleration_status(cpu)["verified"] is False
    assert hardware.acceleration_status([{"name": "m", "size": 5, "size_vram": 4}])["verified"] is True

def test_profile_never_performance_for_integrated(tmp_path):
    base = {"ram_total_gb": 32, "cpu_cores_logical": 16}
    igpu = {"kind": "integrated", "memory_mb": None}
    dgpu = {"kind": "discrete", "memory_mb": 12288}
    assert hardware.recommend_profile({**base, "gpu": igpu}) == "balanced"
    assert hardware.recommend_profile({**base, "gpu": dgpu}) == "performance"
    assert hardware.recommend_profile({**base, "gpu": None, "ram_total_gb": 8, "cpu_cores_logical": 4}) == "low_resource"
