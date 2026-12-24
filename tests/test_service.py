import pytest

from ragmoss.errors import NotFoundError, PermissionDeniedError, ValidationError
from ragmoss.qdrant_store import visibility_filter
from ragmoss.service import RagService


async def test_ingest_bytes_uploads_file(service: RagService, alice):
    result = await service.ingest_bytes(
        user=alice,
        filename="notes.md",
        data=b"# Heading\n\nFile upload works.",
        space="notes",
    )
    assert result.chunks >= 1
    again = await service.ingest_bytes(
        user=alice,
        filename="notes.md",
        data=b"# Heading\n\nFile upload works.",
        space="notes",
    )
    assert again.deduplicated is True
    assert again.doc_id == result.doc_id


async def test_store_deduplicates_same_text(service: RagService, alice):
    first = await service.store(user=alice, text="Hello world", space="notes")
    second = await service.store(user=alice, text="Hello world", space="notes")
    assert first.doc_id == second.doc_id
    assert second.deduplicated is True


async def test_store_adds_second_user_as_co_owner(service: RagService, alice, bob):
    await service.store(user=alice, text="Shared knowledge", space="notes")
    await service.store(user=bob, text="Shared knowledge", space="notes")
    assert len(service.db.visible_documents(bob.id)) == 1
    assert len(service.db.owners_of(service.db.visible_documents(alice.id)[0].doc_id)) == 2


async def test_search_and_get_document(service: RagService, alice):
    stored = await service.store(user=alice, text="Quantum entanglement basics", space="physics")
    hits = await service.search(user=alice, query="quantum", space="physics")
    assert hits and hits[0].doc_id == stored.doc_id
    doc = service.get_document(user=alice, doc_id=stored.doc_id)
    assert "Quantum" in doc["text"]


async def test_store_rejects_empty_and_too_large(service: RagService, alice):
    with pytest.raises(ValidationError):
        await service.store(user=alice, text="   ", space="notes")
    with pytest.raises(ValidationError):
        await service.store(user=alice, text="x" * 1_000_001, space="notes")


def test_visibility_filter_uses_owners_and_shared_with():
    flt = visibility_filter("user-1", space="ai")
    assert flt.must is not None
    assert len(flt.must) == 2  # visibility OR + space


def test_visibility_is_enforced_by_sqlite(service: RagService, alice, bob):
    stored = None
    import asyncio

    async def run():
        nonlocal stored
        stored = await service.store(user=alice, text="Alice only", space="private")
        return stored

    result = asyncio.run(run())
    assert result.doc_id not in [d.doc_id for d in service.db.visible_documents(bob.id)]
    with pytest.raises(NotFoundError):
        service.get_document(user=bob, doc_id=result.doc_id)


async def test_sharing_requires_accept_and_is_reversible(service: RagService, alice, bob):
    stored = await service.store(user=alice, text="Share me", space="notes")
    grant = service.share(user=alice, doc_id=stored.doc_id, target_username="bob")
    assert service.db.visible_documents(bob.id) == []
    service.accept_share(user=bob, grant_id=grant["grant_id"])
    assert [d.doc_id for d in service.db.visible_documents(bob.id)] == [stored.doc_id]
    service.revoke_share(user=alice, doc_id=stored.doc_id, target_username="bob")
    assert service.db.visible_documents(bob.id) == []


async def test_grantee_cannot_delete(service: RagService, alice, bob):
    stored = await service.store(user=alice, text="Share me", space="notes")
    grant = service.share(user=alice, doc_id=stored.doc_id, target_username="bob")
    service.accept_share(user=bob, grant_id=grant["grant_id"])
    with pytest.raises(PermissionDeniedError):
        service.delete(user=bob, doc_id=stored.doc_id)


async def test_delete_removes_last_owner_only(service: RagService, alice, bob):
    stored = await service.store(user=alice, text="Co owned", space="notes")
    await service.store(user=bob, text="Co owned", space="notes")
    service.delete(user=alice, doc_id=stored.doc_id)
    assert [d.doc_id for d in service.db.visible_documents(bob.id)] == [stored.doc_id]
    service.delete(user=bob, doc_id=stored.doc_id)
    assert service.db.visible_documents(bob.id) == []
