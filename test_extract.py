from core.llm_processor import LLMProcessor
import json

# 配置你的 API
API_KEY = "sk-791cd6d4954445a497c59770aa4630ca"
API_URL = "https://api.deepseek.com/chat/completions"

processor = LLMProcessor(API_KEY, API_URL)

# 文档 1 的文本（截取关键部分）
text1 = """为深入贯彻落实《中华人民共和国科学技术进步法》... 交通运输部印发了《交通运输部促进科技成果转化办法》... 内容包括收益分配、绩效评价等..."""
# 文档 2 的文本
text2 = """科技部关于废止部分规章的决定... 废止5部规章：1.基因工程安全管理办法 2.国家科技计划管理暂行规定... 依据《规章制定程序条例》"""

print("正在抽取文档 1...")
res1 = processor.extract_triplets(text1)
print(json.dumps(res1, ensure_ascii=False, indent=2))

print("\n正在抽取文档 2...")
res2 = processor.extract_triplets(text2)
print(json.dumps(res2, ensure_ascii=False, indent=2))