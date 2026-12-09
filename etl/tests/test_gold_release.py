"""Release pointer resolution does not scan or regenerate sealed data."""

import json

import pytest

from etl.publicacion.gold_release import local_fingerprint


def test_resolve_atomic_pointer_and_explicit_override(tmp_path):
    (tmp_path / "current.json").write_text(json.dumps({"fingerprint": "a" * 64}))
    assert local_fingerprint(tmp_path) == "a" * 64
    assert local_fingerprint(tmp_path, "b" * 64) == "b" * 64


@pytest.mark.parametrize("value", ["../outside", "", 42, None])
def test_invalid_pointer_fails_closed(tmp_path, value):
    (tmp_path / "current.json").write_text(json.dumps({"fingerprint": value}))
    with pytest.raises(ValueError):
        local_fingerprint(tmp_path)


def test_activation_reuse_and_stale_generation_in_same_database():
    import os
    from contextlib import contextmanager

    from sqlalchemy import create_engine, text

    from etl import config
    from etl.publicacion.gold_release import activate

    if os.getenv("GOLD_POSTGRES_TESTS") != "1":
        pytest.skip("Opt-in same-database activation probe with outer rollback")
    engine = create_engine(config.database_url(), connect_args={"connect_timeout": 3})
    try:
        with engine.connect() as c:
            outer = c.begin()
            try:
                row = c.execute(
                    text("""SELECT release_id,generation
                    FROM public.publication_gold_activation ORDER BY generation DESC LIMIT 1""")
                )
                existing = row.mappings().one()

                class BoundEngine:
                    @contextmanager
                    def begin(self):
                        with c.begin_nested():
                            yield c

                result = activate(
                    BoundEngine(),
                    existing["release_id"],
                    existing["generation"],
                    "test",
                    "Transactional idempotence probe",
                )
                assert result["reused"] is True
                assert result["generation"] == existing["generation"]
                with pytest.raises(ValueError, match="generation changed"):
                    activate(
                        BoundEngine(),
                        "0" * 64,
                        existing["generation"] + 1,
                        "test",
                        "Stale generation must fail",
                    )
            finally:
                outer.rollback()
    finally:
        engine.dispose()
