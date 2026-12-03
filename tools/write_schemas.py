from pathlib import Path
from aetheratlas.project import Project,Dataset,canonical
from aetheratlas.segment import Segment
root=Path("schemas")
root.mkdir(exist_ok=True)
(root/"project-v1.json").write_bytes(canonical(Project.model_json_schema()))
(root/"dataset-v1.json").write_bytes(canonical(Dataset.model_json_schema()))
(root/"segment-v1.json").write_bytes(canonical(Segment.model_json_schema()))
