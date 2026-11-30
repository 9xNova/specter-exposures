VANTA STUDIO WEBSITE

Files:
- index.html — page content and sections
- styles.css — responsive dark purple-and-teal styling
- script.js — mobile navigation and order form submission
- google-apps-script.gs — Google Sheets receiving endpoint (copy into Apps Script)

Preview:
Open index.html in your browser.

Publish:
Upload the contents of this folder to your website host.

Google Sheets order setup (one-time):
1. Open the Google Sheet linked in your project.
2. Go to Extensions > Apps Script.
3. Replace the editor contents with google-apps-script.gs from this folder, then save.
4. Click Deploy > New deployment > Web app.
5. Set Execute as: Me. Set access to Anyone (if available/appropriate for your account), then deploy and authorize.
6. Copy the Web app URL ending in /exec.
7. In script.js, replace PASTE_YOUR_GOOGLE_APPS_SCRIPT_WEB_APP_URL_HERE with that URL, keeping the quotes.
8. Upload/redeploy your website after saving script.js.

Orders append to a sheet tab named Orders (created automatically if missing), with columns for submission time, name, service, and project details.
The form uses fetch no-cors mode, so it cannot verify Google's response in the browser; it displays a sent status after the request is issued. Check the Orders tab if troubleshooting.

Discord invite: https://discord.gg/a6Nscv72Xz
Custom Discord bot service is source code only, with no hosting.
