import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'

// Paper form scan: photo → review → the intake form is filled for the nurse; nothing is triaged.
// fixtures/form.jpg is a synthetic photo of the printed form (staff vitals 150/92, 104, 37.0, SpO2 95,
// 68 kg; 58 M, chest pain + breathing, 2 days),
// so this passes on mocks and, with E2E_REAL=1, against the real offline reader.
const FORM = fileURLToPath(new URL('./fixtures/form.jpg', import.meta.url))

test('scan paper form → review → fill intake form', async ({ page }) => {
  await page.goto('/console')
  await page.getByRole('button', { name: 'Scan paper form' }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog.getByTestId('scan-plan')).toContainText('Read on this device (offline)')

  await dialog.getByLabel('Take a photo or choose a file').setInputFiles(FORM)
  await expect(dialog.getByRole('heading', { name: 'Check what was read' })).toBeVisible()
  await expect(dialog.locator('[data-field="age_years"]')).toContainText('58')

  let triaged = false
  page.on('request', (r) => { if (r.url().includes('/api/triage')) triaged = true })
  await dialog.getByRole('button', { name: 'Fill intake form' }).click()

  await expect(dialog).toBeHidden()
  await expect(page.getByLabel('Age (years)')).toHaveValue('58')
  await expect(page.locator('#chief_complaint')).toHaveValue(/^chest pain, struggling to breathe for 2 days/)
  await expect(page.getByLabel('Known conditions')).toHaveValue('diabetes')
  // Staff vitals from the form; all present, so focus goes straight to Triage (nothing is submitted).
  await expect(page.getByLabel('SpO2 (%)')).toHaveValue('95')
  await expect(page.getByLabel('BP systolic (mmHg)')).toHaveValue('150')
  await expect(page.getByRole('button', { name: /^Triage/ })).toBeFocused()
  await expect(page.locator('[data-sonner-toast]').filter({ hasText: 'Filled from paper form' })).toBeVisible()
  expect(triaged).toBe(false)
})
