from typing import TypedDict,Any
class ResearchState(TypedDict, total=False):
    request:str; capabilities:dict; plan:dict; actions:list[dict]; evidence:list[dict]; report:str; coverage:int; iteration:int; errors:list[str]

