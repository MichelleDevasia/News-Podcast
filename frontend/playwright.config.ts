import { defineConfig } from '@playwright/test';
export default defineConfig({
 testDir:'./tests', use:{channel:'chrome',baseURL:'http://127.0.0.1:5189'},
 webServer:{command:'npm run dev -- --host 127.0.0.1 --port 5189 --strictPort --bypass-lock',url:'http://127.0.0.1:5189',reuseExistingServer:false}
});
