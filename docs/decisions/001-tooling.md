# 001 Independent application tooling

Each app needs an independent build. Use uv with Python 3.12 for the API and npm for the web app. Commit separate lockfiles. Make provides a common entry point. This keeps each build independent while requiring two toolchains for local checks.
