import { expect, test, type Page } from '@playwright/test'

const click = (page: Page, name: string) =>
  page.getByRole('button', { name, exact: true }).click()

async function screenshot(page: Page, name: string) {
  if (!process.env.RP_SCREENSHOTS) return
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({
    path: 'docs/images/' + name + '.png',
    fullPage: true,
    animations: 'disabled',
  })
}

async function simulate(page: Page, kind: string, target: string) {
  await click(page, 'Simulate failure')
  await page.getByLabel('Failure type').selectOption(kind)
  await page.getByLabel('Target', { exact: false }).selectOption(target)
  await click(page, 'Run simulation')
  await expect(
    page.getByRole('button', { name: 'Back to snapshot' }),
  ).toBeVisible()
}

test.beforeEach(async ({ page }) => {
  await page.goto('/')
  await expect(
    page.getByRole('heading', { name: 'Placement exam readiness' }),
  ).toBeVisible()
  await page
    .getByLabel('Snapshot', { exact: true })
    .selectOption({ label: 'Baseline' })
  await expect(page.getByText('Ready', { exact: true })).toBeVisible()
  await expect(page.locator('canvas').first()).toBeAttached()
})

test('primary failure preserves five exchanges over the standby', async ({
  page,
}) => {
  await screenshot(page, 'topology')
  await simulate(page, 'link', 'Primary')
  await expect(page.getByText(/0 regressions · 5 rerouted/)).toBeVisible()
  await click(page, 'Back to snapshot')
  await expect(page.getByText('Ready', { exact: true })).toBeVisible()
})

test('rank 64 faults and open a full simulation from rehearsal', async ({
  page,
}) => {
  await click(page, 'Rehearse faults')
  const dialog = page.getByRole('dialog', { name: 'Fault rehearsal' })
  await expect(dialog.getByText(/64 scenarios/)).toBeVisible()
  await screenshot(page, 'rehearsal')
  const download = page.waitForEvent('download')
  await click(page, 'Export JSON')
  expect((await download).suggestedFilename()).toBe('rehearsal-1.json')
  await dialog.getByRole('combobox', { name: 'Fault type', exact: true }).selectOption('link')
  await expect(
    dialog.getByRole('button', { name: /Simulate Link failure/ }),
  ).toHaveCount(11)
  await click(page, 'Simulate Link failure Primary')
  await expect(page.getByText(/0 regressions · 5 rerouted/)).toBeVisible()
})

test('DNS failure is persisted, reopened and downloadable', async ({
  page,
}) => {
  await simulate(page, 'dns', 'dns')
  await expect(page.getByText(/2 regressions · 0 rerouted/)).toBeVisible()
  await screenshot(page, 'impact')
  await page.reload()
  await click(page, 'Reports')
  await page.getByRole('button', { name: 'View report' }).first().click()
  await expect(page.getByText(/2 regressions · 0 rerouted/)).toBeVisible()
  const download = page.waitForEvent('download')
  await click(page, 'JSON report')
  expect((await download).suggestedFilename()).toMatch(/\.json$/)
})

test('mobile layout shows the topology and can run a failure', async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await expect(page.getByText('Lab A → Exam portal').first()).toBeVisible()
  await screenshot(page, 'mobile')
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390)
  await simulate(page, 'switch', 'access')
  await expect(page.getByText(/6 regressions/)).toBeVisible()
})

test('inspect a router, reverse the trace and diagnose a VLAN mismatch', async ({
  page,
}) => {
  await page.getByRole('button', { name: /Inspect Edge R1/ }).click()
  await expect(page.getByRole('dialog')).toContainText('10.42.91.2')
  await click(page, 'Close')
  await page.getByLabel('Path direction').selectOption('reverse')
  await expect(page.locator('.pathText')).toHaveText(/^Exam portal.*CSE Lab A$/)
  await simulate(page, 'vlan', 'core:primary')
  await expect(page.getByText(/5 regressions/)).toBeVisible()
  await click(page, 'Graph analysis')
  await expect(page.getByRole('dialog')).toContainText(
    'Connected components · 1',
  )
  await click(page, 'Close')
  await page.getByText('Lab A → Exam portal', { exact: true }).click()
  await expect(
    page.getByRole('region', { name: 'Policy checks' }),
  ).toContainText('VLAN mismatch')
})

test('malformed JSON, ACL regression, diff and rollback preview', async ({
  page,
}) => {
  await click(page, 'Versions')
  await click(page, 'New snapshot')
  await page.getByLabel('Snapshot name').fill('ACL removed')
  const input = page.getByLabel('Topology JSON')
  const config = JSON.parse(await input.inputValue())
  await input.fill('{')
  await click(page, 'Save snapshot')
  await expect(page.getByRole('alert')).toContainText('Invalid JSON')
  config.rules = []
  await input.fill(JSON.stringify(config))
  await click(page, 'Save snapshot')
  await expect(page.getByText('2 failed', { exact: true })).toBeVisible()
  await click(page, 'Versions')
  await click(page, 'Compare')
  await expect(page.getByText(/2 regressions · 0 rerouted/)).toBeVisible()
  await click(page, 'Back to snapshot')
  await page
    .getByLabel('Snapshot', { exact: true })
    .selectOption({ label: 'ACL removed' })
  await expect(page.getByText('2 failed', { exact: true })).toBeVisible()
  await click(page, 'Versions')
  await click(page, 'Preview rollback')
  await expect(page.getByText(/2 recoveries/)).toBeVisible()
  await click(page, 'Back to snapshot')
  await expect(page.getByText('2 failed', { exact: true })).toBeVisible()
})

test('import a separate project with no policy checks', async ({ page }) => {
  await click(page, 'New project')
  await page.getByLabel('Project name').fill('Empty policy lab')
  await page.getByLabel('Import JSON').setInputFiles({
    name: 'empty.json',
    mimeType: 'application/json',
    buffer: Buffer.from(
      JSON.stringify({
        devices: [
          {
            id: 'a',
            kind: 'switch',
            label: 'Access',
            interfaces: [{ name: 'p' }],
          },
        ],
        links: [],
        checks: [],
      }),
    ),
  })
  await expect(page.getByLabel('Topology JSON')).toHaveValue(/"checks":\[\]/)
  await click(page, 'Create project')
  await expect(page.getByText('Unchecked', { exact: true })).toBeVisible()
  await click(page, 'Reports')
  await expect(page.getByText(/save your first impact report/)).toBeVisible()
})
