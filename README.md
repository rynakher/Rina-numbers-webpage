# riri

Private Finance and Work tracker. The hosted page (branch `gh-pages`) carries the app plus one
AES-256-GCM encrypted data envelope; it opens only with the private link (`#key=…`) or a device PIN.

## Layout

| Path | What it is |
| --- | --- |
| `src/shell.html` | Page template: styles, unlock screen, app shell, sync settings |
| `src/loader.html` | Unlock / encryption script inserted at the end of the page |
| `src/vendor.js` | Bundled third-party code (pdf.js, licences) |
| `src/app.js` | The tracker itself (Finance, credit cards, transactions, Work) |
| `tools/build.py` | Encrypts a data file into the template and writes the hosted page |

`src/` was recovered from the live page published on 22 Nov 2026 (gh-pages `dd1f477`); the
decoded app is identical to that page before the December changes.

## Build the hosted page

```
python3 tools/build.py --data /path/outside/repo/riri-private-backup.json \
                       --key-file /path/outside/repo/riri.key \
                       --out /path/outside/repo/index.html
```

* The key file holds the existing access key (the text after `#key=`, or the whole private link).
  Keep the same key so existing links and device PINs keep working.
* The script refuses a data or key file inside this repository, checks that the envelope decrypts
  back to the same data, and stops if readable figures from the data would appear in the page.
* For a code-only update, add `--envelope-from live.html`: the encrypted data block is reused
  unchanged, so devices keep their own saved copy and nothing is restored.
* Publish only the generated `index.html` (and `.nojekyll`) to `gh-pages`.

## Never commit

Keys, private links, backups, exported JSON or any decoded figures. `.gitignore` blocks the usual
names, but check `git status` before every commit.

## Notes on the money logic

* **Recording a paid bill.** A bill payment can say that TNG already includes it, and a card payment
  can also say that the card balance already shows it. Each ticked side is not moved again, so a
  bill that was paid before its balances were updated is settled without a second deduction.
  When a bill was ticked Paid before the payment is recorded, both settings start ticked.
* **Instalments.** A card can list instalment plans (monthly amount, payments left, next due month,
  paid through the card statement or as its own bill). Used still shows the full balance; statement
  amounts taken from a card balance leave out instalments that are not billed yet.
