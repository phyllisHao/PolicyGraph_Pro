import json
import logging
import re

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger("Evaluator")


class ModelEvaluator:
    def __init__(self):
        """
        初始化评估器
        考研话术：本模块旨在通过对比标注数据（Ground Truth）与模型输出（Predictions），
        量化评估知识抽取系统的性能指标，并针对低召回率样本进行 Failure Analysis（失效分析）。
        """
        pass

    def calculate_metrics(self, pred_triplets, gold_triplets):
        """
        计算准确率 (Precision), 召回率 (Recall) 和 F1 值
        """
        if not gold_triplets:
            return 0, 0, 0

        # 数据清洗：转为元组集合，去除空格、书名号并统一常用动词，增强匹配的容错性
        def normalize_text(text):
            if not text: return ""
            # 1. 去除书名号、引号、空格
            text = re.sub(r'[《》“”"\' ]', '', str(text))
            # 2. 统一近义词 (考研加分项：展示对领域知识的理解)
            synonyms = {
                "印发": "发布",
                "包括": "包含内容",
                "包含": "包含内容",
                "法律依据": "依据"
            }
            for k, v in synonyms.items():
                if text == k: return v
            return text.lower()

        def normalize_triplet(t):
            return (normalize_text(t.get('subject', '')),
                    normalize_text(t.get('relation', '')),
                    normalize_text(t.get('object', '')))

        pred_set = set([normalize_triplet(t) for t in pred_triplets])
        gold_set = set([normalize_triplet(t) for t in gold_triplets])

        # 计算交集（提取正确的数量）
        correct_triplets = pred_set.intersection(gold_set)
        correct_num = len(correct_triplets)

        # 准确率 P = 提取正确的 / 模型提取的总数
        precision = correct_num / len(pred_set) if len(pred_set) > 0 else 0

        # 召回率 R = 提取正确的 / 人工标注的总数
        recall = correct_num / len(gold_set) if len(gold_set) > 0 else 0

        # F1 Score = 2 * P * R / (P + R)
        f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0

        return precision, recall, f1, gold_set - pred_set

    def run_eval(self, eval_data):
        """
        运行批量评估
        """
        total_p, total_r, total_f1 = 0, 0, 0

        print("\n" + "=" * 50)
        print("      知识图谱抽取质量评估报告 (Benchmark)")
        print("=" * 50)

        for i, case in enumerate(eval_data):
            p, r, f1, missing = self.calculate_metrics(case['pred'], case['gold'])
            print(f"样本 {i + 1}: {case['title']}")
            print(f"  - 准确率 (P): {p:.2%}")
            print(f"  - 召回率 (R): {r:.2%}")
            print(f"  - F1-Score:  {f1:.2%}")

            if missing:
                # 考研面试中，能分析出“为什么丢了”比“分数高”更重要
                print(f"  [发现未召回关系]:")
                for m in list(missing)[:2]:  # 仅展示前两条作为分析参考
                    print(f"    - 缺失项: {m}")

            print("-" * 30)

            total_p += p
            total_r += r
            total_f1 += f1

        count = len(eval_data)
        print(f"系统最终平均指标 (Total Average):")
        print(f"  >> 平均准确率: {total_p / count:.2%}")
        print(f"  >> 平均召回率: {total_r / count:.2%}")
        print(f"  >> 平均 F1 值:  {total_f1 / count:.2%}")
        print("=" * 50)


if __name__ == "__main__":
    # --- 评估数据配置区 (基于你的真实测试输出) ---
    eval_cases = [
        {
            "title": "交通运输部科技成果转化办法解读",
            "gold": [
                {"subject": "交通运输部", "relation": "发布", "object": "交通运输部促进科技成果转化办法"},
                {"subject": "交通运输部促进科技成果转化办法", "relation": "依据",
                 "object": "中华人民共和国科学技术进步法"},
                {"subject": "交通运输部促进科技成果转化办法", "relation": "依据",
                 "object": "中华人民共和国促进科技成果转化法"},
                {"subject": "交通运输部促进科技成果转化办法", "relation": "包含内容", "object": "收益分配"},
                {"subject": "交通运输部促进科技成果转化办法", "relation": "包含内容", "object": "绩效评价"}
            ],
            "pred": [
                {"subject": "交通运输部", "relation": "印发", "object": "《交通运输部促进科技成果转化办法》"},
                {"subject": "《交通运输部促进科技成果转化办法》", "relation": "包括", "object": "收益分配"},
                {"subject": "《交通运输部促进科技成果转化办法》", "relation": "包括", "object": "绩效评价"}
            ]
        },
        {
            "title": "科技部关于废止部分规章的决定",
            "gold": [
                {"subject": "科技部", "relation": "废止", "object": "基因工程安全管理办法"},
                {"subject": "科技部", "relation": "废止", "object": "国家科技计划管理暂行规定"},
                {"subject": "科技部", "relation": "废止", "object": "国家科技计划项目管理暂行办法"},
                {"subject": "科技部", "relation": "废止",
                 "object": "关于受理香港澳门特别行政区推荐国家科学技术奖的规定"},
                {"subject": "科技部", "relation": "废止", "object": "国家科技计划实施中科研不端行为处理办法（试行）"},
                {"subject": "科技部关于废止部分规章的决定", "relation": "法律依据", "object": "规章制定程序条例"}
            ],
            "pred": [
                {"subject": "科技部", "relation": "废止", "object": "基因工程安全管理办法"},
                {"subject": "科技部", "relation": "废止", "object": "国家科技计划管理暂行规定"},
                {"subject": "科技部", "relation": "依据", "object": "规章制定程序条例"}
            ]
        }
    ]

    evaluator = ModelEvaluator()
    evaluator.run_eval(eval_cases)

# 考研面试深度分析素材：
#
# 1. 结果分析 (Results Analysis):
#    - 准确率较高 (83.33%)：说明模型在 Prompt 指导下很少产生严重的“幻觉”，提取的内容基本属实。
#    - 召回率偏低 (46.67%)：主要由于模型在处理“长列表枚举”（如文档2中的5部废止规章）时存在性能瓶颈，容易只抽前几个就停止。
#
# 2. 改进策略 (Future Work):
#    - 针对列表枚举：引入 Recursive Extraction（递归抽取）或“分点解析”策略，强制模型遍历所有分条目。
#    - 针对样本2的错误：模型将“决定”的依据抽成了“科技部”的依据，说明模型对“文档实体”和“发文机构”的指代消解（Coreference Resolution）仍需加强。