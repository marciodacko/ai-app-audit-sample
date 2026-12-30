# Sample audit of an AI-built app

This repository is a complete example of the audit I do on apps built with AI coding tools such as Lovable, Bolt and Cursor. It holds a small demo app with the flaws those apps usually ship with, the report its owner would receive, the tests that prove each finding, and the fixes, each in its own commit.

**[Read the report (PDF)](audit/report/sample-audit-report-marcio-dacko.pdf)**

[![Three pages of the report: the cover, the fix list and a finding with its proof](docs/report-pages.png)](audit/report/sample-audit-report-marcio-dacko.pdf)

Grooming Bookings is a demo. I built it for this sample and its data is fictional. Twelve of its fourteen flaws are there on purpose, each one a pattern that turns up in real AI-built apps. The other two were not planted: they turned up during the work. The evidence is not staged: every request and response printed in the report was recorded from a test run against a local copy of the app, and one script reproduces both runs.

## What was found

| ID | Finding | CVSS 3.1 | Status |
| --- | --- | --- | --- |
| F-01 | Service-role key in the public JavaScript | 9.8 Critical | Fixed and retested |
| F-02 | Any user can become a platform admin | 8.8 High | Fixed and retested |
| F-03 | Waitlist table has no row-level security | 8.6 High | Fixed and retested |
| F-04 | Staff can read and change other salons' bookings | 8.1 High | Fixed and retested |
| F-13 | Stranger pre-registers someone else's e-mail | 8.1 High | Open, owner's decision |
| F-05 | Dashboard view returns every booking to anyone | 7.5 High | Fixed and retested |
| F-06 | Anyone can call the customer export function | 7.5 High | Fixed and retested |
| F-07 | Profiles and staff list are public | 7.5 High | Fixed and retested |
| F-08 | Payment webhook accepts forged events | 7.5 High | Fixed and retested |
| F-09 | Staff invitation claimed by anyone | 7.4 High | Fixed and retested |
| F-10 | Customer sets the price and the paid status | 6.5 Medium | Fixed and retested |
| F-11 | Pet photos open to every signed-in user | 6.3 Medium | Fixed and retested |
| F-12 | Booking rules only in the browser: overbooking | 5.4 Medium | Fixed and retested |
| F-14 | Salon can book in anyone's name | 5.4 Medium | Fixed and retested |

F-13 is open because closing it changes how people sign up, which is a product decision and not a patch. The report lists the options, the effort each one takes and the one I recommend.

## The app

A booking app for pet grooming salons. Customers pick a service and a time, salon owners and groomers run their day from a dashboard, and payments arrive through a Stripe webhook. It is a React single-page app (Vite, TypeScript, Tailwind) that talks straight to Supabase: Postgres with row-level security, Auth, Storage and one Edge Function.

![The public booking page of a salon](docs/screenshots/booking-page.png)

![The salon dashboard, signed in as an owner](docs/screenshots/dashboard.png)

## How the repository is organized

| Path | What it holds |
| --- | --- |
| tag `audit-baseline` | The app as received, before any fix |
| tag `audit-fixed` | The app after the fixes, as tested for the report |
| `src/`, `supabase/` | The app |
| `audit/tests/` | 51 tests: 32 that try to break a rule, 9 checks on rules that were already right, 10 flows a real user needs |
| `audit/evidence/` | What both test runs recorded: every request, every response, every result |
| `audit/report/` | The report: its text (`findings.toml`), its template and the script that builds the PDF |
| `scripts/` | Demo data, and the scripts that reproduce the evidence |

Each fix is its own commit after the baseline tag. F-10 and F-12 share one, because one database trigger closes both.

```sh
git log --oneline audit-baseline..audit-fixed
```

I cut the commits after the work was done, one per fix, so their timestamps are close together. They show what each fix changes. They are not a log of hours.

## Reproduce the evidence

You need Docker, Node 22.12 or newer and [uv](https://docs.astral.sh/uv/). Everything runs on your machine, in a local Supabase stack. Nothing is sent to a hosted project. The first run downloads the Supabase Docker images, which takes a few minutes.

```sh
npm ci
./scripts/reproduce.sh
```

The script runs the same 51 tests twice, each time against a database rebuilt from the migrations: first on the app as received, then on the fixed app. The first run is supposed to fail, and it does: all 32 tests that try to break a rule break it. In the second run 30 of them are refused. The other 2 belong to F-13, the open finding, and still break their rule. The script ends by comparing both runs with the status the report gives each finding, and prints `Both runs match the report.`

To check the fixes one at a time:

```sh
./scripts/check_each_commit.sh
```

It rebuilds the database and runs the suite at every commit that touches the app, then prints which finding each commit closes and whether any other test changed its result. It takes under a minute per commit.

To rebuild the PDF from the recorded evidence (needs Chrome or Chromium):

```sh
npm ci --prefix audit/report
uv run audit/report/build.py
```

The words of the report come from `findings.toml`. The rest is read, not typed: scores are computed from the CVSS vectors, requests and responses come from `audit/evidence/`, and code excerpts are cut from the files in the repository, so a changed file breaks the build instead of printing stale code.

## Run the app

```sh
npx supabase start
uv run scripts/seed.py
uv run scripts/write_env.py
npm run dev
```

The app opens at http://127.0.0.1:5273. The demo accounts and their password are at the top of `scripts/seed.py`. Stop the stack with `npx supabase stop` when you are done: Docker publishes its ports on every network interface of your machine while it runs.

## Local settings that are not production settings

The local stack is tuned so the test suite can run. Three of its settings should not be copied to a live project:

- In `supabase/config.jsonc`, the Auth rate limits are raised and the minimum interval between e-mails is one second, because the tests sign up and sign in many times from one IP address.
- Also there, e-mails go to the local mail catcher instead of a real provider. The tests read the confirmation links from it.
- In `supabase/functions/.env`, which `reproduce.sh` creates, the webhook gets a random local signing secret. Stripe itself is never called.

## What this is, and what it is not

It is a review of code and configuration across six areas: authentication, data access rules, secrets, payments and webhooks, error handling, and deployment. It is not a penetration test and does not replace a SOC 2 or PCI assessment. Tests show the problems they look for. They cannot show that no other problem exists. The report says what was not tested and why.

## About

I am Marcio Dacko, a senior engineer. I audit and fix apps built with AI tools, and I build AI agents that work inside real business systems.

- [Order the audit on Upwork](https://www.upwork.com/services/product/development-it-a-production-readiness-audit-of-your-ai-built-app-lovable-bolt-cursor-2138074357187772076)
- [Order the audit on Contra](https://contra.com/s/7AFZoovF-production-readiness-audit-for-ai-built-apps)
- [LinkedIn](https://www.linkedin.com/in/marciodacko)

I work asynchronously, in writing: you can explain your app in a recording or on a call, and I reply in writing within 24 hours on business days.
