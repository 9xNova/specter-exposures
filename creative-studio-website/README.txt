VANTA STUDIO WEBSITE

Files:
- index.html — Vanta Studio site, including the Orders tab in the main navigation
- styles.css — responsive dark purple-and-teal styling
- script.js — order submission, admin sign-in, order inbox, and status updates
- supabase-setup.sql — database tables and security policies

The Google Sheets / Apps Script integration has been removed. Orders are stored in Supabase, while the website itself remains a static site that you can host on DigitalOcean.

ONE-TIME SUPABASE SETUP
1. Create a project at https://supabase.com/ (or open your existing project).
2. In the Supabase dashboard, open SQL Editor and run all of supabase-setup.sql.
3. In Project Settings > API, copy the Project URL and anon/publishable key.
4. Open script.js and replace YOUR_SUPABASE_PROJECT_URL and YOUR_SUPABASE_ANON_KEY with those values. Use only the anon/publishable key in the website. NEVER put the service_role/secret key in website code.
5. In Authentication settings, disable public sign-ups. Create your own admin user from the Supabase dashboard (Authentication > Users > Add user).
6. Copy that user's UUID from Authentication > Users. In SQL Editor run this, replacing the example UUID:
   insert into public.order_admins (user_id) values ('PASTE-ADMIN-USER-UUID-HERE');
7. Upload the contents of this folder to your DigitalOcean static site host.
8. Open your website and click Orders in the top navigation. Sign in with the admin email/password you created. Incoming orders appear in this section, and you can change each order's status.

SECURITY NOTES
- Customers can submit orders but cannot read the order list.
- Only user IDs added to public.order_admins can view or update orders.
- Keep public sign-ups disabled so visitors cannot create accounts.
- Never expose the Supabase service_role key in script.js or browser code.

Discord invite: https://discord.gg/a6Nscv72Xz
Custom Discord bot service is source code only, with no hosting.
