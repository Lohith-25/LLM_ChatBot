import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx2
from google.genai import errors, types

from app import create_app
from app.config import Config, DEFAULT_SYSTEM_PROMPT
from app.services.conversation_store import (
    conversation_store,
    slice_context_window,
    validate_context_window,
)
from app.services.gemini_service import clear_client_cache


class TestConfig(Config):
    TESTING = True
    GEMINI_API_KEY = "test-key-not-real"
    GEMINI_MODEL = "gemini-3.5-flash-lite"
    GEMINI_MAX_OUTPUT_TOKENS = 512
    GEMINI_TIMEOUT_SECONDS = 60


class ChatConversationMemoryTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_client_cache()
        conversation_store.clear()
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        conversation_store.clear()
        clear_client_cache()

    def _mock_sdk(self, side_effect=None, return_text="Hello from Gemini!"):
        mock_sdk_client = MagicMock()
        if side_effect is not None:
            mock_sdk_client.models.generate_content.side_effect = side_effect
        else:
            mock_sdk_client.models.generate_content.return_value = SimpleNamespace(
                text=return_text
            )
        return mock_sdk_client

    def test_health_endpoint_preserved(self) -> None:
        resp = self.client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["status"], "ok")

    def test_conversation_creation_generates_unique_uuids(self) -> None:
        mock_sdk = self._mock_sdk(return_text="Hi there!")
        with patch("app.services.gemini_service.genai.Client", return_value=mock_sdk) as mock_cls:
            r1 = self.client.post("/api/chat", json={"message": "Hello"})
            r2 = self.client.post("/api/chat", json={"conversation_id": None, "message": "Hey"})

        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        d1 = r1.get_json()
        d2 = r2.get_json()

        uuid.UUID(d1["conversation_id"])
        uuid.UUID(d2["conversation_id"])
        self.assertNotEqual(d1["conversation_id"], d2["conversation_id"])
        self.assertEqual(d1["response"], "Hi there!")
        self.assertEqual(mock_cls.call_count, 1)

    def test_input_and_conversation_id_validation(self) -> None:
        # Establish session so conversation_id validation returns 400/404 rather than 401
        self.assertEqual(self.client.post("/api/session").status_code, 200)

        invalid_payloads = [
            {},
            {"message": ""},
            {"message": "   "},
            {"message": 123},
            {"conversation_id": "", "message": "Hello"},
            {"conversation_id": "   ", "message": "Hello"},
            {"conversation_id": 42, "message": "Hello"},
            {"conversation_id": "not-a-uuid", "message": "Hello"},
        ]
        for payload in invalid_payloads:
            resp = self.client.post("/api/chat", json=payload)
            self.assertEqual(resp.status_code, 400, f"Expected 400 for {payload}")

        bad_json = self.client.post("/api/chat", data="not-json", content_type="application/json")
        self.assertEqual(bad_json.status_code, 400)

        unknown_id = str(uuid.uuid4())
        missing_conv = self.client.post(
            "/api/chat",
            json={"conversation_id": unknown_id, "message": "Hello"},
        )
        self.assertEqual(missing_conv.status_code, 404)

    def test_history_retention_uses_official_sdk_format(self) -> None:
        captured_contents = []

        def fake_generate_content(*, model, contents, config):
            self.assertEqual(model, "gemini-3.5-flash-lite")
            self.assertEqual(config.max_output_tokens, 512)
            # Snapshot exact Content list passed on each turn
            captured_contents.append(list(contents))
            turn = len(captured_contents)
            if turn == 1:
                return SimpleNamespace(text="Nice to meet you, Alice!")
            return SimpleNamespace(text="Your name is Alice.")

        mock_sdk = self._mock_sdk(side_effect=fake_generate_content)
        with patch("app.services.gemini_service.genai.Client", return_value=mock_sdk):
            r1 = self.client.post("/api/chat", json={"message": "My name is Alice."})
            self.assertEqual(r1.status_code, 200)
            conv_id = r1.get_json()["conversation_id"]

            r2 = self.client.post(
                "/api/chat",
                json={"conversation_id": conv_id, "message": "What is my name?"},
            )
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r2.get_json()["conversation_id"], conv_id)
            self.assertEqual(r2.get_json()["response"], "Your name is Alice.")

        # Turn 1 sent only the initial user message
        self.assertEqual(len(captured_contents[0]), 1)
        self.assertIsInstance(captured_contents[0][0], types.Content)
        self.assertEqual(captured_contents[0][0].role, "user")
        self.assertEqual(captured_contents[0][0].parts[0].text, "My name is Alice.")

        # Turn 2 sent prior user + model turns plus the new user message
        self.assertEqual(len(captured_contents[1]), 3)
        self.assertEqual(
            [(c.role, c.parts[0].text) for c in captured_contents[1]],
            [
                ("user", "My name is Alice."),
                ("model", "Nice to meet you, Alice!"),
                ("user", "What is my name?"),
            ],
        )

        # Stored history has all 4 messages (2 turns)
        conv_resp = self.client.get(f"/api/conversations/{conv_id}")
        self.assertEqual(conv_resp.status_code, 200)
        stored = conv_resp.get_json()["conversation"]["messages"]
        self.assertEqual(len(stored), 4)
        self.assertEqual(
            [(m["role"], m["content"]) for m in stored],
            [
                ("user", "My name is Alice."),
                ("model", "Nice to meet you, Alice!"),
                ("user", "What is my name?"),
                ("model", "Your name is Alice."),
            ],
        )

    def test_conversation_isolation(self) -> None:
        seen_by_call = []

        def fake_generate_content(*, model, contents, config):
            seen_by_call.append([(c.role, c.parts[0].text) for c in contents])
            last_text = contents[-1].parts[0].text
            return SimpleNamespace(text=f"Reply to: {last_text}")

        mock_sdk = self._mock_sdk(side_effect=fake_generate_content)
        with patch("app.services.gemini_service.genai.Client", return_value=mock_sdk):
            conv_a = self.client.post(
                "/api/chat", json={"message": "Secret A: blue"}
            ).get_json()["conversation_id"]
            conv_b = self.client.post(
                "/api/chat", json={"message": "Secret B: green"}
            ).get_json()["conversation_id"]

            self.client.post(
                "/api/chat", json={"conversation_id": conv_a, "message": "Recall A"}
            )
            self.client.post(
                "/api/chat", json={"conversation_id": conv_b, "message": "Recall B"}
            )

        self.assertEqual(
            seen_by_call[2],
            [
                ("user", "Secret A: blue"),
                ("model", "Reply to: Secret A: blue"),
                ("user", "Recall A"),
            ],
        )
        self.assertEqual(
            seen_by_call[3],
            [
                ("user", "Secret B: green"),
                ("model", "Reply to: Secret B: green"),
                ("user", "Recall B"),
            ],
        )

    def test_failed_api_requests_do_not_corrupt_or_store_history(self) -> None:
        # 1. Failure on new conversation (timeout -> 504) does not store a conversation
        mock_timeout = self._mock_sdk(side_effect=httpx2.ReadTimeout("Timed out"))
        with patch("app.services.gemini_service.genai.Client", return_value=mock_timeout):
            r_fail_new = self.client.post("/api/chat", json={"message": "Will time out"})
        self.assertEqual(r_fail_new.status_code, 504)
        self.assertEqual(len(conversation_store._conversations), 0)

        # 2. Failure on existing conversation (APIError -> 502) keeps prior history clean
        clear_client_cache()
        calls = {"count": 0}

        def flaky_generate_content(*, model, contents, config):
            calls["count"] += 1
            if calls["count"] == 1:
                return SimpleNamespace(text="First reply")
            if calls["count"] == 2:
                raise errors.APIError(500, {"error": {"message": "Upstream error"}}, None)
            return SimpleNamespace(text="Recovered reply")

        mock_flaky = self._mock_sdk(side_effect=flaky_generate_content)
        with patch("app.services.gemini_service.genai.Client", return_value=mock_flaky):
            conv_id = self.client.post("/api/chat", json={"message": "First"}).get_json()[
                "conversation_id"
            ]
            r_fail_existing = self.client.post(
                "/api/chat",
                json={"conversation_id": conv_id, "message": "Fails mid-conversation"},
            )
            self.assertEqual(r_fail_existing.status_code, 502)

            # History must still contain only the first successful turn
            history_after_fail = self.client.get(f"/api/conversations/{conv_id}").get_json()[
                "conversation"
            ]["messages"]
            self.assertEqual(
                [(m["role"], m["content"]) for m in history_after_fail],
                [("user", "First"), ("model", "First reply")],
            )

            # Next successful call must proceed cleanly without the failed message
            r_recover = self.client.post(
                "/api/chat",
                json={"conversation_id": conv_id, "message": "Third"},
            )
            self.assertEqual(r_recover.status_code, 200)
            history_after_recover = self.client.get(f"/api/conversations/{conv_id}").get_json()[
                "conversation"
            ]["messages"]
            self.assertEqual(
                [(m["role"], m["content"]) for m in history_after_recover],
                [
                    ("user", "First"),
                    ("model", "First reply"),
                    ("user", "Third"),
                    ("model", "Recovered reply"),
                ],
            )

        # 3. Missing API key -> 503 without mutating store
        class NoKeyConfig(TestConfig):
            GEMINI_API_KEY = ""

        no_key_client = create_app(NoKeyConfig).test_client()
        r_no_key = no_key_client.post("/api/chat", json={"message": "Hello"})
        self.assertEqual(r_no_key.status_code, 503)


class ContextWindowTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_client_cache()
        conversation_store.clear()
        self.app = create_app(TestConfig)
        self.client = self.app.test_client()

    def tearDown(self) -> None:
        conversation_store.clear()
        clear_client_cache()

    def _run_turns_and_capture(self, client, messages, conversation_id=None):
        captured_contents = []

        def fake_generate_content(*, model, contents, config):
            self.assertEqual(model, "gemini-3.5-flash-lite")
            self.assertEqual(config.max_output_tokens, 512)
            captured_contents.append([(c.role, c.parts[0].text) for c in contents])
            user_text = contents[-1].parts[0].text
            return SimpleNamespace(text=f"reply:{user_text}")

        mock_sdk = MagicMock()
        mock_sdk.models.generate_content.side_effect = fake_generate_content

        conv_id = conversation_id
        with patch("app.services.gemini_service.genai.Client", return_value=mock_sdk):
            for msg in messages:
                payload = {"message": msg}
                if conv_id is not None:
                    payload["conversation_id"] = conv_id
                resp = client.post("/api/chat", json=payload)
                self.assertEqual(resp.status_code, 200)
                conv_id = resp.get_json()["conversation_id"]

        return conv_id, captured_contents

    def test_fewer_than_10_messages_sends_all_history(self) -> None:
        # 4 completed turns = 8 stored messages; 5th request sends all 8 history messages + current
        conv_id, captured = self._run_turns_and_capture(
            self.client,
            ["u1", "u2", "u3", "u4", "u5"],
        )

        # Before turn 5, 8 messages existed in history -> turn 5 sends 8 history + 1 current = 9
        self.assertEqual(len(captured[4]), 9)
        self.assertEqual(
            captured[4],
            [
                ("user", "u1"),
                ("model", "reply:u1"),
                ("user", "u2"),
                ("model", "reply:u2"),
                ("user", "u3"),
                ("model", "reply:u3"),
                ("user", "u4"),
                ("model", "reply:u4"),
                ("user", "u5"),
            ],
        )
        # Full history now has 10 stored messages (5 pairs)
        stored_msgs = self.client.get(f"/api/conversations/{conv_id}").get_json()["conversation"][
            "messages"
        ]
        self.assertEqual(len(stored_msgs), 10)

    def test_exactly_10_messages_sends_full_10_message_history(self) -> None:
        # After 5 turns, storage has exactly 10 messages; 6th request sends all 10 history + current
        conv_id, captured = self._run_turns_and_capture(
            self.client,
            ["u1", "u2", "u3", "u4", "u5", "u6"],
        )

        history_sent_on_turn_6 = captured[5][:-1]
        self.assertEqual(len(history_sent_on_turn_6), 10)
        self.assertEqual(history_sent_on_turn_6[0], ("user", "u1"))
        self.assertEqual(history_sent_on_turn_6[-1], ("model", "reply:u5"))
        self.assertEqual(captured[5][-1], ("user", "u6"))
        stored_msgs = self.client.get(f"/api/conversations/{conv_id}").get_json()["conversation"][
            "messages"
        ]
        self.assertEqual(len(stored_msgs), 12)

    def test_more_than_10_messages_excludes_older_and_preserves_full_storage(self) -> None:
        # 7 turns: turn 7 sees 12 stored messages -> must send only latest 10 history + current
        conv_id, captured = self._run_turns_and_capture(
            self.client,
            ["u1", "u2", "u3", "u4", "u5", "u6", "u7"],
        )

        # Turn 7 history passed to Gemini (excludes u1 / reply:u1)
        history_sent_on_turn_7 = captured[6][:-1]
        self.assertEqual(len(history_sent_on_turn_7), 10)
        self.assertEqual(
            history_sent_on_turn_7,
            [
                ("user", "u2"),
                ("model", "reply:u2"),
                ("user", "u3"),
                ("model", "reply:u3"),
                ("user", "u4"),
                ("model", "reply:u4"),
                ("user", "u5"),
                ("model", "reply:u5"),
                ("user", "u6"),
                ("model", "reply:u6"),
            ],
        )
        self.assertEqual(captured[6][-1], ("user", "u7"))

        # Complete history (14 messages = 7 pairs) remains preserved in storage
        full_history = self.client.get(f"/api/conversations/{conv_id}").get_json()["conversation"][
            "messages"
        ]
        self.assertEqual(len(full_history), 14)
        self.assertEqual((full_history[0]["role"], full_history[0]["content"]), ("user", "u1"))
        self.assertEqual(
            (full_history[1]["role"], full_history[1]["content"]), ("model", "reply:u1")
        )
        self.assertEqual(
            (full_history[-1]["role"], full_history[-1]["content"]), ("model", "reply:u7")
        )

    def test_complete_user_assistant_pairs_and_window_validation(self) -> None:
        # Validate positive & even window enforcement
        for invalid in [0, -2, -1, 1, 3, 7, "10.5", "abc", None, True, 4.5]:
            with self.assertRaises(ValueError):
                validate_context_window(invalid)

        self.assertEqual(validate_context_window(10), 10)
        self.assertEqual(validate_context_window("4"), 4)

        # Endpoint rejects invalid CONTEXT_WINDOW_MESSAGES configuration with 503
        class OddWindowConfig(TestConfig):
            CONTEXT_WINDOW_MESSAGES = 5

        bad_client = create_app(OddWindowConfig).test_client()
        resp = bad_client.post("/api/chat", json={"message": "Hello"})
        self.assertEqual(resp.status_code, 503)
        self.assertIn("positive even integer", resp.get_json()["error"])

        # Defensive pair alignment check on slice_context_window
        sample = [
            types.Content(role="model", parts=[types.Part.from_text(text="orphan-model")]),
            types.Content(role="user", parts=[types.Part.from_text(text="u1")]),
            types.Content(role="model", parts=[types.Part.from_text(text="m1")]),
            types.Content(role="user", parts=[types.Part.from_text(text="u2")]),
            types.Content(role="model", parts=[types.Part.from_text(text="m2")]),
        ]
        window = slice_context_window(sample, window_size=4)
        self.assertEqual(
            [(c.role, c.parts[0].text) for c in window],
            [("user", "u1"), ("model", "m1"), ("user", "u2"), ("model", "m2")],
        )

    def test_windowed_conversation_isolation(self) -> None:
        # Run 7 turns in conversation A and 7 turns in conversation B interleaved
        captured_a = []
        captured_b = []

        def fake_generate_content(*, model, contents, config):
            items = [(c.role, c.parts[0].text) for c in contents]
            last_text = items[-1][1]
            if last_text.startswith("A"):
                captured_a.append(items)
            else:
                captured_b.append(items)
            return SimpleNamespace(text=f"reply:{last_text}")

        mock_sdk = MagicMock()
        mock_sdk.models.generate_content.side_effect = fake_generate_content

        with patch("app.services.gemini_service.genai.Client", return_value=mock_sdk):
            conv_a = None
            conv_b = None
            for i in range(1, 8):
                p_a = {"message": f"A{i}"}
                if conv_a:
                    p_a["conversation_id"] = conv_a
                conv_a = self.client.post("/api/chat", json=p_a).get_json()["conversation_id"]

                p_b = {"message": f"B{i}"}
                if conv_b:
                    p_b["conversation_id"] = conv_b
                conv_b = self.client.post("/api/chat", json=p_b).get_json()["conversation_id"]

        self.assertNotEqual(conv_a, conv_b)
        self.assertEqual(len(captured_a[-1]), 11)
        self.assertEqual(len(captured_b[-1]), 11)
        self.assertTrue(all(text.replace("reply:", "").startswith("A") for _, text in captured_a[-1]))
        self.assertTrue(all(text.replace("reply:", "").startswith("B") for _, text in captured_b[-1]))
        msgs_a = self.client.get(f"/api/conversations/{conv_a}").get_json()["conversation"][
            "messages"
        ]
        msgs_b = self.client.get(f"/api/conversations/{conv_b}").get_json()["conversation"][
            "messages"
        ]
        self.assertEqual(len(msgs_a), 14)
        self.assertEqual(len(msgs_b), 14)


class ConversationPrivacyAndDashboardApiTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_client_cache()
        conversation_store.clear()
        self.app = create_app(TestConfig)
        self.owner_client = self.app.test_client()
        self.other_client = self.app.test_client()

    def tearDown(self) -> None:
        conversation_store.clear()
        clear_client_cache()

    def test_unauthenticated_access_blocked_with_401(self) -> None:
        random_id = str(uuid.uuid4())
        self.assertEqual(self.owner_client.get("/api/conversations").status_code, 401)
        self.assertEqual(self.owner_client.post("/api/conversations").status_code, 401)
        self.assertEqual(self.owner_client.get(f"/api/conversations/{random_id}").status_code, 401)
        self.assertEqual(
            self.owner_client.patch(
                f"/api/conversations/{random_id}", json={"title": "Renamed"}
            ).status_code,
            401,
        )
        self.assertEqual(
            self.owner_client.delete(f"/api/conversations/{random_id}").status_code, 401
        )
        self.assertEqual(
            self.owner_client.post(
                "/api/chat", json={"conversation_id": random_id, "message": "Hi"}
            ).status_code,
            401,
        )

    def test_session_cookie_flags_and_owner_isolation(self) -> None:
        session_resp = self.owner_client.post("/api/session")
        self.assertEqual(session_resp.status_code, 200)
        set_cookie = session_resp.headers.get("Set-Cookie", "")
        self.assertIn("HttpOnly", set_cookie)
        self.assertIn("SameSite=Lax", set_cookie)

        mock_sdk = MagicMock()
        mock_sdk.models.generate_content.return_value = SimpleNamespace(text="Private reply")
        with patch("app.services.gemini_service.genai.Client", return_value=mock_sdk):
            chat_resp = self.owner_client.post(
                "/api/chat", json={"message": "My private banking question"}
            )
        self.assertEqual(chat_resp.status_code, 200)
        conv_id = chat_resp.get_json()["conversation_id"]

        # Second authenticated user cannot list, view, rename, delete, or append
        self.assertEqual(self.other_client.post("/api/session").status_code, 200)
        other_list = self.other_client.get("/api/conversations")
        self.assertEqual(other_list.status_code, 200)
        self.assertEqual(other_list.get_json()["conversations"], [])

        self.assertEqual(
            self.other_client.get(f"/api/conversations/{conv_id}").status_code, 404
        )
        self.assertEqual(
            self.other_client.patch(
                f"/api/conversations/{conv_id}", json={"title": "Hijacked"}
            ).status_code,
            404,
        )
        self.assertEqual(
            self.other_client.delete(f"/api/conversations/{conv_id}").status_code, 404
        )
        with patch("app.services.gemini_service.genai.Client", return_value=mock_sdk):
            self.assertEqual(
                self.other_client.post(
                    "/api/chat", json={"conversation_id": conv_id, "message": "Leak"}
                ).status_code,
                404,
            )

        # Owner still sees the uncorrupted conversation
        owner_conv = self.owner_client.get(f"/api/conversations/{conv_id}")
        self.assertEqual(owner_conv.status_code, 200)
        self.assertEqual(owner_conv.get_json()["conversation"]["title"], "My private banking question")

    def test_conversation_crud_search_rename_delete_and_cors_credentials(self) -> None:
        self.assertEqual(self.owner_client.post("/api/session").status_code, 200)

        # Create empty conversation
        create_resp = self.owner_client.post("/api/conversations")
        self.assertEqual(create_resp.status_code, 201)
        empty_id = create_resp.get_json()["conversation"]["conversation_id"]
        self.assertEqual(create_resp.get_json()["conversation"]["title"], "New Chat")

        # First chat on empty conversation auto-generates title
        mock_sdk = MagicMock()
        mock_sdk.models.generate_content.return_value = SimpleNamespace(text="Flask uses routes.")
        with patch("app.services.gemini_service.genai.Client", return_value=mock_sdk):
            chat1 = self.owner_client.post(
                "/api/chat",
                json={"conversation_id": empty_id, "message": "Explain Flask routing"},
            )
            chat2 = self.owner_client.post(
                "/api/chat",
                json={"message": "React hooks tutorial"},
            )
        self.assertEqual(chat1.status_code, 200)
        self.assertEqual(chat1.get_json()["title"], "Explain Flask routing")
        react_id = chat2.get_json()["conversation_id"]

        # Search filtering
        search_resp = self.owner_client.get("/api/conversations?q=react")
        self.assertEqual(search_resp.status_code, 200)
        items = search_resp.get_json()["conversations"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["conversation_id"], react_id)

        # Rename validation and success
        self.assertEqual(
            self.owner_client.patch(
                f"/api/conversations/{empty_id}", json={"title": "   "}
            ).status_code,
            400,
        )
        rename_resp = self.owner_client.patch(
            f"/api/conversations/{empty_id}", json={"title": "Flask Routing Guide"}
        )
        self.assertEqual(rename_resp.status_code, 200)
        self.assertEqual(rename_resp.get_json()["conversation"]["title"], "Flask Routing Guide")

        # Delete
        del_resp = self.owner_client.delete(f"/api/conversations/{empty_id}")
        self.assertEqual(del_resp.status_code, 200)
        self.assertEqual(
            self.owner_client.get(f"/api/conversations/{empty_id}").status_code, 404
        )

        # CORS credentials header for allowed origin only
        cors_ok = self.owner_client.get(
            "/api/conversations", headers={"Origin": "http://localhost:5173"}
        )
        self.assertEqual(
            cors_ok.headers.get("Access-Control-Allow-Credentials"), "true"
        )
        self.assertEqual(
            cors_ok.headers.get("Access-Control-Allow-Origin"), "http://localhost:5173"
        )


class SystemPromptTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_client_cache()
        conversation_store.clear()

    def tearDown(self) -> None:
        conversation_store.clear()
        clear_client_cache()

    def test_default_system_instruction_passed_to_gemini(self) -> None:
        client = create_app(TestConfig).test_client()
        mock_sdk = MagicMock()
        mock_sdk.models.generate_content.return_value = SimpleNamespace(text="Clear explanation")

        with patch("app.services.gemini_service.genai.Client", return_value=mock_sdk):
            resp = client.post("/api/chat", json={"message": "Explain recursion simply"})

        self.assertEqual(resp.status_code, 200)
        _, kwargs = mock_sdk.models.generate_content.call_args
        self.assertEqual(kwargs["config"].system_instruction, DEFAULT_SYSTEM_PROMPT)
        self.assertIn("friendly", kwargs["config"].system_instruction.lower())
        self.assertIn("do not invent facts", kwargs["config"].system_instruction.lower())

    def test_custom_system_prompt_override_is_respected(self) -> None:
        class CustomPromptConfig(TestConfig):
            GEMINI_SYSTEM_PROMPT = "You are a concise Python tutor."

        client = create_app(CustomPromptConfig).test_client()
        mock_sdk = MagicMock()
        mock_sdk.models.generate_content.return_value = SimpleNamespace(text="Use a list.")

        with patch("app.services.gemini_service.genai.Client", return_value=mock_sdk):
            resp = client.post("/api/chat", json={"message": "How do I store items?"})

        self.assertEqual(resp.status_code, 200)
        _, kwargs = mock_sdk.models.generate_content.call_args
        self.assertEqual(kwargs["config"].system_instruction, "You are a concise Python tutor.")


