import os
import secrets
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass
class Settings:
    app_name: str
    demo: bool
    token: str
    client_id: str
    client_secret: str
    guild_id: int
    staff_roles: list[int]
    public_url: str
    public_view: bool
    host: str
    port: int
    data_dir: Path
    secret: str
    claude_key: str = ""
    claude_model: str = "claude-opus-5-6"


def load(demo=False) -> Settings:
    load_dotenv()
    env = lambda key, default="": os.environ.get(key, "").strip() or default
    data = Path(env("DATA_DIR", "data"))
    data.mkdir(parents=True, exist_ok=True)
    port = int(env("PORT", "8000"))
    if not demo:
        need = ("DISCORD_TOKEN", "DISCORD_CLIENT_ID", "DISCORD_CLIENT_SECRET", "GUILD_ID")
        missing = [k for k in need if not env(k)]
        if missing:
            raise SystemExit(f"Missing from .env: {', '.join(missing)}. See README.md, "
                             "or try it without Discord: python -m inhouse --demo")
        if not env("GUILD_ID").isdigit():
            raise SystemExit("GUILD_ID in .env must be the server's numeric ID.")
    try:
        staff = [int(x) for x in env("STAFF_ROLE_ID").replace(",", " ").split()]
    except ValueError:
        raise SystemExit("STAFF_ROLE_ID must be role IDs, separated by commas.") from None
    secret = env("SECRET_KEY")
    if not secret:
        path = data / "secret.key"
        if not path.exists():
            path.write_text(secrets.token_urlsafe(48))
        secret = path.read_text().strip()
    return Settings(
        app_name=env("APP_NAME", "6Mans"), demo=demo, token=env("DISCORD_TOKEN"),
        client_id=env("DISCORD_CLIENT_ID"), client_secret=env("DISCORD_CLIENT_SECRET"),
        guild_id=int(env("GUILD_ID", "0")) if not demo else 0, staff_roles=staff,
        public_url=env("PUBLIC_URL", f"http://localhost:{port}").rstrip("/"),
        public_view=env("PUBLIC_VIEW").lower() in ("1", "true", "yes"),
        # Demo mode lets anyone sign in as anyone, so it never leaves this computer.
        host="127.0.0.1" if demo else env("HOST", "127.0.0.1"), port=port, data_dir=data, secret=secret,
        claude_key=env("ANTHROPIC_API_KEY"), claude_model=env("SCOREBOARD_MODEL", "claude-opus-5-6"))
