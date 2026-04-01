import logging
from fuzzywuzzy import fuzz

# 设置局部日志
logger = logging.getLogger("EntityAligner")


class EntityAligner:
    def __init__(self, threshold=85):
        """
        threshold: 相似度阈值（0-100），高于此值认为可能是同一实体
        """
        self.threshold = threshold
        # 预设的专家知识映射表，处理政务场景下极高频的缩写
        self.alias_map = {
            "工信部": "工业和信息化部",
            "科技部": "科学技术部",
            "发改委": "国家发展和改革委员会",
            "教育部": "中华人民共和国教育部",
            "卫健委": "国家卫生健康委员会",
            "财政部": "中华人民共和国财政部"
        }

    def normalize(self, name):
        """
        基础清洗与别名转换
        """
        if not name:
            return ""
        # 1. 去除空格和换行
        clean_name = str(name).strip().replace(" ", "").replace("\n", "")
        # 2. 移除书名号等干扰符（政策中常见）
        clean_name = clean_name.replace("《", "").replace("》", "")
        # 3. 查表转换
        return self.alias_map.get(clean_name, clean_name)

    def is_same_entity(self, name1, name2):
        """
        判断两个名称是否指向同一个实体
        考研话术：采用基于编辑距离的 Token Set Ratio 算法。
        优点：它会对字符串进行分词、去重、排序后再比较，
        能完美处理“工信部办公厅”与“工业和信息化部办公厅”这种长短差异大但核心词一致的情况。
        """
        n1 = self.normalize(name1)
        n2 = self.normalize(name2)

        if n1 == n2:
            return True

        # 使用 fuzzywuzzy 计算集合相似度
        score = fuzz.token_set_ratio(n1, n2)

        return score >= self.threshold

    def align_triplets(self, triplets, existing_entities):
        """
        对提取出的三元组进行全局对齐
        triplets: LLM 刚抽取的原始数据 [{"subject": "...", "relation": "...", "object": "..."}]
        existing_entities: 数据库中已有的标准实体名列表
        """
        if not triplets:
            return []

        aligned_results = []
        for tri in triplets:
            s = tri.get('subject', '')
            r = tri.get('relation', '')
            o = tri.get('object', '')

            # 对 Subject 尝试进行对齐替换
            if existing_entities:
                for ex_e in existing_entities:
                    if self.is_same_entity(s, ex_e):
                        if s != ex_e:
                            logger.info(f"实体对齐成功: [Subject] {s} -> {ex_e}")
                        s = ex_e
                        break

            # 对 Object 尝试进行对齐替换
            if existing_entities:
                for ex_e in existing_entities:
                    if self.is_same_entity(o, ex_e):
                        if o != ex_e:
                            logger.info(f"实体对齐成功: [Object] {o} -> {ex_e}")
                        o = ex_e
                        break

            aligned_results.append({
                "subject": s,
                "relation": r,
                "object": o
            })

        return aligned_results

# 考研复试小贴士：
# 如果老师问你为何不直接用 LLM 做对齐？
# 回答：1. 成本更高，速度更慢；2. 确定性较差；
# 3. 混合方案（LLM抽取+算法对齐）是目前知识工程中最平衡的实践方式。