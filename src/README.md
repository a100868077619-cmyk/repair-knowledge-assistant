# Source Entry Map

This repository does not use a single `src/` tree today. Real source code is
split by deployable boundary:

- `../apps/`: browser-facing apps.
- `../services/`: API, workers, and cloud function services.
- `../packages/`: reusable Python packages and contracts.
- `../infra/`: cloud deployment and Aliyun loop tooling.

This folder exists as a left-sidebar navigation anchor for new sessions. Do not
move existing source code here without a deliberate import/path migration plan.

