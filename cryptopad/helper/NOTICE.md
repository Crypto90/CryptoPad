# controltogether-pad

CryptoPad's **Play on the console** uses **controltogether-pad**, a separate program from
ControlTogether by Crypto90. It speaks Remote Play with a PS5 or PS4 and is built on chiaki-ng.

- **Licence:** GNU Affero General Public License 3.0 only, with an OpenSSL exception
  (`LicenseRef-AGPL-3.0-only-OpenSSL`).
- **Source:** https://github.com/Crypto90/ControlTogether. The exact version a CryptoPad build carries
  is the tag in `release.json`, at `https://github.com/Crypto90/ControlTogether/tree/<tag>`.

CryptoPad (AGPL 3.0 as well) links none of its code. CryptoPad starts it as a program of its own and talks to it
over its standard input and output (`cryptopad/console.py`, the interface of ControlTogether's
`docs/pad-helper.md`, protocol 1). The builds carry it in this folder, with the zip's `README.txt`
(the exact source it was built from), `LICENSE.txt` and `THIRD-PARTY.txt`:
`scripts/fetch_helper.py` puts all of it here from ControlTogether's release, checked by its SHA-256.
