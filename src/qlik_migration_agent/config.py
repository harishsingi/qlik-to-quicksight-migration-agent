"""Configuration, kept separate from logic and loaded from JSON."""
import json
from dataclasses import dataclass, field
from pathlib import Path

from .exceptions import MigrationError

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "agent.json"
DEFAULT_KB_DIR = REPO_ROOT / "kb"
DEFAULT_INVENTORY_PATH = REPO_ROOT / "examples" / "qlik_inventory.json"


@dataclass(frozen=True)
class Config:
    retire_max_monthly_views: int = 20
    complexity_weights: dict = field(default_factory=lambda: {
        "per_visual": 5, "per_expression": 4, "per_set_analysis": 8,
        "per_unsupported": 15, "per_connection": 3})
    band_thresholds: dict = field(default_factory=lambda: {"medium": 35, "high": 65})
    llm_backend: str = "deterministic"
    require_human_approval: bool = True
    deploy_dry_run_only: bool = True
    kb_dir: Path = DEFAULT_KB_DIR

    def band_for(self, score: int) -> str:
        if score >= int(self.band_thresholds["high"]):
            return "high"
        if score >= int(self.band_thresholds["medium"]):
            return "medium"
        return "low"


def load_config(path=None) -> Config:
    """Load config from JSON; fall back to defaults when no file is given."""
    if path is None:
        return Config()
    p = Path(path)
    if not p.exists():
        raise MigrationError(f"config file not found: {p}")
    d = json.loads(p.read_text())
    return Config(
        retire_max_monthly_views=int(d.get("retire_max_monthly_views", 20)),
        complexity_weights=d.get("complexity_weights") or Config().complexity_weights,
        band_thresholds=d.get("band_thresholds") or Config().band_thresholds,
        llm_backend=str(d.get("llm_backend", "deterministic")),
        require_human_approval=bool(d.get("require_human_approval", True)),
        deploy_dry_run_only=bool(d.get("deploy_dry_run_only", True)),
    )
