import pytest

from ragmoss.errors import ConflictError, NotFoundError, ValidationError
from ragmoss.service import RagService


async def test_search_rejects_bad_params(service: RagService, alice):
    with pytest.raises(ValidationError):
        await service.search(user=alice, query="  ")
    with pytest.raises(ValidationError):
        await service.search(user=alice, query="x", mode="bogus")
    with pytest.raises(ValidationError):
        await service.search(user=alice, query="x", visibility="bogus")


async def test_search_modes_and_visibility(service: RagService, alice, bob):
    await service.store(user=alice, text="Alpha document", space="a")
    await service.store(user=bob, text="Beta document", space="a")
    for mode in ("dense", "keyword", "hybrid"):
        hits = await service.search(user=alice, query="alpha", mode=mode)
        assert hits
    # FakeQdrant ignores filters; visibility filtering itself is
    # covered by test_visibility_filter_variants and db-level tests.
    await service.search(user=alice, query="document", visibility="mine")
    multi = await service.search(user=alice, query="document", spaces=["a", "b"])
    assert multi


def test_list_spaces_and_documents(service: RagService, alice, bob):
    import asyncio

    async def run():
        await service.store(user=alice, text="One", space="zebra", title="One")
        await service.store(user=alice, text="Two", space="alpha", title="Two")

    asyncio.run(run())
    assert service.list_spaces(user=alice) == ["alpha", "zebra"]
    assert service.list_spaces(user=bob) == []
    docs = service.list_documents(user=alice, space="alpha")
    assert len(docs) == 1 and docs[0]["title"] == "Two"
    assert service.stats(user=alice)["zebra"]["documents"] == 1


async def test_share_error_cases(service: RagService, alice, bob):
    stored = await service.store(user=alice, text="Doc", space="notes")
    with pytest.raises(ValidationError):
        service.share(user=alice, doc_id=stored.doc_id, target_username="alice")
    with pytest.raises(NotFoundError):
        service.share(user=alice, doc_id=stored.doc_id, target_username="ghost")
    from ragmoss.errors import PermissionDeniedError

    with pytest.raises(PermissionDeniedError):
        service.share(user=bob, doc_id=stored.doc_id, target_username="alice")
    grant = service.share(user=alice, doc_id=stored.doc_id, target_username="bob")
    with pytest.raises(ConflictError):
        service.share(user=alice, doc_id=stored.doc_id, target_username="bob")
    service.accept_share(user=bob, grant_id=grant["grant_id"])
    with pytest.raises(ConflictError):
        service.accept_share(user=bob, grant_id=grant["grant_id"])
    service.unshare(user=bob, doc_id=stored.doc_id)
    assert service.db.visible_documents(bob.id) == []


async def test_decline_and_revoke(service: RagService, alice, bob):
    stored = await service.store(user=alice, text="Doc2", space="notes")
    grant = service.share(user=alice, doc_id=stored.doc_id, target_username="bob")
    service.decline_share(user=bob, grant_id=grant["grant_id"])
    assert service.db.visible_documents(bob.id) == []
    with pytest.raises(ConflictError):
        service.accept_share(user=bob, grant_id=grant["grant_id"])


async def test_delete_user_keeps_docs_when_flag_off(service: RagService, alice):
    stored = await service.store(user=alice, text="Keep me", space="notes")
    result = service.delete_user(user_id=alice.id, delete_documents=False)
    assert result["deleted_documents"] == []
    assert result["kept_documents"] == [stored.doc_id]
    assert service.db.get_document(stored.doc_id) is not None


async def test_ingest_bytes_rejects_bad_inputs(service: RagService, alice):
    with pytest.raises(ValidationError):
        await service.ingest_bytes(user=alice, filename="x.exe", data=b"data", space="n")
    with pytest.raises(ValidationError):
        await service.ingest_bytes(user=alice, filename="x.txt", data=b"", space="n")
    with pytest.raises(ValidationError):
        await service.ingest_bytes(user=alice, filename="x.txt", data=b"hi", space=" ")


async def test_reconcile_pending_reindexes(service: RagService, alice):
    # Simulate a doc stuck in pending state by inserting directly.
    service.db.insert_document_pending(
        doc_id="pending-1",
        content_hash="h",
        embedding_model="test-model",
        embedding_dim=8,
        space="notes",
        title="Pending",
        source="test",
        tags=[],
        text="Pending text",
    )
    service.db.add_owner("pending-1", alice.id)
    recovered = await service.reconcile_pending()
    assert recovered == 1
    assert service.db.get_document("pending-1").status == "indexed"
