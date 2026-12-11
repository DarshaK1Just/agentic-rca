import { test, expect } from '@playwright/test';

test('real investigation, evidence, tenant overview, history and export', async ({ page }) => {
  const errors:string[]=[]; page.on('pageerror',error=>errors.push(error.message));
  await page.goto('/');
  const app=page.frameLocator('iframe');
  await app.getByRole('button',{name:'Investigate',exact:true}).click();
  await app.getByRole('button',{name:'Event trace',exact:true}).click();
  await expect(app.getByText('Leading hypothesis',{exact:true})).toBeVisible();
  await expect(app.getByText(/3252/).first()).toBeVisible();
  const download=page.waitForEvent('download');
  await app.getByRole('button',{name:'Export trace'}).click();
  expect((await download).suggestedFilename()).toMatch(/json$/);
  await app.getByRole('button',{name:'Tenant overview',exact:true}).click();
  await expect(app.locator('tbody tr')).toHaveCount(9);
  await app.getByRole('button',{name:'Engine settings',exact:true}).click();
  await expect(app.getByText('Evidence safeguards',{exact:true})).toBeVisible();
  expect(errors).toEqual([]);
});

test('mobile layout fits and navigation works',async({page})=>{
  await page.setViewportSize({width:390,height:844});await page.goto('/');
  const app=page.frameLocator('iframe');
  await expect(app.getByRole('button',{name:'Investigate',exact:true})).toBeVisible();
  const frame=page.frames().find(f=>f.url().includes('/component/'))!;
  expect(await frame.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
  await app.getByRole('button',{name:'Tenant overview',exact:true}).click();
  await expect(app.locator('tbody tr')).toHaveCount(9);
});

test('uploads stay private to a session', async ({page,browser})=>{
  await page.goto('/');const app=page.frameLocator('iframe');
  await app.locator('input[type=file]').setInputFiles({name:'qa-isolated.log',mimeType:'text/plain',buffer:Buffer.from('2026-05-26 12:00:00.000 [TENANT-QA] ERROR qa.Component - QA timeout\n')});
  await expect(app.getByText('qa-isolated',{exact:true})).toBeVisible();
  const other=await browser.newPage();await other.goto('/');
  await expect(other.frameLocator('iframe').getByRole('button',{name:'Investigate',exact:true})).toBeVisible();
  await expect(other.frameLocator('iframe').getByText('qa-isolated',{exact:true})).toHaveCount(0);
  await other.close();
});

for (const width of [768,1440,2720]) {
  test(`responsive and keyboard controls at ${width}px`,async({page})=>{
    await page.setViewportSize({width,height:1000});await page.goto('/');
    const app=page.frameLocator('iframe');
    await expect(app.getByRole('button',{name:'Investigate',exact:true})).toBeVisible();
    const frame=page.frames().find(f=>f.url().includes('/component/'))!;
    expect(await frame.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBeTruthy();
    await expect(app.getByRole('button',{name:'Investigate',exact:true})).toBeEnabled();
    await app.getByRole('button',{name:'Investigate',exact:true}).focus();
    await expect(app.getByRole('button',{name:'Investigate',exact:true})).toBeFocused();
    await page.keyboard.press('Enter');
    await app.getByRole('button',{name:'Event trace',exact:true}).click();
    await expect(app.getByText('Leading hypothesis',{exact:true})).toBeVisible();
  });
}

test('review flags are annotations and reset for a different investigation', async ({page})=>{
  await page.goto('/'); const app=page.frameLocator('iframe');
  await app.getByRole('button',{name:'Investigate',exact:true}).click();
  await app.getByRole('button',{name:'Event trace',exact:true}).click();
  await expect(app.getByRole('heading',{name:'Human review & next checks'})).toBeVisible();
  await app.getByLabel('Flag this investigation').selectOption('Needs more evidence');
  await app.getByLabel('Reviewer note').fill('Check capacity before changing settings.');
  await app.getByRole('checkbox',{name:'Confirm tenant, time window, and source coverage'}).check();
  await app.getByRole('button',{name:'Playground',exact:true}).click();
  await app.getByRole('button',{name:'Event trace',exact:true}).click();
  await expect(app.getByLabel('Flag this investigation')).toHaveValue('Needs more evidence');
  await app.getByRole('button',{name:'Playground',exact:true}).click();
  await app.getByRole('button',{name:'Run scenario',exact:true}).nth(1).click();
  await app.getByRole('button',{name:'Event trace',exact:true}).click();
  await expect(app.getByLabel('Flag this investigation')).toHaveValue('Unreviewed');
  await expect(app.getByLabel('Reviewer note')).toHaveValue('');
});

test('charts show actual indexed counts and sampled evidence timing', async ({page})=>{
  await page.goto('/'); const app=page.frameLocator('iframe');
  await app.getByRole('button',{name:'Investigate',exact:true}).click();
  await app.getByRole('button',{name:'Event trace',exact:true}).click();
  await expect(app.getByRole('img',{name:'Timestamp distribution of sampled evidence'})).toBeVisible();
  await expect(app.getByText(/A bounded evidence sample/)).toBeVisible();
  await app.getByRole('button',{name:'Tenant overview',exact:true}).click();
  await expect(app.getByRole('img',{name:'Observed log volume and errors per tenant'})).toBeVisible();
  await expect(app.locator('tbody tr')).toHaveCount(9);
});

test('prepared scenarios recover from an empty corpus and all four complete', async ({page})=>{
  await page.goto('/'); const app=page.frameLocator('iframe');
  await expect(app.getByRole('button',{name:'Investigate',exact:true})).toBeEnabled();
  await app.locator('.file-card input').nth(0).uncheck();
  await expect(app.locator('.file-card input').nth(0)).not.toBeChecked();
  await app.locator('.file-card input').nth(1).uncheck();
  await expect(app.getByRole('button',{name:'Use sample logs',exact:true})).toBeVisible();
  await expect(app.getByRole('button',{name:'Run scenario',exact:true}).first()).toBeEnabled();
  for (const index of [0,1,2,3]) {
    if(index) await app.getByRole('button',{name:'Playground',exact:true}).click();
    await app.getByRole('button',{name:'Run scenario',exact:true}).nth(index).click();
    await expect(app.getByRole('button',{name:'Export trace',exact:true})).toBeVisible();
    await expect(app.locator('.file-card input').nth(0)).toBeChecked();
    await expect(app.locator('.file-card input').nth(1)).toBeChecked();
    await expect(app.locator('.history-item')).toHaveCount(index+1);
  }
});
