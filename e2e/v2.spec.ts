import { expect, test, type Page } from '@playwright/test'

const click = (page: Page, name: string) => page.getByRole('button', { name, exact: true }).click()

async function openBaseline(page: Page) {
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Placement exam readiness' })).toBeVisible()
  await page.getByLabel('Snapshot', { exact: true }).selectOption({ label: 'Baseline' })
  await expect(page.getByText('Ready', { exact: true })).toBeVisible()
}

test('change gate finds hidden return-route regression, replays and retests', async ({ page }) => {
  await openBaseline(page)
  await click(page, 'Change gate')
  await expect(page.getByRole('heading', { name: 'Network change gate' })).toBeVisible()
  await click(page, 'Validate change')
  await expect(page.getByRole('heading', { name: 'BLOCK', exact: true })).toBeVisible()
  const summary = page.locator('.gateMetrics')
  await expect(summary).toContainText('7/7')
  await expect(summary).toContainText('4')
  const primary = page.locator('.matrixRow').filter({ hasText: /Link failure · Primary/ })
  await expect(primary).toContainText('7/7')
  await expect(primary).toContainText('3/7')
  await primary.click()
  await expect(page.getByRole('region', { name: 'Selected scenario evidence' })).toContainText(
    'Return path failed',
  )
  if (process.env.RP_SCREENSHOTS) {
    await page.evaluate(() => document.fonts.ready)
    await page.screenshot({
      path: 'docs/images/v2-gate.png',
      fullPage: true,
      animations: 'disabled',
    })
  }
  const file = page.waitForEvent('download')
  await click(page, 'Export JSON')
  expect((await file).suggestedFilename()).toBe('routeproof-change-gate.json')
  const pdf = await page.pdf({ format: 'A4', printBackground: true })
  expect(pdf.subarray(0, 4).toString()).toBe('%PDF')
  await click(page, 'Open proposed trace')
  await expect(page.getByText(/4 regressions/)).toBeVisible()
  await expect(page.getByText('Selected path', { exact: true })).toBeVisible()
  await page.getByLabel('Path direction').selectOption('reverse')
  await expect(page.getByText('Affected path', { exact: true })).toBeVisible()
  await click(page, 'Next hop')
  await expect(page.locator('.playbackText')).toContainText('Hop 1/')
  await click(page, 'Next hop')
  await expect(page.locator('.playbackText')).toContainText('Hop 2/')
  await click(page, 'Next hop')
  await expect(page.locator('.playbackText')).toContainText('Return path failed')
  await click(page, 'Change gate')
  await click(page, 'Retest correction')
  await expect(
    page.getByText(/Correction evaluated against the selected fault coverage/),
  ).toBeVisible()
  await expect(page.locator('.gateMetrics').getByText('Blocking scenarios')).toBeVisible()
  await expect(page.locator('.gateMetrics').getByText('0', { exact: true }).first()).toBeVisible()
})

test('workbench imports a Cisco configuration and validates IPv6 and OSPF examples', async ({
  page,
}) => {
  await openBaseline(page)
  await click(page, 'Workbench')
  await expect(page.getByRole('heading', { name: 'Topology workbench' })).toBeVisible()
  await click(page, 'Cisco import')
  await click(page, 'Load campus Core example')
  await click(page, 'Import configuration')
  await expect(page.getByRole('heading', { name: 'Device inspector' })).toBeVisible()
  await click(page, 'Compare with gate')
  await click(page, 'Validate change')
  await expect(page.getByRole('heading', { name: 'BLOCK', exact: true })).toBeVisible()
  await click(page, 'Workbench')
  await page.getByLabel('Load sample').selectOption('ipv6')
  await expect(page.getByLabel('IP / CIDR').first()).toHaveValue(/:/)
  await click(page, 'Validate draft')
  await expect(page.getByText('Ready', { exact: true })).toBeVisible()
  await click(page, 'Workbench')
  await page.getByLabel('Load sample').selectOption('ospf')
  await expect(page.getByRole('button', { name: /Inspect.*router/i }).first()).toBeVisible()
  await click(page, 'Validate draft')
  await expect(page.getByText('Ready', { exact: true })).toBeVisible()
  await page
    .getByRole('button', { name: /Inspect.*router/i })
    .first()
    .click()
  await expect(page.getByRole('dialog')).toContainText('Active forwarding entries')
})

test('combine physical outages and use dark mobile gate', async ({ page }) => {
  await openBaseline(page)
  await click(page, 'Simulate failure')
  await page.getByLabel('Failure type').selectOption('link')
  await page.getByRole('combobox', { name: 'Target', exact: true }).selectOption('Primary')
  await click(page, 'Add another fault')
  await page.getByRole('combobox', { name: 'Target', exact: true }).selectOption('Backup')
  await click(page, 'Run simulation')
  await expect(page.locator('.title').getByText(/Combined fault preview/)).toBeVisible()
  await expect(page.getByText(/5 regressions/)).toBeVisible()
  await click(page, 'Change gate')
  await page.setViewportSize({ width: 390, height: 844 })
  await click(page, 'Switch to dark theme')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await click(page, 'Validate change')
  await expect(page.getByRole('heading', { name: 'BLOCK', exact: true })).toBeVisible()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  if (process.env.RP_SCREENSHOTS)
    await page.screenshot({
      path: 'docs/images/v2-mobile.png',
      fullPage: false,
      animations: 'disabled',
    })
})

