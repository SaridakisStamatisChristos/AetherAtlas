from pathlib import Path
from aetheratlas.project import Project,Dataset,canonical
root=Path("schemas")
root.mkdir(exist_ok=True)
(root/"project-v1.json").write_bytes(canonical(Project.model_json_schema()))
(root/"dataset-v1.json").write_bytes(canonical(Dataset.model_json_schema()))
