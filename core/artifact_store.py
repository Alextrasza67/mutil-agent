"""
Artifact Store: 产出物统一存储
- Git版本控制（必须commit）
- Chroma向量检索（历史PRD/代码复用）
"""
import os
import git
import hashlib
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime

try:
    import chromadb
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    CHROMA_AVAILABLE = True
except ImportError:
    CHROMA_AVAILABLE = False

class ArtifactStore:
    def __init__(self, base_path: str = "projects", vector_db_path: str = "vector_db"):
        self.base_path = Path(base_path)
        self.base_path.mkdir(exist_ok=True)

        # Git仓库初始化
        self.repo = None
        if (self.base_path / ".git").exists():
            self.repo = git.Repo(self.base_path)
        else:
            self.repo = git.Repo.init(self.base_path)

        # 向量数据库（用于RAG检索历史项目）
        self.chroma_client = None
        self.collection = None
        if CHROMA_AVAILABLE:
            self.chroma_client = chromadb.PersistentClient(path=vector_db_path)
            self.collection = self.chroma_client.get_or_create_collection(
                name="artifacts",
                embedding_function=SentenceTransformerEmbeddingFunction(model_name="all-MiniLM-L6-v2")
            )

    def save_artifact(self, project_id: str, artifact_type: str, 
                      content: str, version: str = "1.0.0",
                      metadata: Dict = None) -> str:
        """保存产出物并自动Git提交"""

        # 标准化路径: projects/{project_id}/{type}_v{version}.md
        safe_type = artifact_type.replace("/", "_")
        filename = f"{safe_type}_v{version}.md"
        file_path = self.base_path / project_id / filename
        file_path.parent.mkdir(parents=True, exist_ok=True)

        # 写入内容
        header = f"""---
project: {project_id}
type: {artifact_type}
version: {version}
created: {datetime.now().isoformat()}
metadata: {metadata or {}}
---

"""
        full_content = header + content
        file_path.write_text(full_content, encoding="utf-8")

        # Git提交
        self.repo.index.add([str(file_path.relative_to(self.base_path))])
        commit_msg = f"[{project_id}] {artifact_type} v{version}"
        commit = self.repo.index.commit(commit_msg)

        # 向量入库（用于历史检索）
        if self.collection:
            doc_id = f"{project_id}:{artifact_type}:{version}:{commit.hexsha[:8]}"
            self.collection.add(
                documents=[content[:5000]],  # 限制长度
                metadatas=[{
                    "project": project_id,
                    "type": artifact_type,
                    "version": version,
                    "commit": commit.hexsha,
                    "path": str(file_path)
                }],
                ids=[doc_id]
            )

        return str(file_path)

    def get_artifact(self, project_id: str, artifact_type: str, 
                     version: Optional[str] = None) -> Optional[str]:
        """读取产出物"""
        project_dir = self.base_path / project_id
        if not project_dir.exists():
            return None

        if version:
            file_path = project_dir / f"{artifact_type}_v{version}.md"
            if file_path.exists():
                return file_path.read_text(encoding="utf-8")
        else:
            # 找最新版本
            files = sorted(project_dir.glob(f"{artifact_type}_v*.md"))
            if files:
                return files[-1].read_text(encoding="utf-8")
        return None

    def search_history(self, query: str, artifact_type: Optional[str] = None,
                       n_results: int = 5) -> List[Dict]:
        """RAG检索历史项目产出物"""
        if not self.collection:
            return []

        where_filter = {"type": artifact_type} if artifact_type else None
        results = self.collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where_filter
        )

        artifacts = []
        for i in range(len(results["ids"][0])):
            artifacts.append({
                "id": results["ids"][0][i],
                "content": results["documents"][0][i][:500],
                "metadata": results["metadatas"][0][i],
                "distance": results["distances"][0][i]
            })
        return artifacts

    def list_project_artifacts(self, project_id: str) -> List[Dict]:
        """列出项目所有产出物"""
        project_dir = self.base_path / project_id
        if not project_dir.exists():
            return []

        artifacts = []
        for f in project_dir.glob("*_v*.md"):
            parts = f.stem.split("_v")
            if len(parts) == 2:
                artifacts.append({
                    "type": parts[0],
                    "version": parts[1],
                    "path": str(f),
                    "size": f.stat().st_size
                })
        return sorted(artifacts, key=lambda x: x["path"])