test('guided demo, dual-fault coverage and service dependency sample', async ({ page }) => {
  await openBaseline(page)
  await click(page, 'Guided demo')
  await click(page, 'Start demo')
  await page.getByLabel('Fault coverage').selectOption('2')
  await click(page, 'Validate change')
  await expect(page.getByRole('heading', { name: 'BLOCK', exact: true })).toBeVisible()
  await expect(page.locator('.gateMetrics')).toContainText('160')
  await click(page, 'Workbench')
  await page.getByLabel('Load sample').selectOption('service-dependency')
  await expect(page.getByText('Application service', { exact: true })).toBeVisible()
  await click(page, 'Validate draft')
  await expect(page.getByText('Ready', { exact: true })).toBeVisible()
  if (process.env.ROUTEPROOF_PUBLIC_DEMO === '1') {
    await click(page, 'Reset demo')
    await expect(page.getByRole('heading', { name: 'Placement exam readiness' })).toBeVisible()
    await expect(page.getByText('Ready', { exact: true })).toBeVisible()
  }
})

test('visual topology edits produce a valid draft', async ({ page }) => {
  await openBaseline(page)
  await click(page, 'Workbench')
  await click(page, 'Router')
  await expect(page.getByLabel('Selected device')).toHaveValue('router-1')
  await click(page, 'Add interface')
  const addresses = page.getByLabel('IP / CIDR')
  await expect(addresses).toHaveCount(2)
  expect(await addresses.nth(0).inputValue()).not.toBe(await addresses.nth(1).inputValue())
  const node = page.getByRole('button', { name: /Inspect router-1, router, up/ })
  const bounds = await node.boundingBox()
  expect(bounds).not.toBeNull()
  if (bounds) {
    await page.mouse.move(bounds.x + bounds.width / 2, bounds.y + bounds.height / 2)
    await page.mouse.down()
    await page.mouse.move(bounds.x + bounds.width / 2 + 35, bounds.y + bounds.height / 2 + 20, {
      steps: 8,
    })
    await page.mouse.up()
  }
  await click(page, 'JSON')
  const raw = JSON.parse(await page.getByLabel('Draft topology JSON').inputValue())
  const router = raw.devices.find((d: { id: string }) => d.id === 'router-1')
  expect(typeof router.x).toBe('number')
  expect(router.interfaces).toHaveLength(2)
  await click(page, 'Apply validated JSON')
  await expect(page.getByRole('heading', { name: 'Device inspector' })).toBeVisible()
})

test('manual interface outage and dependency trace are independently inspectable', async ({
  page,
}) => {
  await openBaseline(page)
  await click(page, 'Simulate failure')
  await page.getByLabel('Failure type').selectOption('interface')
  await page.getByRole('combobox', { name: 'Target', exact: true }).selectOption('edge:primary')
  await click(page, 'Run simulation')
  await expect(page.getByText(/0 regressions · 5 rerouted/)).toBeVisible()
  await click(page, 'Back to snapshot')
  await click(page, 'Workbench')
  await page.getByLabel('Load sample').selectOption('service-dependency')
  await expect(page.getByText('Application service', { exact: true })).toBeVisible()
  await page.getByLabel('Selected device').selectOption('dns')
  await page.getByLabel('Hosted services (comma separated)').fill('')
  await click(page, 'Validate draft')
  await expect(page.getByText('4 failed', { exact: true })).toBeVisible()
  const network = page.getByRole('region', { name: 'Network topology' })
  await network.getByLabel('Trace subject').selectOption('dns:dns')
  await expect(network.locator('.pathText')).toContainText('DNS server')
  await expect(network.getByText('Selected path', { exact: true })).toBeVisible()
  await expect(
    network.getByLabel('Path direction').locator('option[value="reverse"]'),
  ).toBeDisabled()
})

test('workbench keeps JSON drafts, service lists and ACL ordering editable', async ({ page }) => {
  await openBaseline(page)
  await click(page, 'Workbench')
  await page.getByLabel('Selected device').selectOption('lab-a')
  const services = page.getByLabel('Hosted services (comma separated)')
  await services.fill('http,')
  await services.pressSequentially('https')
  await expect(services).toHaveValue('http,https')
  await click(page, 'Add rule')
  await page.getByLabel('Rule action').last().selectOption('permit')
  await click(page, 'Move rule 2 up')
  await expect(page.getByLabel('Rule action').first()).toHaveValue('permit')
  await click(page, 'JSON')
  const editor = page.getByLabel('Draft topology JSON')
  const draft = JSON.parse(await editor.inputValue())
  expect(draft.devices.find((d: { id: string }) => d.id === 'lab-a').services).toEqual([
    'http',
    'https',
  ])
  draft.devices[0].label = 'Renamed lab draft'
  await editor.fill(JSON.stringify(draft, null, 2))
  await click(page, 'Versions')
  await click(page, 'Workbench')
  await expect(page.getByLabel('Draft topology JSON')).toHaveValue(/Renamed lab draft/)
  await click(page, 'Visual')
  await expect(page.getByLabel('Display name')).toHaveValue('Renamed lab draft')
})
