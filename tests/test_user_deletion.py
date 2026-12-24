
from agentic_rag.service import RagService


async def test_delete_user_promotes_grantee_to_co_owner(service: RagService, alice, bob):
    stored = await service.store(user=alice, text="Shared doc", space="notes")
    grant = service.share(user=alice, doc_id=stored.doc_id, target_username="bob")
    service.accept_share(user=bob, grant_id=grant["grant_id"])
    result = service.delete_user(user_id=alice.id)
    assert result["deleted_documents"] == []
    assert result["kept_documents"] == [stored.doc_id]
    assert service.db.get_user(alice.id) is None
    assert [d.doc_id for d in service.db.visible_documents(bob.id)] == [stored.doc_id]


async def test_delete_user_with_flag_deletes_sole_owner_docs(service: RagService, alice):
    stored = await service.store(user=alice, text="Solo doc", space="notes")
    result = service.delete_user(user_id=alice.id, delete_documents=True)
    assert result["deleted_documents"] == [stored.doc_id]
    assert service.db.get_document(stored.doc_id) is None


async def test_delete_user_keeps_co_owned_docs(service: RagService, alice, bob):
    stored = await service.store(user=alice, text="Co owned", space="notes")
    await service.store(user=bob, text="Co owned", space="notes")
    result = service.delete_user(user_id=alice.id, delete_documents=True)
    assert result["deleted_documents"] == []
    assert [d.doc_id for d in service.db.visible_documents(bob.id)] == [stored.doc_id]
