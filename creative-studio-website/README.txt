VANTA STUDIO WEBSITE — STATIC SITE + PRIVATE ORDER DASHBOARD

Files:
- index.html / styles.css — public website
- script.js — public order form; saves orders to Supabase
- admin.html / admin.css / admin.js — private sign-in and order dashboard
- supabase-config.js — Supabase project URL and anon/public key
- supabase-setup.sql — database table and row-level security policies

IMPORTANT: The site remains static. Supabase is the hosted database/auth service that stores orders. No Google Sheets or Apps Script is used.

SETUP
1. Create a Supabase project at https://supabase.com/.
2. In the Supabase dashboard, open SQL Editor, create a new query, paste all of supabase-setup.sql, and run it.
3. In Supabase Project Settings > API (or Connect), copy the Project URL and anon/public key. Do NOT use or publish the service_role/secret key.
4. Open supabase-config.js and replace the two PASTE_ values with your Project URL and anon/public key. Keep the quotes.
5. In Supabase Authentication settings, turn off public sign-ups / disable new user registration.
6. Create your own admin user from Authentication > Users > Add user. Use an email and password only you control. Do not create public sign-up links.
7. Upload every file in this folder to your static website host, keeping them together in the same directory.
8. Visit yoursite.com/admin.html, sign in with the admin user, and view incoming orders. Use the status selector to update orders.
9. Submit a test order from the public homepage. It should appear in the admin dashboard after refresh.

SECURITY NOTES
- The public website can submit orders but cannot read them.
- Only signed-in Supabase users can read or update orders. Keep public sign-ups disabled and only create trusted admin accounts.
- The browser anon/public key is expected to be visible; database Row Level Security protects the data. Never place a service_role/secret key in website files.
- Public forms can receive spam. For a high-traffic public launch, add CAPTCHA/Turnstile or another abuse-prevention layer.

Discord invite: https://discord.gg/a6Nscv72Xz
Custom Discord bot service is source code only, with no hosting.
