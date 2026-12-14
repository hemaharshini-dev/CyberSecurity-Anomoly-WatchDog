# SentinelOps frontend

Use Node.js 22. The [Windows and WSL guide](../docs/WSL_GUIDE.md) covers the full application.
The frontend uses React, Rsbuild and Jest. Run these commands in this directory
for frontend-only work.

```bash
npm ci
npm audit
npm audit --omit=dev
npm test -- --runInBand
npm run build
npm start
```

The dev server binds to 127.0.0.1:3000. Stop the full launcher before starting
a standalone server. The API must be running on port 5000 for sign-in.
The optimized site is written to `build/`. Only use the backend environment
file for credentials.

## Maintenance

Keep the lockfile in version control. The glob and minimatch overrides
cover the Jest dependency tree. Before removing or updating either pin,
inspect `npm ls glob minimatch`, run both audits and check test discovery
and coverage with `npm test -- --runInBand --coverage`. The application
does not import either utility.

The SWC Jest transform accepts JSX in .js files. Rsbuild injects the
generated assets into public/index.html. Builds no longer run the former
Create React App ESLint pass. Use the full WSL verification and live smoke
test when changing build tools.
