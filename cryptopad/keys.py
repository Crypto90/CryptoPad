"""The project's public keys and its looks server.

CryptoPad holds no private key. Skins and supporter keys are signed by the project at home; anybody
can check them with these public keys alone. They are the same as ControlTogether's
(CMakeLists.txt PSRPT_SKIN_PUBKEY and PSRPT_SUPPORTER_PUBKEY), so that a skin, a Ko-fi code or a
supporter key works in both apps.
"""

#: Controller skins (``.psrptskin`` files): Ed25519, base64url, 32 bytes.
SKIN_PUBLIC_KEY = "kF57pEeza3fAG7yGRxYH6Y5x5u-fBM2wB0jsH2KrLA0"

#: Supporter keys (``psrpt-s1.…``): Ed25519, base64url, 32 bytes.
SUPPORTER_PUBLIC_KEY = "3T_eRiJiscwiP1dkxhdM6wJTb8vELICk5DXUoJSozdU"

#: Ownership proofs (ownership.py): the looks server's proof key, Ed25519, base64url, 32 bytes. The
#: same as ControlTogether's PSRPT_PROOF_PUBKEY. Made on gamernova.net on 2026-12-01 ("php
#: psrpt_looks.php proofkey <file>", which prints this public half); the server signs proofs only.
#: Empty: a build knows no proofs and goes by the list in its settings, as CryptoPad 0.3.0 did.
PROOF_PUBLIC_KEY = "V7VsVnK8372km23so04DALe9uieXZ3P4zrjNAjwaL2w"

#: From this day (2027-03-01 00:00 UTC, as ControlTogether's kProofsNeededFrom) a build with a proof
#: key counts proofs only; before it also the list kept from 0.3.0, so that nothing goes away for a
#: buyer before CryptoPad has fetched its proofs once.
PROOFS_NEEDED_FROM = 1803859200

#: ControlTogether's looks server: the skins that are out, their files, and the Ko-fi codes.
#: A self-hostable PHP file (ControlTogether's server/looks/psrpt_looks.php); can be changed in
#: the settings file ("server").
LOOKS_URL = "https://gamernova.net/api/psrpt_looks.php"

KOFI_SHOP = "https://ko-fi.com/crypto90/shop"
KOFI_SUPPORT = "https://ko-fi.com/crypto90"
KOFI_ANY_FOUR = "https://ko-fi.com/s/d33b0bdbf8"
CONTROLTOGETHER_URL = "https://github.com/Crypto90/ControlTogether"
CRYPTOPAD_URL = "https://github.com/Crypto90/CryptoPad"


def kofi_item(code: str) -> str:
    """A Ko-fi shop item's address from its code (``ko-fi.com/s/<code>``)."""
    return "https://ko-fi.com/s/" + code
