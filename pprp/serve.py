import os
from waitress import serve

if __name__ == "__main__":
    if len(os.getenv("SECRET_KEY", "")) < 32:
        raise SystemExit("Set SECRET_KEY to at least 32 random characters.")
    if len(os.getenv("PPRP_ADMIN_PASSWORD", "")) < 16:
        raise SystemExit("Set PPRP_ADMIN_PASSWORD to at least 16 characters.")
    if not os.getenv("PPRP_DATA_DIR"):
        raise SystemExit("Set PPRP_DATA_DIR to persistent storage.")
    from app import app
    app.config.update(SESSION_COOKIE_SECURE=True, SESSION_COOKIE_SAMESITE="Lax")
    serve(app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5051")))
