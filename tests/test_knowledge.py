import sys
import unittest

from timekanban.ai_review import knowledge_text, model_messages
from timekanban.pet import SPRITE, main


class KnowledgeTests(unittest.TestCase):
    def test_review_and_coach_prompts_include_the_editable_file(self):
        knowledge = knowledge_text()
        self.assertIn("不要编造没有出现在事实里的时长", knowledge)
        messages = model_messages(
            {"goals": [], "switches": 0, "bursts": [], "sites": [], "demo_data": True}
        )
        system = messages[0]["content"]
        self.assertIn(knowledge, system)
        self.assertIn("demo_data", messages[1]["content"])
        self.assertNotIn("bilibili.com", system)

    def test_sprite_is_stored_and_the_pet_does_not_open_off_macos(self):
        self.assertTrue(SPRITE.is_file())
        self.assertGreater(SPRITE.stat().st_size, 1000)
        if sys.platform == "darwin":
            return
        self.assertEqual(main([]), 2)
