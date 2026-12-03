"""Central configuration and normalization rules for the PYQ pipeline."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class PipelineConfig:
    """Immutable configuration resolved from environment and repo layout."""

    repo_root: Path
    ftp_host: str = "103.220.82.76"
    ftp_fallback_host: str = "172.16.191.17"
    ftp_port: int = 21
    ftp_user: str = "anonymous"
    ftp_password: str = "anonymous@example.com"
    ftp_timeout: int = 20
    github_repo: str = "deveshbaderiya/rbu-rcoem-pyq-archive"
    site_base_path: str = "/projects/1249/"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    repeat_similarity_threshold: float = 0.80
    high_weightage_share: float = 0.22
    medium_weightage_share: float = 0.14
    min_chars_for_digital_pdf: int = 120

    @property
    def state_dir(self) -> Path:
        return self.repo_root / "state"

    @property
    def manifest_path(self) -> Path:
        """Legacy monolithic manifest path, retained for migration reads."""
        return self.state_dir / "manifest.json"

    @property
    def manifest_dir(self) -> Path:
        return self.state_dir / "manifest"

    @property
    def syllabi_raw_dir(self) -> Path:
        return self.repo_root / "syllabi" / "raw"

    @property
    def syllabi_parsed_dir(self) -> Path:
        return self.repo_root / "syllabi" / "parsed"

    @property
    def web_data_dir(self) -> Path:
        return self.repo_root / "web" / "public" / "data"

    @property
    def search_stubs_dir(self) -> Path:
        return self.repo_root / "web" / "public" / "search-docs"

    @classmethod
    def from_env(cls, repo_root: Path | None = None) -> PipelineConfig:
        root = repo_root or Path(__file__).resolve().parents[3]
        return cls(
            repo_root=root,
            ftp_host=os.getenv("FTP_HOST", "103.220.82.76"),
            ftp_fallback_host=os.getenv("FTP_FALLBACK_HOST", "172.16.191.17"),
            ftp_port=int(os.getenv("FTP_PORT", "21")),
            ftp_user=os.getenv("FTP_USER", "anonymous"),
            ftp_password=os.getenv("FTP_PASSWORD", "anonymous@example.com"),
            ftp_timeout=int(os.getenv("FTP_TIMEOUT", "20")),
            github_repo=os.getenv("GITHUB_REPOSITORY", "deveshbaderiya/rbu-rcoem-pyq-archive"),
            site_base_path=os.getenv("VITE_BASE_PATH", "/projects/1249/"),
        )


SUPPORTED_EXTENSIONS = {".pdf"}

PROGRAM_SLUGS = {
    "B. E": "be",
    "B.E": "be",
    "BE": "be",
    "M. TECH": "mtech",
    "M.TECH": "mtech",
    "MTECH": "mtech",
    "BBA": "bba",
    "BCA": "bca",
    "MBA": "mba",
    "MBA(INTEGRATED)": "mba-int",
    "MCA": "mca",
    "RBU MBA": "rbu-mba",
    "RBU MCA": "rbu-mca",
}
