import { defineConfig } from '@playwright/test';
export default defineConfig({testDir:'./tests',timeout:60000,expect:{timeout:30000},use:{baseURL:'http://localhost:8503',launchOptions:{executablePath:process.env.CHROME_BIN || '/usr/bin/google-chrome',args:['--no-sandbox']}}});
