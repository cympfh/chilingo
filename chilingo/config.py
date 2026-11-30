import os
from dataclasses import dataclass
from pathlib import Path

V1_DROPBOX_URL = (
    "https://www.dropbox.com/scl/fi/b1bxhq60uomcnt4s9e0u5/chilingo.toml"
    "?rlkey=8nc6em3grkv34p1hlgzuzwuuj&st=6bb6bvf3&dl=1"
)


@dataclass
class Settings:
    data_dir: Path
    token: str
    seed_url: str
    static_dir: Path
    xai_api_key: str = ""

    @property
    def db_path(self) -> Path:
        return self.data_dir / "chilingo.db"

    @property
    def audio_dir(self) -> Path:
        return self.data_dir / "audio"


def load_settings() -> Settings:
    return Settings(
        data_dir=Path(os.environ.get("CHILINGO_DATA_DIR", "./data")),
        token=os.environ.get("CHILINGO_TOKEN", ""),
        seed_url=os.environ.get("CHILINGO_SEED_URL", V1_DROPBOX_URL),
        static_dir=Path(
            os.environ.get(
                "CHILINGO_STATIC_DIR",
                str(Path(__file__).resolve().parent.parent / "frontend" / "dist"),
            )
        ),
        xai_api_key=os.environ.get("XAI_API_KEY", ""),
    )
