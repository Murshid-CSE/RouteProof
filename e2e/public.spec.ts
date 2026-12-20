import { expect, test } from '@playwright/test'

test.skip(
  process.env.ROUTEPROOF_PUBLIC_DEMO !== '1',
  'Requires the public demo.',
)

test('visitors can try faults and use their own report history', async ({
  page,
}) => {
  await page.goto('/')
  await expect(page.getByText('Public demo', { exact: true })).toBeVisible()
  await expect(page.getByLabel('Snapshot', { exact: true })).toContainText(
    'Baseline',
  )
  await expect(page.getByText('Ready', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'New project' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Versions', exact: true }).click()
  await expect(
    page.getByText('Transit VLAN mismatch', { exact: false }).first(),
  ).toBeAttached()
  await expect(page.getByRole('button', { name: 'New snapshot' })).toHaveCount(
    0,
  )
  await page.getByRole('button', { name: 'Topology', exact: true }).click()
  await page
    .getByRole('button', { name: 'Simulate failure', exact: true })
    .click()
  await page.getByRole('combobox', { name: 'Failure type' }).selectOption('dns')
  await page.getByRole('combobox', { name: 'Target' }).selectOption('dns')
  await page
    .getByRole('button', { name: 'Run simulation', exact: true })
    .click()
  await expect(page.getByText(/2 regressions · 0 rerouted/)).toBeVisible()
  await expect(
    page.getByRole('button', { name: 'Save as snapshot' }),
  ).toHaveCount(0)
  await page.getByRole('button', { name: 'Reports', exact: true }).click()
  await page.getByRole('button', { name: 'View report' }).click()
  await expect(page.getByText(/2 regressions · 0 rerouted/)).toBeVisible()
  await page.reload()
  await page.getByRole('button', { name: 'Reports', exact: true }).click()
  await expect(page.getByRole('button', { name: 'View report' })).toHaveCount(0)
})
