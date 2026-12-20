import { defineConfig } from '@playwright/test'
const baseURL = 'http://127.0.0.1:18766'
const python = process.env.RP_PYTHON || 'python'

export default defineConfig({
  testDir: 'e2e',
  workers: 1,
  reporter: 'list',
  use: {
    baseURL,
    viewport: { width: 1440, height: 900 },
    trace: 'retain-on-failure',
  },
  webServer: {
    command: '"' + python + '" -m e2e.server',
    url: baseURL + '/api/health',
    timeout: 60000,
    reuseExistingServer: false,
  },
})
