"""Serve the prebuilt frontend and Python backend on Render's single HTTP port."""
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from bloomcart.config.deployment import render_environment


if __name__ == "__main__":
    try:
        env = render_environment(os.environ, runtime=True)
        if not Path(env["GOOGLE_APPLICATION_CREDENTIALS"]).is_file():
            raise ValueError("Add firebase-service-account.json to Render Secret Files before deploying.")
        if not (ROOT / ".web/build/client/index.html").is_file():
            raise ValueError("Frontend build missing. Deploy using the committed Dockerfile.")
    except ValueError as error:
        raise SystemExit(str(error)) from None
    os.environ.update(env)
    os.chdir(ROOT)
    import uvicorn
    uvicorn.run("bloomcart.backend.asgi:create_app", factory=True, host="0.0.0.0", port=int(env["PORT"]),
                workers=1, proxy_headers=True, forwarded_allow_ips="*")
