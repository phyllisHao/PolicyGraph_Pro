from py2neo import Graph, Node, Relationship
import logging

logger = logging.getLogger("Neo4jHandler")


class Neo4jHandler:
    def __init__(self, uri, user, password):
        """
        初始化 Neo4j 连接
        """
        try:
            self.graph = Graph(uri, auth=(user, password))
            logger.info("成功连接到 Neo4j 数据库")
            # 在启动时自动创建索引和约束，体现专业性
            self._prepare_constraints()
        except Exception as e:
            logger.error(f"Neo4j 连接失败: {e}")
            raise e

    def _prepare_constraints(self):
        """
        预先创建唯一性约束，防止数据重复，并提高查询效率
        这是面试时的加分点
        """
        try:
            # 假设我们主要的实体标签是 'Entity'，根据你的论文可以细化为 'Policy', 'Agency' 等
            self.graph.run("CREATE CONSTRAINT IF NOT EXISTS FOR (n:Entity) REQUIRE n.name IS UNIQUE")
            logger.info("数据库唯一性约束已就绪")
        except Exception as e:
            logger.warning(f"创建约束失败（可能已存在或版本不支持）: {e}")

    def save_triplets(self, triplets):
        """
        将三元组保存到 Neo4j
        使用 MERGE 语句确保幂等性（即重复执行不会产生重复数据）
        """
        success_count = 0
        for item in triplets:
            try:
                sub_name = item.get('subject')
                rel_type = item.get('relation')
                obj_name = item.get('object')

                if not all([sub_name, rel_type, obj_name]):
                    continue

                # Cypher 语句：创建/匹配节点，并创建关系
                # 使用 MERGE 防止重复创建实体
                query = """
                MERGE (s:Entity {name: $sub_name})
                MERGE (o:Entity {name: $obj_name})
                MERGE (s)-[r:RELATION {type: $rel_type}]->(o)
                ON CREATE SET r.created_at = timestamp()
                """

                self.graph.run(query, sub_name=sub_name, obj_name=obj_name, rel_type=rel_type)
                success_count += 1
            except Exception as e:
                logger.error(f"保存三元组出错: {item}, 错误: {e}")

        logger.info(f"成功保存 {success_count} 条关系到图数据库")

    def clear_all(self):
        """
        清空数据库（谨慎使用，通常用于测试环境）
        """
        self.graph.run("MATCH (n) DETACH DELETE n")
        logger.info("数据库已清空")