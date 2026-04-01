import unittest
import sys
import os

# 确保能导入项目中的模块
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PolicyGraph_Pro.processor.aligner import EntityAligner


class TestEntityAligner(unittest.TestCase):
    """
    针对实体对齐模块的单元测试 (Unit Test)
    体现测开岗位的工程严谨性：对边界条件、正则清洗、别名映射进行专项验证
    """

    def setUp(self):
        # 每个测试用例执行前都会运行，初始化阈值为 85
        self.aligner = EntityAligner(threshold=85)

    def test_normalize_basic(self):
        """测试基础清洗逻辑：空格、换行、书名号"""
        self.assertEqual(self.aligner.normalize("  《工信部》  "), "工业和信息化部")
        self.assertEqual(self.aligner.normalize("科技部\n"), "科学技术部")

    def test_alias_mapping(self):
        """测试专家知识映射（别名表）"""
        self.assertEqual(self.aligner.normalize("发改委"), "国家发展和改革委员会")
        self.assertEqual(self.aligner.normalize("卫健委"), "国家卫生健康委员会")

    def test_is_same_entity_exact(self):
        """测试完全匹配和别名匹配"""
        # 别名匹配
        self.assertTrue(self.aligner.is_same_entity("工信部", "工业和信息化部"))
        # 完全一致
        self.assertTrue(self.aligner.is_same_entity("教育部", "教育部"))

    def test_is_same_entity_fuzzy(self):
        """测试模糊匹配阈值"""
        # 高度相似（应通过）
        self.assertTrue(self.aligner.is_same_entity("工业信息化部", "工业和信息化部"))
        # 完全不同（应拒绝）
        self.assertFalse(self.aligner.is_same_entity("农业部", "工业和信息化部"))

    def test_align_triplets_integration(self):
        """测试整个三元组列表的对齐替换逻辑"""
        raw_triplets = [
            {"subject": "工信部", "relation": "发布", "object": "互联网计划"},
            {"subject": "某研究中心", "relation": "参与", "object": "发改委"}
        ]
        # 模拟数据库中已有的标准名称
        existing = ["工业和信息化部", "国家发展和改革委员会"]

        aligned = self.aligner.align_triplets(raw_triplets, existing)

        # 验证对齐后的结果
        self.assertEqual(aligned[0]['subject'], "工业和信息化部")
        self.assertEqual(aligned[1]['object'], "国家发展和改革委员会")


if __name__ == '__main__':
    # 使用 verbosity=2 展示详细测试进度
    unittest.main(verbosity=2)