"""Verify the original TestPyPI v2.1.0 files before promoting them."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from urllib.request import urlopen

from cryptography import x509
from pypi_attestations import Provenance
from sigstore.verify.policy import OIDCSourceRepositoryDigest, OIDCSourceRepositoryRef

repo = "jpekala/ManchesterDecoder"
tag = "refs/tags/v2.1.0"
commit = "6a57b747c87b92f77f8a4e275c28a4b4769ecd37"
peeled = subprocess.check_output(["git", "rev-parse", tag + "^{}"], text=True).strip()
if peeled != commit:
    raise ValueError(f"Unexpected release tag target {peeled}")

base = "https://test.pypi.org"
with urlopen(base + "/pypi/manchester-decoder/2.1.0/json") as response:
    files = json.load(response)["urls"]
expected = {"manchester_decoder-2.1.0-py3-none-any.whl", "manchester_decoder-2.1.0.tar.gz"}
if len(files) != 2 or {f["filename"] for f in files} != expected:
    raise ValueError("Unexpected TestPyPI release file list")

Path("dist").mkdir()
for entry in files:
    name = entry["filename"]
    target = Path("dist", name)
    with urlopen(entry["url"]) as response:
        target.write_bytes(response.read())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != entry["digests"]["sha256"]:
        raise ValueError(f"Index digest mismatch for {name}")
    provenance = Path(name + ".provenance.json")
    with urlopen(f"{base}/integrity/manchester-decoder/2.1.0/{name}/provenance") as response:
        provenance.write_bytes(response.read())
    subprocess.run([
        sys.executable, "-m", "pypi_attestations", "verify", "pypi",
        "--repository", f"https://github.com/{repo}",
        "--provenance-file", str(provenance), str(target),
    ], check=True)
    bundles = Provenance.model_validate_json(provenance.read_bytes()).attestation_bundles
    if len(bundles) != 1 or not bundles[0].attestations:
        raise ValueError("Unexpected attestation bundle")
    publisher = bundles[0].publisher
    if (publisher.kind, publisher.repository.lower(), publisher.workflow) != (
        "GitHub", repo.lower(), "release.yml"
    ):
        raise ValueError(f"Unexpected publisher for {name}")
    for attestation in bundles[0].attestations:
        cert = x509.load_der_x509_certificate(attestation.verification_material.certificate)
        OIDCSourceRepositoryDigest(commit).verify(cert)
        OIDCSourceRepositoryRef(tag).verify(cert)
    print(f"Verified {digest}  {name} against {tag} at {commit}", flush=True)
