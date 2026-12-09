# lance le serveur web local d'analyse de regimes et portefeuille avec uvicorn
import os
from pathlib import Path
import uvicorn

from api.security import load_local_env, parse_int_env


# demarre uvicorn sur l'hote et le port configures localement ou par l'hebergeur cloud
def main():
    root_dir = Path(__file__).resolve().parent
    load_local_env(root_dir, root_dir / "static")
    host = os.environ.get("APP_HOST", "127.0.0.1").strip() or "127.0.0.1"
    port_var = "APP_PORT" if os.environ.get("APP_PORT", "").strip() else "PORT"
    port = parse_int_env(port_var, 8000, 1, 65535, clamp=False)
    uvicorn.run("api.server:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    main()
