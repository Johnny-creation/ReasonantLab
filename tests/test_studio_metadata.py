"""Offline checks for the calibration-to-distribution metadata change."""
from copy import deepcopy
import json

from scripts import studio


def test_catalog_publication_removes_provenance_only():
    payload = (studio.CAT.parent / studio.CATALOG_PATH).read_bytes()
    catalog = json.loads(payload)
    assert "source" not in catalog
    private = studio.encode({**catalog, "source": "internal"})
    for path in studio.CATALOGS:
        assert studio.public_payload(path, private) == payload
        assert studio.read(studio.LOCK)["files"][path]["sha256"] == studio.sha(payload)
    assert studio.public_payload("Runtime/other.json", private) == private


def test_both_runtime_revisions_cover_physics_code():
    lock = studio.read(studio.LOCK)
    for base in studio.ENGINES:
        original, public = studio.runtime_pair(lock, base)
        expected = {row["solver_sha256"] for row in studio.catalog().values()
                    if studio.runtime_dir(row) == base}
        assert expected == {original}
        assert original != public
        changed = deepcopy(lock)
        changed["files"][base + "/resonantlab/library.py"]["sha256"] = "0" * 64
        altered_original, altered_public = studio.runtime_pair(changed, base)
        assert altered_original != original
        assert altered_public != public
