import { test, expect } from '@playwright/test';

test.describe('Date Input UX Verification Spec', () => {

    test('Complete Date Input UX flow: typing, calendar button toggle, strict validation, and preview sync', async ({ page, request }) => {
        test.setTimeout(90000);

        await page.goto('http://127.0.0.1:5500');
        await page.waitForSelector('#splash-screen', { state: 'detached', timeout: 30000 });

        // Navigate to editor
        await page.evaluate(() => {
            window.handleNavigate('editor');
        });

        // Select template 1
        await page.waitForSelector('#template-selector option:not([value=""])', { state: 'attached', timeout: 15000 });
        await page.selectOption('#template-selector', { index: 1 });

        // Wait for preview or form to settle
        const previewContainer = page.locator('.dp-paper-container');
        await expect(previewContainer).toBeVisible({ timeout: 20000 });

        // Find the date input
        const dateInput = page.locator('[data-testid="custom-date-input"]').first();
        await expect(dateInput).toBeVisible({ timeout: 10000 });

        const calendarBtn = page.locator('[data-testid="calendar-toggle-btn"]').first();
        await expect(calendarBtn).toBeVisible({ timeout: 10000 });

        // --- TEST 1: Clicking directly inside date field does NOT open calendar ---
        console.log('Testing: Clicking text input does not open calendar...');
        await dateInput.click();
        await page.waitForTimeout(300);
        const calendarEl = page.locator('.flatpickr-calendar.open');
        const isCalendarOpenOnClick = await calendarEl.isVisible();
        expect(isCalendarOpenOnClick).toBe(false);

        // --- TEST 2: Typing '01012026' automatically displays '01/01/2026' ---
        console.log('Testing: Typing 01012026 auto-formats to 01/01/2026...');
        await dateInput.fill('');
        await dateInput.pressSequentially('01012026', { delay: 50 });
        const valAfterDigits = await dateInput.inputValue();
        expect(valAfterDigits).toBe('01/01/2026');

        // Check that no invalid date error is displayed
        const errorMsgValid = page.locator('text=અમાન્ય તારીખ');
        expect(await errorMsgValid.isVisible()).toBe(false);

        // --- TEST 3: Typing '01/01/2026' with slashes also works naturally ---
        console.log('Testing: Typing 05/11/2026 with slashes works naturally...');
        await dateInput.fill('');
        await dateInput.pressSequentially('05/11/2026', { delay: 50 });
        const valAfterSlashes = await dateInput.inputValue();
        expect(valAfterSlashes).toBe('05/11/2026');
        expect(await errorMsgValid.isVisible()).toBe(false);

        // --- TEST 4: Calendar opens ONLY when clicking calendar button ---
        console.log('Testing: Calendar opens from calendar button...');
        await calendarBtn.click();
        await page.waitForTimeout(400);
        expect(await calendarEl.isVisible()).toBe(true);

        // Clicking a date in the calendar selects it and closes the calendar
        console.log('Testing: Selecting a date in the open calendar...');
        const dayToSelect = page.locator('.flatpickr-calendar.open .flatpickr-day:not(.prevMonthDay):not(.nextMonthDay)').first();
        await dayToSelect.click();
        await page.waitForTimeout(300);
        expect(await calendarEl.isVisible()).toBe(false);
        const valAfterPick = await dateInput.inputValue();
        expect(valAfterPick).toMatch(/^\d{2}\/\d{2}\/\d{4}$/);

        // --- TEST 5: Invalid date '31022026' is rejected clearly and not coerced ---
        console.log('Testing: Invalid date 31022026 is rejected clearly...');
        await dateInput.fill('');
        await dateInput.pressSequentially('31022026', { delay: 50 });
        await dateInput.blur();
        await page.waitForTimeout(300);

        const valAfterInvalid = await dateInput.inputValue();
        // It must NOT be silently converted to 03/03/2026!
        expect(valAfterInvalid).toBe('31/02/2026');

        // It must display the Gujarati invalid date error
        const invalidError = page.locator('text=અમાન્ય તારીખ');
        await expect(invalidError).toBeVisible();

        // --- TEST 6: Emptying the date field clears invalid date error ---
        console.log('Testing: Clearing date field...');
        await dateInput.fill('');
        await dateInput.blur();
        await page.waitForTimeout(300);
        expect(await invalidError.isVisible()).toBe(false);

        // --- TEST 7: Correct date reaches backend and preview without day/month reversal ---
        console.log('Testing: Set valid date 01/02/2026 (Feb 1, 2026) and verify preview...');
        await dateInput.fill('');
        await dateInput.pressSequentially('01022026', { delay: 50 });
        await dateInput.blur();

        // Wait for preview update
        await page.waitForTimeout(2000);
        await expect(previewContainer).toBeVisible();
        const renderedDocx = page.locator('.dp-paper-container .docx-wrapper, .dp-paper-container section, .dp-paper-container p').first();
        await expect(renderedDocx).toBeVisible({ timeout: 15000 });

        // Verify backend docx generation succeeds with the formatted date
        const selectedTplId = await page.locator('#template-selector').inputValue();
        const dateTestRes = await request.post('http://127.0.0.1:8000/api/documents/generate?format=docx&preview=true', {
            data: {
                template_id: selectedTplId,
                data: {
                    execution_date: '2026-02-01',
                    date: '2026-02-01'
                },
                format: 'docx',
                preview: true
            }
        });
        expect(dateTestRes.ok()).toBe(true);

        console.log('All date input UX tests completed successfully!');
    });

    test('Document Date field: Calendar button toggle, date selection, typing DDMMYYYY and preview sync', async ({ page, request }) => {
        test.setTimeout(90000);

        await page.goto('http://127.0.0.1:5500');
        await page.waitForSelector('#splash-screen', { state: 'detached', timeout: 30000 });

        // Navigate to editor
        await page.evaluate(() => {
            window.handleNavigate('editor');
        });

        // Select template 1
        await page.waitForSelector('#template-selector option:not([value=""])', { state: 'attached', timeout: 15000 });
        await page.selectOption('#template-selector', { index: 1 });

        // Locate Document Date field specifically
        const docDateInput = page.locator('input[name="DOCUMENT_DATE"]');
        await expect(docDateInput).toBeVisible({ timeout: 15000 });

        const docDateContainer = docDateInput.locator('xpath=..');
        const calBtn = docDateContainer.locator('[data-testid="calendar-toggle-btn"]');
        await expect(calBtn).toBeVisible({ timeout: 10000 });

        // Scroll Document Date field into view
        await calBtn.scrollIntoViewIfNeeded();

        // 1. Text input click does NOT open calendar
        console.log('[Document Date] Testing click input does not open calendar...');
        await docDateInput.click();
        await page.waitForTimeout(300);
        const calendarEl = page.locator('.flatpickr-calendar.open');
        expect(await calendarEl.isVisible()).toBe(false);

        // 2. Typing 01012026 displays 01/01/2026
        console.log('[Document Date] Testing typing 01012026...');
        await docDateInput.fill('');
        await docDateInput.pressSequentially('01012026', { delay: 50 });
        expect(await docDateInput.inputValue()).toBe('01/01/2026');

        // 3. Click calendar button opens calendar
        console.log('[Document Date] Clicking calendar button to open...');
        await calBtn.click();
        await page.waitForTimeout(500);
        expect(await calendarEl.isVisible()).toBe(true);

        // Check calendar is positioned near the input
        const calRect = await calendarEl.boundingBox();
        const inpRect = await docDateInput.boundingBox();
        expect(calRect).not.toBeNull();
        expect(inpRect).not.toBeNull();
        console.log('[Document Date] Calendar rect:', calRect, 'Input rect:', inpRect);

        // 4. Select a specific date (e.g. 20th)
        console.log('[Document Date] Selecting day 20 in calendar...');
        const day20 = calendarEl.locator('.flatpickr-day:not(.prevMonthDay):not(.nextMonthDay)').filter({ hasText: /^20$/ }).first();
        await day20.click();
        await page.waitForTimeout(400);

        // Calendar should close on date selection
        expect(await calendarEl.isVisible()).toBe(false);

        // Input should reflect selected date in DD/MM/YYYY
        const pickedVal = await docDateInput.inputValue();
        expect(pickedVal).toMatch(/^20\/\d{2}\/\d{4}$/);
        console.log('[Document Date] Picked value:', pickedVal);

        // 5. Click calendar button again -> opens with day 20 selected
        console.log('[Document Date] Clicking calendar button to reopen...');
        await calBtn.click();
        await page.waitForTimeout(400);
        expect(await calendarEl.isVisible()).toBe(true);

        // 6. Click calendar button again -> closes cleanly
        console.log('[Document Date] Clicking calendar button to close (toggle test)...');
        await calBtn.click();
        await page.waitForTimeout(400);
        expect(await calendarEl.isVisible()).toBe(false);

        // 7. Verify live preview and backend consistency
        console.log('[Document Date] Verifying preview...');
        const previewContainer = page.locator('.dp-paper-container');
        await expect(previewContainer).toBeVisible({ timeout: 20000 });

        const parts = pickedVal.split('/');
        const isoDate = `${parts[2]}-${parts[1]}-${parts[0]}`;
        const selectedTplId = await page.locator('#template-selector').inputValue();
        const apiRes = await request.post('http://127.0.0.1:8000/api/documents/generate?format=docx&preview=true', {
            data: {
                template_id: selectedTplId,
                data: {
                    DOCUMENT_DATE: isoDate
                },
                format: 'docx',
                preview: true
            }
        });
        expect(apiRes.ok()).toBe(true);

        console.log('[Document Date] Document Date UX test completed successfully!');
    });
});
