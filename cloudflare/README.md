# bom.best/313-studio

A small Cloudflare Worker that shows the app on Vercel at `https://bom.best/313-studio/`. The app deploys to Vercel on
every push to `main`, as before. Deploy this Worker only when a file in this folder changes:

```sh
cd cloudflare && npx wrangler@4 deploy
```

Undo: `npx wrangler@4 delete` in this folder. `https://313-studio.vercel.app` keeps working.

The build uses relative addresses, so the same files work at both. Work is kept per address: a project made at one does
not show at the other. Move it with **Export project file** and **Import project file** on the Box page.

Chromebook admin policy must allow `https://bom.best` for USB serial, and `https://bom.best/313-studio/` in the web filter.
