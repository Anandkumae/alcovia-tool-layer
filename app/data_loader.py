import json
import os
import threading
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from app.utils import DataError, ensure_path_within


class DataLoader:
    JSON_FILES = (
        "students.json",
        "parents.json",
        "coaches.json",
        "roadmaps.json",
        "sessions.json",
        "progress_logs.json",
        "faqs.json",
        "meta.json",
    )

    def __init__(self, project_root: Path | None = None):
        self.project_root = project_root or Path(__file__).resolve().parent.parent
        self.original_dir = self.project_root / "data"
        self.runtime_dir = self.project_root / "data" / "runtime"
        self.actions_log = self.project_root / "data" / "actions_log.jsonl"
        self.runtime_actions_log = self.runtime_dir / "actions_log.jsonl"
        self._lock = threading.RLock()
        self._ensure_runtime()

    def _ensure_runtime(self) -> None:
        self.runtime_dir.mkdir(parents=True, exist_ok=True)
        for filename in self.JSON_FILES:
            source = ensure_path_within(self.original_dir, filename)
            target = ensure_path_within(self.runtime_dir, filename)
            if not target.exists():
                if not source.exists():
                    raise DataError(f"Missing original dataset: {filename}")
                target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
        if not self.runtime_actions_log.exists():
            self.runtime_actions_log.write_text("", encoding="utf-8")

    def load(self, filename: str) -> object:
        path = ensure_path_within(self.runtime_dir, filename)
        try:
            with self._lock:
                with path.open("r", encoding="utf-8") as handle:
                    return json.load(handle)
        except FileNotFoundError as exc:
            raise DataError(f"Missing runtime data file: {filename}") from exc
        except json.JSONDecodeError as exc:
            raise DataError(f"Invalid JSON in runtime data file: {filename}") from exc

    def load_original(self, filename: str) -> object:
        path = ensure_path_within(self.original_dir, filename)
        try:
            with path.open("r", encoding="utf-8") as handle:
                return json.load(handle)
        except (FileNotFoundError, json.JSONDecodeError) as exc:
            raise DataError(f"Invalid or missing original data file: {filename}") from exc

    def write(self, filename: str, data: object) -> None:
        path = ensure_path_within(self.runtime_dir, filename)
        temporary = path.with_suffix(path.suffix + ".tmp")
        try:
            with self._lock:
                encoded = json.dumps(data, ensure_ascii=False, indent=2)
                temporary.write_text(encoded + "\n", encoding="utf-8")
                os.replace(temporary, path)
        except (OSError, TypeError, ValueError) as exc:
            raise DataError(f"Could not safely write {filename}") from exc

    def reset(self) -> None:
        with self._lock:
            for filename in self.JSON_FILES:
                source = ensure_path_within(self.original_dir, filename)
                target = ensure_path_within(self.runtime_dir, filename)
                target.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
            self.runtime_actions_log.write_text("", encoding="utf-8")
            self.actions_log.write_text("", encoding="utf-8")

    def append_action(self, action: dict) -> None:
        encoded = json.dumps(action, ensure_ascii=False)
        with self._lock:
            runtime_before = self.runtime_actions_log.read_text(encoding="utf-8")
            original_before = self.actions_log.read_text(encoding="utf-8")
            try:
                with self.runtime_actions_log.open("a", encoding="utf-8") as handle:
                    handle.write(encoded + "\n")
                with self.actions_log.open("a", encoding="utf-8") as handle:
                    handle.write(encoded + "\n")
            except (OSError, UnicodeError) as exc:
                self.runtime_actions_log.write_text(runtime_before, encoding="utf-8")
                self.actions_log.write_text(original_before, encoding="utf-8")
                raise DataError("Could not persist action log") from exc

    def reference_now(self) -> datetime:
        meta = self.load("meta.json")
        if not isinstance(meta, dict) or not meta.get("now"):
            raise DataError("meta.json must contain a 'now' value")
        timezone_name = meta.get("timezone", "UTC")
        timezone = ZoneInfo(timezone_name)
        value = str(meta["now"]).strip()
        if value.endswith("Z"):
            value = value[:-1] + "+00:00"
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone)
        return parsed

    def snapshot(self) -> dict[str, object]:
        return {filename: deepcopy(self.load(filename)) for filename in self.JSON_FILES}
