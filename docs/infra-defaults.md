# Infra Defaults (Cost-Optimized)

These defaults prioritize low cost while keeping good performance for a small team.

- Compute: Hetzner Cloud shared vCPU instances (CX series)
- Object storage: Cloudflare R2 (S3-compatible)
- Database: Postgres (self-hosted initially; can move to managed later)
- Queue: Redis

All components are replaceable without code changes because the API uses S3-compatible storage and standard Postgres drivers.
