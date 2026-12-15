import { expect, test } from '@playwright/test'

// Part D spec "Tests": the one end-to-end flow a judge would click through.
// Mock state lives in the page, so the test moves between pages with in-app links, not page.goto.
test('console → audit → rules → safety', async ({ page }) => {
  await page.goto('/console')
  await expect(page.getByRole('heading', { name: 'Nurse console' })).toBeVisible()

  // Load demo case 1 (Alt+1) and triage it.
  await page.getByLabel('Age (years)').waitFor()
  // Demo cases arrive asynchronously; retry the shortcut until the form fills.
  await expect(async () => {
    await page.keyboard.press('Alt+1')
    await expect(page.locator('#chief_complaint')).not.toHaveValue('', { timeout: 500 })
  }).toPass()
  await page.getByRole('button', { name: /^Triage/ }).click()

  const result = page.locator('#result')
  await expect(result.getByLabel('Escalation rules fired')).toBeVisible()
  await expect(result.locator('[data-level="1"]').first()).toBeVisible()

  // Accept writes an audit row for this visit.
  await result.getByRole('button', { name: 'Accept' }).click()
  const toast = page.locator('[data-sonner-toast]').filter({ hasText: 'Accepted' })
  await expect(toast).toBeVisible()
  const visitId = ((await toast.locator('[data-description]').textContent()) ?? '').split(' · ')[0]
  expect(visitId).toBeTruthy()

  await page.getByRole('navigation', { name: 'Main' }).first().getByRole('link', { name: 'Audit' }).click()
  const row = page.getByRole('row').filter({ hasText: visitId! }).filter({ hasText: 'accept' })
  await expect(row.first()).toBeVisible()

  // Rules: SpO2 88 floors the case at Level 2.
  await page.getByRole('navigation', { name: 'Main' }).first().getByRole('link', { name: 'Rules' }).click()
  await page.getByRole('button', { name: 'SpO2 88' }).click()
  const out = page.locator('[aria-live="polite"]').filter({ hasText: 'Floor' })
  await expect(out.locator('[data-level="2"]').first()).toBeVisible()

  // Safety: the emergency recall headline is on screen.
  await page.getByRole('navigation', { name: 'Main' }).first().getByRole('link', { name: 'Safety' }).click()
  await expect(page.getByRole('region', { name: 'Emergency recall' })).toContainText('%')
})
