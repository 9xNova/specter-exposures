VANTA STUDIO WEBSITE

The Orders tab is part of the main Vanta Studio page. Clicking Orders scrolls to the public order board on the same page. There is no admin login or separate admin panel.

Files:
- index.html — Vanta Studio site and public Orders section
- styles.css — responsive dark purple-and-teal styling
- script.js — order submission and public order-board loading
- supabase-setup.sql — database table and public-read security policies

ONE-TIME SUPABASE SETUP
1. Create a project at https://supabase.com/ (or open your existing project).
2. In the Supabase dashboard, open SQL Editor and run all of supabase-setup.sql.
3. In Project Settings > API, copy the Project URL and anon/publishable key.
4. Open script.js and replace YOUR_SUPABASE_PROJECT_URL and YOUR_SUPABASE_ANON_KEY with those values. Use only the anon/publishable key in website code. NEVER put a service_role/secret key in website code.
5. Upload the contents of this folder to your DigitalOcean static site host.

HOW THE PUBLIC ORDERS TAB WORKS
- Anyone can click Orders in the Vanta Studio navigation and see the order board on the same website page.
- New orders submitted through the form appear in the board.
- The public board shows service, submission date, and status.
- Customer names and project descriptions are intentionally hidden from public view.
- There is no admin login. Public visitors can view orders but cannot change statuses.
- Statuses can be updated directly in the Supabase dashboard by the site owner.

The Google Sheets / Apps Script integration has been removed. The website remains a static site hosted on DigitalOcean; Supabase provides the shared database.

Discord invite: https://discord.gg/a6Nscv72Xz
Custom Discord bot service is source code only, with no hosting.
