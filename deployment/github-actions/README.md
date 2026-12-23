# GitHub Actions Workflows

The CI workflow lives at `.github/workflows/ci.yml` and runs on pull requests and pushes to
`master` and `main`. It splits backend quality checks, unit tests, PostgreSQL integration tests,
MCP contract tests, frontend quality checks, and frontend unit/build checks into parallel jobs.
Playwright runs after those checks pass, followed by Docker validation and image builds.

This repository is Python and TypeScript; it has no Ruby application, `Gemfile`, RuboCop, or
RSpec. Ruff provides the backend lint/format checks and pytest runs the backend tests. Playwright
runs the browser end-to-end suite. This workflow validates changes and builds containers; it does
not deploy them. Deployment targets and procedures are documented in `docs/deployment.md`.
