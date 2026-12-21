const { execSync } = require('node:child_process');

// When the running version was merged, shown in the nav as "Updated ...". Read once at start-up.
function lastUpdate() {
  try {
    return execSync('git log -1 --format=%cI', { encoding: 'utf8' }).trim();
  } catch {
    return '';
  }
}

/** @type {import('next').NextConfig} */
const nextConfig = {
  env: { NEXT_PUBLIC_APP_UPDATED: lastUpdate() },
  // The reel templates ship as TypeScript source from the workspace.
  transpilePackages: ['@content-lab/reel-templates'],
  // The render service runs Remotion's own webpack + headless Chrome; keep them out of
  // Next's server bundle and load them from node_modules at runtime.
  serverExternalPackages: ['@remotion/renderer', '@remotion/bundler'],
};
module.exports = nextConfig;
