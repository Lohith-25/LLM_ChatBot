import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

from pymongo.errors import PyMongoError

from app.services.conversation_store import (
    ConversationStoreError,
    InMemoryConversationStore,
    MongoConversationStore,
    generate_conversation_title,
)


class ConversationStoreTests(unittest.TestCase):
    def test_auto_title_generation(self) -> None:
        self.assertEqual(generate_conversation_title("   Hello   world  "), "Hello world")
        long_prompt = "Explain how MongoDB Atlas indexing works for multi-tenant chatbot applications in production"
        title = generate_conversation_title(long_prompt)
        self.assertLessEqual(len(title), 60)
        self.assertTrue(title.endswith("..."))

    def test_in_memory_store_ownership_crud_and_search(self) -> None:
        store = InMemoryConversationStore()
        created = store.create_with_turn("user-a", "Python decorators guide", "Decorators wrap functions.")
        conv_id = created["conversation_id"]
        self.assertEqual(created["title"], "Python decorators guide")
        self.assertEqual(created["message_count"], 2)

        # Other owner cannot view, list, append, rename, or delete
        self.assertEqual(store.list_conversations("user-b"), [])
        self.assertIsNone(store.get_conversation(conv_id, "user-b"))
        self.assertIsNone(store.get_windowed_history(conv_id, "user-b", 10))
        self.assertIsNone(store.append_turn(conv_id, "user-b", "hijack", "nope"))
        self.assertIsNone(store.rename_conversation(conv_id, "user-b", "Hacked"))
        self.assertFalse(store.delete_conversation(conv_id, "user-b"))

        # Owner can list, search, rename, append, and delete
        other = store.create_empty("user-a")
        self.assertEqual(other["title"], "New Chat")
        store.append_turn(other["conversation_id"], "user-a", "Flask blueprint tips", "Use Blueprint().")

        all_a = store.list_conversations("user-a")
        self.assertEqual(len(all_a), 2)
        self.assertEqual(len(store.list_conversations("user-a", search="decorators")), 1)

        renamed = store.rename_conversation(conv_id, "user-a", "Python Decorators")
        self.assertEqual(renamed["title"], "Python Decorators")
        self.assertTrue(store.delete_conversation(conv_id, "user-a"))
        self.assertIsNone(store.get_conversation(conv_id, "user-a"))

    def test_mongo_store_queries_filter_by_owner_id_and_handle_errors(self) -> None:
        mock_collection = MagicMock()
        mock_client = {"llm_chatbot": {"conversations": mock_collection}}
        store = MongoConversationStore(
            "mongodb+srv://user:pass@cluster.example.net/",
            "llm_chatbot",
            "conversations",
            client=mock_client,
        )

        # Create with turn inserts owner_id + title + messages + timestamps
        summary = store.create_with_turn("owner-1", "What is Flask?", "A Python web microframework.")
        self.assertEqual(summary["title"], "What is Flask?")
        inserted_doc = mock_collection.insert_one.call_args[0][0]
        self.assertEqual(inserted_doc["owner_id"], "owner-1")
        self.assertEqual(len(inserted_doc["messages"]), 2)
        self.assertIn("created_at", inserted_doc)
        self.assertIn("updated_at", inserted_doc)

        # Get conversation scopes query by both conversation_id and owner_id
        mock_collection.find_one.return_value = None
        self.assertIsNone(store.get_conversation(summary["conversation_id"], "owner-2"))
        query_filter = mock_collection.find_one.call_args[0][0]
        self.assertEqual(
            query_filter,
            {"conversation_id": summary["conversation_id"], "owner_id": "owner-2"},
        )

        # Delete scopes query by both conversation_id and owner_id
        mock_collection.delete_one.return_value = SimpleNamespace(deleted_count=0)
        self.assertFalse(store.delete_conversation(summary["conversation_id"], "owner-2"))
        del_filter = mock_collection.delete_one.call_args[0][0]
        self.assertEqual(
            del_filter,
            {"conversation_id": summary["conversation_id"], "owner_id": "owner-2"},
        )

        # PyMongoError translates cleanly to ConversationStoreError without leaking URI
        mock_collection.find.side_effect = PyMongoError("connection failed to mongodb+srv://user:pass")
        with self.assertRaises(ConversationStoreError) as ctx:
            store.list_conversations("owner-1")
        self.assertNotIn("mongodb+srv", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