class SecurityAndErrorHandlingTests(unittest.TestCase):
    def setUp(self) -> None:
        clear_client_cache()
        conversation_store.clear()

    def tearDown(self) -> None:
        conversation_store.clear()
        clear_client_cache()

    def test_gitignore_and_env_example_placeholders(self) -> None:
        root_dir = Path(__file__).resolve().parents[2]
        gitignore_text = (root_dir / ".gitignore").read_text(encoding="utf-8")
        env_example_text = (root_dir / ".env.example").read_text(encoding="utf-8")

        self.assertIn(".env", gitignore_text.splitlines())
        self.assertIn("GEMINI_API_KEY=your_gemini_api_key_here", env_example_text)
        self.assertIn("FLASK_DEBUG=false", env_example_text)

    def test_placeholder_api_key_returns_503(self) -> None:
        class PlaceholderKeyConfig(TestConfig):
            GEMINI_API_KEY = "your_gemini_api_key_here"

        client = create_app(PlaceholderKeyConfig).test_client()
        resp = client.post("/api/chat", json={"message": "Hello"})
        self.assertEqual(resp.status_code, 503)
        self.assertNotIn("your_gemini_api_key_here", resp.get_data(as_text=True))

    def test_cors_allows_only_configured_origins(self) -> None:
        client = create_app(TestConfig).test_client()
        allowed = client.get("/api/health", headers={"Origin": "http://localhost:5173"})
        blocked = client.get("/api/health", headers={"Origin": "https://evil.example.com"})

        self.assertEqual(allowed.headers.get("Access-Control-Allow-Origin"), "http://localhost:5173")
        self.assertIsNone(blocked.headers.get("Access-Control-Allow-Origin"))

    def test_no_stack_trace_or_api_key_in_logs_or_responses(self) -> None:
        secret = "secret-api-key-value-12345"

        class SecretTestConfig(TestConfig):
            GEMINI_API_KEY = secret
            DEBUG = True
            TESTING = False

        app = create_app(SecretTestConfig)
        client = app.test_client()

        mock_sdk = MagicMock()
        mock_sdk.models.generate_content.side_effect = RuntimeError(
            f"Transport exploded with key={secret}"
        )

        with patch("app.services.gemini_service.genai.Client", return_value=mock_sdk):
            with self.assertLogs("app.services.gemini_service", level="ERROR") as captured_logs:
                resp = client.post("/api/chat", json={"message": "Hello"})

        self.assertEqual(resp.status_code, 502)
        body = resp.get_data(as_text=True)
        logs_text = "\n".join(captured_logs.output)

        self.assertNotIn(secret, body)
        self.assertNotIn("Traceback", body)
        self.assertNotIn(secret, logs_text)
        self.assertNotIn("Traceback", logs_text)

    def test_unhandled_route_exception_returns_safe_json_without_traceback(self) -> None:
        class DebugOffTestingConfig(TestConfig):
            DEBUG = True
            TESTING = False

        app = create_app(DebugOffTestingConfig)

        @app.get("/api/boom")
        def boom():
            raise RuntimeError("sensitive internal detail")

        client = app.test_client()
        with self.assertLogs("app", level="ERROR") as captured_logs:
            resp = client.get("/api/boom")

        self.assertEqual(resp.status_code, 500)
        self.assertEqual(resp.get_json(), {"error": "Internal server error."})
        logs_text = "\n".join(captured_logs.output)
        self.assertNotIn("sensitive internal detail", logs_text)
        self.assertNotIn("Traceback", logs_text)

        not_found = client.get("/api/nonexistent")
        self.assertEqual(not_found.status_code, 404)
        self.assertEqual(not_found.get_json(), {"error": "Not Found"})


if __name__ == "__main__":
    unittest.main()
