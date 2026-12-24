# The shared service of the World monitor's Live Players tab

Monitors whose player turned sharing on send their status here and get everyone else's back. Cloudflare Pages Functions
and one small D1 table; the free plan is enough. The rules are in `lib/status.js`, tested by `npm test`.

| Route | What it does |
|---|---|
| `POST /api/status` | Stores the player's row and answers with everyone's, and how long to wait before the next sync |
| `POST /api/leave` | Removes the row at once (sharing turned off). With `"off": true` (logged out) the row stays as offline |

There is no route that only reads the list: who shares sees the others. A row is replaced at every sync. Who logs out
stays for a day after the last sync, in the answer's `offline` list, when their monitor asked for it (`keep`, monitor
2.94.0 and newer); the rows of older monitors are deleted at logout or within a few hours. IP addresses are not stored (they are counted in memory for a minute, against
floods). The `days` table keeps the number of visits and syncs of each day, without names.

The answer's `peak` is the most players sharing at the same time, in the last 24 hours and ever (monitor 2.101.0 and
newer shows it). The `peaks` table keeps one row an hour for two days, and the row with the record.

## Try it on this PC

```sh
npm install
npm run db:migrate:local
npm run dev                 # http://127.0.0.1:8871
```

Start the monitor with `XIFO_ONLINE_URL=http://127.0.0.1:8871`.

## Put it on a Cloudflare account

```sh
npx wrangler login
npx wrangler d1 create xifo-online-db                                  # put its id in wrangler.jsonc
npx wrangler pages project create <name> --production-branch main --force   # put the name there too
npm run db:migrate
npm run deploy
```

The one everybody uses is https://xifo-world-monitor.pages.dev. For another address, set `SERVICE_URL` in
`../world_monitor_online.py` to `https://<name>.pages.dev` and release the monitor.

## How busy it may get

The free plan's 100,000 requests a day are for the whole Cloudflare account, its other sites included. `DAILY_SYNCS`
in `wrangler.jsonc` (40,000) is this service's share: the more people play, the less often each monitor is told to sync.
27 players can sync every minute, 138 every 5 minutes, 416 every 15 and 1,666 every hour. It holds back the monitors,
not someone who floods the address on purpose: refused requests count towards the account's limit too.

`npm run traffic` shows the visits and syncs of the last 30 days (`syncs` is nearly the number of requests).

## Move it to another account

1. Put it on the new account as above.
2. Here, set `MOVED_TO` in `wrangler.jsonc` to the new address (`https://...`) and deploy. Every monitor hears of it at
   its next sync and goes there by itself. If the new address does not answer five times running, it comes back.
3. Put the new address in `SERVICE_URL` and release the monitor. Keep this one up until `npm run traffic` is quiet.

There is no data to move.

## Hide a player

`npx wrangler d1 execute xifo-online-db --remote --command "UPDATE players SET hidden = 1 WHERE name = '...'"` keeps
that monitor's player off everyone's map from then on, whatever name it uses.
