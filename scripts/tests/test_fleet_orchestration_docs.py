"""Regression checks for the fleet-orchestration design documents.

These checks are dependency-free. They validate cross-document status/version
pointers, not the correctness or implementation of the fleet.
"""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
DESIGN = ROOT / "docs" / "design"
ARCHITECTURE = DESIGN / "dev-fleet-orchestration-architecture.md"
CONTRACT = DESIGN / "dev-fleet-orchestration-contracts-v1.0.0-rc7.md"
ROADMAP = DESIGN / "dev-fleet-orchestration-development-roadmap-v0.1.md"
HANDOFF = DESIGN / "dev-fleet-orchestration-handoff.md"


class FleetOrchestrationDocumentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.architecture = ARCHITECTURE.read_text(encoding="utf-8")
        cls.contract = CONTRACT.read_text(encoding="utf-8")
        cls.roadmap = ROADMAP.read_text(encoding="utf-8")
        cls.handoff = HANDOFF.read_text(encoding="utf-8")

    def test_rc7_freeze_target_uses_current_candidate(self):
        self.assertIn("批准时 rc7 → v1.0.0", self.contract)
        self.assertNotIn("批准时 rc6 → v1.0.0", self.contract)

    def test_architecture_records_s0_ratification(self):
        self.assertIn("FLEET-S0-APPROVAL-001", self.architecture)
        self.assertIn("v0.3.3 已由", self.architecture)
        self.assertNotIn("v0.3.3 待用户追认", self.architecture)

    def test_roadmap_points_to_v033_architecture(self):
        self.assertIn("当前文档标注 v0.3.3", self.roadmap)
        self.assertNotIn("当前文档标注 v0.3.2", self.roadmap)

    def test_roadmap_current_prompt_targets_s1(self):
        start = self.roadmap.index("## 24. 可直接交给编程智能体的开工提示词")
        end = self.roadmap.index("## 25. 本大纲的完成状态", start)
        current_prompt = self.roadmap[start:end]
        self.assertIn("S1 契约冻结前", current_prompt)
        self.assertNotIn("当前只执行 FLEET-S0-001", current_prompt)

    def test_roadmap_acknowledges_partial_event_store_implementation(self):
        start = self.roadmap.index("## 25. 本大纲的完成状态")
        end = self.roadmap.index("## 26. S0 执行记录", start)
        current_status = self.roadmap[start:end]
        self.assertIn("EventStore 垂直切片", current_status)
        self.assertNotIn("实现代码仍然为零", current_status)
        self.assertIn("不得进入 S2", current_status)

    def test_handoff_preserves_both_s1_hard_gates(self):
        self.assertIn("独立外部交叉评审", self.handoff)
        self.assertIn("用户正式批准契约冻结", self.handoff)
        self.assertIn("不得进入 S2", self.handoff)
        self.assertIn("FLEET-S0-APPROVAL-001", self.handoff)


if __name__ == "__main__":
    unittest.main()
