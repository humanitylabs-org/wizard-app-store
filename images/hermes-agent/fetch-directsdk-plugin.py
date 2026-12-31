"""Fetch NousResearch's Claude Subscription DirectSDK (Experimental) plugin at a pinned commit.

Usage: python3 fetch-directsdk-plugin.py <output dir>
Only the runtime files are kept, each checked against its sha256 at that commit. The plugin is MIT
licensed (its LICENSE ships alongside). 0.3.3 is the first version that hands Claude's safety refusals to
Hermes as refusals (wizard-app-store#115) and the last before 0.3.4, whose requests are billed as extra
usage (hermes-official-plugins#296): never move past it without checking that. The commit is the head of
Wizard's plain copy of NousResearch/hermes-official-plugins. James picked it in wizard-app-store#115.
"""
import hashlib
import os
import sys
import urllib.request

REPO = "humanitylabs-org/hermes-official-plugins"
SUBDIR = "claude-subscription-directsdk"
COMMIT = "e8fd18256fba5f8337633e167da1f136d16d9b12"
VERSION = "0.3.3"
FILES = {
    "LICENSE": "f26e906c042707a257816cf8a0396556b596be540b8add290132b8d72c080d60",
    "README.md": "3b20b1440dc7d1fc2c366562c50f91afcdc4580de52695316a77446422498624",
    "plugin.yaml": "c2909242c6cfbb61a60a22273451e34c885e578978736c5401e450bc6a9b26af",
    "__init__.py": "e5f5de498ed0f8ece012e5a1f4d85aa613471602d9e9f43438934d48a051eae3",
    "admission.py": "edddfa6edd89e0745d5a5684b83fdb96c0ef5daeebf297cb8e73c105b64a6d58",
    "directsdk.py": "5d517454c3dcf66ea42ca2c55368977ee25e02f0e16628b087a1d0364235c0da",
    "directsdk_setup.py": "23968286ecee515babac334714bd7f4718891a86741caabfca5805554c9e346f",
    "inert_mcp.py": "bf20a09b2358600981b115c32845ec24722cb66adfc18d247d1c35ed999a0e0a",
    "model_catalog.py": "fbf20b4e0a3d16a15c10d25755fdc5a8617e152870f5669c29fa79966cf400de",
}


def main(out: str) -> None:
    os.makedirs(out, exist_ok=True)
    for name, digest in FILES.items():
        url = f"https://raw.githubusercontent.com/{REPO}/{COMMIT}/{SUBDIR}/{name}"
        data = urllib.request.urlopen(url, timeout=120).read()
        if hashlib.sha256(data).hexdigest() != digest:
            sys.exit(f"sha256 mismatch for {name}")
        with open(os.path.join(out, name), "wb") as fh:
            fh.write(data)
    if f"\nversion: {VERSION}\n" not in open(os.path.join(out, "plugin.yaml")).read():
        sys.exit(f"plugin.yaml is not version {VERSION}")
    with open(os.path.join(out, "PINNED_COMMIT"), "w") as fh:
        fh.write(f"https://github.com/{REPO}/tree/{COMMIT}/{SUBDIR}\n")
    print(f"DirectSDK plugin {VERSION} ({COMMIT[:12]}): {len(FILES)} files verified")


if __name__ == "__main__":
    main(sys.argv[1])
