"""Path management utilities for subtitle and audio artifacts.

This module centralises the logic for deriving file paths that were
previously scattered across multiple UI implementations.  Keeping it in a
single location avoids subtle inconsistencies between windows and makes it
simpler to maintain output naming conventions.
"""
from __future__ import annotations

import os
import re
from typing import Dict


class SubtitlePathManager:
    """Helper class that standardises derived file paths.

    Parameters
    ----------
    base_path:
        Directory where all generated artefacts should be stored.
    video_filename:
        Optional path or filename of the video being processed.  When
        provided we use its stem as the prefix for derived artefacts so that
        outputs remain grouped together.
    """

    def __init__(self, base_path: str, video_filename: str | None = None) -> None:
        self.base_path = os.path.abspath(base_path).replace("\\", "/")
        self.temp_files = []  # Track temporary files created during a run

        if video_filename:
            prefix_source = os.path.splitext(os.path.basename(video_filename))[0]
        else:
            import time

            prefix_source = f"video_{int(time.time())}"

        # Normalise the prefix so it is safe to use inside file names on all OSes
        self.file_prefix = re.sub(r"[^\w\-_]", "_", prefix_source)

    # --- path helpers -------------------------------------------------
    def ensure_directory_exists(self) -> bool:
        try:
            os.makedirs(self.base_path, exist_ok=True)
            return True
        except Exception as exc:  # pragma: no cover - defensive logging
            print(f"创建目录失败 {self.base_path}: {exc}")
            return False

    def get_original_subtitle_path(self) -> str:
        return self._build_path(f"{self.file_prefix}_subtitle.srt")

    def get_translated_subtitle_path(self, conversion_suffix: str) -> str:
        return self._build_path(f"{self.file_prefix}_subtitle_{conversion_suffix}.srt")

    def get_audio_path(self) -> str:
        return self._build_path(f"{self.file_prefix}_extractedAudio.wav")

    def get_video_without_audio_path(self) -> str:
        return self._build_path(f"{self.file_prefix}_videoWithoutAudio.mp4")

    def get_output_video_path(self, base_name: str, conversion_suffix: str) -> str:
        name, ext = os.path.splitext(base_name)
        return self._build_path(f"{name}_{conversion_suffix}{ext}")

    def get_temp_file_path(self, filename: str) -> str:
        base_name, ext = os.path.splitext(filename)
        temp_path = self._build_path(f"{self.file_prefix}_{base_name}{ext}")
        self.temp_files.append(temp_path)
        return temp_path

    # --- filename helpers ---------------------------------------------
    def get_extracted_audio_filename(self) -> str:
        return f"{self.file_prefix}_extractedAudio.wav"

    def get_original_subtitle_filename(self) -> str:
        return f"{self.file_prefix}_subtitle.srt"

    def get_silent_video_filename(self) -> str:
        return f"{self.file_prefix}_videoWithoutAudio.mp4"

    # --- inspection ---------------------------------------------------
    def validate_file_exists(self, file_path: str, file_description: str = "文件") -> bool:
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"{file_description}不存在: {file_path}")
        return True

    def get_file_info(self, file_path: str) -> Dict[str, object]:
        try:
            if os.path.exists(file_path):
                size = os.path.getsize(file_path)
                return {
                    "exists": True,
                    "size": size,
                    "size_mb": size / (1024 * 1024),
                    "path": file_path,
                }
            return {"exists": False, "path": file_path}
        except Exception as exc:  # pragma: no cover - defensive logging
            return {"exists": False, "error": str(exc), "path": file_path}

    # --- cleanup ------------------------------------------------------
    def cleanup_temp_files(self) -> None:
        cleaned_count = 0
        for temp_file in self.temp_files:
            try:
                if os.path.exists(temp_file):
                    os.remove(temp_file)
                    cleaned_count += 1
                    print(f"已清理临时文件: {temp_file}")
            except Exception as exc:  # pragma: no cover - defensive logging
                print(f"清理临时文件失败 {temp_file}: {exc}")
        self.temp_files.clear()
        print(f"临时文件清理完成，共清理 {cleaned_count} 个文件")

    # --- internal helpers --------------------------------------------
    def _build_path(self, filename: str) -> str:
        return os.path.normpath(os.path.join(self.base_path, filename)).replace("\\", "/")
