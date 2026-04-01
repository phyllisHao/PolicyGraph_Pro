import json
import logging
import os
import sys
import re

# 确保可以导入项目根目录下的模块
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# 根据你的项目结构修正：main.py 中使用的是 core.llm_processor
from PolicyGraph_Pro.core.llm_processor import LLMProcessor

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("Benchmark")


class BenchmarkTester:
    def __init__(self, api_key=None, api_url="https://api.deepseek.com/chat/completions"):
        """
        初始化评估器
        api_key: 用于调用 LLMProcessor 时的 API 密钥
        """
        # 优先从环境变量获取 API KEY，如果参数传入则覆盖
        self.api_key = api_key or os.getenv("DEEPSEEK_API_KEY", "your_api_key_here")
        self.processor = LLMProcessor(api_key=self.api_key, api_url=api_url)

        # --- 核心：定义黄金标准 (Ground Truth) ---
        self.test_cases = [
            {
                "title": "样本 1: 工业互联网政策",
                "text": "工信部发布了《工业互联网高质量发展计划》，由中国工业互联网研究院负责标准制定。",
                "gold_standard": [
                    {"subject": "工信部", "relation": "发布", "object": "工业互联网高质量发展计划"},
                    {"subject": "中国工业互联网研究院", "relation": "负责", "object": "标准制定"}
                ]
            },
            {
                "title": "样本 2: 科技成果转化",
                "text": "交通运输部印发《科技成果转化办法》，旨在加强人工智能在交通领域的应用。",
                "gold_standard": [
                    {"subject": "交通运输部", "relation": "发布", "object": "科技成果转化办法"},
                    {"subject": "科技成果转化办法", "relation": "涉及", "object": "人工智能"},
                    {"subject": "人工智能", "relation": "应用场景", "object": "交通领域"}
                ]
            }
        ]

    def _normalize_triplet(self, triplet):
        """
        归一化处理：去除空格、书名号，统一小写，增强匹配的鲁棒性
        """

        def clean(s):
            if not s: return ""
            return re.sub(r'[《》“”"\' ]', '', str(s)).lower()

        # 兼容不同的键名：subject/source, relation/type, object/target
        return (
            clean(triplet.get('subject') or triplet.get('source')),
            clean(triplet.get('relation') or triplet.get('type')),
            clean(triplet.get('object') or triplet.get('target'))
        )

    def calculate_metrics(self, pred_triplets, gold_triplets):
        """
        核心算法：计算准确率、召回率和 F1 值，并返回差异项
        """
        if not pred_triplets: return 0, 0, 0, [], gold_triplets

        # 转换为归一化后的映射
        pred_map = {self._normalize_triplet(t): t for t in pred_triplets}
        gold_map = {self._normalize_triplet(t): t for t in gold_triplets}

        pred_set = set(pred_map.keys())
        gold_set = set(gold_map.keys())

        # 交集：预测正确的数量
        correct_keys = pred_set.intersection(gold_set)

        # 差异分析
        missing = [gold_map[k] for k in (gold_set - pred_set)]
        extra = [pred_map[k] for k in (pred_set - gold_set)]

        correct_count = len(correct_keys)
        precision = correct_count / len(pred_set) if len(pred_set) > 0 else 0
        recall = correct_count / len(gold_set) if len(gold_set) > 0 else 0
        f1 = 2 * precision * recall / (precision + recall) if (precision + recall) > 0 else 0

        return precision, recall, f1, extra, missing

    def _draw_progress_bar(self, score, length=20):
        """生成一个简单的可视化进度条"""
        filled = int(length * score)
        bar = "█" * filled + "░" * (length - filled)
        return f"[{bar}] {score:.2%}"

    def run_benchmark(self, mock_mode=True):
        """
        执行评估流程
        mock_mode: True 为模拟测试模式，False 为调用真实 LLM
        """
        print("\n" + "=" * 60)
        print("      知识图谱抽取质量评估报告 (Benchmark Professional)")
        print("=" * 60)

        total_f1 = 0

        for i, case in enumerate(self.test_cases):
            print(f"正在测试样本 {i + 1}: {case['title']}")

            if mock_mode:
                # 模拟逻辑
                prediction = [
                    {"subject": "工信部", "relation": "发布", "object": "工业互联网高质量发展计划"},
                    {"subject": "中国工业互联网研究院", "relation": "负责", "object": "标准制定"}
                ] if i == 0 else [
                    {"subject": "交通运输部", "relation": "发布", "object": "科技成果转化办法"}
                ]
            else:
                try:
                    prediction = self.processor.extract_triplets(case['text'])
                except Exception as e:
                    logger.error(f"提取失败: {e}")
                    prediction = []

            p, r, f1, extra, missing = self.calculate_metrics(prediction, case['gold_standard'])
            total_f1 += f1

            print(f"  - 准确率 (P): {p:.2%}")
            print(f"  - 召回率 (R): {r:.2%}")
            print(f"  - F1-Score:  {self._draw_progress_bar(f1)}")

            if extra:
                print(f"  [!] 多余提取 (Noise): {extra}")
            if missing:
                print(f"  [?] 漏掉提取 (Missing): {missing}")
            print("-" * 40)

        avg_f1 = total_f1 / len(self.test_cases)
        print(f"\n系统最终平均 F1 值: {self._draw_progress_bar(avg_f1, length=30)}")

        if avg_f1 < 0.8:
            print("\n建议：当前 F1 低于 80%，建议优化 Prompt 增加对‘隐含关系’的引导。")
        else:
            print("\n提示：系统表现良好，可尝试增加更复杂的长文本测试案例。")

        print("=" * 60)
        return avg_f1


if __name__ == "__main__":
    # 使用测试
    # 你可以运行 python processor/benchmark_tester.py 来查看此报告
    tester = BenchmarkTester()
    tester.run_benchmark(mock_mode=True)