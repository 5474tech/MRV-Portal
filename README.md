# MRV Portal

## Windows preview
Install Python 3.12, run `python -m pip install -r pprp/requirements.txt` and open Start-PPRP.cmd. A fresh local database prints the first admin password in the private terminal. Keep Codespaces port 5051 private.

## HTTPS deployment
Use a Python host with a persistent local disk and TLS reverse proxy. Run one instance for SQLite. GitHub stores source and OneDrive stores backups. Neither runs this server.

1. Build with `python -m pip install -r pprp/requirements.txt`.
2. Mount a writable persistent directory outside the source tree and set PPRP_DATA_DIR to its absolute path. For migration, extract the private backup there before startup. Confirm weather.db is directly inside that directory. Stop the existing server before replacing any data and back up existing files first.
3. Set SECRET_KEY to a stable random secret of 32 or more characters and PPRP_ADMIN_PASSWORD to a unique secret of at least 16 characters using host secrets. The password only initializes an empty users table. Restored accounts keep their passwords.
4. Start with `python pprp/serve.py`. Default bind is 127.0.0.1 on PORT or 5051. Set HOST to 0.0.0.0 only inside a private network behind the HTTPS proxy. Check /login over HTTPS. Secure cookies require HTTPS.
5. Verify restored counts and templates before switching users over. Keep the live database outside sync folders. Restrict private backup access to authorized staff. Never commit data or secrets.

## Windows desktop
For a new laptop, use Setup-Laptop-Baru.cmd from the private OneDrive Deploy folder alongside the base archive MRV-Portal-ceba906.zip and the sibling Backup-Sulit directory. It restores the latest backup into a new workspace and installs PySide6. Existing workspaces keep their database. The Desktop shortcut starts workspace.py with pythonw. Backup-MRV.cmd makes a verified private snapshot. The export scripts write mobile summaries to OneDrive. Keep these files private.
