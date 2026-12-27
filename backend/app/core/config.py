"""Application settings, loaded from environment / backend/.env."""
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]  # backend/


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BASE_DIR / ".env"), env_file_encoding="utf-8", extra="ignore")

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    osm_nominatim_url: str = "https://nominatim.openstreetmap.org"
    osrm_base_url: str = "https://router.project-osrm.org"
    osm_user_agent: str = "TrafficSense-AI/1.0 (set OSM_USER_AGENT with maintainer contact)"
    gemini_api_key_2: str = ""
    gemini_api_key_3: str = ""
    gemini_keys_independent_quotas: bool = False
    ollama_remote_url: str = ""
    ollama_model: str = ""
    fallback_api_base_url: str = ""
    fallback_api_key: str = ""
    fallback_model: str = ""
    allow_paid_fallback: bool = False
    admin_monitoring_token: str = ""
    root_dir: str = str(BASE_DIR)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173"

    # default congestion thresholds (percentiles of the dataset's own volume distribution)
    congestion_low_pct: float = 50.0
    congestion_high_pct: float = 85.0

    @property
    def root(self) -> Path:
        return Path(self.root_dir)

    @property
    def db_path(self) -> Path:
        return Path(self.root_dir) / "app.db"

    @property
    def datasets_dir(self) -> Path:
        return Path(self.root_dir) / "datasets"

    @property
    def upload_dir(self) -> Path:
        return self.datasets_dir / "uploads"

    @property
    def models_dir(self) -> Path:
        return Path(self.root_dir) / "trained_models"

    @property
    def risk_models_dir(self) -> Path:
        return Path(self.root_dir) / "models"

    @property
    def reports_dir(self) -> Path:
        return Path(self.root_dir) / "reports"

    @property
    def charts_dir(self) -> Path:
        return self.reports_dir / "charts"

    @property
    def sample_path(self) -> Path:
        # bundled sample always lives in backend/datasets, even when ROOT_DIR (data dir) is overridden
        return BASE_DIR / "datasets" / "sample_traffic.csv"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def ensure_dirs(self) -> None:
        for d in (self.datasets_dir, self.upload_dir, self.models_dir, self.risk_models_dir, self.reports_dir, self.charts_dir):
            d.mkdir(parents=True, exist_ok=True)


settings = Settings()
