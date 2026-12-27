"""Safe local Steam sync & rollback tool for A House of Many Doors.

- Backs up original game files into Backup_Original/ (once, never overwriting original backups).
- Preserves all user saves and settings (SaveFile*.homd, HOMD.homd, Game Data.ini, options.ini).
- Deploys Build/data.win and Build/Images/*.png into Game/ and verifies byte-for-byte SHA-256.
- Supports --restore to roll back Game/ to Backup_Original/.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

PROJECT_DIR = Path(r"D:\StaticHanHua\Projects\a-house-of-many-doors")
GAME_DIR = PROJECT_DIR / "Game"
BUILD_DIR = PROJECT_DIR / "Build"
BACKUP_DIR = PROJECT_DIR / "Backup_Original"

TARGETS = [
    ("data.win", "data.win"),
    ("Images/buzzardsOmen.png", "Images/buzzardsOmen.png"),
    ("Images/Placeholder.png", "Images/Placeholder.png"),
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_game_not_running() -> None:
    res = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq A House of Many Doors.exe", "/NH"],
        capture_output=True,
        text=True,
        check=False,
    )
    if "A House of Many Doors.exe" in (res.stdout or ""):
        raise RuntimeError("A House of Many Doors.exe is currently running! Please exit the game before syncing.")


def backup_originals() -> dict:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    manifest_path = BACKUP_DIR / "BACKUP_SHA256.json"
    if manifest_path.exists():
        print(f"  [OK] Existing original backup preserved: {manifest_path}")
        return json.loads(manifest_path.read_text(encoding="utf-8"))

    records = {}
    for _, rel in TARGETS:
        src = GAME_DIR / rel
        dst = BACKUP_DIR / rel
        if not src.exists():
            raise FileNotFoundError(f"Original game file missing: {src}")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        src_h = sha256_file(src)
        dst_h = sha256_file(dst)
        assert src_h == dst_h, f"Backup verification mismatch for {rel}"
        records[rel] = {
            "size": dst.stat().st_size,
            "sha256": dst_h,
        }
        print(f"  [BACKUP] {rel} ({dst.stat().st_size:,} bytes, sha256={dst_h[:16]}...)")

    payload = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "game_dir": str(GAME_DIR.resolve()),
        "files": records,
    }
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload


def sync_build() -> None:
    ensure_game_not_running()
    real_game_dir = GAME_DIR.resolve()
    print(f"1. Target Steam directory: {real_game_dir}")

    print("2. Ensuring safe original backup...")
    backup_info = backup_originals()

    print("3. Deploying localized Build/ files to Game/...")
    deployed = {}
    for build_rel, game_rel in TARGETS:
        src = BUILD_DIR / build_rel
        dst = GAME_DIR / game_rel
        if not src.exists():
            raise FileNotFoundError(f"Built payload missing: {src}")
        src_h = sha256_file(src)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        dst_h = sha256_file(dst)
        assert src_h == dst_h, f"Post-deploy SHA-256 mismatch for {game_rel}"
        deployed[game_rel] = {
            "size": dst.stat().st_size,
            "sha256": dst_h,
            "target_path": str((real_game_dir / game_rel)),
        }
        print(f"  [SYNCED] {game_rel} ({dst.stat().st_size:,} bytes, sha256={dst_h})")

    report = {
        "synced_at": datetime.now(timezone.utc).isoformat(),
        "game_dir": str(real_game_dir),
        "backup_dir": str(BACKUP_DIR),
        "original_files": backup_info["files"],
        "deployed_files": deployed,
        "in_game_check": "pending_user_steam_test",
    }
    report_path = BUILD_DIR / "LOCAL_SYNC_REPORT.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  [PASS] Local Steam sync complete! Report: {report_path}")


def restore_originals() -> None:
    ensure_game_not_running()
    manifest_path = BACKUP_DIR / "BACKUP_SHA256.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Backup manifest not found: {manifest_path}")
    backup_info = json.loads(manifest_path.read_text(encoding="utf-8"))
    for rel, meta in backup_info["files"].items():
        src = BACKUP_DIR / rel
        dst = GAME_DIR / rel
        assert sha256_file(src) == meta["sha256"], f"Backup corrupted: {src}"
        shutil.copy2(src, dst)
        assert sha256_file(dst) == meta["sha256"], f"Restore mismatch: {dst}"
        print(f"  [RESTORED] {rel} ({meta['size']:,} bytes)")
    print("  [PASS] Restored original game files cleanly.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--restore", action="store_true", help="Restore original files from Backup_Original/")
    args = ap.parse_args()
    if args.restore:
        restore_originals()
    else:
        sync_build()
