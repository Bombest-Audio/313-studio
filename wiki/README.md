# Wiki source

These files are the repo's [GitHub wiki](https://github.com/Bombest-Audio/313-studio/wiki). Edit them here, so changes go
through a pull request, then publish from `main`:

```sh
wiki/publish.sh
```

The script replaces everything in the wiki with the pages in this folder. An edit made on the wiki itself is lost the next
time someone runs it. The wiki is public, and pages go live as soon as the script finishes.

GitHub creates the wiki's git repo when its first page is saved. If the script says the wiki has no pages yet, open the
**Wiki** tab, choose **Create the first page**, save it with any text, and run the script again.

Links between pages use the page name with no `.md`, which works on the wiki and not in this folder. Pictures come from
`docs/media/` on `main`.
