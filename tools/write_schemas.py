from pathlib import Path
from aetheratlas.project import Project,Dataset,canonical
from aetheratlas.segment import Segment
root=Path("schemas")
root.mkdir(exist_ok=True)
(root/"project-v1.json").write_bytes(canonical(Project.model_json_schema()))
(root/"dataset-v1.json").write_bytes(canonical(Dataset.model_json_schema()))
(root/"segment-v1.json").write_bytes(canonical(Segment.model_json_schema()))

from aetheratlas.evidence import Lab,Query
from aetheratlas.gazetteer import Search
(root/"history-lab-v1.json").write_bytes(canonical(Lab.model_json_schema()))
(root/"history-query-v1.json").write_bytes(canonical(Query.model_json_schema()))
(root/"history-search-v1.json").write_bytes(canonical(Search.model_json_schema()))

from aetheratlas.quantitative import Quantitative,Query as AnalysisQuery
(root/"analysis-lab-v1.json").write_bytes(canonical(Quantitative.model_json_schema()))
(root/"analysis-query-v1.json").write_bytes(canonical(AnalysisQuery.model_json_schema()))

from aetheratlas.cinematic import Film
(root/"cinema-film-v1.json").write_bytes(canonical(Film.model_json_schema()))

from aetheratlas.script_plan import Script
(root/"documentary-script-v1.json").write_bytes(canonical(Script.model_json_schema()))

from aetheratlas.local_narration import VoiceLock
(root/"voice-lock-v1.json").write_bytes(canonical(VoiceLock.model_json_schema()))
