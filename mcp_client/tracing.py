from __future__ import annotations
from dataclasses import dataclass,asdict
from datetime import datetime,timezone
import uuid
@dataclass
class TraceEvent:
    timestamp:str; server:str; tool:str; arguments_summary:str; duration_ms:int; status:str; result_summary:str=""; error:str|None=None
    def dump(self):return asdict(self)
class Trace:
    def __init__(self):self.events:list[TraceEvent]=[]
    def add(self,**data):self.events.append(TraceEvent(timestamp=datetime.now(timezone.utc).isoformat(),**data))
    def dump(self):return [e.dump() for e in self.events]
