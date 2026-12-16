"""Check the reorganized file paths without opening serial hardware."""

from pathlib import Path
import ast
import hashlib
import importlib.util
from email.message import Message
from io import BytesIO
import json
import re
import runpy
import sys
import types
from unittest.mock import patch


WORKSPACE = Path(__file__).resolve().parents[1]
TRACKING = WORKSPACE / "tracking"
REPORT = WORKSPACE / "report"
BUILD = REPORT / "documentation" / "_build"


def check():
    manifest = json.loads((REPORT / "organization_manifest.json").read_text(encoding="utf-8-sig"))
    missing = []
    cleaned_build_outputs = []
    changed = []
    documents = []
    for record in manifest:
        file = WORKSPACE / record["After"]
        if not file.is_file():
            if file == REPORT / "combine" / "Fin_Lab_Detailed_Project_Report.docx":
                original = REPORT / "documentation" / file.name
                assert hashlib.sha256(original.read_bytes()).hexdigest().upper() == record["SHA256"]
                cleaned_build_outputs.append(record["After"])
                continue
            if file.is_relative_to(BUILD) and re.fullmatch(
                r"(?:(?:rendered|combined_rendered|explanatory_rendered)/(?:page|review)-[0-9]+\.png"
                r"|__pycache__/[^/]+\.pyc|Fin_Lab_(?:Complete|Detailed)_Project_Report\.pdf"
                r"|combines\.pdf|fin_merge_source\.docx)",
                file.relative_to(BUILD).as_posix(),
            ):
                cleaned_build_outputs.append(record["After"])
                continue
            missing.append(record["After"])
            continue
        digest = hashlib.sha256(file.read_bytes()).hexdigest().upper()
        if digest != record["SHA256"]:
            changed.append(record["After"])
        if file.suffix == ".docx":
            assert digest == record["SHA256"], file
            documents.append(record["After"])
        if record["After"].startswith("tracking\\"):
            assert digest == record["SHA256"], file
    assert not missing, missing

    parsed = []
    for folder in [TRACKING, BUILD]:
        for file in folder.rglob("*.py"):
            ast.parse(file.read_text(encoding="utf-8-sig"), filename=str(file))
            parsed.append(str(file.relative_to(WORKSPACE)))

    source_manifest = json.loads((BUILD / "source_manifest.json").read_text())
    for record in source_manifest:
        assert hashlib.sha256((TRACKING / record["path"]).read_bytes()).hexdigest() == record["sha256"]

    # Only inspect launcher destinations; never execute the serial bridge entry point.
    launches = []
    for file, expected in [
        (WORKSPACE / "run_fin_lab.py", TRACKING / "run_fin_lab.py"),
        (TRACKING / "run_fin_lab.py", TRACKING / "bridge" / "read_mpu_com7.py"),
    ]:
        with patch.object(runpy, "run_path") as target:
            exec(compile(file.read_text(encoding="utf-8-sig"), str(file), "exec"), {"__file__": str(file), "__name__": "__main__"})
            assert Path(target.call_args.args[0]) == expected
            assert expected.is_file()
            launches.append(str(expected.relative_to(WORKSPACE)))

    html = (TRACKING / "app" / "index.html").read_text(encoding="utf-8-sig")
    local_links = re.findall(r'(?:src|href)="([^"#]+)"', html)
    asset_links = []
    for reference in local_links:
        if reference.startswith(("http:", "https:")):
            continue
        destination = (TRACKING / "app" / reference).resolve()
        assert destination.is_file(), reference
        asset_links.append(reference)

    tracker = TRACKING / "X Balloon_tracking"
    for file in tracker.glob("*.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8-sig"))):
            if isinstance(node, ast.ImportFrom) and node.module in {
                "balloon_detector", "balloon_tracker", "camera", "config", "main_window", "offset_calculator"
            }:
                assert (tracker / (node.module + ".py")).is_file()

    # Exercise GET handlers in memory, without sockets or a serial-reader thread.
    serial_stub = types.ModuleType("serial")
    serial_stub.Serial = type("SerialNotOpened", (), {})
    serial_stub.SerialException = type("SerialException", (Exception,), {})
    spec = importlib.util.spec_from_file_location("fin_paths_check", TRACKING / "bridge" / "read_mpu_com7.py")
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"serial": serial_stub}):
        spec.loader.exec_module(module)
    assert module.PROJECT == TRACKING
    feed = module.LiveFeed("PATH-CHECK-NO-HARDWARE")
    handler_type = module.handler_for(feed)
    routes = []
    paths = list(module.ASSETS) + ["/" + module.SKETCH.relative_to(TRACKING).as_posix(), "/bench-info"]
    for route in paths:
        handler = handler_type.__new__(handler_type)
        handler.path = route
        handler.headers = Message()
        handler.headers["Host"] = "127.0.0.1:8765"
        handler.request_version = "HTTP/1.1"
        handler.requestline = "GET " + route + " HTTP/1.1"
        handler.command = "GET"
        handler.wfile = BytesIO()
        handler.do_GET()
        response = handler.wfile.getvalue()
        head, body = response.split(b"\r\n\r\n", 1)
        assert head.startswith(b"HTTP/1.0 200"), (route, head)
        assert body, route
        routes.append(route)

    root_links = re.findall(r'\]\(([^)]+)\)', (WORKSPACE / "README.md").read_text(encoding="utf-8-sig"))
    for reference in root_links:
        assert (WORKSPACE / reference).exists(), reference
    assert (WORKSPACE / "drone mapping").is_dir()

    # Builder imports resolve from their relocated support folder.
    sys.path.insert(0, str(BUILD))
    import build_report
    import build_explanatory
    assert build_report.ROOT == TRACKING
    assert build_report.REPORT_ROOT == REPORT
    assert build_explanatory.OUTPUT == REPORT / "documentation" / "Fin_Lab_Detailed_Project_Report.docx"

    results = {
        "moved_files_present": len(manifest) - len(cleaned_build_outputs),
        "cleaned_build_outputs": len(cleaned_build_outputs),
        "missing_files": missing,
        "path_support_files_updated": changed,
        "unchanged_word_documents": documents,
        "tracking_sources_unchanged": True,
        "source_manifest_verified": len(source_manifest),
        "python_files_parsed": len(parsed),
        "launcher_targets_checked": launches,
        "offline_asset_links_checked": asset_links,
        "http_get_paths_checked": routes,
        "handler_checks_used_network": False,
        "desktop_local_import_paths_checked": True,
        "report_builder_paths_checked": True,
        "serial_hardware_opened": False,
    }
    (REPORT / "organization_verification.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    check()
